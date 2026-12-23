"""One pass over every open market on both exchanges.

Crawl, put baskets together, read the books of those that could pay, and read
the best of them once more at a single moment. What comes out is small enough
for the web app to re-price in one request.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.clients.kalshi import Kalshi
from app.clients.polymarket import Polymarket
from app.core.find import find
from app.core.live import Pricer, Reading, price_all
from app.core.model import Basket, Event, Leg, Market
from app.core.price import Quote
from app.core.shapes import basket_from_dict, basket_to_dict, days_locked

logger = logging.getLogger(__name__)

# By the crawl's own prices, further from paying than this is not worth a book.
WORTH_READING = -0.03
# What the web app re-prices on a request.
BOARD_GAPS = 420
BOARD_NEAR = 60
BOARD_NEAR_EACH = 15
BOARD_MOST = 600  # with what is kept while an exchange is down
WIDEST_SET = 60  # outcomes; more would crowd out everything else


class Sweep:
    def __init__(self) -> None:
        self.at = 0.0
        self.board: Dict[str, Any] = {}
        self.field: Dict[str, Any] = {}
        self.markets: Dict[str, Any] = {}
        self.search: Dict[str, Any] = {}
        self.reading: Reading = Reading([], {})
        self.down: Set[str] = set()  # exchanges that could not be read in full
        self._read: Set[str] = set()
        self._cut: Set[str] = set()

    def settled(self, gaps: Set[str]) -> Set[str]:
        """Which of these gaps this pass can speak for. A pass that read
        everything speaks for all: what it did not come across has closed."""
        if self.down or self.reading.errors:
            return gaps & self._read
        return gaps - self._cut


async def run(polymarket: Polymarket, kalshi: Kalshi, previous: Optional[Dict[str, Any]] = None) -> Sweep:
    began = time.time()
    out = Sweep()
    crawls = await asyncio.gather(polymarket.crawl(), kalshi.crawl(), return_exceptions=True)
    errors = {}
    events: List[List[Event]] = []
    for name, crawl in zip(("polymarket", "kalshi"), crawls):
        if isinstance(crawl, BaseException):
            if not isinstance(crawl, Exception):
                raise crawl
            logger.error("%s crawl failed: %s", name, crawl)
            errors[name] = str(crawl)
            events.append([])
        else:
            events.append(crawl)
    if len(errors) == 2:
        raise RuntimeError(f"Neither exchange answered: {errors}")
    crawled = time.time()

    found = find(events[0], events[1])
    _name_groups(found.baskets)
    worth = [b for b in found.baskets if len(b.slots) <= WIDEST_SET and (b.kind == "pair" or (-1 if b.estimate is None else b.estimate) > WORTH_READING)]
    pricer = Pricer(polymarket, kalshi)
    first = await pricer.quote(worth)
    out.down = {*errors, *first.errors}
    if len(out.down) == 2 and not first.quotes:
        raise RuntimeError(f"No order books: {({**errors, **first.errors})}")
    chosen = _board(first.quotes)
    ids = {b.id for b in chosen}
    out._cut = {q.basket.id for q in first.quotes if q.profit > 0} - ids
    if out.down and previous:
        # Keep what was known about the exchange that is down, and only that.
        for basket in map(basket_from_dict, previous.get("baskets") or []):
            venues = {leg.market.venue for slot in basket.slots for leg in slot.legs}
            if basket.id not in ids and venues & out.down and (basket.ends is None or basket.ends > crawled):
                chosen.append(basket)
        chosen = chosen[:BOARD_MOST]
    # The first books were read over some seconds; prices may have moved apart
    # meanwhile. What counts is this second look, taken all at once.
    out.reading = await pricer.quote(chosen)
    out.at = time.time()
    # Read twice for the chosen, once for the rest.
    out._read = {q.basket.id for q in first.sure} - ids - out._cut | {q.basket.id for q in out.reading.sure}
    confirmed = {q.basket.id: q for q in out.reading.quotes}

    counts = {**found.counts, "books": len(first.books), "priced": len(first.quotes), "seconds": round(out.at - began)}
    if errors and previous:
        counts = {**(previous.get("counts") or {}), **{k: v for k, v in counts.items() if v}}
    out.board = {"at": out.at, "counts": counts, "errors": {**errors, **first.errors}, "cut": len(out._cut), "baskets": [basket_to_dict(b) for b in chosen]}
    out.field = _field([confirmed.get(q.basket.id, q) for q in first.quotes], out.at)
    out.markets, out.search = _support(events[0], events[1], found.twins, out.at)
    logger.info("Sweep: %s events, %s baskets, %s books in %.0fs (crawl %.0fs)", len(events[0]) + len(events[1]), len(found.baskets), len(first.books), out.at - began, crawled - began)
    return out


def _board(quotes: Sequence[Quote]) -> List[Basket]:
    """The gaps, the nearest misses overall, and the nearest of each kind."""
    gaps = sorted((q for q in quotes if q.profit > 0), key=lambda q: -q.profit * (1 + 50 * q.edge))[:BOARD_GAPS]
    taken = {q.basket.id for q in gaps}
    near = [q for q in quotes if q.basket.id not in taken and q.profit <= 0]
    picked = near[:BOARD_NEAR]
    for kind in ("pair", "every", "against", "order"):
        picked += [q for q in near if q.basket.kind == kind][:BOARD_NEAR_EACH]
    out = {q.basket.id: q.basket for q in (*gaps, *picked)}
    return list(out.values())


def _name_groups(baskets: Sequence[Basket]) -> None:
    """Baskets that touch the same events are about the same thing."""
    parent: Dict[str, str] = {}

    def root(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    titles: Dict[str, str] = {}
    for basket in baskets:
        keys = [leg.event.key for slot in basket.slots for leg in slot.legs]
        for leg in (leg for slot in basket.slots for leg in slot.legs):
            titles[leg.event.key] = leg.event.title
        for key in keys[1:]:
            parent[root(keys[0])] = root(key)
        root(keys[0])
    names: Dict[str, Counter] = defaultdict(Counter)
    for basket in baskets:
        basket.group = root(basket.slots[0].legs[0].event.key)
        for slot in basket.slots:
            for leg in slot.legs:
                # Polymarket's titles read better alone
                names[basket.group][leg.event.title] += 3 if leg.event.key.startswith("p") else 1
    for basket in baskets:
        basket.group_title = names[basket.group].most_common(1)[0][0]


KINDS = ("pair", "every", "against", "order")
BIN = 0.0025
LOW, HIGH = -0.05, 0.05


def _field(quotes: Sequence[Quote], now: float) -> Dict[str, Any]:
    """Every priced basket as one count in a histogram of what a dollar costs,
    and the few hundred nearest the line by name."""
    size = round((HIGH - LOW) / BIN)
    bins = {name: [0] * size for name in ("both", "one")}
    beyond = {"low": 0, "high": 0}
    dots = []
    for q in quotes:
        both = len({f.leg.market.venue for f in q.fills}) > 1
        if q.edge < LOW or q.edge >= HIGH:
            beyond["low" if q.edge < LOW else "high"] += 1
            continue
        bins["both" if both else "one"][int((q.edge - LOW) / BIN)] += 1
    for q in quotes[:600]:
        both = len({f.leg.market.venue for f in q.fills}) > 1
        dots.append([q.basket.id, q.basket.title, KINDS.index(q.basket.kind), int(both), round(q.edge, 5), round(q.profit, 2), round(q.cost, 2), days_locked(q, now)])
    return {"at": now, "bin": BIN, "low": LOW, "high": HIGH, "bins": bins, "beyond": beyond, "dots": dots, "total": len(quotes)}


def _row(event: Event, market: Market, twin: Optional[Leg]) -> Dict[str, Any]:
    price = (market.bid + market.ask) / 2 if market.bid and market.ask else market.ask or market.bid
    row = {
        "key": market.key,
        "venue": market.venue,
        "book": market.book,
        "title": event.title,
        "label": market.label if len(event.markets) > 1 and market.label != event.title else "",
        "url": event.url,
        "image": market.image or event.image or (twin.market.image or twin.event.image if twin else ""),
        "category": event.category,
        "price": round(price, 4) if price else None,
        "change": market.change_24h,
        "volume": round(market.volume_24h),
        "ends": market.ends,
        "starts": event.starts,
    }
    if twin:
        m = twin.market
        other = (m.bid + m.ask) / 2 if m.bid and m.ask else m.ask or m.bid
        row["twin"] = {"key": m.key, "venue": m.venue, "book": m.book, "url": twin.event.url, "price": round(other, 4) if other else None}
    return row


_COMMON = set(
    "will what which who when where how many much does did the for and not are was has high low next first january february "
    "march april may june july august september october november december before after above below price rate winner".split()
)
_ALIKE = {"btc": "bitcoin", "eth": "ethereum", "sol": "solana"}


def _topics(title: str) -> set:
    """The names in a title, to keep one subject from filling a whole list."""
    words = (w.lower() for w in re.findall(r"\b[A-Z][A-Za-z]{2,}", title))
    return {_ALIKE.get(w, w) for w in words if w not in _COMMON}


def _outcomes(event: Event) -> List[List[Any]]:
    """The likeliest named outcomes, so that a name finds its event."""
    if len(event.markets) < 2:
        return []
    named = [(m.ask or m.bid or 0.0, m.label) for m in event.markets if not m.other and not re.search(r"\d", m.label)]
    return [[label, round(price, 3)] for price, label in sorted(named, reverse=True)[:12]]


def _support(polymarket: Sequence[Event], kalshi: Sequence[Event], twins: Dict[str, List[Leg]], now: float) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """The lists around the main idea, and an index of every open event."""
    rows: List[Tuple[Event, Market]] = [(e, m) for e in (*polymarket, *kalshi) for m in e.markets if m.two_sided]

    def twin(market: Market) -> Optional[Leg]:
        return next(iter(twins.get(market.key, [])), None)

    def best(candidates: List[Tuple[Event, Market]], key: Any, limit: int) -> List[Dict[str, Any]]:
        """At most one market per event, three on one subject, and never the
        same question twice."""
        out, used = [], set()
        subjects: Counter = Counter()
        for event, market in sorted(candidates, key=key, reverse=True):
            other = twin(market)
            if event.key in used or (other and other.event.key in used):
                continue
            topics = _topics(event.title)
            if any(subjects[t] >= 3 for t in topics):
                continue
            subjects.update(topics)
            used.add(event.key)
            if other:
                used.add(other.event.key)
            out.append(_row(event, market, other))
            if len(out) == limit:
                break
        return out

    def split(candidates: List[Tuple[Event, Market]], key: Any, each: int) -> List[Dict[str, Any]]:
        picked = []
        for venue in ("polymarket", "kalshi"):
            picked += best([r for r in candidates if r[1].venue == venue], key, each)
        return picked

    hot = split(rows, lambda r: r[1].volume_24h, 24)
    moving = [r for r in rows if r[1].change_24h and r[1].volume_24h >= 5000 and not r[0].game_id and abs(r[1].change_24h) >= 0.03 and (r[1].ends or 0) > now + 86400]
    movers = split(moving, lambda r: abs(r[1].change_24h or 0) * min(1.0, (r[1].volume_24h / 50000) ** 0.5), 24)
    soon = [r for r in rows if r[1].ends and now < r[1].ends < now + 86400 and r[1].volume_24h >= 2000 and 0.04 < (r[1].bid or 0) < 0.96]
    closing = split(soon, lambda r: r[1].volume_24h, 24)

    def gap(row: Tuple[Event, Market]) -> float:
        other = twin(row[1]).market  # type: ignore[union-attr]
        return abs((row[1].bid + row[1].ask) - (other.bid + other.ask)) / 2

    def tight(market: Market) -> bool:
        return market.two_sided and market.ask - market.bid <= 0.06  # type: ignore[operator]

    both = [
        r for r in rows
        if r[1].venue == "polymarket" and twin(r[1]) and tight(r[1]) and tight(twin(r[1]).market)  # type: ignore[union-attr]
        and not (r[0].starts and r[0].starts < now)  # a game in play moves between the two crawls
    ]  # fmt: skip
    apart = best(both, gap, 30)

    index = []
    for event in (*polymarket, *kalshi):
        lead = max(event.markets, key=lambda m: ((m.bid or 0) + (m.ask or 0)) if len(event.markets) > 1 else 1)
        price = (lead.bid + lead.ask) / 2 if lead.bid and lead.ask else lead.ask or lead.bid
        index.append(
            [
                "p" if event.venue == "polymarket" else "k",
                event.title,
                event.subtitle if event.venue == "kalshi" else "",
                event.url,
                event.category,
                round(event.volume_24h),
                round(event.markets[0].ends or 0),
                len(event.markets),
                lead.label if len(event.markets) > 1 else "",
                round(price, 3) if price else None,
                int(any(m.key in twins for m in event.markets)),
                _outcomes(event),
            ]
        )
    index.sort(key=lambda r: -r[5])
    return {"at": now, "hot": hot, "movers": movers, "closing": closing, "apart": apart}, {"at": now, "events": index}
