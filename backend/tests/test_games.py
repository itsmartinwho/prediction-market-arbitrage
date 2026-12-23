"""Matching games across the exchanges and ordering their lines."""
from datetime import timedelta

import pytest

from app.core.detect import set_baskets
from app.core.find import find
from app.core.matching.games import game_groups, match_games
from app.core.matching.names import pair_up, same_team

from tests.fakes import (
    GAME_DAY, LAKERS, SIXERS, k_game, k_market, k_parsed, pm_game, pm_line, pm_market, pm_moneyline, pm_parsed,
)  # fmt: skip

NBA = (SIXERS, LAKERS)
HEADLINE = "Philadelphia vs Los Angeles L"


def pm_nba(*extra, **kwargs):
    return pm_parsed(pm_game("500", NBA, [pm_moneyline("501", NBA, 0.38, 0.40), *extra], **kwargs))


def kalshi_winner(day=GAME_DAY, headline=HEADLINE, series="KXNBAGAME", ticker="G"):
    markets = [k_market(f"{ticker}-PHI", headline.split(" vs ")[0]), k_market(f"{ticker}-LAL", headline.split(" vs ")[1].split(":")[0])]
    return k_parsed(k_game(ticker, series, headline, markets, day=day))


def test_same_teams_on_the_same_day_match():
    [game] = match_games(pm_nba(), kalshi_winner())
    assert game.title == "76ers vs Lakers"


@pytest.mark.parametrize(
    "kalshi",
    [
        kalshi_winner(day=GAME_DAY + timedelta(days=1)),
        kalshi_winner(headline="Boston vs Los Angeles L"),
        kalshi_winner(headline="Philadelphia vs Los Angeles C"),
        kalshi_winner(series="KXWNBAGAME"),  # the women's league
        kalshi_winner(series="KXNCAAMBGAME"),
    ],
    ids=["other day", "other opponent", "other team of the city", "womens league", "college"],
)
def test_anything_else_does_not_match(kalshi):
    assert match_games(pm_nba(), kalshi) == []


def test_two_games_that_both_fit_match_neither():
    twice = pm_nba() + pm_parsed(pm_game("600", NBA, [pm_moneyline("601", NBA, 0.38, 0.40)]))
    assert match_games(twice, kalshi_winner()) == []


def test_different_postponement_rules_keep_the_winner_apart():
    events = kalshi_winner()
    for market in events[0].markets:
        market.rules = market.rules.replace("48 hours", "two weeks")
    assert match_games(pm_nba(), events) == []


@pytest.mark.parametrize(
    "label, team, same",
    [
        ("Utah", {"name": "Utah State", "alias": "Aggies"}, False),
        ("Utah St.", {"name": "Utah State", "alias": "Aggies"}, True),
        ("Southern Utah", {"name": "Utah", "alias": "Utes"}, False),
        ("Wake Forest", {"name": "Wake Forest", "alias": "Demon Deacons"}, True),
        ("Stanford", {"name": "Stanford Women", "alias": ""}, False),
        ("Los Angeles L", {"name": "Lakers", "alias": "Los Angeles Lakers"}, True),
        ("Los Angeles C", {"name": "Lakers", "alias": "Los Angeles Lakers"}, False),
    ],
)
def test_team_names(label, team, same):
    assert same_team(label, team) is same


def test_pair_up_needs_exactly_one_reading():
    assert pair_up(("Los Angeles L", "Philadelphia"), list(NBA)) == (1, 0)
    assert pair_up(("Philadelphia", "Philadelphia"), list(NBA)) is None


def widest_first(chains, title_end=""):
    [chain] = [c for c in chains if c.title == f"76ers vs Lakers{title_end}"]
    return [(c.label, sorted((leg.market.id, leg.side) for leg in c.legs)) for c in chain.claims]


def test_spreads_and_winner_form_one_chain_from_widest_to_narrowest():
    pm = pm_nba(
        pm_line("502", "spreads", -5.5, ("76ers", "Lakers"), 0.2, 0.22),
        pm_line("503", "spreads", -3.5, ("Lakers", "76ers"), 0.2, 0.22),
    )
    kalshi = k_parsed(k_game("S", "KXNBASPREAD", f"{HEADLINE}: Spread", exclusive=False, markets=[
        k_market("S-PHI7", "Philadelphia wins by over 7.5 points", strike="greater", floor=7.5),
        k_market("S-LAL1", "Los Angeles L wins by over 1.5 points", strike="greater", floor=1.5),
    ]))  # fmt: skip
    [game] = match_games(pm, kalshi_winner() + kalshi)
    chains, sets = game_groups(game)
    assert sets == []
    # "76ers by more than t" for t = -3.5, -1.5, 0, 5.5, 7.5
    assert widest_first(chains) == [
        ("Lakers not by over 3.5", [("503", "no")]),
        ("Lakers not by over 1.5", [("S-LAL1", "no")]),
        ("76ers", [("501", "yes"), ("G-LAL", "no"), ("G-PHI", "yes")]),
        ("76ers by over 5.5", [("502", "yes")]),
        ("76ers by over 7.5", [("S-PHI7", "yes")]),
    ]


def test_totals_run_from_the_lowest_line_up():
    pm = pm_nba(pm_line("504", "totals", 224.5, ("Over", "Under"), 0.5, 0.52), pm_line("505", "totals", 220.5, ("Over", "Under"), 0.6, 0.62))
    kalshi = k_parsed(k_game("T", "KXNBATOTAL", f"{HEADLINE}: Total Points", exclusive=False, markets=[
        k_market("T-222", "Over 222.5 points", strike="greater", floor=222.5)]))  # fmt: skip
    [game] = match_games(pm, kalshi)
    labels = [label for label, _ in widest_first(game_groups(game)[0], ": total")]
    assert labels == ["Over 220.5", "Over 222.5", "Over 224.5"]


def test_a_sport_that_can_tie_is_never_a_complete_two_way_set():
    teams = ({"name": "Giants", "alias": "New York Giants"}, {"name": "Lions", "alias": "Detroit Lions"})
    pm = pm_parsed(pm_game("500", teams, [pm_moneyline("501", teams, 0.38, 0.40)], league="nfl"))
    markets = [k_market("N-NYG", "New York G", 0.2, 0.22), k_market("N-DET", "Detroit", 0.2, 0.22)]
    kalshi = k_parsed(k_game("N", "KXNFLGAME", "New York G vs Detroit", markets))
    found = find(pm, kalshi, matches=[])
    assert found.counts["games"] == 1
    assert not [b for b in found.baskets if b.kind == "every"]


def soccer():
    teams = ({"name": "Arsenal", "alias": "Arsenal FC"}, {"name": "Chelsea", "alias": "Chelsea FC"})
    pm_markets = [pm_market(i, f"Will {n} win?", 0.28, 0.30, label=n, sportsMarketType="moneyline") for i, n in (("1", "Arsenal"), ("2", "Draw"), ("3", "Chelsea"))]
    pm = pm_parsed(pm_game("500", teams, pm_markets, league="epl", title="Arsenal FC vs. Chelsea FC", negRisk=True))
    markets = [k_market("E-ARS", "Arsenal", 0.28, 0.30), k_market("E-TIE", "Tie", 0.28, 0.30), k_market("E-CFC", "Chelsea", 0.28, 0.30)]
    return pm, k_parsed(k_game("E", "KXEPLGAME", "Arsenal vs Chelsea", markets))


def test_a_three_way_game_is_one_complete_set_across_both_exchanges():
    pm, kalshi = soccer()
    [game] = match_games(pm, kalshi)
    _, [group] = game_groups(game)
    assert group.complete
    assert [sorted((leg.market.id, leg.side) for leg in c.legs) for c in group.claims] == [
        [("1", "yes"), ("E-ARS", "yes")],
        [("2", "yes"), ("E-TIE", "yes")],
        [("3", "yes"), ("E-CFC", "yes")],
    ]
    baskets = find(pm, kalshi, matches=[]).baskets
    assert len([b for b in baskets if b.kind == "every"]) == 1
    assert len([b for b in baskets if b.kind == "against"]) == 1
    assert {b.kind for b in set_baskets(group)} == {"every", "against"}


def test_a_started_game_is_marked_in_play():
    [game] = match_games(pm_nba(), kalshi_winner())
    assert not game_groups(game, now=game.starts - 1)[0][0].in_play
    assert game_groups(game, now=game.starts + 1)[0][0].in_play


def test_polymarket_pays_half_when_the_rules_say_fifty_fifty():
    [game] = match_games(pm_nba(), kalshi_winner())
    assert game_groups(game)[0][0].off == "half"
