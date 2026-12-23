"""The shapes everything else works with.

Both exchanges are turned into the same `Event` and `Market`, so no detector
needs to know whose market it is looking at.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Tuple

Venue = Literal["polymarket", "kalshi"]
Side = Literal["yes", "no"]

POLYMARKET: Venue = "polymarket"
KALSHI: Venue = "kalshi"


@dataclass(slots=True)
class Market:
    """One yes/no question with an order book."""

    venue: Venue
    id: str  # Polymarket market id, or Kalshi ticker
    book: str  # what the order book is asked for by: the YES token id, or the ticker
    label: str  # short name of the outcome, e.g. "Gavin Newsom"
    question: str
    bid: Optional[float]  # best price someone pays for YES
    ask: Optional[float]  # best price YES is sold at
    fee_rate: float  # r in  fee = r x contracts x price x (1 - price)
    rules: str = ""
    ends: Optional[float] = None  # when the answer is expected, epoch seconds
    volume_24h: float = 0.0
    liquidity: float = 0.0
    change_24h: Optional[float] = None
    other: bool = False  # an "Other" outcome or an unnamed placeholder
    # Polymarket sports: what the question is about
    sport_type: Optional[str] = None
    line: Optional[float] = None
    outcomes: Tuple[str, str] = ("Yes", "No")
    # Kalshi: how the threshold is defined
    strike_type: Optional[str] = None
    floor: Optional[float] = None
    cap: Optional[float] = None
    subject: Optional[str] = None  # who or what the strike is about
    image: str = ""  # a picture of the outcome, where the exchange has one

    @property
    def key(self) -> str:
        return f"{'p' if self.venue == POLYMARKET else 'k'}:{self.id}"

    @property
    def two_sided(self) -> bool:
        return bool(self.bid and self.ask and 0 < self.bid < 1 and 0 < self.ask < 1)


@dataclass(slots=True)
class Event:
    """A group of markets that belong to one question."""

    venue: Venue
    id: str
    title: str
    url: str
    category: str
    markets: List[Market]
    subtitle: str = ""
    series: str = ""
    image: str = ""
    volume_24h: float = 0.0
    # What the exchange itself guarantees about the markets of this event:
    at_most_one: bool = False  # two of them can never both pay
    exactly_one: bool = False  # and one of them always does
    frees_cash: bool = False  # NO on several of them gives money back at once
    # Sports
    league: Optional[str] = None
    game_id: Optional[str] = None
    starts: Optional[float] = None
    teams: List[Dict[str, str]] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{'p' if self.venue == POLYMARKET else 'k'}:{self.id}"


@dataclass(slots=True)
class Leg:
    """Something you can buy: YES or NO of one market."""

    market: Market
    side: Side
    event: Event
    note: str = ""  # how its rules differ from its twin's on the other exchange

    @property
    def top(self) -> Optional[float]:
        """Best price at the last crawl. Buying NO means hitting the YES bids."""
        m = self.market
        if self.side == "yes":
            return m.ask if m.ask and 0 < m.ask < 1 else None
        return 1 - m.bid if m.bid and 0 < m.bid < 1 else None

    @property
    def top_with_fee(self) -> Optional[float]:
        p = self.top
        return None if p is None else p + self.market.fee_rate * p * (1 - p)

    def flip(self) -> "Leg":
        return Leg(self.market, "no" if self.side == "yes" else "yes", self.event, self.note)


@dataclass(slots=True)
class Slot:
    """One place in a basket, and every leg that can fill it equally well."""

    label: str
    legs: List[Leg]

    @property
    def top_with_fee(self) -> Optional[float]:
        prices = [p for p in (leg.top_with_fee for leg in self.legs) if p is not None]
        return min(prices) if prices else None


Kind = Literal["pair", "every", "against", "order"]
# pair:    the same question on both exchanges: YES on one, NO on the other
# every:   YES on every outcome of a set where exactly one wins
# against: NO on several outcomes of a set where at most one wins
# order:   YES on the wider claim, NO on the narrower one it contains


@dataclass(slots=True)
class Basket:
    """A purchase that cannot lose, if it can be had for less than it returns.

    Per unit it returns at least 1 dollar ("pair", "every", "order"), or the
    number of slots bought minus 1 dollar ("against", where any two or more
    slots will do).
    """

    id: str
    kind: Kind
    title: str
    slots: List[Slot]
    ends: Optional[float] = None
    note: str = ""  # what the two sets of rules do not say alike
    off: str = ""  # a game that is called off: Polymarket pays "half" or a "fair" price
    late: str = ""  # with no result by this date, every YES on Polymarket loses
    frees_cash: bool = False
    in_play: bool = False
    category: str = ""
    group: str = ""  # baskets about the same thing share this
    group_title: str = ""

    @property
    def estimate(self) -> Optional[float]:
        """Profit per dollar returned at the crawl's best prices, after fees."""
        prices = [s.top_with_fee for s in self.slots]
        if self.kind == "against":
            good = [1 - p for p in prices if p is not None and p < 1]
            return (sum(good) - 1) / (len(good) - 1) if len(good) >= 2 else None
        if any(p is None for p in prices):
            return None
        return 1 - sum(prices)  # type: ignore[arg-type]


Level = Tuple[float, float]  # price, contracts


@dataclass(slots=True)
class Book:
    """A YES order book. NO is the same book seen from the other side."""

    asks: List[Level]  # cheapest first
    bids: List[Level]  # highest first
    at: float  # when it was read

    def offers(self, side: Side) -> List[Level]:
        if side == "yes":
            return self.asks
        return [(round(1 - p, 6), s) for p, s in self.bids]
