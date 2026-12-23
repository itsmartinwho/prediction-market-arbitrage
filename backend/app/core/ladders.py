"""Finding claims inside one exchange that contain each other.

"By January" is contained in "by March"; "above 150" is contained in "above
140". Two markets are put on one ladder only when their questions and their
full rules are the same text once the dates and numbers are taken out, and
only one of the two kinds of value differs. Which way the ladder leans comes
from the exchange's own threshold field, or from the words right around the
value ("before", "above", "or more"). Anything else is left alone.
"""
from __future__ import annotations

import re
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from functools import lru_cache
from typing import Dict, Iterable, List, Optional, Tuple

from app.core.detect import Chain, Claim, notes_of
from app.core.model import KALSHI, Event, Leg, Market

MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_WEEKDAY = r"(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,? )?"
_VALUE = re.compile(
    rf"{_WEEKDAY}\b(?P<month>{_MONTH})\.? (?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?:,? (?P<year>20\d\d))?\b"
    rf"|\b(?P<month2>{_MONTH}) (?P<year2>20\d\d)\b"
    r"|(?P<sign>(?<![\w)%.])[-\u2212])?(?P<number>\d[\d,]*(?:\.\d+)?)(?: ?(?P<unit>k|m|b|t|bn|million|billion|trillion)\b)?",
    re.IGNORECASE,
)
_SCALE = {"k": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9, "t": 1e12, "trillion": 1e12}

# "Larger value, wider claim" (+1) or "larger value, narrower claim" (-1)
_BEFORE_VALUE = (
    (re.compile(r"(?i)\b(?:by|before|on or before|by the end of|by end of|no later than)\s*$"), "date", 1),
    (re.compile(r"(?i)(?:\b(?:above|over|exceeds?|at least|more than|greater than|higher than|reach(?:es)?|surpass(?:es)?|hit \(high\)|or more than)|≥|>|>=)\s*[$€£]?\s*$"), "number", -1),
    (re.compile(r"(?i)(?:\b(?:below|under|less than|fewer than|lower than|at most|up to|dip to|drop to|fall to|hit \(low\)|in the top|top)|≤|<|<=)\s*[$€£]?\s*$"), "number", 1),
)
_AFTER_VALUE = (
    (re.compile(r"(?i)^\s*(?:%|bps|°[cf]?|points?|seats?|goals?)?\s*(?:\+|or more\b|or higher\b|or above\b|or greater\b|plus\b)"), "number", -1),
    (re.compile(r"(?i)^\s*(?:%|bps|°[cf]?|points?|seats?|goals?)?\s*(?:or less\b|or lower\b|or below\b|or fewer\b)"), "number", 1),
)

# "Still in office by June", "no ceasefire by June": here the later date is the
# narrower claim. Too many ways to say it, so such questions are left alone.
_TWISTED = re.compile(r"(?i)\b(?:no|not|never|none|nobody|without|still|remains?|stays?|keeps?|avoids?|fails?|lasts?|survives?)\b|n['\u2019]t\b")

Dates = Tuple[Tuple[int, int, int], ...]
Numbers = Tuple[float, ...]


def _is_year(found: "re.Match[str]", text: str) -> bool:
    """A bare 20xx is read as a year, never as an amount."""
    alone = found["number"] and not found["unit"] and not found["sign"] and re.fullmatch(r"20\d\d", found["number"])
    return bool(alone) and text[max(0, found.start() - 1) : found.start()] not in ("$", "€", "£")


def dissect(text: str) -> Tuple[str, Dates, Numbers]:
    """The text without its values, the dates in it, the numbers in it.

    A date without a year is kept as year 0: it can differ, not be ordered.
    Dates written in different ways leave different marks behind, because
    "by March 2027" and "by March 31, 2027" need not mean the same day.
    """
    dates: List[Tuple[int, int, int]] = []
    numbers: List[float] = []

    def swap(found: "re.Match[str]") -> str:
        if found["month"]:
            dates.append((int(found["year"] or 0), MONTHS[found["month"][:3].lower()], int(found["day"])))
            return "\x01"
        if found["month2"]:
            dates.append((int(found["year2"]), MONTHS[found["month2"][:3].lower()], 0))
            return "\x03"
        if _is_year(found, text):
            ending = re.search(r"(?i)end of $", text[: found.start()])
            dates.append((int(found["number"]), 12, 31) if ending else (int(found["number"]), 0, 0))
            return "\x04"
        value = float(found["number"].replace(",", "") or 0) * (-1 if found["sign"] else 1)
        numbers.append(value * _SCALE.get((found["unit"] or "").lower(), 1))
        return "\x02"

    return re.sub(r"\s+", " ", _VALUE.sub(swap, text)), tuple(dates), tuple(numbers)


@lru_cache(maxsize=100_000)
def leans(text: str) -> Tuple[Tuple[Optional[int], ...], Tuple[Optional[int], ...]]:
    """For every date and every number in a question, which way the words
    around it point: +1 if a larger value makes the claim wider, -1 if
    narrower, None if they do not say."""
    dates: List[Optional[int]] = []
    numbers: List[Optional[int]] = []
    for match in _VALUE.finditer(text):
        is_date = bool(match["month"] or match["month2"]) or _is_year(match, text)
        before, after = text[: match.start()], text[match.end() :]
        found = {d for pattern, applies, d in _BEFORE_VALUE if (applies == "date") == is_date and pattern.search(before)}
        if not is_date:
            found |= {d for pattern, _, d in _AFTER_VALUE if pattern.search(after)}
        (dates if is_date else numbers).append(found.pop() if len(found) == 1 else None)
    return tuple(dates), tuple(numbers)


def _strike_lean(market: Market) -> Optional[int]:
    if market.strike_type in ("greater", "greater_or_equal"):
        return -1
    if market.strike_type in ("less", "less_or_equal"):
        return 1
    return None


@dataclass(slots=True)
class _Row:
    leg: Leg
    asked: str  # the question
    in_question: tuple  # values of one kind in the question
    in_rules: tuple  # and in the rules


def _day(value: Tuple[int, int, int]) -> date:
    try:
        return date(value[0], value[1] or 1, value[2] or 1)
    except ValueError:  # 31 June
        return date(value[0], value[1], 28)


def _order(rows: List[_Row], kind: str, today: date) -> Optional[List[_Row]]:
    """The rows from widest to narrowest, or None unless that is certain."""
    if len({(len(r.in_question), len(r.in_rules)) for r in rows}) != 1:
        return None
    strikes = kind == "number" and all(_strike_lean(r.leg.market) for r in rows)

    def moving(values: List[tuple]) -> List[int]:
        return [i for i in range(len(values[0])) if len({v[i] for v in values}) > 1]

    asked, ruled = moving([r.in_question for r in rows]), moving([r.in_rules for r in rows])
    if len(asked) != 1 and not strikes:
        return None  # exactly one thing in the question may change
    if strikes:
        value = {id(r): _strike(r.leg.market) for r in rows}
        directions = {_strike_lean(r.leg.market) for r in rows}
        if None in value.values():
            return None
        for i in ruled:
            # The rules may count in other units, but must move with the threshold.
            offsets = {round(r.in_rules[i] - value[id(r)], 6) for r in rows}  # type: ignore[operator]
            ratios = {round(r.in_rules[i] / value[id(r)], 6) if value[id(r)] else None for r in rows}  # type: ignore[operator]
            if len(offsets) != 1 and len(ratios - {None}) != 1:
                return None
    else:
        at = asked[0]
        if any(_TWISTED.search(r.leg.market.question) for r in rows):
            return None
        directions = {leans(r.asked)[0 if kind == "date" else 1][at] for r in rows}
        value = {id(r): r.in_question[at] for r in rows}
        if kind == "date" and any(v[0] == 0 for v in value.values()):  # type: ignore[index]
            # "by June 30": the year has to come from the rules
            dated = [i for i in ruled if all(r.in_rules[i][0] and r.in_rules[i][1:] == value[id(r)][1:] for r in rows)]  # type: ignore[index]
            if not dated:
                return None
            value = {id(r): r.in_rules[dated[0]] for r in rows}
        starts: List[int] = []
        for i in ruled:
            for r in rows:
                there, here = r.in_rules[i], value[id(r)]
                if kind == "number":
                    if there != here:
                        return None  # the rules move by something else than the question
                elif there[0] == 0:
                    if there[1:] != here[1:]:  # type: ignore[index]
                        return None
                elif abs((_day(there) - _day(here)).days) > 3:  # type: ignore[arg-type]
                    if _day(there) >= today:
                        return None  # neither the deadline nor a start that has passed
                    starts.append(i)
    direction = directions.pop() if len(directions) == 1 else None
    if direction is None or len(set(value.values())) != len(rows):
        return None
    ordered = sorted(rows, key=lambda r: value[id(r)], reverse=direction > 0)  # type: ignore[arg-type,return-value]
    if not strikes:
        for i in starts:  # a wider window that opened later misses what came before it
            opened = [_day(r.in_rules[i]) for r in ordered]
            if opened != sorted(opened):
                return None
    return ordered


def _strike(market: Market) -> Optional[float]:
    return market.floor if market.floor is not None else market.cap


def _names(legs: List[Leg]) -> List[str]:
    """Labels, or the whole questions when the labels do not tell them apart."""
    labels = [leg.market.label for leg in legs]
    return labels if len(set(labels)) == len(labels) else [leg.market.question for leg in legs]


def ladders(events: Iterable[Event], twins: Optional[Dict[str, List[Leg]]] = None, now: Optional[float] = None) -> List[Chain]:
    """`twins`: legs on the other exchange that mean exactly what a market means."""
    twins = twins or {}
    today = datetime.fromtimestamp(now or time.time(), timezone.utc).date()
    # Questions first: most have no sibling, and their long rules can stay unread.
    alike: Dict[tuple, List[Tuple[Event, Market, str, Dates, Numbers]]] = defaultdict(list)
    for event in events:
        if event.at_most_one:
            continue
        for market in event.markets:
            if not market.two_sided or market.other or not market.rules or market.sport_type:
                continue
            asked = market.label if market.venue == KALSHI else market.question
            asked_text, dates, numbers = dissect(asked)
            if dates or numbers:
                home = event.series or event.id
                alike[(market.venue, home, asked_text, market.strike_type, market.subject)].append((event, market, asked, dates, numbers))

    buckets: Dict[tuple, List[_Row]] = defaultdict(list)
    for (_, home, *text), found in alike.items():
        if len(found) < 2:
            continue
        for event, market, asked, d1, n1 in found:
            rules_text, d2, n2 = dissect(market.rules)
            leg = Leg(market, "yes", event)
            # Deadlines are often events of their own in one series; thresholds
            # always sit in one event. Only one of the two may change.
            buckets[("date", home, n1 + n2, rules_text, *text)].append(_Row(leg, asked, d1, d2))
            buckets[("number", event.key, d1 + d2, rules_text, *text)].append(_Row(leg, asked, n1, n2))

    chains: List[Chain] = []
    for (kind, *_), rows in buckets.items():
        ordered = _order(rows, kind, today) if len(rows) > 1 else None
        if ordered is None:
            continue
        legs = [r.leg for r in ordered]
        event = legs[0].event
        claims = [Claim(name, [leg, *twins.get(leg.market.key, [])]) for name, leg in zip(_names(legs), legs)]
        chains.append(
            Chain(
                title=event.title,
                claims=claims,
                note=notes_of(claims),
                ends=max((leg.market.ends for leg in legs if leg.market.ends), default=None),
                category=event.category,
            )
        )
    return chains
