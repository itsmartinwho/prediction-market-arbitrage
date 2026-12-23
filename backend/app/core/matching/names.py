"""Deciding whether two exchanges mean the same team."""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional, Set, Tuple

# Words that tell apart two schools or clubs whose names otherwise overlap:
# "Utah" is not "Utah State", "Southern Utah" or "Utah Tech".
QUALIFIERS = set(
    "state southern northern eastern western central north south east west tech am christian international "
    "baptist poly city united valley upstate women reserves ii b u21 u23 u20 u19 a&m marshall pan".split()
)
# Words that say nothing about which club it is.
NOISE = set("fc cf afc sc ac cd sk bc kk hc ssc csc cs club the of de basket basketball university college".split())


def words(text: str) -> List[str]:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    text = text.replace("a&m", "am").replace("'", "").replace("’", "")
    out = re.findall(r"[a-z0-9]+", text)
    # "Michigan St." is Michigan State; "St. John's" is Saint John's
    if len(out) > 1 and out[-1] == "st":
        out[-1] = "state"
    if out and out[0] == "st":
        out[0] = "saint"
    return ["saint" if w == "st" else w for w in out]


def same_team(label: str, team: Dict[str, str]) -> bool:
    """Is Kalshi's `label` ("New York G", "Utah St.") this Polymarket team?"""
    mine = [w for w in words(label)]
    full = words(team.get("name", "")) + words(team.get("alias", ""))
    theirs = set(full)
    if not mine or not theirs:
        return False
    core = [w for w in mine if w not in NOISE] or mine
    # Two teams of one city are told apart by a final initial: "Los Angeles L"
    initial: Optional[str] = core[-1] if len(core) > 1 and len(core[-1]) == 1 else None
    if initial:
        core = core[:-1]
        rest = [w for w in theirs if w not in core]
        if not any(w.startswith(initial) for w in rest):
            return False
    if not set(core) <= theirs:
        return False
    return (theirs & QUALIFIERS) - set(mine) <= _mascot_words(team, set(core))


def _mascot_words(team: Dict[str, str], core: Set[str]) -> Set[str]:
    """Qualifier-looking words that belong to the nickname, which Kalshi drops.

    When Polymarket gives a separate alias, the qualifiers in the part that
    holds the place name count; those that appear only in the other part (as
    in "Demon Deacons") do not. With one combined name there is no telling,
    so none are excused.
    """
    name, alias = set(words(team.get("name", ""))), set(words(team.get("alias", "")))
    if not alias or not name:
        return set()
    place = name if core <= name else alias if core <= alias else name | alias
    return ((name | alias) - place) & QUALIFIERS


def pair_up(labels: Tuple[str, str], teams: List[Dict[str, str]]) -> Optional[Tuple[int, int]]:
    """Which team each label is, or None unless exactly one reading fits."""
    if len(teams) != 2:
        return None
    a, b = labels
    straight = same_team(a, teams[0]) and same_team(b, teams[1])
    crossed = same_team(a, teams[1]) and same_team(b, teams[0])
    if straight == crossed:
        return None
    return (0, 1) if straight else (1, 0)
