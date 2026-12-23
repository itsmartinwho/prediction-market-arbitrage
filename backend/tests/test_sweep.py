"""A whole pass over the fake exchanges."""
import pytest

from app.core.record import is_gap
from app.core.store import Store
from app.core.sweep import run as sweep_run
from app.jobs import sweep as job

from tests.fakes import FakeExchanges, YEAR, planted_world, pm_event, pm_market, run


def sweep(world, previous=None):
    async def go():
        polymarket, kalshi = world.clients()
        return await sweep_run(polymarket, kalshi, previous)

    return run(go())


def legs_bought(quote):
    return sorted((f.leg.market.id, f.leg.side) for f in quote.fills)


# Profits for 100 contracts, worked out by hand. Kalshi's fee: 0.07 x 100 x p x (1-p).
EXPECTED = {
    # 40 + 55 + 1.7325
    "pair": ([("501", "yes"), ("KXNBAGAME-A-LAL", "yes")], 100 - 96.7325),
    # 92 + 1.12 + 1.3125 + 1.3125 + 1.2012
    "every": ([(f"KXTEMP-A-{i}", "yes") for i in range(4)], 100 - 96.9462),
    # NO at 0.55, 0.60, 0.75; two of the three always pay
    "against": ([("601", "no"), ("602", "no"), ("603", "no")], 200 - 190),
    # YES June 0.30, NO March 1 - 0.36
    "order": ([("701", "no"), ("702", "yes")], 100 - 94),
}


def test_it_finds_exactly_the_planted_gap_of_each_kind():
    result = sweep(planted_world())
    gaps = [q for q in result.reading.quotes if is_gap(q)]
    assert sorted(q.basket.kind for q in gaps) == ["against", "every", "order", "pair"]
    for quote in gaps:
        legs, profit = EXPECTED[quote.basket.kind]
        assert legs_bought(quote) == sorted(legs), quote.basket.kind
        assert quote.size == 100
        assert quote.profit == pytest.approx(profit, abs=1e-6), quote.basket.kind
    assert not result.board["errors"]


def test_the_too_good_gap_is_kept_apart_and_traps_are_not_gaps():
    result = sweep(planted_world())
    paying = [q for q in result.reading.quotes if q.profit > 0]
    [held] = [q for q in paying if not is_gap(q)]
    assert legs_bought(held) == [("801", "no"), ("802", "yes")]
    assert held.profit == pytest.approx(100 - 20 - 50)
    assert len(paying) == 5
    used = {leg["id"] for b in result.board["baskets"] for slot in b["slots"] for leg in slot["legs"]}
    assert not used & {"901", "902"}  # different rules: no ladder
    for basket in result.board["baskets"]:
        ids = {leg["id"] for slot in basket["slots"] for leg in slot["legs"]}
        if ids & {"KXNBAGAME-B-PHI", "KXNBAGAME-B-LAL"}:
            assert "501" not in ids  # the other date is another game
        if ids & {"KXTEMP-B-0", "601"}:
            assert basket["kind"] != "every"  # a hole, or a set that can grow


def test_the_files_it_writes():
    result = sweep(planted_world())
    counts = result.board["counts"]
    assert (counts["games"], counts["polymarket_events"], counts["kalshi_events"]) == (1, 5, 4)
    assert result.field["total"] == counts["priced"]
    assert sum(sum(v) for v in result.field["bins"].values()) + sum(result.field["beyond"].values()) == result.field["total"]
    assert len(result.search["events"]) == 9
    assert {r["venue"] for r in result.markets["hot"]} == {"polymarket", "kalshi"}


@pytest.mark.parametrize("down, alive", [("k", "polymarket"), ("pm", "kalshi")])
def test_one_exchange_down_still_gives_the_other(down, alive):
    world = planted_world()
    world.down(down)
    result = sweep(world)
    gone = {"k": "kalshi", "pm": "polymarket"}[down]
    assert list(result.board["errors"]) == [gone]
    kinds = sorted(q.basket.kind for q in result.reading.quotes if is_gap(q))
    assert kinds == (["against", "order"] if alive == "polymarket" else ["every"])


def test_one_exchange_down_keeps_what_was_known_about_it():
    world = planted_world()
    before = sweep(world).board
    world.down("k")
    after = sweep(world, before)
    ids = {b["id"] for b in after.board["baskets"]}
    assert {b["id"] for b in before["baskets"]} <= ids
    assert after.board["counts"]["kalshi_events"] == 4


@pytest.mark.parametrize("route", ["k.books", "k.events"])
def test_a_failure_during_the_sweep_does_not_drop_what_was_on_the_board(route):
    world = planted_world()
    before = sweep(world).board
    world.fail(route, 429, times=4)
    after = sweep(world, before)
    assert {b["id"] for b in before["baskets"]} <= {b["id"] for b in after.board["baskets"]}
    assert after.down == {"kalshi"} and list(after.board["errors"]) == ["kalshi"]


def test_no_order_books_at_all_publishes_nothing():
    world = planted_world()
    before = sweep(world).board
    world.down("k.books")
    world.down("pm.books")
    with pytest.raises(RuntimeError, match="No order books"):
        sweep(world, before)


def test_the_board_does_not_grow_while_an_exchange_stays_down():
    world = planted_world()
    board = sweep(world).board
    world.down("k.events")
    kept = {b["id"] for b in board["baskets"] if any(leg["venue"] == "kalshi" for s in b["slots"] for leg in s["legs"])}
    for i in range(3):
        rules = [f"Yes if it happens by {m} 28, {YEAR}." for m in ("March", "June")]
        asks = (0.52, 0.45)
        world.pm_events.clear()
        world.add_pm(pm_event(f"9{i}", "By ...?", [
            pm_market(f"9{i}{j}", f"Will it happen by {m} 28, {YEAR}?", ask - 0.02, ask, label=m, rules=rules[j])
            for j, (m, ask) in enumerate(zip(("March", "June"), asks))]))  # fmt: skip
        board = sweep(world, board).board
        assert len({b["id"] for b in board["baskets"]} - kept) == 1  # only this pass's own


def test_what_a_pass_can_say_about_open_gaps():
    world = planted_world()
    whole = sweep(world)
    known = {q.basket.id for q in whole.reading.quotes}
    assert whole.settled(known | {"closed since"}) == known | {"closed since"}
    whole._cut = {"did not fit on the board"}
    assert whole.settled({"did not fit on the board"}) == set()
    world.down("k")
    half = sweep(world, whole.board)
    ours = {b.basket.id for b in half.reading.sure}
    assert ours and half.settled(known | {"on the exchange that is down"}) == ours


def test_both_down_raises():
    world = planted_world()
    world.down("pm")
    world.down("k")
    with pytest.raises(RuntimeError, match="Neither exchange"):
        sweep(world)


def test_a_basket_that_breaks_even_at_the_crawl_prices_has_its_books_read():
    def rules(month):
        return f"Resolves Yes if it happens by {month} {YEAR}."

    world = FakeExchanges()
    march = pm_market("1", f"Will it happen by March 31, {YEAR}?", 0.50, 0.52, label="March", rules=rules("March 31,"))
    june = pm_market("2", f"Will it happen by June 30, {YEAR}?", 0.48, 0.50, label="June", rules=rules("June 30,"))
    world.add_pm(pm_event("1", "By ...?", [march, june]))
    world.set_pm_book("tok-2", asks=[(0.40, 100)])  # cheaper now than in the crawl
    assert [q.profit for q in sweep(world).reading.quotes] == [pytest.approx(100 - 40 - 50)]


def test_the_job_writes_every_file_and_records(monkeypatch, tmp_path):
    world = planted_world()
    world.series = [{"ticker": "KXNBAGAME", "fee_type": "quadratic", "fee_multiplier": 0.5}]
    polymarket, kalshi = world.clients()
    monkeypatch.setattr(job, "Polymarket", lambda: polymarket)
    monkeypatch.setattr(job, "Kalshi", lambda: kalshi)
    store = Store(folder=tmp_path / "out", seed=tmp_path / "seed")

    async def twice():
        await job.once(store, record=True)
        await job.once(store, record=False)
        return [await store.load(n, max_age=0) for n in ("fees", "board", "field", "markets", "search", "history")]

    fees, board, field, markets, search, history = run(twice())
    assert fees["kalshi"] == {"KXNBAGAME": 0.5}
    assert world.calls["k.series"] == 1  # once a day is enough
    assert board["baskets"] and board["calls"] and field["total"] and markets["hot"] and search["events"]
    assert len(history["episodes"]) == 4 and len(history["pulses"]) == 1


def test_half_a_pass_does_not_replace_the_lists_of_a_whole_one(monkeypatch, tmp_path):
    world = planted_world()
    clients = [world.clients() for _ in range(2)]
    monkeypatch.setattr(job, "Polymarket", lambda: clients[0][0])
    monkeypatch.setattr(job, "Kalshi", lambda: clients.pop(0)[1])
    store = Store(folder=tmp_path / "out", seed=tmp_path / "seed")

    async def twice():
        await job.once(store, record=True)
        whole = await store.load("search", max_age=0)
        world.down("k")
        await job.once(store, record=True)
        return whole, await store.load("search", max_age=0), await store.load("history", max_age=0)

    whole, after, history = run(twice())
    assert after["at"] == whole["at"] and len(after["events"]) == 9
    assert all(e["ended"] is None for e in history["episodes"]) and len(history["pulses"]) == 1
