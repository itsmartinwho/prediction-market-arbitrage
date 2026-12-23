"""Matches between the exchanges that somebody read both sets of rules for.

`app/data/matches.json` holds one entry per pair of events: how they relate,
which outcomes are the same, what a buyer should know, and a fingerprint of
the rules that were read. If either exchange edits its rules, the fingerprint
no longer fits and the match is not used until it is read again.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Literal, Set, Tuple

from app.core.detect import Chain, Claim
from app.core.model import Event, Leg, Market

FILE = Path(__file__).resolve().parents[2] / "data" / "matches.json"

Relation = Literal["same", "pm_in_k", "k_in_pm"]


@dataclass(frozen=True)
class Match:
    polymarket: str  # event id
    kalshi: str  # event ticker
    relation: Relation  # pm_in_k: whenever Polymarket pays YES, so does Kalshi
    pairs: Tuple[Tuple[str, str, str], ...]  # market id, ticker, fingerprint
    note: str = ""


def fingerprint(polymarket: Market, kalshi: Market) -> str:
    text = polymarket.question + "\n" + polymarket.rules + "\n" + kalshi.question + "\n" + kalshi.rules
    return hashlib.sha256(re.sub(r"\s+", " ", text).strip().encode()).hexdigest()[:16]


_LAST_DAY = re.compile(r"\b(?:by|and|through|until|before) ([A-Z][a-z]+ \d{1,2},? \d{4}),? (?:at )?11:59")
_NOT_THAT_DAY = re.compile(r"\bbefore ([A-Z][a-z]{2,8} \d{1,2},? \d{4})")


def _days(pattern: "re.Pattern[str]", rules: str) -> Set[date]:
    days = set()
    for text in pattern.findall(rules):
        for form in ("%B %d %Y", "%b %d %Y"):
            try:
                days.add(datetime.strptime(text.replace(",", ""), form).date())
                break
            except ValueError:
                continue
    return days


def corners(polymarket: Market, kalshi: Market, note: str) -> str:
    """The reviewer's note, and what the rules always hide in the same words."""
    known, ours, theirs = note.lower(), polymarket.rules.lower(), kalshi.rules.lower()
    more = []
    if "alphabet" in ours and not re.search(r"\btie|alphabet", known):
        split = re.search(r"\btie", theirs) and re.search(r"split|equal", theirs)
        more.append("On an exact tie, Polymarket pays the first name by the alphabet" + (" and Kalshi splits the payout." if split else "."))
    if "50-50" in ours and "50-50" not in theirs and "half" not in known:
        more.append("If it is called off, Polymarket pays half.")
    # "by January 11, 11:59 PM" and "before January 11" are a day apart
    until = _days(_NOT_THAT_DAY, kalshi.rules)
    apart = sorted(d for d in _days(_LAST_DAY, polymarket.rules) & until if d + timedelta(days=1) not in until)
    if apart and not note:
        more.append(f"{apart[0]:%B} {apart[0].day} itself counts on Polymarket, not on Kalshi.")
    return " ".join([note, *more]).strip()


@lru_cache(maxsize=1)
def load(path: Path = FILE) -> Tuple[Match, ...]:
    if not path.exists():
        return ()
    return tuple(
        Match(m["polymarket"], m["kalshi"], m["relation"], tuple(tuple(p) for p in m["pairs"]), m.get("note", ""))
        for m in json.loads(path.read_text())["matches"]
    )


def apply(matches: Iterable[Match], polymarket: Iterable[Event], kalshi: Iterable[Event]) -> Tuple[List[Chain], Dict[str, List[Leg]]]:
    """Chains for every reviewed pair still on sale, and exact twins by market key."""
    ours, theirs = {e.id: e for e in polymarket}, {e.id: e for e in kalshi}
    chains: List[Chain] = []
    twins: Dict[str, List[Leg]] = defaultdict(list)
    for match in matches:
        a, b = ours.get(match.polymarket), theirs.get(match.kalshi)
        if not a or not b:
            continue
        a_markets, b_markets = {m.id: m for m in a.markets}, {m.id: m for m in b.markets}
        for market_id, ticker, read in match.pairs:
            m, k = a_markets.get(market_id), b_markets.get(ticker)
            if not m or not k or fingerprint(m, k) != read:
                continue
            note = corners(m, k, match.note)
            here, there = Leg(m, "yes", a, note), Leg(k, "yes", b, note)
            title = a.title if len(a.markets) == 1 or m.label == m.question else f"{a.title}: {m.label}"
            ends = max((x for x in (m.ends, k.ends) if x), default=None)
            if match.relation == "same":
                claims = [Claim(m.label if len(a.markets) > 1 else "Yes", [here, there], f"Not {m.label}" if len(a.markets) > 1 else "No")]
                twins[m.key].append(there)
                twins[k.key].append(here)
            else:
                wide, narrow = (there, here) if match.relation == "pm_in_k" else (here, there)
                claims = [Claim(wide.market.label, [wide]), Claim(narrow.market.label, [narrow])]
            chains.append(Chain(title, claims, note=note, ends=ends, category=a.category))
    return chains, dict(twins)
