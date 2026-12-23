"""What the API answers from.

Both ways of running share one path: take the baskets the last sweep chose,
read their books from both exchanges at once, price them.

- on_request: a request does that when the last answer is too old.
- continuous: a loop does it every few seconds, writes the history and sends
  alerts, while a second process sweeps every market every few minutes.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from app.clients.http import UpstreamError
from app.clients.kalshi import Kalshi
from app.clients.polymarket import Polymarket
from app.config import BACKEND, Settings
from app.core.cache import TTLCache
from app.core.live import Pricer, Reading
from app.core.model import KALSHI, POLYMARKET, Basket, Book
from app.core.record import Recorder, is_gap
from app.core.shapes import basket_from_dict, quote_to_dict
from app.core.store import Store
from app.services.notifications import describe, notifiers

logger = logging.getLogger(__name__)

NEAR_SHOWN = 60


class Scanner:
    def __init__(self, settings: Settings, polymarket: Optional[Polymarket] = None, kalshi: Optional[Kalshi] = None, store: Optional[Store] = None):
        self.settings = settings
        self.polymarket, self.kalshi = polymarket or Polymarket(), kalshi or Kalshi()
        self.pricer = Pricer(self.polymarket, self.kalshi)
        self.continuous = settings.mode == "continuous"
        self.store = store or Store(folder=settings.data_dir if self.continuous else None, url=settings.published_at)
        self.cache = TTLCache()
        self.recorder: Optional[Recorder] = None
        self.notifiers = notifiers(settings) if self.continuous else []
        self.started = time.time()
        self._baskets: Tuple[float, List[Basket]] = (0.0, [])
        self._swept = 0.0
        self._watching = False
        self._tasks: List["asyncio.Task[None]"] = []
        self._sweeper: Optional[asyncio.subprocess.Process] = None
        self.readings = 0
        self.failed_readings = 0

    # -- answering ---------------------------------------------------------

    async def baskets(self) -> Tuple[Dict[str, Any], List[Basket]]:
        saved = await self.store.load("board", max_age=5 if self.continuous else 60) or {"at": 0, "counts": {}, "baskets": []}
        if saved["at"] != self._baskets[0] or not self._baskets[1]:
            self._baskets = (saved["at"], [basket_from_dict(b) for b in saved["baskets"]])
        now = time.time()
        # A market that has closed since the sweep has no books left to read.
        return saved, [b for b in self._baskets[1] if b.ends is None or b.ends > now - 86400]

    async def _read_board(self) -> Dict[str, Any]:
        saved, baskets = await self.baskets()
        reading = await self.pricer.quote(baskets)
        self.readings += 1
        if reading.errors:
            self.failed_readings += 1
        if len(reading.errors) == 2 and not reading.quotes:
            raise UpstreamError("both exchanges", "; ".join(reading.errors.values()), None)
        now = time.time()
        if self.recorder is not None and saved["at"]:
            await self._record(reading, saved, now)
        return self._board(reading, saved, now)

    def _board(self, reading: Reading, saved: Dict[str, Any], now: float) -> Dict[str, Any]:
        gaps = [q for q in reading.quotes if is_gap(q)]
        held = [q for q in reading.quotes if q.profit > 0 and not is_gap(q) and q.profit >= 0.05]
        near = [q for q in reading.sure if q.edge <= -0.00005][:NEAR_SHOWN]
        return {
            "at": now,
            "swept_at": saved.get("at"),
            "counts": saved.get("counts") or {},
            "sources": {name: {"ok": name not in reading.errors, "error": reading.errors.get(name)} for name in (POLYMARKET, KALSHI)},
            "gaps": [quote_to_dict(q, reading.books, now) for q in gaps],
            "held": [quote_to_dict(q, reading.books, now) for q in held],
            "near": [quote_to_dict(q, reading.books, now) for q in near],
        }

    async def board(self) -> Dict[str, Any]:
        ttl = self.settings.live_interval_seconds * 3 if self.continuous and self._tasks else self.settings.cache_ttl_seconds
        return (await self.cache.get("board", ttl, self._read_board)).value

    async def saved(self, name: str) -> Any:
        if name == "history" and self.recorder is not None:
            return self.recorder.to_dict()
        return await self.store.load(name)

    async def live_books(self, wanted: Dict[str, Tuple[str, str]]) -> Dict[str, Book]:
        """Books for the lists around the board: {key: (venue, token or ticker)}."""
        ours = {k: b for k, (v, b) in wanted.items() if v == POLYMARKET}
        theirs = {k: b for k, (v, b) in wanted.items() if v == KALSHI}
        answers = await asyncio.gather(self.polymarket.books(ours.values()), self.kalshi.books(theirs.values()), return_exceptions=True)
        out: Dict[str, Book] = {}
        for ids, answer in zip((ours, theirs), answers):
            found = answer if isinstance(answer, dict) else getattr(answer, "found", {})
            out.update({k: found[b] for k, b in ids.items() if b in found})
        return out

    # -- continuous mode ---------------------------------------------------

    async def _record(self, reading: Reading, saved: Dict[str, Any], now: float) -> None:
        assert self.recorder is not None
        first, self._watching = not self._watching, True
        new_sweep = saved["at"] != self._swept
        settled = {q.basket.id for q in reading.sure}
        if new_sweep and not saved.get("errors") and not saved.get("cut"):
            # A full pass keeps every gap there is: what it left out has closed.
            settled |= self.recorder.open_ids() - {b["id"] for b in saved.get("baskets") or []}
        began = self.recorder.note(reading.sure, settled, now, pulse=new_sweep and not reading.errors)
        self._swept = saved["at"]
        await asyncio.to_thread(self.store.save, "history", self.recorder.to_dict())
        if first:
            return  # everything is new to a process that has just started
        ids = {e["id"] for e in began}
        for quote in reading.quotes:
            if quote.basket.id in ids and quote.profit >= self.settings.alert_min_profit:
                for notifier in self.notifiers:
                    await notifier.send(describe(quote, now))

    async def _watch(self) -> None:
        while True:
            began = time.time()
            try:
                if await self.store.load("board", max_age=5):
                    await self.cache.refresh("board", self._read_board)
            except Exception as e:
                self.failed_readings += 1
                logger.warning("This reading failed: %s", e)
            await asyncio.sleep(max(2.0, self.settings.live_interval_seconds - (time.time() - began)))

    async def _keep_sweeping(self) -> None:
        """The sweep is heavy on the processor, so it gets a process of its own."""
        command = [sys.executable, "-m", "app.jobs.sweep", "--to", str(self.settings.data_dir), "--every", str(self.settings.sweep_interval_seconds)]
        while True:
            self._sweeper = await asyncio.create_subprocess_exec(*command, cwd=BACKEND)
            code = await self._sweeper.wait()
            logger.error("The sweeping process stopped (%s); starting it again", code)
            await asyncio.sleep(10)

    async def start(self) -> None:
        if not self.continuous or self._tasks:
            return
        self.recorder = Recorder(await self.store.load("history", max_age=0))
        self._tasks = [asyncio.create_task(self._watch()), asyncio.create_task(self._keep_sweeping())]

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
        if self._sweeper and self._sweeper.returncode is None:
            self._sweeper.terminate()
            await self._sweeper.wait()
        for notifier in self.notifiers:
            close = getattr(notifier, "close", None)
            if close:
                await close()
        await self.polymarket.close()
        await self.kalshi.close()

    def health(self) -> Dict[str, Any]:
        def calls(client: Any) -> List[Dict[str, Any]]:
            return [{"host": u.base_url.split("/")[2], "last_ok": u.last_ok, "last_error": u.last_error, **dict(u.stats)} for u in client.upstreams]

        return {
            "mode": self.settings.mode,
            "up_since": self.started,
            "readings": self.readings,
            "failed_readings": self.failed_readings,
            "board_age": self.cache.age("board"),
            "polymarket": calls(self.polymarket),
            "kalshi": calls(self.kalshi),
        }
