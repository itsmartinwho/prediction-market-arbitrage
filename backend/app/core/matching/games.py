"""Matching sports games by league, date and both team names.

Nothing here reads free text for meaning: the league, the kick-off date, the
two teams, the kind of question and the line are fields (or fixed phrases) on
both exchanges. A game is used only if exactly one game fits on each side and
both say the same about postponement.
"""
from __future__ import annotations

import re
import time
from collections import defaultdict
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from app.core.detect import Chain, Claim, Exclusive
from app.core.matching.names import pair_up, same_team
from app.core.model import Event, Leg, Market

NEW_YORK = ZoneInfo("America/New_York")

# Kalshi series prefix -> Polymarket league code, and whether a draw is a result
# of its own there ("3" for football), which decides what "wins" excludes.
LEAGUES: Dict[str, Tuple[str, int]] = {
    "KXNBA": ("nba", 2), "KXWNBA": ("wnba", 2), "KXNFL": ("nfl", 2), "KXNHL": ("nhl", 2), "KXMLB": ("mlb", 2),
    "KXNCAAF": ("cfb", 2), "KXNCAAMB": ("cbb", 2), "KXNCAAWB": ("cwbb", 2),
    "KXEUROLEAGUE": ("euroleague", 2), "KXEUROCUP": ("bkeurocup", 2), "KXCBA": ("bkcba", 2), "KXKHL": ("khl", 2),
    "KXNBL": ("bknbl", 2), "KXNBB": ("bknbb", 2), "KXBBL": ("bkbbl", 2),
    "KXEPL": ("epl", 3), "KXLALIGA": ("lal", 3), "KXSERIEA": ("sea", 3), "KXBUNDESLIGA": ("bun", 3), "KXLIGUE1": ("fl1", 3),
    "KXMLS": ("mls", 3), "KXUCL": ("ucl", 3), "KXUEL": ("uel", 3), "KXUECL": ("uecl", 3), "KXAFCCL": ("acle", 3),
    "KXEFLCHAMPIONSHIP": ("elc", 3), "KXEFLL1": ("el1", 3), "KXEFLL2": ("el2", 3), "KXENGNL": ("enl", 3),
    "KXLIGAPORTUGAL": ("por", 3), "KXSCOTTISHPREM": ("scop", 3), "KXBELGIANPL": ("bel1", 3), "KXEREDIVISIE": ("ere", 3),
    "KXSUPERLIG": ("tur", 3), "KXALEAGUE": ("aus", 3), "KXUAEPL": ("uae1", 3), "KXBOTOLA": ("mar1", 3),
    "KXEGYPL": ("egy1", 3), "KXIDNSL": ("idn1", 3), "KXTHAIL1": ("tha1", 3), "KXSLGREECE": ("gre1", 3), "KXLIGAMX": ("mex", 3),
}  # fmt: skip

# Kalshi series ending -> (what is asked, Polymarket's name for it). Second
# halves and fourth quarters are left out: overtime counts on one side only.
FAMILIES: Dict[str, Tuple[str, str]] = {
    "GAME": ("winner", "moneyline"),
    "SPREAD": ("margin", "spreads"),
    "TOTAL": ("total", "totals"),
    "BTTS": ("both", "both_teams_to_score"),
    "1HSPREAD": ("margin", "first_half_spreads"),
    "1HTOTAL": ("total", "first_half_totals"),
    "1QSPREAD": ("margin", "q1_spreads"),
    "1QTOTAL": ("total", "q1_totals"),
    "2QSPREAD": ("margin", "q2_spreads"),
    "2QTOTAL": ("total", "q2_totals"),
    "3QSPREAD": ("margin", "q3_spreads"),
    "3QTOTAL": ("total", "q3_totals"),
}

_MONTH_DAY = r"([A-Z][a-z]+\.? \d{1,2}, \d{4})"


def split_series(series: str) -> Optional[Tuple[str, str]]:
    """'KXNBA1HTOTAL' -> ('KXNBA', '1HTOTAL')."""
    for prefix in sorted(LEAGUES, key=len, reverse=True):
        if series.startswith(prefix) and series[len(prefix) :] in FAMILIES:
            return prefix, series[len(prefix) :]
    return None


def _day(text: str) -> Optional[date]:
    text = text.replace(".", "")
    for form in ("%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, form).date()
        except ValueError:
            continue
    return None


def scheduled_day(rules: str) -> Optional[date]:
    found = re.search(r"originally scheduled for (?:[A-Z][a-z]+day, )?" + _MONTH_DAY, rules)
    return _day(found.group(1)) if found else None


def grace_days(rules: str) -> Optional[int]:
    """How long after the planned start a late game still counts, in days."""
    until = re.search(r"does not start by (?:[A-Z][a-z]+day, )?" + _MONTH_DAY, rules)
    planned = scheduled_day(rules)
    if until and planned:
        last = _day(until.group(1))
        return (last - planned).days if last else None
    if re.search(r"48 hours|two days|2 days", rules):
        return 2
    if re.search(r"two weeks|14 days", rules):
        return 14
    return None


def _headline(title: str) -> Optional[Tuple[str, str]]:
    names = re.split(r"\s+(?:vs\.?|at|@)\s+", title.split(":")[0].strip())
    return (names[0].strip(), names[1].strip()) if len(names) == 2 else None


def _short(team: Dict[str, str]) -> str:
    return team.get("shown") or team.get("alias") or team.get("name") or ""


# Leagues whose teams are known by nickname: "Lakers", not "Los Angeles L".
NICKNAMES = {"nba", "wnba", "nfl", "nhl", "mlb"}


def _refund(game: "Game") -> str:
    """What Polymarket pays if the game is called off: "half" or "fair"."""
    said = [m.rules for e in game.polymarket for m in e.markets if m.sport_type]
    half = any(re.search(r"(?i)(cancel|abandon)[^.]*resolve[sd]? 50-50", r) for r in said)
    return "half" if half else "fair"


class Game:
    """One game with every market both exchanges have on it."""

    def __init__(self, polymarket: List[Event], teams: List[Dict[str, str]], ways: int):
        self.polymarket, self.teams, self.ways = polymarket, teams, ways
        self.kalshi: List[Tuple[Event, str, Tuple[int, int]]] = []
        self.starts = next((e.starts for e in polymarket if e.starts), None)

    @property
    def title(self) -> str:
        return f"{_short(self.teams[0])} vs {_short(self.teams[1])}"


def _legs_total(game: Game, kind: str, family: str) -> Dict[float, Claim]:
    claims: Dict[float, Claim] = {}

    def add(line: float, leg: Leg) -> None:
        claim = claims.setdefault(line, Claim(f"Over {line:g}", [], f"Under {line:g}"))
        claim.legs.append(leg)

    for event in game.polymarket:
        for m in event.markets:
            if m.sport_type == kind and m.line is not None and m.line % 1 == 0.5 and m.outcomes[0].lower() == "over":
                add(m.line, Leg(m, "yes", event))
    for event, fam, _ in game.kalshi:
        if fam == family:
            for m in event.markets:
                if m.strike_type == "greater" and m.floor is not None and m.floor % 1 == 0.5:
                    add(m.floor, Leg(m, "yes", event))
    return claims


def _legs_margin(game: Game, kind: str, family: str, with_winner: bool) -> Dict[float, Claim]:
    """Claims of the form 'team 0 wins by more than t', t running below zero
    for the other team's margins, so both teams' spreads form one chain."""
    names = [_short(t) for t in game.teams]
    claims: Dict[float, Claim] = {}

    def text(t: float) -> Tuple[str, str]:
        if t > 0:
            return f"{names[0]} by over {t:g}", f"{names[0]} not by over {t:g}"
        return f"{names[1]} not by over {-t:g}", f"{names[1]} by over {-t:g}"

    def add(t: float, leg: Leg, label: Optional[Tuple[str, str]] = None) -> None:
        yes, no = label or text(t)
        claims.setdefault(t, Claim(yes, [], no)).legs.append(leg)

    for event in game.polymarket:
        for m in event.markets:
            if m.sport_type == kind and m.line is not None and m.line % 1 == 0.5:
                who = _team_index(m.outcomes[0], game.teams)
                if who is None:
                    continue
                # outcome 0 pays when its margin beats -line
                t = -m.line
                add(t, Leg(m, "yes", event)) if who == 0 else add(-t, Leg(m, "no", event))
    for event, fam, order in game.kalshi:
        if fam != family:
            continue
        labels = _headline(event.title)
        for m in event.markets:
            said = re.match(r"(?i)(.+?) wins? (?:the .*?)?by (?:more than|over) ([\d.]+)", m.label)
            if not said or m.strike_type != "greater" or m.floor is None or m.floor % 1 != 0.5 or float(said.group(2).rstrip(".")) != m.floor or not labels:
                continue
            who = _which(said.group(1), labels, order)
            if who is None:
                continue
            add(m.floor, Leg(m, "yes", event)) if who == 0 else add(-m.floor, Leg(m, "no", event))
    if with_winner:
        for t, claim in _winner_claims(game).items():
            for leg in claim.legs:
                add(t, leg, (claim.label, claim.inverse))
    return claims


def _which(label: str, labels: Tuple[str, str], order: Tuple[int, int]) -> Optional[int]:
    if label.strip().lower() == labels[0].lower():
        return order[0]
    if label.strip().lower() == labels[1].lower():
        return order[1]
    return None


def _team_index(name: str, teams: List[Dict[str, str]]) -> Optional[int]:
    fits = [i for i, t in enumerate(teams) if name.strip().lower() in (t["name"].lower(), t["alias"].lower())]
    if len(fits) == 1:
        return fits[0]
    fits = [i for i, t in enumerate(teams) if same_team(name, t)]
    return fits[0] if len(fits) == 1 else None


def _winner_claims(game: Game) -> Dict[float, Claim]:
    """'Team 0 wins' and, where draws exist, 'team 1 does not win'."""
    names = [_short(t) for t in game.teams]
    two_way = game.ways == 2
    home, away = (0.0, 0.0) if two_way else (0.5, -0.5)
    claims = {home: Claim(names[0], [], names[1] if two_way else f"{names[0]} not to win")}
    claims.setdefault(away, Claim(f"{names[1]} not to win", [], names[1]))

    def add(who: int, leg: Leg) -> None:
        claims[home].legs.append(leg) if who == 0 else claims[away].legs.append(leg.flip())

    for event in game.polymarket:
        for m in event.markets:
            if m.sport_type != "moneyline":
                continue
            if m.outcomes == ("Yes", "No"):
                who = None if re.search(r"(?i)\bdraw\b|\btie\b", m.label) else _team_index(m.label, game.teams)
                if who is not None and not two_way:
                    add(who, Leg(m, "yes", event))
            elif two_way:
                first, second = (_team_index(o, game.teams) for o in m.outcomes)
                if first is not None and second is not None and first != second:
                    add(first, Leg(m, "yes", event))
    for event, fam, order in game.kalshi:
        labels = _headline(event.title)
        if fam == "GAME" and labels and len(event.markets) == game.ways:
            for m in event.markets:
                who = _which(m.label, labels, order)
                if who is not None:
                    add(who, Leg(m, "yes", event))
    return {t: c for t, c in claims.items() if c.legs}


def _draw_legs(game: Game) -> List[Leg]:
    legs = [Leg(m, "yes", e) for e in game.polymarket for m in e.markets if m.sport_type == "moneyline" and m.outcomes == ("Yes", "No") and re.search(r"(?i)\bdraw\b|\btie\b", m.label)]
    legs += [Leg(m, "yes", e) for e, fam, _ in game.kalshi if fam == "GAME" and len(e.markets) == 3 for m in e.markets if m.label.lower() in ("tie", "draw")]
    return legs


def match_games(polymarket: List[Event], kalshi: List[Event]) -> List[Game]:
    wanted = {code for code, _ in LEAGUES.values()}
    grouped: Dict[Tuple[str, str], List[Event]] = defaultdict(list)
    for event in polymarket:
        if event.league in wanted and event.game_id and event.starts and len(event.teams) == 2:
            grouped[(event.league, event.game_id)].append(event)
    by_day: Dict[Tuple[str, date], List[Game]] = defaultdict(list)
    ways = {code: w for code, w in LEAGUES.values()}
    for (league, _), events in grouped.items():
        events.sort(key=lambda e: len(e.title))
        game = Game(events, events[0].teams, ways[league])
        day = datetime.fromtimestamp(events[0].starts or 0, NEW_YORK).date()
        by_day[(league, day)].append(game)

    for event in kalshi:
        split = split_series(event.series)
        if not split:
            continue
        prefix, family = split
        labels, day = _headline(event.title), scheduled_day(event.markets[0].rules)
        if not labels or not day:
            continue
        fits = [(g, order) for g in by_day.get((LEAGUES[prefix][0], day), []) if (order := pair_up(labels, g.teams))]
        if len(fits) != 1:
            continue
        game, order = fits[0]
        theirs = grace_days(event.markets[0].rules)
        ours = next((d for e in game.polymarket for m in e.markets if (d := grace_days(m.rules)) is not None), None)
        if family == "GAME" and (theirs is None or theirs != ours):
            continue
        if theirs is not None and theirs != ours:
            continue
        # Two Kalshi games for one Polymarket game means a doubleheader: leave it.
        if any(fam == family for _, fam, _ in game.kalshi):
            game.kalshi = [k for k in game.kalshi if k[1] != family]
            continue
        game.kalshi.append((event, family, order))
        for label, index in zip(labels, order):
            team = game.teams[index]
            nick = min((n for n in (team["alias"], team["name"]) if n), key=len)
            team["shown"] = nick if game.polymarket[0].league in NICKNAMES else label
    return [g for games in by_day.values() for g in games if g.kalshi]



def game_groups(game: Game, now: Optional[float] = None) -> Tuple[List[Chain], List[Exclusive]]:
    now = now or time.time()
    chains: List[Chain] = []
    base = {"off": _refund(game), "in_play": bool(game.starts and game.starts < now), "category": "Sports"}
    ends = max((m.ends for e, _, _ in game.kalshi for m in e.markets if m.ends), default=game.starts)

    def chain(claims: Dict[float, Claim], what: str) -> None:
        # The lower the bar, the wider the claim.
        ordered = [claims[t] for t in sorted(claims)]
        if ordered:
            chains.append(Chain(f"{game.title}{what}", ordered, ends=ends, **base))

    chain(_legs_margin(game, "spreads", "SPREAD", with_winner=True), "")
    chain(_legs_total(game, "totals", "TOTAL"), ": total")
    for part, name in (("1H", "first half"), ("1Q", "first quarter"), ("2Q", "second quarter"), ("3Q", "third quarter")):
        kind = "first_half" if part == "1H" else f"q{part[0]}"
        chain(_legs_margin(game, f"{kind}_spreads", f"{part}SPREAD", with_winner=False), f", {name}")
        chain(_legs_total(game, f"{kind}_totals", f"{part}TOTAL"), f": {name} total")

    both = [Leg(m, "yes", e) for e in game.polymarket for m in e.markets if m.sport_type == "both_teams_to_score" and m.outcomes == ("Yes", "No")]
    both += [Leg(m, "yes", e) for e, fam, _ in game.kalshi if fam == "BTTS" and len(e.markets) == 1 for m in e.markets]
    if len({leg.market.venue for leg in both}) > 1:
        chains.append(Chain(f"{game.title}: both teams score", [Claim("Both score", both, "Not both")], ends=ends, **base))

    sets: List[Exclusive] = []
    if game.ways == 3:
        winners, draw = _winner_claims(game), _draw_legs(game)
        home, away = winners.get(0.5), winners.get(-0.5)
        if home and away and draw:
            names = [_short(t) for t in game.teams]
            claims = [Claim(names[0], home.legs), Claim("Draw", draw), Claim(names[1], [leg.flip() for leg in away.legs])]
            sets.append(Exclusive(id=f"game:{game.polymarket[0].league}:{game.polymarket[0].game_id}", title=game.title, claims=claims, complete=True, ends=ends, **base))
    return chains, sets


def markets_used(game: Game) -> List[Market]:
    return [m for e in game.polymarket for m in e.markets] + [m for e, _, _ in game.kalshi for m in e.markets]
