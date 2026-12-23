"""Building baskets from chains and sets."""
import pytest

from app.core.detect import Chain, Claim, Exclusive, chain_baskets, event_set, set_baskets
from app.core.find import find
from app.core.matching import reviewed

from tests.fakes import k_event, k_market, k_parsed, pm_event, pm_market, pm_parsed, ranges


def pm_leg_events(n, bid=0.30, ask=0.32, **changes):
    markets = [pm_market(f"{i}", f"Will N{i} win?", bid, ask, label=f"N{i}") for i in range(n)]
    return pm_parsed(pm_event("10", "Race", markets, neg_risk=True, **changes))[0]


def kinds(baskets):
    return sorted(b.kind for b in baskets)


def test_a_complete_set_gives_every_and_against():
    baskets = set_baskets(event_set(pm_leg_events(3), {}))
    assert kinds(baskets) == ["against", "every"]
    every, against = sorted(baskets, key=lambda b: b.kind, reverse=True)
    assert [leg.side for slot in every.slots for leg in slot.legs] == ["yes"] * 3
    assert [leg.side for slot in against.slots for leg in slot.legs] == ["no"] * 3


def test_an_open_ended_set_never_gives_every():
    assert kinds(set_baskets(event_set(pm_leg_events(3, negRiskAugmented=True), {}))) == ["against"]
    kalshi = k_parsed(k_event("E", "KXS", "Who?", [k_market("E-A", "Ann"), k_market("E-B", "Bob")], exclusive=True))[0]
    assert kinds(set_baskets(event_set(kalshi, {}))) == ["against"]


def test_an_outcome_nobody_sells_means_no_every():
    event = pm_leg_events(3)
    event.markets[0].ask = None
    assert "every" not in kinds(set_baskets(event_set(event, {})))


def test_other_is_left_out_of_an_open_set():
    markets = [pm_market(str(i), "Q?", label=name) for i, name in enumerate(["Ann", "Bob", "Other"])]
    event = pm_parsed(pm_event("10", "Race", markets, neg_risk=True, negRiskAugmented=True))[0]
    assert [c.label for c in event_set(event, {}).claims] == ["Ann", "Bob"]


def test_an_event_that_promises_nothing_is_not_a_set():
    event = pm_parsed(pm_event("10", "Race", [pm_market("1", "Q?"), pm_market("2", "R?")]))[0]
    assert event_set(event, {}) is None


def test_a_set_of_one_has_no_baskets():
    assert set_baskets(Exclusive("x", "x", [Claim("a", [])], complete=True)) == []


def test_a_claim_on_two_exchanges_gives_a_pair_with_yes_and_no():
    ours = pm_parsed(pm_event("1", "E", [pm_market("1", "Q?")]))[0]
    theirs = k_parsed(k_event("E", "KXS", "E", [k_market("E-A", "a")]))[0]
    from app.core.model import Leg

    claim = Claim("Yes", [Leg(ours.markets[0], "yes", ours), Leg(theirs.markets[0], "yes", theirs)], "No")
    [pair] = chain_baskets(Chain("t", [claim]))
    assert pair.kind == "pair"
    assert [[(leg.market.venue, leg.side) for leg in slot.legs] for slot in pair.slots] == [
        [("polymarket", "yes"), ("kalshi", "yes")],
        [("polymarket", "no"), ("kalshi", "no")],
    ]


def chain_of(*prices):
    """Claims widest first, each priced (bid, ask)."""
    from app.core.model import Leg

    markets = [pm_market(str(i), f"Q{i}?", bid, ask) for i, (bid, ask) in enumerate(prices)]
    event = pm_parsed(pm_event("1", "E", markets))[0]
    return Chain("t", [Claim(f"c{i}", [Leg(m, "yes", event)]) for i, m in enumerate(event.markets)])


def test_order_buys_yes_on_the_wider_and_no_on_the_narrower():
    [basket] = chain_baskets(chain_of((0.28, 0.30), (0.36, 0.38)))
    assert basket.kind == "order"
    assert [(s.legs[0].market.id, s.legs[0].side) for s in basket.slots] == [("0", "yes"), ("1", "no")]
    assert basket.estimate == pytest.approx(1 - 0.30 - 0.64)


def test_the_best_pair_of_a_far_from_paying_chain_is_kept():
    baskets = chain_baskets(chain_of((0.88, 0.90), (0.48, 0.50), (0.08, 0.10)))
    # widest ask 0.90 + NO of the next 0.52 = -0.42; with the last: -0.82; 0.50 + 0.92 = -0.42
    assert len(baskets) == 1
    assert baskets[0].estimate == pytest.approx(-0.42)


def twin_events(kalshi_exclusive=True):
    ours = pm_event("10", "Race", [pm_market("1", "Will Ann win?", label="Ann", rules="r1"), pm_market("2", "Will Bob win?", label="Bob", rules="r2")], neg_risk=True)
    theirs = k_event("E", "KXS", "Race", [k_market("E-A", "Ann", rules="r3"), k_market("E-B", "Bob", rules="r4")], exclusive=kalshi_exclusive)
    pm, k = pm_parsed(ours), k_parsed(theirs)
    pairs = tuple((m.id, t.id, reviewed.fingerprint(m, t)) for m, t in zip(pm[0].markets, k[0].markets))
    return pm, k, reviewed.Match("10", "E", "same", pairs)


def test_the_same_set_seen_from_both_exchanges_is_one_basket():
    pm, k, match = twin_events()
    found = find(pm, k, matches=[match])
    against = [b for b in found.baskets if b.kind == "against"]
    every = [b for b in found.baskets if b.kind == "every"]
    assert len(against) == 1 and len(every) == 1
    for basket in (*against, *every):
        assert all({leg.market.venue for leg in slot.legs} == {"polymarket", "kalshi"} for slot in basket.slots)
    assert kinds(found.baskets) == ["against", "every", "pair", "pair"]
    assert found.counts["both_exchanges"] == 4


def test_what_the_rules_do_not_share_follows_a_twin_into_every_basket():
    pm, k, match = twin_events()
    noted = reviewed.Match(match.polymarket, match.kalshi, match.relation, match.pairs, "They count ties apart.")
    baskets = find(pm, k, matches=[noted]).baskets
    assert {b.kind for b in baskets} == {"against", "every", "pair"}
    assert {b.note for b in baskets} == {"They count ties apart."}


def test_twins_are_reported_both_ways():
    pm, k, match = twin_events()
    twins = find(pm, k, matches=[match]).twins
    assert [leg.market.key for leg in twins["p:1"]] == ["k:E-A"]
    assert [leg.market.key for leg in twins["k:E-A"]] == ["p:1"]


def test_an_incomplete_kalshi_range_event_never_gives_every():
    rows = [("less", None, 40, 0.1, 0.12), ("between", 42, 43, 0.1, 0.12), ("greater", 43, None, 0.1, 0.12)]
    events = k_parsed(k_event("E", "KXT", "Temp", ranges("E", rows), exclusive=True))
    assert kinds(find([], events, matches=[]).baskets) == ["against"]
