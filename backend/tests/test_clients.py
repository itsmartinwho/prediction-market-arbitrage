"""Reading both exchanges: parsing, books, paging, retries."""
import httpx
import pytest

from app.clients import http as http_module
from app.clients.http import Pacer, SomeMissing, Upstream, UpstreamError
from app.clients.kalshi import covers_everything, parse_event as parse_kalshi, parse_market as parse_k_market
from app.clients.polymarket import parse_event, parse_market, yes_token

from tests.fakes import FakeExchanges, k_event, k_market, pm_event, pm_market, ranges, run


# -- Polymarket parsing --------------------------------------------------------


def test_old_markets_use_clob_token_ids_and_new_ones_position_ids():
    assert yes_token(pm_market("1", "Q?")) == "tok-1"
    assert yes_token(pm_market("2", "Q?", v2=True)) == "tok-2"
    both = pm_market("3", "Q?", v2=True, clobTokenIds='["old-yes", "old-no"]')
    assert yes_token(both) == "tok-3"
    assert yes_token(pm_market("4", "Q?", clobTokenIds='["only-one"]')) is None


@pytest.mark.parametrize("change", [{"closed": True}, {"acceptingOrders": False}, {"clobTokenIds": None}, {"outcomes": '["A"]'}])
def test_markets_that_cannot_be_bought_are_left_out(change):
    assert parse_market(pm_market("1", "Q?", **change)) is None


def test_a_market_keeps_its_prices_fee_and_one_sided_state():
    market = parse_market(pm_market("1", "Q?", 0.31, 0.33, fee=0.04, label="Ann"))
    assert (market.bid, market.ask, market.fee_rate, market.label) == (0.31, 0.33, 0.04, "Ann")
    assert market.two_sided
    one_sided = parse_market(pm_market("2", "Q?", 0, 0.33))
    assert one_sided.bid is None and not one_sided.two_sided


def test_a_fee_curve_the_code_does_not_know_drops_the_market():
    assert parse_market(pm_market("1", "Q?", fee=0.04, feeSchedule={"exponent": 2, "rate": 0.04})) is None


@pytest.mark.parametrize("label", ["Other", "Another candidate", "Person B", "Player AB"])
def test_other_and_unnamed_placeholders_are_marked(label):
    assert parse_market(pm_market("1", "Q?", label=label)).other


def test_a_named_outcome_is_not_other():
    assert not parse_market(pm_market("1", "Q?", label="Otherton")).other
    assert parse_market(pm_market("2", "Q?", label="Rest", negRiskOther=True)).other


def candidates(n=3, **changes):
    return [pm_market(str(i), f"Will {i} win?", label=f"N{i}", **changes) for i in range(1, n + 1)]


def test_a_neg_risk_event_with_every_outcome_on_sale_is_complete():
    event = parse_event(pm_event("9", "Race", candidates(), neg_risk=True))
    assert (event.at_most_one, event.exactly_one, event.frees_cash) == (True, True, True)


def test_a_plain_event_promises_nothing():
    event = parse_event(pm_event("9", "Race", candidates()))
    assert (event.at_most_one, event.exactly_one, event.frees_cash) == (False, False, False)


def test_an_augmented_set_is_never_complete():
    event = parse_event(pm_event("9", "Race", candidates(), neg_risk=True, negRiskAugmented=True))
    assert event.at_most_one and not event.exactly_one


def test_an_outcome_that_is_open_but_not_on_sale_makes_the_set_incomplete():
    markets = candidates()
    markets[2]["acceptingOrders"] = False
    event = parse_event(pm_event("9", "Race", markets, neg_risk=True))
    assert len(event.markets) == 2 and event.at_most_one and not event.exactly_one


def test_an_outcome_already_lost_does_not_count_and_one_already_won_ends_the_set():
    lost = candidates()
    lost[2].update(closed=True, outcomePrices='["0", "1"]')
    assert parse_event(pm_event("9", "Race", lost, neg_risk=True)).exactly_one
    won = candidates()
    won[2].update(closed=True, outcomePrices='["1", "0"]')
    event = parse_event(pm_event("9", "Race", won, neg_risk=True))
    assert not event.at_most_one and not event.exactly_one


def test_an_event_with_nothing_on_sale_is_skipped():
    assert parse_event(pm_event("9", "Race", candidates(acceptingOrders=False))) is None


# -- Kalshi parsing ------------------------------------------------------------


def test_only_active_binary_markets_are_read():
    assert parse_k_market(k_market("T", "x", status="closed"), 1.0) is None
    assert parse_k_market(k_market("T", "x", market_type="scalar"), 1.0) is None
    market = parse_k_market(k_market("T", "x", 0.31, 0.33), 0.5)
    assert (market.bid, market.ask, market.book) == (0.31, 0.33, "T")
    assert market.fee_rate == pytest.approx(0.035)


def test_other_on_kalshi():
    assert parse_k_market(k_market("T", "Someone else"), 1.0).other
    assert not parse_k_market(k_market("T", "Ann"), 1.0).other


def test_mutually_exclusive_means_at_most_one_not_exactly_one():
    raw = k_event("E", "KXS", "Who?", [k_market("E-A", "Ann"), k_market("E-B", "Bob")], exclusive=True)
    event = parse_kalshi(raw, {})
    assert event.at_most_one and not event.exactly_one
    raw["mutually_exclusive"] = False
    assert not parse_kalshi(raw, {}).at_most_one
    raw["mutually_exclusive"] = True
    raw["markets"][0]["result"] = "yes"
    assert not parse_kalshi(raw, {}).at_most_one


def numbers(*rows):
    """(kind, floor, cap) -> parsed markets."""
    return [parse_k_market(r, 1.0) for r in ranges("R", [(*row, 0.1, 0.12) for row in rows])]


@pytest.mark.parametrize(
    "rows",
    [
        [("less", None, 40), ("between", 40, 41), ("between", 42, 43), ("greater", 43, None)],
        [("less", None, 1.0), ("between", 1.0, 1.4), ("between", 1.5, 1.9), ("greater", 1.9, None)],
    ],
)
def test_ranges_without_a_hole_are_complete(rows):
    assert covers_everything(numbers(*rows))


@pytest.mark.parametrize(
    "rows",
    [
        [("less", None, 40), ("between", 40, 41), ("between", 44, 45), ("between", 46, 47), ("greater", 47, None)],  # hole
        [("between", 40, 41), ("between", 42, 43), ("greater", 43, None)],  # nothing below
        [("less", None, 40), ("between", 40, 41), ("between", 42, 43)],  # nothing above
        [("less", None, 38), ("between", 40, 41), ("between", 42, 43), ("greater", 43, None)],  # hole at the bottom
    ],
)
def test_ranges_with_a_hole_are_not_complete(rows):
    assert not covers_everything(numbers(*rows))


def test_equal_holes_as_wide_as_the_ranges_are_still_holes():
    # 20 to 30 is in no market, yet the step (10) is not more than the width (10).
    rows = [("less", None, 10), ("between", 10, 20), ("between", 30, 40), ("greater", 40, None)]
    assert not covers_everything(numbers(*rows))


def test_a_count_may_start_at_zero():
    rows = [("between", 0, 0), ("between", 1, 1), ("between", 2, 2), ("greater", 2, None)]
    assert covers_everything(numbers(*rows), counts=True)
    assert not covers_everything(numbers(*rows), counts=False)


def test_strike_bounds_must_meet_exactly():
    below_or = lambda kind_low, kind_high: [
        parse_k_market(k_market("A", "lo", strike=kind_low, cap=3), 1.0),
        parse_k_market(k_market("B", "hi", strike=kind_high, floor=3), 1.0),
    ]
    assert covers_everything(below_or("less", "greater_or_equal"))
    assert covers_everything(below_or("less_or_equal", "greater"))
    assert not covers_everything(below_or("less", "greater"))  # 3 itself is missing
    assert not covers_everything(below_or("less_or_equal", "greater_or_equal"))  # 3 pays twice


def whole_set():
    rows = [("less", None, 40, 0.1, 0.12), ("between", 40, 41, 0.1, 0.12), ("between", 42, 43, 0.1, 0.12), ("greater", 43, None, 0.1, 0.12)]
    return k_event("E", "KXT", "Temperature", ranges("E", rows), exclusive=True)


def test_a_covering_event_is_complete_unless_an_outcome_is_not_on_sale():
    assert parse_kalshi(whole_set(), {}).exactly_one
    for status in ("closed", "inactive", "initialized"):
        raw = whole_set()
        raw["markets"].append(k_market("E-9", "extra", status=status))
        assert not parse_kalshi(raw, {}).exactly_one, status


def test_multi_game_bundles_are_skipped():
    assert parse_kalshi(k_event("E", "KXMVE-X", "Bundle", [k_market("E-A", "a")]), {}) is None


# -- Order books ---------------------------------------------------------------


def test_kalshi_bids_for_no_become_asks_for_yes():
    world = FakeExchanges()
    # Served as yes bids 0.41, 0.43 and no bids 0.50, 0.55.
    world.set_kalshi_book("T", asks=[(0.50, 7), (0.45, 3)], bids=[(0.41, 5), (0.43, 2)])
    assert world.kalshi_books["T"][1] == [(0.5, 7), (0.55, 3)]
    _, kalshi = world.clients()
    book = run(kalshi.books(["T"]))["T"]
    assert book.asks == [(0.45, 3.0), (0.50, 7.0)]
    assert book.bids == [(0.43, 2.0), (0.41, 5.0)]
    assert book.offers("no") == [(0.57, 2.0), (0.59, 5.0)]


def test_polymarket_books_are_sorted_and_bad_levels_dropped():
    world = FakeExchanges()
    world.set_pm_book("t", asks=[(0.60, 1), (0.50, 2), (1.0, 9), (0.55, 0)], bids=[(0.30, 1), (0.40, 2), (0, 5)])
    polymarket, _ = world.clients()
    out = run(polymarket.books(["t", "t", "missing"]))
    assert list(out) == ["t"]
    assert out["t"].asks == [(0.50, 2.0), (0.60, 1.0)]
    assert out["t"].bids == [(0.40, 2.0), (0.30, 1.0)]


def test_books_are_asked_for_in_batches_of_500_and_100():
    world = FakeExchanges()  # the fake refuses bigger batches
    polymarket, kalshi = world.clients()
    run(polymarket.books([f"t{i}" for i in range(1001)]))
    run(kalshi.books([f"T{i}" for i in range(201)]))
    assert world.calls["pm.books"] == 3
    assert world.calls["k.books"] == 3


# -- Crawling ------------------------------------------------------------------


def test_crawls_follow_every_page():
    world = FakeExchanges(page_size=2)
    world.add_pm(*(pm_event(str(i), f"Event {i}", [pm_market(f"m{i}", "Q?")]) for i in range(5)))
    world.add_kalshi(*(k_event(f"E{i}", "KXS", f"Event {i}", [k_market(f"E{i}-A", "a")]) for i in range(5)))
    polymarket, kalshi = world.clients()
    assert sorted(e.id for e in run(polymarket.crawl())) == ["0", "1", "2", "3", "4"]
    assert sorted(e.id for e in run(kalshi.crawl())) == ["E0", "E1", "E2", "E3", "E4"]
    assert world.calls["k.events"] == 3


def test_kalshi_fee_list_keeps_only_quadratic_series_that_differ_from_one():
    world = FakeExchanges()
    world.series = [
        {"ticker": "HALF", "fee_type": "quadratic", "fee_multiplier": 0.5},
        {"ticker": "FREE", "fee_type": "quadratic_with_maker_fees", "fee_multiplier": 0},
        {"ticker": "PLAIN", "fee_type": "quadratic", "fee_multiplier": 1},
        {"ticker": "FLAT", "fee_type": "flat", "fee_multiplier": 3},
    ]
    world.add_kalshi(k_event("E", "HALF", "x", [k_market("E-A", "a")]))
    _, kalshi = world.clients()
    assert run(kalshi.load_fees()) == {"HALF": 0.5, "FREE": 0.0}
    assert run(kalshi.crawl())[0].markets[0].fee_rate == pytest.approx(0.035)


def test_large_trades_drop_the_small_ones():
    world = FakeExchanges()
    base = {"side": "BUY", "timestamp": 1, "title": "Q", "event_slug": "e", "proxy_wallet": "0x1234567890abcdef", "token_id": "t", "transaction_hash": "h"}
    world.trades = [{**base, "size": 10000, "price": 0.6}, {**base, "size": 100, "price": 0.5, "side": "SELL"}]
    polymarket, _ = world.clients()
    trades = run(polymarket.large_trades(5000, 10))
    assert [(t["dollars"], t["side"], t["trader"]) for t in trades] == [(6000.0, "buy", "0x1234…cdef")]


# -- Retrying ------------------------------------------------------------------


def test_one_failed_batch_does_not_cost_the_books_of_the_others():
    world = FakeExchanges()
    for i in range(201):
        world.set_kalshi_book(f"T{i}", asks=[(0.5, 10)])
    _, kalshi = world.clients()
    world.fail("k.books", 403)  # the first of three batches
    with pytest.raises(SomeMissing) as failed:
        run(kalshi.books([f"T{i}" for i in range(201)]))
    assert len(failed.value.found) in (101, 200) and failed.value.status == 403


@pytest.mark.parametrize("kind", [429, 500, 503, "timeout", "garbage"])
def test_a_passing_failure_is_retried(kind):
    world = FakeExchanges()
    world.fail("k.books", kind, times=2)
    _, kalshi = world.clients()
    run(kalshi.books(["T"]))
    assert world.calls["k.books"] == 3
    assert kalshi.api.stats["retries"] == 2


def test_after_four_attempts_it_gives_up():
    world = FakeExchanges()
    world.down("k")
    _, kalshi = world.clients()
    with pytest.raises(UpstreamError) as failed:
        run(kalshi.books(["T"]))
    assert failed.value.status == 500 and world.calls["k.books"] == 4


def test_a_refusal_is_not_retried():
    world = FakeExchanges()
    world.fail("k.books", 403, times=9)
    _, kalshi = world.clients()
    with pytest.raises(UpstreamError):
        run(kalshi.books(["T"]))
    assert world.calls["k.books"] == 1


class Clock:
    def __init__(self):
        self.now, self.slept = 0.0, []

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def test_the_pacer_allows_a_burst_then_the_rate():
    clock = Clock()
    pacer = Pacer(rate=2, burst=2, clock=clock, sleep=clock.sleep)

    async def three():
        for _ in range(3):
            await pacer.wait()

    run(three())
    assert clock.slept == [0.5]


def test_a_429_holds_every_caller_back_for_as_long_as_the_exchange_says(monkeypatch):
    clock = Clock()
    world = FakeExchanges()
    world.fail("k.books", 429, headers={"retry-after": "7"})
    upstream = Upstream("kalshi", "https://api.elections.kalshi.com/trade-api/v2", rate=100, burst=100, transport=world.transport, backoff=0)
    upstream.pacer = Pacer(100, 100, clock=clock, sleep=clock.sleep)
    waits = []

    async def note(seconds):  # the retry's own wait; the clock does not move
        waits.append(seconds)

    monkeypatch.setattr(http_module.asyncio, "sleep", note)
    run(upstream.get("/markets/orderbooks", [("tickers", "T")]))
    assert waits == [7.0]
    assert clock.slept == [7.0]  # the pacer then held the next call for the same time


def test_one_exchange_answer_that_is_not_json_counts_as_a_failure():
    world = FakeExchanges()
    world.down("pm.market", "garbage")
    polymarket, _ = world.clients()
    with pytest.raises(UpstreamError):
        run(polymarket.market("1"))
    assert polymarket.gamma.stats["bad_json"] == 4
