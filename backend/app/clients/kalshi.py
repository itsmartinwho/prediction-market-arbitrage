"""Kalshi's public data: every open event and order books.

Read-only and keyless. Kalshi gives a caller without a key a bucket of 600
points that fills by about 200 a second (its `x-ratelimit-*` headers). A page
of events with their markets costs 100 and a batch of order books 10, so the
pace here is counted in points and stays under that.
Its live feed needs an account, so books are asked for instead.
"""
from __future__ import annotations

import logging
import re
import time
from urllib.parse import quote
from typing import Any, Dict, Iterable, List, Optional

import httpx

from app.clients.http import Upstream, read_chunks
from app.clients.polymarket import _number, _time
from app.core.fees import KALSHI_TAKER_RATE
from app.core.model import KALSHI, Book, Event, Market

logger = logging.getLogger(__name__)

API = "https://api.elections.kalshi.com/trade-api/v2"
EVENTS_PER_PAGE = 200
BOOKS_PER_CALL = 100

# Bundles of several games in one ticket: no set to complete, nothing to match.
SKIP_SERIES = re.compile(r"^KXMVE")


def parse_market(raw: Dict[str, Any], fee_multiplier: float) -> Optional[Market]:
    if raw.get("status") != "active" or raw.get("market_type", "binary") != "binary":
        return None
    custom = raw.get("custom_strike")
    subject = raw.get("primary_participant_key")
    if isinstance(custom, dict) and custom:
        subject = "|".join(f"{k}={v}" for k, v in sorted(custom.items()))
    price, before = _number(raw.get("last_price_dollars")), _number(raw.get("previous_price_dollars"))
    return Market(
        venue=KALSHI,
        id=raw["ticker"],
        book=raw["ticker"],
        label=str(raw.get("yes_sub_title") or raw.get("title") or "").strip(),
        question=str(raw.get("title") or "").strip(),
        bid=_number(raw.get("yes_bid_dollars")) or None,
        ask=_number(raw.get("yes_ask_dollars")) or None,
        fee_rate=KALSHI_TAKER_RATE * fee_multiplier,
        rules="\n\n".join(t for t in (raw.get("rules_primary"), raw.get("rules_secondary")) if t),
        ends=_time(raw.get("expected_expiration_time") or raw.get("close_time")),
        # Kalshi counts contracts; at a price of p each is worth p dollars.
        volume_24h=(_number(raw.get("volume_24h_fp")) or 0.0) * (price or 0.5),
        liquidity=(_number(raw.get("open_interest_fp")) or 0.0) * (price or 0.5),
        change_24h=round(price - before, 4) if price and before else None,
        other=bool(re.fullmatch(r"(?i)(other|another .*|someone else|field|none of .*)", str(raw.get("yes_sub_title") or "").strip())),
        strike_type=raw.get("strike_type"),
        floor=_number(raw.get("floor_strike")),
        cap=_number(raw.get("cap_strike")),
        subject=subject,
    )


def covers_everything(markets: List[Market], counts: bool = False) -> bool:
    """Do these number ranges cover every number, with no hole and no overlap?

    Kalshi writes neighbours one unit apart ("40 to 41", "42 to 43"), or as
    single numbers for things that are counted ("45", "46"). `counts` says the
    number is a count, so a set may start at 0 instead of at "below ...".
    """
    middle = sorted((m for m in markets if m.strike_type == "between"), key=lambda m: m.floor or 0)
    low = [m for m in markets if m.strike_type in ("less", "less_or_equal")]
    high = [m for m in markets if m.strike_type in ("greater", "greater_or_equal")]
    if len(low) > 1 or len(high) != 1 or len(low) + len(middle) + 1 != len(markets):
        return False
    if any(m.floor is None or m.cap is None for m in middle) or high[0].floor is None or (low and low[0].cap is None):
        return False
    if not middle:
        # "below 3" with "3 or above" meet; "below 3" with "above 3" leaves 3 out
        meets = {("less", "greater_or_equal"), ("less_or_equal", "greater")}
        return bool(low) and low[0].cap == high[0].floor and (low[0].strike_type, high[0].strike_type) in meets
    steps = {round(b.floor - a.cap, 6) for a, b in zip(middle, middle[1:])}  # type: ignore[operator]
    widths = [round(m.cap - m.floor, 6) for m in middle]  # type: ignore[operator]
    if len(steps) != 1:
        return False
    unit = steps.pop()
    whole = unit == 1 and all(float(m.floor or 0).is_integer() for m in middle)
    # Values come in steps of `unit`; a step as wide as a range could be a hole.
    if unit <= 0 or (not whole and (min(widths) == 0 or unit > min(widths) / 2)):
        return False
    if low:
        starts = round(middle[0].floor - low[0].cap, 6) == (0 if low[0].strike_type == "less" else unit)  # type: ignore[operator]
    else:
        starts = counts and middle[0].floor == 0
    ends = round(high[0].floor - middle[-1].cap, 6) == (0 if high[0].strike_type == "greater" else unit)  # type: ignore[operator]
    return starts and ends


def parse_event(raw: Dict[str, Any], fee_multipliers: Dict[str, float]) -> Optional[Event]:
    series = raw.get("series_ticker") or ""
    if SKIP_SERIES.match(series):
        return None
    every = raw.get("markets") or []
    multiplier = fee_multipliers.get(series, 1.0)
    markets = [m for m in (parse_market(r, multiplier) for r in every) if m]
    if not markets:
        return None
    settled = any(r.get("result") == "yes" for r in every)
    waiting = any(r.get("status") in ("inactive", "initialized") for r in every)
    at_most_one = bool(raw.get("mutually_exclusive")) and not settled
    ticker = raw["event_ticker"]
    return Event(
        venue=KALSHI,
        id=ticker,
        title=str(raw.get("title") or "").strip(),
        subtitle=str(raw.get("sub_title") or "").strip(),
        url=f"https://kalshi.com/markets/{series.lower()}/{ticker.lower()}",
        category=raw.get("category") or "Other",
        markets=markets,
        series=series,
        volume_24h=sum(m.volume_24h for m in markets),
        at_most_one=at_most_one,
        # Kalshi only promises "at most one". A set is complete when its number
        # ranges provably cover everything.
        exactly_one=at_most_one
        and not waiting
        and len(markets) == sum(1 for r in every if r.get("status") != "finalized")
        and covers_everything(markets, counts=bool(re.search(r"(?i)how many|number of", raw.get("title") or ""))),
        frees_cash=raw.get("collateral_return_type") == "MECNET",
    )


class Kalshi:
    def __init__(self, transport: Optional[httpx.AsyncBaseTransport] = None, backoff: float = 0.5):
        self.api = Upstream("kalshi", API, rate=150, burst=300, concurrency=8, transport=transport, timeout=30, backoff=backoff)
        self.fee_multipliers: Dict[str, float] = {}

    @property
    def upstreams(self) -> List[Upstream]:
        return [self.api]

    async def close(self) -> None:
        await self.api.close()

    async def load_fees(self) -> Dict[str, float]:
        """Fee multipliers that differ from 1. The list is large (every series
        ever made), so this belongs to the background job, once in a while."""
        page = await self.api.get("/series", cost=100)
        found = {}
        for row in page.get("series") or []:
            kind, multiplier = row.get("fee_type") or "", _number(row.get("fee_multiplier"))
            if kind.startswith("quadratic") and multiplier is not None and multiplier != 1:
                found[row["ticker"]] = multiplier
        self.fee_multipliers = found
        return found

    async def crawl(self) -> List[Event]:
        params: Dict[str, Any] = {"status": "open", "with_nested_markets": "true", "limit": EVENTS_PER_PAGE}
        events: Dict[str, Event] = {}
        while True:
            page = await self.api.get("/events", params, cost=100)
            for raw in page.get("events") or []:
                try:
                    event = parse_event(raw, self.fee_multipliers)
                except (KeyError, TypeError, ValueError) as e:
                    logger.warning("Skipped an event Kalshi sent in an unknown shape: %r", e)
                    continue
                if event:
                    events[event.id] = event
            cursor = page.get("cursor")
            if not cursor:
                return list(events.values())
            params = {**params, "cursor": cursor}

    async def books(self, tickers: Iterable[str]) -> Dict[str, Book]:
        """YES order books by ticker.

        Kalshi lists only bids, for YES and for NO. Someone bidding p for NO
        is someone selling YES at 1 - p, which is how the asks are made here.
        """
        out: Dict[str, Book] = {}

        async def read(chunk: List[str]) -> None:
            page = await self.api.get("/markets/orderbooks", [("tickers", t) for t in chunk], cost=10)
            at = time.time()
            for row in page.get("orderbooks") or []:
                book = row.get("orderbook_fp") or {}
                yes, no = _bids(book.get("yes_dollars")), _bids(book.get("no_dollars"))
                out[row["ticker"]] = Book(
                    asks=sorted((round(1 - p, 6), s) for p, s in no),
                    bids=sorted(yes, reverse=True),
                    at=at,
                )

        return await read_chunks(read, tickers, BOOKS_PER_CALL, out)

    async def market(self, ticker: str) -> Optional[Dict[str, Any]]:
        return (await self.api.get(f"/markets/{quote(ticker, safe='')}", cost=10)).get("market")


def _bids(rows: Any) -> List[tuple]:
    levels = []
    for row in rows or []:
        price, size = _number(row[0]), _number(row[1])
        if price and size and 0 < price < 1 and size > 0:
            levels.append((price, size))
    return levels
