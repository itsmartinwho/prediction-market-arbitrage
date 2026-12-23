"""From two crawls to every basket worth pricing."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, Iterable, List, Optional, Sequence

from app.core.detect import chain_baskets, dedupe, event_set, set_baskets
from app.core.ladders import ladders
from app.core.matching import reviewed
from app.core.matching.games import game_groups, match_games
from app.core.model import KALSHI, POLYMARKET, Basket, Event, Leg


# 'If no nominee is announced by November 7, 2028, 11:59 PM ET, this market
# will resolve to "Other".' Kalshi would still pay the late winner.
_DEADLINE = re.compile(
    r"(?:by|after|before) ([A-Z][a-z]+ \d{1,2},? \d{4})[^.]*resolve to [\"\u201c']?Other"
    r"|(?:known|announced|declared|postponed)[^.]*? (?:by|after) ([A-Z][a-z]+ \d{1,2},? \d{4})[^.]*resolve to [\"\u201c']?No\b"
)


@lru_cache(maxsize=100_000)
def deadline(rules: str) -> str:
    found = _DEADLINE.search(rules)
    return (found.group(1) or found.group(2)) if found else ""


@dataclass(slots=True)
class Found:
    baskets: List[Basket]
    counts: Dict[str, int] = field(default_factory=dict)
    twins: Dict[str, List[Leg]] = field(default_factory=dict)  # market key -> the same question elsewhere


def find(polymarket: Sequence[Event], kalshi: Sequence[Event], matches: Optional[Iterable[reviewed.Match]] = None, now: Optional[float] = None) -> Found:
    baskets: List[Basket] = []
    pairs, twins = reviewed.apply(reviewed.load() if matches is None else matches, polymarket, kalshi)
    for chain in pairs:
        baskets += chain_baskets(chain)

    games = match_games(polymarket, kalshi)
    in_games = set()
    game_twins: Dict[str, List[Leg]] = {}
    for game in games:
        chains, sets = game_groups(game, now)
        for chain in chains:
            baskets += chain_baskets(chain)
            for claim in chain.claims:
                for leg in claim.legs:
                    game_twins[leg.market.key] = [x for x in claim.legs if x.market.venue != leg.market.venue and x.side == leg.side]
        for group in sets:
            baskets += set_baskets(group)
            in_games.update(leg.market.key for claim in group.claims for leg in claim.legs)

    for chain in ladders([*polymarket, *kalshi], twins, now):
        baskets += chain_baskets(chain)

    for event in (*polymarket, *kalshi):
        if event.markets[0].key in in_games:
            continue  # its set is already there, with both exchanges in it
        group = event_set(event, twins)
        if group:
            baskets += set_baskets(group)

    baskets = dedupe(baskets)
    both = 0
    for basket in baskets:
        if len({leg.market.venue for slot in basket.slots for leg in slot.legs}) > 1:
            both += 1
            basket.late = next(filter(None, (deadline(leg.market.rules) for slot in basket.slots for leg in slot.legs if leg.market.venue == POLYMARKET and leg.side == "yes")), "")
    counts = Counter(b.kind for b in baskets)
    return Found(
        baskets,
        {
            "games": len(games),
            "reviewed": len(pairs),
            "same_question": counts["pair"],
            "both_exchanges": both,
            "baskets": len(baskets),
            "polymarket_events": len(polymarket),
            "kalshi_events": len(kalshi),
            "polymarket_markets": sum(len(e.markets) for e in polymarket),
            "kalshi_markets": sum(len(e.markets) for e in kalshi),
            "kalshi_sets": sum(1 for e in kalshi if e.exactly_one and e.venue == KALSHI),
        },
        {**{k: v for k, v in game_twins.items() if v}, **twins},
    )
