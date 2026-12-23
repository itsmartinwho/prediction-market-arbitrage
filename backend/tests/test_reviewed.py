"""Matches that somebody read the rules for."""
import json

import pytest

from app.core.find import deadline, find
from app.core.matching import reviewed

from tests.fakes import k_event, k_market, k_parsed, pm_event, pm_market, pm_parsed


def events():
    pm = pm_parsed(pm_event("1", "Will X?", [pm_market("11", "Will X?", 0.38, 0.40, rules="Official only.")]))
    kalshi = k_parsed(k_event("E", "KXS", "Will X?", [k_market("E-A", "X", 0.38, 0.40, rules="Official or reported.")]))
    return pm, kalshi


def match(relation, pm, kalshi):
    return reviewed.Match("1", "E", relation, (("11", "E-A", reviewed.fingerprint(pm[0].markets[0], kalshi[0].markets[0])),), "read the rules")


def test_a_same_match_gives_a_pair_and_twins():
    pm, kalshi = events()
    chains, twins = reviewed.apply([match("same", pm, kalshi)], pm, kalshi)
    assert len(chains) == 1 and chains[0].note == "read the rules"
    assert set(twins) == {"p:11", "k:E-A"}


@pytest.mark.parametrize("venue, field", [(0, "rules"), (0, "question"), (1, "rules"), (1, "question")])
def test_an_edit_to_either_side_drops_the_match(venue, field):
    pm, kalshi = events()
    read = match("same", pm, kalshi)
    market = (pm, kalshi)[venue][0].markets[0]
    setattr(market, field, getattr(market, field) + " Edited.")
    assert reviewed.apply([read], pm, kalshi) == ([], {})


def test_spacing_alone_keeps_the_fingerprint():
    pm, kalshi = events()
    before = reviewed.fingerprint(pm[0].markets[0], kalshi[0].markets[0])
    pm[0].markets[0].rules = "Official   only.  "
    assert reviewed.fingerprint(pm[0].markets[0], kalshi[0].markets[0]) == before


@pytest.mark.parametrize(
    "relation, yes_on, no_on",
    [("pm_in_k", "kalshi", "polymarket"), ("k_in_pm", "polymarket", "kalshi")],
)
def test_a_one_way_match_only_gives_the_safe_direction(relation, yes_on, no_on):
    pm, kalshi = events()
    found = find(pm, kalshi, matches=[match(relation, pm, kalshi)])
    [basket] = found.baskets
    assert basket.kind == "order" and not found.twins
    assert [(s.legs[0].market.venue, s.legs[0].side) for s in basket.slots] == [(yes_on, "yes"), (no_on, "no")]


def test_every_entry_in_the_file_is_well_formed():
    entries = json.loads(reviewed.FILE.read_text())["matches"]
    assert entries
    for entry in entries:
        name = (entry["polymarket"], entry["kalshi"])
        assert entry["relation"] in ("same", "pm_in_k", "k_in_pm"), name
        assert entry["pairs"] and all(len(p) == 3 and all(isinstance(x, str) and x for x in p) for p in entry["pairs"]), name
        ids = [p[0] for p in entry["pairs"]]
        tickers = [p[1] for p in entry["pairs"]]
        assert len(set(ids)) == len(ids), name
        assert len(set(tickers)) == len(tickers), name
    assert len(reviewed.load()) == len(entries)


@pytest.mark.parametrize("ours, theirs, note, said", [
    ("Ties go by alphabetical order.", "Tied candidates split the payout equally.", "", "On an exact tie, Polymarket pays the first name by the alphabet and Kalshi splits the payout."),
    ("Ties go by alphabetical order.", "The certified winner.", "", "On an exact tie, Polymarket pays the first name by the alphabet."),
    ("Ties go by alphabetical order.", "The certified winner.", "On a tie, only Kalshi waits.", "On a tie, only Kalshi waits."),
    ("If called off, this resolves 50-50.", "The winner.", "Read.", "Read. If it is called off, Polymarket pays half."),
    ("Joins by January 11, 2027, 11:59 PM ET.", "Joins before Jan 11, 2027.", "", "January 11 itself counts on Polymarket, not on Kalshi."),
    ("Happens by December 31, 2026, 11:59 PM ET.", "Happens before Jan 1, 2027.", "", ""),
    ("The winner.", "The winner.", "", ""),
])  # fmt: skip
def test_corners_that_rules_word_alike_are_found_without_a_reviewer(ours, theirs, note, said):
    pm, kalshi = events()
    pm[0].markets[0].rules, kalshi[0].markets[0].rules = ours, theirs
    assert reviewed.corners(pm[0].markets[0], kalshi[0].markets[0], note) == said


@pytest.mark.parametrize("rules, date", [
    ('If no nominee is announced by November 7, 2028, 11:59PM ET, this market will resolve to "Other".', "November 7, 2028"),
    ("If it is cancelled, postponed after April 19, 2027, 11:59 PM ET, or has no champion, this market will resolve to \u201cOther\u201d.", "April 19, 2027"),
    ('If the results are not known by December 31, 2027, 11:59 PM ET, this market will resolve to "No".', "December 31, 2027"),
    ('This market resolves to "Yes" if it happens by December 31, 2027. Otherwise, it will resolve to "No".', ""),
])  # fmt: skip
def test_the_date_after_which_every_yes_loses(rules, date):
    assert deadline(rules) == date
    pm, kalshi = events()
    pm[0].markets[0].rules = rules
    [basket] = find(pm, kalshi, matches=[match("same", pm, kalshi)]).baskets
    assert basket.late == date
