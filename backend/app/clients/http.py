"""One polite HTTP client per exchange.

Every request goes through `Upstream`, which paces calls under the exchange's
published limit, retries what is worth retrying with growing waits, honours
Retry-After, and counts everything it did, so a long run can be judged on
numbers instead of impressions.
"""
from __future__ import annotations

import asyncio
import logging
import random
import time
from collections import Counter
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional

import httpx
import orjson

logger = logging.getLogger(__name__)

RETRY_STATUSES = {408, 425, 429, 500, 502, 503, 504, 520, 522, 524}


class UpstreamError(Exception):
    """An exchange did not give a usable answer after every retry."""

    def __init__(self, source: str, detail: str, status: Optional[int] = None):
        super().__init__(f"{source}: {detail}")
        self.source, self.detail, self.status = source, detail, status


class SomeMissing(UpstreamError):
    """Part of a long list could not be read; `found` is the part that was."""

    def __init__(self, first: UpstreamError, found: Dict[str, Any]):
        super().__init__(first.source, first.detail, first.status)
        self.found = found


async def read_chunks(read: Callable[[List[str]], Awaitable[None]], wanted: Iterable[str], size: int, out: Dict[str, Any]) -> Dict[str, Any]:
    """Run `read` over `wanted` in chunks; each call puts what it finds in `out`."""
    ids = list(dict.fromkeys(wanted))
    answers = await asyncio.gather(*(read(ids[i : i + size]) for i in range(0, len(ids), size)), return_exceptions=True)
    failures = [a for a in answers if isinstance(a, BaseException)]
    for failure in failures:
        if not isinstance(failure, UpstreamError):
            raise failure
    if failures:
        raise SomeMissing(failures[0], out)
    return out


class Pacer:
    """At most `rate` units per second on average, with short bursts of `burst`.

    A call is one unit unless the exchange counts it as more."""

    def __init__(self, rate: float, burst: int, clock=time.monotonic, sleep=asyncio.sleep):
        self.rate, self.burst = rate, burst
        self._clock, self._sleep = clock, sleep
        self._tokens, self._at = float(burst), clock()
        self._pause_until = 0.0

    def pause(self, seconds: float) -> None:
        """Hold every caller back, after the exchange said 'too many'."""
        self._pause_until = max(self._pause_until, self._clock() + seconds)

    async def wait(self, cost: float = 1) -> None:
        while True:
            now = self._clock()
            if now < self._pause_until:
                await self._sleep(self._pause_until - now)
                continue
            self._tokens = min(self.burst, self._tokens + (now - self._at) * self.rate)
            self._at = now
            if self._tokens >= cost:
                self._tokens -= cost
                return
            await self._sleep((cost - self._tokens) / self.rate)


class Upstream:
    def __init__(
        self,
        name: str,
        base_url: str,
        *,
        rate: float,
        burst: int,
        concurrency: int = 10,
        attempts: int = 4,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout: float = 20.0,
        backoff: float = 0.5,
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.attempts = attempts
        self.backoff = backoff
        self.pacer = Pacer(rate, burst)
        self._gate = asyncio.Semaphore(concurrency)
        self._transport = transport
        self._timeout = httpx.Timeout(timeout, connect=8.0)
        self._limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
        self._http: Optional[httpx.AsyncClient] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self.stats: Counter = Counter()
        self.last_ok: Optional[float] = None
        self.last_error: Optional[str] = None

    def _client(self) -> httpx.AsyncClient:
        # A warm serverless instance can be handed a new event loop; a pooled
        # connection from the old one would fail, so the client follows the loop.
        loop = asyncio.get_running_loop()
        if self._http is None or self._loop is not loop:
            self._http = httpx.AsyncClient(
                headers={"Accept": "application/json", "Accept-Encoding": "gzip"},
                timeout=self._timeout,
                limits=self._limits,
                transport=self._transport,
                follow_redirects=False,
            )
            self._loop = loop
            self._gate = asyncio.Semaphore(self._limits.max_connections or 10)
        return self._http

    async def close(self) -> None:
        if self._http is not None and self._loop is asyncio.get_running_loop():
            await self._http.aclose()
        self._http = None

    async def get(self, path: str, params: Any = None, cost: float = 1) -> Any:
        return await self._send("GET", path, cost, params=params)

    async def read_batch(self, path: str, payload: Any) -> Any:
        """A POST that only reads: Polymarket's order-book batch, nothing else."""
        return await self._send("POST", path, 1, json=payload)

    async def _send(self, method: str, path: str, cost: float, **kwargs: Any) -> Any:
        client = self._client()
        problem, status = "no answer", None
        for attempt in range(self.attempts):
            await self.pacer.wait(cost)
            retry_after = None
            async with self._gate:
                self.stats["requests"] += 1
                try:
                    response = await client.request(method, self.base_url + path, **kwargs)
                    status = response.status_code
                    self.stats[f"status_{status}"] += 1
                    self.stats["bytes"] += response.num_bytes_downloaded
                    if status == 200:
                        data = orjson.loads(response.content)
                        self.last_ok = time.time()
                        return data
                    problem = f"{path} answered {status}"
                    retry_after = response.headers.get("retry-after") or response.headers.get("x-ratelimit-reset")
                    if status not in RETRY_STATUSES:
                        break
                except httpx.TransportError as e:
                    status = None
                    problem = f"{path} {type(e).__name__}"
                    self.stats["transport_errors"] += 1
                except orjson.JSONDecodeError:
                    problem = f"{path} answered something that is not JSON"
                    self.stats["bad_json"] += 1
            wait = self.backoff * 2**attempt * (1 + random.random() / 2)
            if retry_after and retry_after.replace(".", "", 1).isdigit():
                wait = max(wait, min(float(retry_after), 30.0))
            if status == 429:
                self.pacer.pause(wait)  # this call may be giving up, the next should still wait
            if attempt + 1 < self.attempts:
                self.stats["retries"] += 1
                await asyncio.sleep(wait)
        self.stats["failed"] += 1
        self.last_error = problem
        logger.warning("%s: %s", self.name, problem)
        raise UpstreamError(self.name, problem, status)
