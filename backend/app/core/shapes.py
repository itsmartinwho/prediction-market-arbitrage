"""Baskets and quotes as plain JSON: for files between runs, and for the page."""
from __future__ import annotations

import time
from typing import Any, Dict, List, Mapping, Optional

from app.core.model import KALSHI, POLYMARKET, Basket, Book, Event, Leg, Market, Slot
from app.core.price import Quote

SHORT = {"p": POLYMARKET, "k": KALSHI}

# Gaps wider than this are more often a misread rule or a dead market than a
# gift. They are kept apart, for someone to read the rules, and never counted.
TOO_GOOD = {"pair": 0.12, "order": 0.12, "every": 0.08, "against": 0.08}


def basket_to_dict(basket: Basket) -> Dict[str, Any]:
    return {
        "id": basket.id,
        "kind": basket.kind,
        "title": basket.title,
        "ends": basket.ends,
        "note": basket.note,
        "off": basket.off,
        "late": basket.late,
        "frees": basket.frees_cash,
        "play": basket.in_play,
        "category": basket.category,
        "group": basket.group,
        "group_title": basket.group_title,
        "slots": [
            {
                "label": slot.label,
                "legs": [
                    {
                        "venue": leg.market.venue,
                        "side": leg.side,
                        "id": leg.market.id,
                        "book": leg.market.book,
                        "fee": leg.market.fee_rate,
                        "label": leg.market.label,
                        "event": leg.event.title,
                        "url": leg.event.url,
                        "outcomes": list(leg.market.outcomes) if leg.market.outcomes != ("Yes", "No") else None,
                        "image": leg.market.image,
                        "cover": leg.event.image,
                    }
                    for leg in slot.legs
                ],
            }
            for slot in basket.slots
        ],
    }


def basket_from_dict(raw: Mapping[str, Any]) -> Basket:
    slots = []
    for slot in raw["slots"]:
        legs = []
        for leg in slot["legs"]:
            outcomes = tuple(leg.get("outcomes") or ("Yes", "No"))
            market = Market(
                venue=leg["venue"], id=leg["id"], book=leg["book"], label=leg["label"], question=leg["label"],
                bid=None, ask=None, fee_rate=leg["fee"], outcomes=outcomes, image=leg.get("image") or "",  # type: ignore[arg-type]
            )  # fmt: skip
            event = Event(venue=leg["venue"], id="", title=leg["event"], url=leg["url"], category="", markets=[], image=leg.get("cover") or "")
            legs.append(Leg(market, leg["side"], event))
        slots.append(Slot(slot["label"], legs))
    return Basket(
        id=raw["id"], kind=raw["kind"], title=raw["title"], slots=slots, ends=raw.get("ends"), note=raw.get("note", ""),
        off=raw.get("off", ""), late=raw.get("late", ""), frees_cash=raw.get("frees", False), in_play=raw.get("play", False), category=raw.get("category", ""),
        group=raw.get("group", ""), group_title=raw.get("group_title", ""),
    )  # fmt: skip


def buy_label(leg: Leg) -> str:
    """What to press on the exchange: YES, NO, or the name of the side."""
    if leg.market.outcomes != ("Yes", "No"):
        return leg.market.outcomes[0 if leg.side == "yes" else 1]
    return "Yes" if leg.side == "yes" else "No"


def picture(basket: Basket) -> str:
    """What the bet is about: the one outcome two exchanges price differently,
    or the whole event when several outcomes are bought."""
    own = {leg.market.image for slot in basket.slots for leg in slot.legs if leg.market.image}
    cover = next((leg.event.image for slot in basket.slots for leg in slot.legs if leg.event.image), "")
    return own.pop() if len(own) == 1 else cover


def days_locked(quote: Quote, now: float) -> Optional[float]:
    if quote.basket.frees_cash and len({f.leg.market.venue for f in quote.fills}) == 1:
        return 0.0  # the exchange pays the guaranteed part back at once
    return None if quote.basket.ends is None else round(max(0.0, (quote.basket.ends - now) / 86400), 2)


def _offers(leg: Leg, book: Optional[Book], size: float) -> List[List[float]]:
    """The offers up to `size` contracts, and one more level."""
    out, total = [], 0.0
    for p, available in book.offers(leg.side) if book else []:
        out.append([p, round(available, 2)])
        total += available
        if total >= size:
            break
    return out


def quote_to_dict(quote: Quote, books: Optional[Mapping[str, Book]] = None, now: Optional[float] = None) -> Dict[str, Any]:
    """What the page shows for one basket. With `books`, every leg carries the
    offers it was priced from, so the page can price another amount itself."""
    basket, now = quote.basket, now or time.time()
    fills = {f.slot: f for f in quote.fills}
    days = days_locked(quote, now)
    returned = quote.profit / quote.cost if quote.cost else 0.0
    slots: List[Dict[str, Any]] = []
    for i, slot in enumerate(basket.slots):
        fill = fills.get(i)
        legs = []
        for leg in slot.legs:
            row: Dict[str, Any] = {
                "venue": leg.market.venue,
                "side": leg.side,
                "buy": buy_label(leg),
                "id": leg.market.id,
                "book": leg.market.book,
                "label": leg.market.label,
                "event": leg.event.title,
                "url": leg.event.url,
                "rate": leg.market.fee_rate,
            }
            if books is not None:
                row["offers"] = _offers(leg, books.get(leg.market.key), quote.size)
            legs.append(row)
        slots.append(
            {
                "label": slot.label,
                "image": next((leg.market.image for leg in slot.legs if leg.market.image), ""),
                "legs": legs,
                "pick": next((n for n, leg in enumerate(slot.legs) if fill and leg is fill.leg), None),
                "price": round(fill.paid / fill.size, 4) if fill else None,
                "limit": round(fill.limit, 4) if fill else None,
                "cost": round(fill.cost, 4) if fill else None,
            }
        )
    return {
        "id": basket.id,
        "kind": basket.kind,
        "title": basket.title,
        "category": basket.category,
        "group": basket.group,
        "group_title": basket.group_title,
        "image": picture(basket),
        "note": basket.note,
        "off": basket.off,
        "late": basket.late,
        "play": basket.in_play,
        "both": len({leg.market.venue for slot in basket.slots for leg in slot.legs}) > 1,
        "ends": basket.ends,
        "days": days,
        "at": round(quote.at, 1),
        "size": round(quote.size, 2),
        "back": round(quote.back, 4),
        "cost": round(quote.cost, 4),
        "fees": round(quote.fees, 4),
        "profit": round(quote.profit, 4),
        "edge": round(quote.edge, 5),
        "yearly": round(returned * 365 / max(days, 1), 4) if days is not None and quote.profit > 0 else None,
        "check": quote.edge > TOO_GOOD[basket.kind],
        "slots": slots,
    }
