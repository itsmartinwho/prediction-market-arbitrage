"""What a basket really costs: walking the order books, with fees.

The best price is only good for the few contracts offered at it. For every
size that some price level ends at, this adds up what each leg would cost,
puts the exchange's fee on it, takes the cheapest exchange for each slot, and
keeps the size with the largest profit.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from app.core.fees import fee_for
from app.core.model import KALSHI, Basket, Book, Leg, Level

# Polymarket takes no order under 5 contracts.
SMALLEST = 5
# Levels past this many are never reached by a basket that still pays.
DEPTH = 40


@dataclass(slots=True)
class Fill:
    """Buying `size` contracts of one leg."""

    slot: int
    leg: Leg
    size: float
    paid: float  # without the fee
    fee: float
    limit: float  # the worst price paid: what to set as the limit

    @property
    def cost(self) -> float:
        return self.paid + self.fee


@dataclass(slots=True)
class Quote:
    basket: Basket
    size: float  # contracts of every leg
    fills: List[Fill]
    back: float  # dollars that come back whatever happens
    at: float  # when the oldest of its books was read

    @property
    def cost(self) -> float:
        return sum(f.cost for f in self.fills)

    @property
    def fees(self) -> float:
        return sum(f.fee for f in self.fills)

    @property
    def profit(self) -> float:
        return self.back - self.cost

    @property
    def edge(self) -> float:
        """Profit per dollar that comes back: 0.03 is three cents."""
        return self.profit / self.back if self.back else -1.0


def buy(slot: int, leg: Leg, offers: Sequence[Level], size: float) -> Optional[Fill]:
    left, taken = size, []
    for price, available in offers:
        amount = min(left, available)
        taken.append((price, amount))
        left -= amount
        if left <= 1e-9:
            paid = sum(p * n for p, n in taken)
            return Fill(slot, leg, size, paid, fee_for(leg.market.venue, leg.market.fee_rate, taken), taken[-1][0])
    return None


def _sizes(ladders: Sequence[Sequence[Level]]) -> List[int]:
    """Whole numbers of contracts at which some price level runs out."""
    sizes = {SMALLEST}
    for offers in ladders:
        total = 0.0
        for _, available in offers:
            total += available
            if total >= SMALLEST:
                sizes.update((math.floor(total), math.ceil(total)))
    return sorted(sizes)


def _at(basket: Basket, offers: List[List[Tuple[Leg, List[Level]]]], size: float, at: float) -> Optional[Quote]:
    chosen: List[Fill] = []
    for i, legs in enumerate(offers):
        options = [f for f in (buy(i, leg, levels, size) for leg, levels in legs) if f]
        best = min(options, key=lambda f: f.cost, default=None)
        if basket.kind == "against":
            # A NO that costs its whole dollar adds nothing: leave that outcome out.
            if best is not None and best.cost < size:
                chosen.append(best)
        elif best is None:
            return None
        else:
            chosen.append(best)
    if basket.kind == "against":
        if len(chosen) < 2:
            return None
        return Quote(basket, size, chosen, size * (len(chosen) - 1), at)
    return Quote(basket, size, chosen, size, at)


def price(basket: Basket, books: Mapping[str, Book]) -> Optional[Quote]:
    """The most profitable way to buy the basket, or, when nothing about it is
    profitable, what the smallest order would lose. None without the books."""
    offers: List[List[Tuple[Leg, List[Level]]]] = []
    read: List[float] = []
    for slot in basket.slots:
        legs = []
        for leg in slot.legs:
            book = books.get(leg.market.key)
            levels = book.offers(leg.side)[:DEPTH] if book else []
            if book and levels:
                legs.append((leg, levels))
                read.append(book.at)
        if not legs and basket.kind != "against":
            return None
        offers.append(legs)
    if not read:
        return None
    at = min(read)
    best = _at(basket, offers, SMALLEST, at)
    if best is None or best.edge < -0.001:
        # Every further contract costs at least as much as the first ones, so
        # a basket that loses on the smallest order loses on all of them.
        return best
    for size in _sizes([levels for legs in offers for _, levels in legs])[1:]:
        quote = _at(basket, offers, size, at)
        if quote is None:
            if basket.kind == "against":
                continue
            break  # some slot has run out for good
        if quote.profit > best.profit:
            best = quote
        elif best.profit > 0 and quote.profit < 0:
            break
    return best


def one_exchange(quote: Quote) -> bool:
    return len({f.leg.market.venue for f in quote.fills}) == 1


def books_needed(baskets: Sequence[Basket]) -> Tuple[Dict[str, str], Dict[str, str]]:
    """What to ask each exchange for: {market key: token or ticker}."""
    polymarket: Dict[str, str] = {}
    kalshi: Dict[str, str] = {}
    for basket in baskets:
        for slot in basket.slots:
            for leg in slot.legs:
                (kalshi if leg.market.venue == KALSHI else polymarket)[leg.market.key] = leg.market.book
    return polymarket, kalshi
