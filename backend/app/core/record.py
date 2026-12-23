"""The history of gaps: when each was first and last seen, and how big it got.

A gap is written down only from order books read at the same moment. It ends
when its books are read again and there is nothing left to earn. If it could
not be read (an exchange was down), it neither grows nor ends.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set

from app.core.model import POLYMARKET
from app.core.price import Quote
from app.core.shapes import TOO_GOOD, days_locked, picture

KEEP_DAYS = 45
KEEP_EPISODES = 3000
KEEP_PULSES = 4000
# The same gap coming back within this time is the same gap.
SAME_GAP_SECONDS = 30 * 60
# Less than this is noise from rounding, not a gap.
SMALLEST_PROFIT = 0.05


def is_gap(quote: Quote) -> bool:
    return quote.profit >= SMALLEST_PROFIT and quote.edge <= TOO_GOOD[quote.basket.kind]


def has_catch(quote: Quote) -> bool:
    """The two exchanges could settle this differently, in some corner of their
    rules, so it does not pay whatever happens."""
    basket, bought = quote.basket, {(f.leg.market.venue, f.leg.side) for f in quote.fills}
    late = basket.late and (POLYMARKET, "yes") in bought
    return bool(basket.note or basket.off or late) and len({venue for venue, _ in bought}) > 1


class Recorder:
    def __init__(self, saved: Optional[Dict[str, Any]] = None):
        saved = saved or {}
        self.at: float = saved.get("at") or 0.0
        self.since: Optional[float] = saved.get("since")
        self.episodes: List[Dict[str, Any]] = list(saved.get("episodes") or [])
        self.pulses: List[List[float]] = list(saved.get("pulses") or [])
        self._latest = {e["id"]: e for e in self.episodes}

    def open_ids(self) -> Set[str]:
        return {e["id"] for e in self.episodes if not e["ended"]}

    def note(self, quotes: Iterable[Quote], read: Set[str], now: float, pulse: bool = False) -> List[Dict[str, Any]]:
        """Take in one reading. `read` are the ids of all baskets it can speak
        for, gap or not. Returns the episodes that began with it."""
        quotes = list(quotes)
        gaps = [q for q in quotes if is_gap(q)]
        began = []
        for quote in gaps:
            basket = quote.basket
            episode = self._latest.get(basket.id)
            if episode is None or (episode["ended"] and now - episode["last"] > SAME_GAP_SECONDS):
                episode = {
                    "id": basket.id, "kind": basket.kind, "title": basket.title, "play": basket.in_play,
                    "both": len({leg.market.venue for slot in basket.slots for leg in slot.legs}) > 1,
                    "catch": has_catch(quote), "category": basket.category, "first": now, "last": now, "ended": None, "seen": 0,
                    "profit": 0.0, "cost": 0.0, "edge": 0.0, "days": days_locked(quote, now),
                }  # fmt: skip
                self.episodes.append(episode)
                self._latest[basket.id] = episode
                began.append(episode)
            episode["last"], episode["ended"] = now, None
            episode["image"] = picture(basket)
            episode["seen"] += 1
            if quote.profit > episode["profit"]:
                episode["profit"], episode["cost"] = round(quote.profit, 2), round(quote.cost, 2)
            episode["edge"] = max(episode["edge"], round(quote.edge, 5))
        open_now = {q.basket.id for q in gaps}
        for quote in quotes:
            # Grown too good to be true: off the list, but it has not closed.
            episode = self._latest.get(quote.basket.id)
            if quote.profit >= SMALLEST_PROFIT and episode and not episode["ended"]:
                open_now.add(quote.basket.id)
                episode["last"] = now
        looked_away = now - self.at > SAME_GAP_SECONDS
        for key in read - open_now:
            episode = self._latest.get(key)
            if episode and not episode["ended"]:
                # After a long time without readings, only the last one is known.
                episode["ended"] = episode["last"] if looked_away else now
        if pulse:
            sure = sum(1 for q in gaps if not has_catch(q))
            best = max((q.edge for q in gaps), default=0.0)
            self.pulses.append([round(now), len(gaps), sure, round(sum(q.profit for q in gaps), 2), round(best, 5)])
        self.at = now
        self.since = self.since or now
        self._trim(now)
        return began

    def _trim(self, now: float) -> None:
        horizon = now - KEEP_DAYS * 86400
        if len(self.episodes) > KEEP_EPISODES * 1.2 or (self.episodes and self.episodes[0]["last"] < horizon):
            kept = [e for e in self.episodes if e["last"] >= horizon or not e["ended"]]
            # The most telling first: what is open, then the latest.
            kept.sort(key=lambda e: (e["ended"] is None, e["last"]))
            self.episodes = sorted(kept[-KEEP_EPISODES:], key=lambda e: e["first"])
            self._latest = {e["id"]: e for e in self.episodes}
        self.pulses = [p for p in self.pulses[-KEEP_PULSES:] if p[0] >= horizon]

    def to_dict(self) -> Dict[str, Any]:
        return {"at": self.at, "since": self.since, "episodes": self.episodes, "pulses": self.pulses}
