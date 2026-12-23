"""Polymarket's public data: every open event, order books, large trades.

Read-only and keyless. Documented limits (https://docs.polymarket.com/quickstart/introduction/rate-limits):
500 event requests, 500 book batches and 300 trade requests per 10 seconds.
The paces below stay at about a fifth of that.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional

import httpx
import orjson

from app.clients.http import Upstream, read_chunks
from app.core.model import POLYMARKET, Book, Event, Market

logger = logging.getLogger(__name__)

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
DATA = "https://data-api.polymarket.com"

PAGE = 100  # the most /events/keyset returns at once
BOOKS_PER_CALL = 500  # the most /books takes at once

# The crawl is cut into windows of end dates, in hours from now, and the
# windows are read side by side. Chosen so each holds about as much data.
WINDOWS = (-48, 0, 6, 12, 24, 48, 72, 120, 168, 240, 336, 600, 1200, 2400, 4000, 5400)


def _time(value: Any) -> Optional[float]:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00").replace(" ", "T")
    text = re.sub(r"([+-]\d\d)$", r"\1:00", text)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def _number(value: Any) -> Optional[float]:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def _list(value: Any) -> List[str]:
    """Gamma sends lists as JSON text ('["Yes", "No"]') or as real lists."""
    if isinstance(value, str):
        try:
            value = orjson.loads(value)
        except orjson.JSONDecodeError:
            return []
    return [str(v) for v in value] if isinstance(value, list) else []


def yes_token(raw: Dict[str, Any]) -> Optional[str]:
    """The id its YES book is filed under.

    Markets made since the December 2026 upgrade carry `positionIds`; older
    ones carry `clobTokenIds`. Reading only the old field misses half of them.
    """
    newer = raw.get("version") == "v2"
    ids = _list(raw.get("positionIds")) if newer else []
    ids = ids or _list(raw.get("clobTokenIds")) or _list(raw.get("positionIds"))
    return ids[0] if len(ids) == 2 else None


def _won(raw: Dict[str, Any]) -> bool:
    prices = _list(raw.get("outcomePrices"))
    return bool(raw.get("closed")) and bool(prices) and _number(prices[0]) == 1.0


def parse_market(raw: Dict[str, Any]) -> Optional[Market]:
    token = yes_token(raw)
    outcomes = _list(raw.get("outcomes"))
    if raw.get("closed") or not raw.get("acceptingOrders") or not token or len(outcomes) != 2:
        return None
    schedule = raw.get("feeSchedule") or {}
    if raw.get("feesEnabled") and schedule.get("exponent", 1) != 1:
        return None  # a fee curve this code does not know: better left out than priced wrong
    label = raw.get("groupItemTitle") or raw.get("question") or ""
    return Market(
        venue=POLYMARKET,
        id=str(raw["id"]),
        book=token,
        label=str(label).strip(),
        question=str(raw.get("question") or "").strip(),
        bid=_number(raw.get("bestBid")) or None,
        ask=_number(raw.get("bestAsk")) or None,
        fee_rate=(_number(schedule.get("rate")) or 0.0) if raw.get("feesEnabled") else 0.0,
        rules=raw.get("description") or "",
        ends=_time(raw.get("endDate")),
        volume_24h=_number(raw.get("volume24hr")) or 0.0,
        liquidity=_number(raw.get("liquidityNum")) or 0.0,
        change_24h=_number(raw.get("oneDayPriceChange")),
        other=bool(raw.get("negRiskOther"))
        or bool(re.fullmatch(r"(?i)(other|another .*|(person|player|team|candidate|option|company|movie|artist) [a-z]{1,2})", str(label).strip())),
        sport_type=raw.get("sportsMarketType"),
        line=_number(raw.get("line")),
        outcomes=(outcomes[0], outcomes[1]),
        image=raw.get("icon") or raw.get("image") or "",
    )


def parse_event(raw: Dict[str, Any]) -> Optional[Event]:
    every = raw.get("markets") or []
    markets = [m for m in (parse_market(r) for r in every) if m]
    if not markets:
        return None
    exclusive = bool(raw.get("negRisk")) and all(r.get("negRisk") for r in every)
    settled = any(_won(r) for r in every)
    # Every outcome still possible must be on sale, or the set has a hole in it.
    missing = sum(1 for r in every if not r.get("closed")) - len(markets)
    tags = [t.get("label") for t in raw.get("tags") or [] if t.get("label") not in (None, "All", "Recurring", "Games")]
    series = (raw.get("series") or [{}])[0]
    slug = raw.get("slug") or ""
    return Event(
        venue=POLYMARKET,
        id=str(raw["id"]),
        title=str(raw.get("title") or "").strip(),
        url=f"https://polymarket.com/event/{slug}",
        category=tags[0] if tags else "Other",
        markets=markets,
        series=series.get("slug") or raw.get("seriesSlug") or "",
        image=raw.get("icon") or raw.get("image") or "",
        volume_24h=_number(raw.get("volume24hr")) or 0.0,
        at_most_one=exclusive and not settled,
        # "Augmented" sets can still gain outcomes, so they are never complete.
        exactly_one=exclusive and not settled and not raw.get("negRiskAugmented") and missing == 0,
        frees_cash=exclusive,
        league=(raw.get("sport") or {}).get("sport"),
        game_id=str(raw["gameId"]) if raw.get("gameId") else None,
        starts=_time(raw.get("startTime")),
        teams=[{"name": t.get("name") or "", "alias": t.get("alias") or "", "code": t.get("abbreviation") or ""} for t in raw.get("teams") or []],
    )


class Polymarket:
    def __init__(self, transport: Optional[httpx.AsyncBaseTransport] = None, backoff: float = 0.5):
        self.gamma = Upstream("polymarket", GAMMA, rate=10, burst=16, concurrency=16, transport=transport, timeout=30, backoff=backoff)
        self.clob = Upstream("polymarket", CLOB, rate=10, burst=8, concurrency=6, transport=transport, backoff=backoff)
        self.data = Upstream("polymarket", DATA, rate=5, burst=5, concurrency=4, transport=transport, backoff=backoff)

    @property
    def upstreams(self) -> List[Upstream]:
        return [self.gamma, self.clob, self.data]

    async def close(self) -> None:
        for upstream in self.upstreams:
            await upstream.close()

    async def crawl(self, windows: Iterable[float] = WINDOWS) -> List[Event]:
        """Every open event with money in its books."""
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        cuts = [None, *(now + timedelta(hours=h) for h in windows), None]
        found: Dict[str, Event] = {}

        async def read(start: Optional[datetime], end: Optional[datetime]) -> None:
            params: Dict[str, Any] = {"closed": "false", "limit": PAGE, "liquidity_min": 1}
            if start:
                params["end_date_min"] = start.strftime("%Y-%m-%dT%H:%M:%SZ")
            if end:
                params["end_date_max"] = end.strftime("%Y-%m-%dT%H:%M:%SZ")
            while True:
                page = await self.gamma.get("/events/keyset", params)
                for raw in page.get("events") or []:
                    try:
                        event = parse_event(raw)
                    except (KeyError, TypeError, ValueError) as e:
                        logger.warning("Skipped an event Polymarket sent in an unknown shape: %r", e)
                        continue
                    if event:
                        found[event.id] = event
                cursor = page.get("next_cursor")
                if not cursor:
                    return
                params = {**params, "after_cursor": cursor}

        await asyncio.gather(*(read(a, b) for a, b in zip(cuts, cuts[1:])))
        return list(found.values())

    async def books(self, tokens: Iterable[str]) -> Dict[str, Book]:
        """YES order books by token id. Tokens without a book are left out."""
        out: Dict[str, Book] = {}

        async def read(chunk: List[str]) -> None:
            rows = await self.clob.read_batch("/books", [{"token_id": t} for t in chunk])
            at = time.time()
            for row in rows or []:
                out[str(row.get("asset_id"))] = Book(
                    asks=sorted(_levels(row.get("asks"))),
                    bids=sorted(_levels(row.get("bids")), reverse=True),
                    at=at,
                )

        return await read_chunks(read, tokens, BOOKS_PER_CALL, out)

    async def market(self, market_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.gamma.get("/markets", {"id": market_id})
        return rows[0] if rows else None

    async def large_trades(self, min_dollars: float, limit: int = 100) -> List[Dict[str, Any]]:
        """Latest trades worth at least `min_dollars`, newest first."""
        page = await self.data.get(
            "/v2/trades",
            {"limit": limit, "taker_only": "true", "filter_type": "CASH", "filter_amount": int(min_dollars)},
        )
        trades = []
        for row in page.get("data") or []:
            size, price = _number(row.get("size")) or 0.0, _number(row.get("price")) or 0.0
            if size * price < min_dollars:
                continue
            wallet = row.get("proxy_wallet") or ""
            trades.append(
                {
                    "id": f"{row.get('transaction_hash')}:{row.get('token_id')}:{size}",
                    "at": row.get("timestamp"),
                    "side": "buy" if row.get("side") == "BUY" else "sell",
                    "dollars": round(size * price, 2),
                    "price": round(price, 4),
                    "outcome": row.get("outcome") or "",
                    "title": row.get("title") or "",
                    "url": f"https://polymarket.com/event/{row.get('event_slug') or row.get('slug') or ''}",
                    "image": row.get("icon") or "",
                    "trader": row.get("name") or row.get("pseudonym") or f"{wallet[:6]}…{wallet[-4:]}",
                    "trader_url": f"https://polymarket.com/profile/{wallet}" if wallet else "",
                }
            )
        return trades


def _levels(rows: Any) -> List[tuple]:
    levels = []
    for row in rows or []:
        price, size = _number(row.get("price")), _number(row.get("size"))
        if price and size and 0 < price < 1 and size > 0:
            levels.append((price, size))
    return levels
