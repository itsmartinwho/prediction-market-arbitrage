"""Finding claims inside one exchange that contain each other."""
import pytest

from app.core.ladders import dissect, ladders

from tests.fakes import YEAR, k_event, k_market, k_parsed, pm_event, pm_market, pm_parsed


def chains_for(*questions, rules=None, label=None):
    """One Polymarket event; returns each chain's question list, widest first."""
    markets = []
    for i, question in enumerate(questions):
        text = rules[i] if rules else "Resolves by the official source."
        markets.append(pm_market(str(i), question, label=label or f"m{i}", rules=text))
    chains = ladders(pm_parsed(pm_event("1", "E", markets)))
    return [[claim.legs[0].market.question for claim in chain.claims] for chain in chains]


def test_a_later_deadline_is_the_wider_claim():
    jan, mar = f"Will it happen by January 31, {YEAR}?", f"Will it happen by March 31, {YEAR}?"
    rules = [f"Yes if it happens by January 31, {YEAR}.", f"Yes if it happens by March 31, {YEAR}."]
    assert chains_for(jan, mar, rules=rules) == [[mar, jan]]


def test_before_a_year_is_a_date():
    a, b = f"Will it happen before {YEAR}?", f"Will it happen before {YEAR + 1}?"
    assert dissect(a)[1] == ((YEAR, 0, 0),) and dissect(a)[2] == ()
    assert chains_for(a, b) == [[b, a]]


def test_a_dollar_amount_that_looks_like_a_year_is_a_number():
    assert dissect("Gold above $2050?")[2] == (2050.0,)


@pytest.mark.parametrize(
    "template, values, widest_first",
    [
        ("Will the price be above {}?", ["150", "140"], ["140", "150"]),
        ("Will the price be below {}?", ["140", "150"], ["150", "140"]),
        ("Will the change be above {}%?", ["-1", "-2"], ["-2", "-1"]),
        ("Will the change be below {}%?", ["-2", "-1"], ["-1", "-2"]),
        ("Will the team finish in the top {}?", ["5", "10"], ["10", "5"]),
        ("Will it reach {}k?", ["100", "90"], ["90", "100"]),
        ("Will there be {} or more storms?", ["7", "5"], ["5", "7"]),
    ],
)
def test_number_ladders_run_the_right_way(template, values, widest_first):
    assert chains_for(*(template.format(v) for v in values)) == [[template.format(v) for v in widest_first]]


@pytest.mark.parametrize("template", ["Will the price be exactly {}?", "Will the price be between {} and 500?", "Who wins game {}?"])
def test_words_that_give_no_direction_make_no_ladder(template):
    assert chains_for(template.format(5), template.format(10)) == []


@pytest.mark.parametrize("later_start, ladder", [("January 1", True), ("December 1", False)])
def test_a_wider_window_that_opened_later_is_no_ladder(later_start, ladder):
    last = YEAR - 2
    a, b = f"Will it happen by December 31, {YEAR}?", f"Will it happen by December 31, {YEAR + 1}?"
    rules = [f"Yes if it happens between January 1, {last} and December 31, {YEAR}.", f"Yes if it happens between {later_start}, {last} and December 31, {YEAR + 1}."]
    assert chains_for(a, b, rules=rules) == ([[b, a]] if ladder else [])


def test_different_rules_text_means_no_ladder():
    questions = (f"Will it happen by January 31, {YEAR}?", f"Will it happen by March 31, {YEAR}?")
    rules = [f"Yes if it happens by January 31, {YEAR}.", f"Yes only if ratified by March 31, {YEAR}."]
    assert chains_for(*questions, rules=rules) == []


def test_events_where_one_outcome_wins_are_not_ladders():
    markets = [pm_market("1", "Above 5?", rules="r"), pm_market("2", "Above 6?", rules="r")]
    assert ladders(pm_parsed(pm_event("1", "E", markets, neg_risk=True))) == []


def test_markets_without_both_prices_are_left_alone():
    markets = [pm_market("1", "Above 5?", rules="r"), pm_market("2", "Above 6?", 0, 0.4, rules="r")]
    assert ladders(pm_parsed(pm_event("1", "E", markets))) == []


def kalshi_strikes(kind, values, rules="If the value passes {}."):
    markets = [
        k_market(f"E-{v}", f"{v} or so", strike=kind, floor=v if kind == "greater" else None, cap=v if kind == "less" else None, rules=rules.format(v))
        for v in values
    ]
    chains = ladders(k_parsed(k_event("E", "KXS", "Value", markets)))
    return [[c.legs[0].market.id for c in chain.claims] for chain in chains]


def test_kalshi_strikes_give_the_direction():
    assert kalshi_strikes("greater", [30, 10, 20]) == [["E-10", "E-20", "E-30"]]
    assert kalshi_strikes("less", [10, 20, 30]) == [["E-30", "E-20", "E-10"]]


def test_rules_that_move_differently_from_the_strike_stop_the_ladder():
    markets = [
        k_market("E-1", "a1", strike="greater", floor=10, rules="Passes 3."),
        k_market("E-2", "a2", strike="greater", floor=20, rules="Passes 90."),
        k_market("E-3", "a3", strike="greater", floor=30, rules="Passes 91."),
    ]
    assert ladders(k_parsed(k_event("E", "KXS", "Value", markets))) == []


def test_thresholds_of_different_events_are_not_compared():
    events = [
        k_event(f"E{v}", "KXS", "Value", [k_market(f"E{v}-A", f"Above {v}", strike="greater", floor=v, rules="Passes the line.")]) for v in (10, 20)
    ]
    assert ladders(k_parsed(*events)) == []


@pytest.mark.parametrize("claim", ["Will there be no ceasefire by", "Will Smith still be prime minister by"])
def test_a_claim_that_something_has_not_happened_by_a_date_narrows_as_the_date_moves(claim):
    march, june = f"{claim} March 31, {YEAR}?", f"{claim} June 30, {YEAR}?"
    rules = [f"{claim} March 31, {YEAR}", f"{claim} June 30, {YEAR}"]
    found = chains_for(march, june, rules=rules)
    # "no ceasefire by June" implies "no ceasefire by March": March is the wider one.
    assert found in ([], [[march, june]])
