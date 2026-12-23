"""Pricing baskets with order books read from both exchanges at one moment."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Sequence, Tuple

from app.clients.kalshi import Kalshi
from app.clients.polymarket import Polymarket
from app.core.model import Basket, Book
from app.core.price import Quote, books_needed, price

logger = logging.getLogger(__name__)

# If an exchange stops answering, its last books may stand in for this long.
# Longer, and a price would be shown that nobody can still get.
LAST_BOOKS_SECONDS = 45


@dataclass(slots=True)
class Reading:
    quotes: List[Quote]
    books: Dict[str, Book]
    errors: Dict[str, str] = field(default_factory=dict)  # exchange -> what went wrong

    @property
    def sure(self) -> List[Quote]:
        """The quotes for which every book that matters was read just now. Only
        these say anything about whether a gap is there or gone."""
        if not self.errors:
            return self.quotes
        return [q for q in self.quotes if not self.errors.keys() & {leg.market.venue for slot in q.basket.slots for leg in slot.legs}]


class Pricer:
    def __init__(self, polymarket: Polymarket, kalshi: Kalshi):
        self.polymarket, self.kalshi = polymarket, kalshi
        self._last: Dict[str, Book] = {}

    async def read(self, baskets: Sequence[Basket]) -> Tuple[Dict[str, Book], Dict[str, str]]:
        """Books by market key. One exchange failing does not cost the other's."""
        ours, theirs = books_needed(baskets)
        answers = await asyncio.gather(
            self.polymarket.books(ours.values()), self.kalshi.books(theirs.values()), return_exceptions=True
        )
        books: Dict[str, Book] = {}
        errors: Dict[str, str] = {}
        for name, wanted, answer in zip(("polymarket", "kalshi"), (ours, theirs), answers):
            if isinstance(answer, BaseException):
                if not isinstance(answer, Exception):
                    raise answer
                logger.warning("%s books failed: %s", name, answer)
                errors[name] = str(answer)
                recent = time.time() - LAST_BOOKS_SECONDS
                books.update({k: self._last[k] for k in wanted if k in self._last and self._last[k].at > recent})
                found = getattr(answer, "found", {})
                books.update({key: found[token] for key, token in wanted.items() if token in found})
            else:
                books.update({key: answer[token] for key, token in wanted.items() if token in answer})
        self._last = books
        return books, errors

    async def quote(self, baskets: Sequence[Basket]) -> Reading:
        books, errors = await self.read(baskets)
        return Reading(price_all(baskets, books), books, errors)


def price_all(baskets: Sequence[Basket], books: Mapping[str, Book]) -> List[Quote]:
    quotes = [q for q in (price(b, books) for b in baskets) if q]
    quotes.sort(key=lambda q: -q.edge)
    return quotes
