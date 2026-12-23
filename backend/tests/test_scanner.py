"""Continuous mode: what goes into the history and what is sent as an alert."""
import time

import pytest

from app.config import Settings
from app.core.live import Reading
from app.core.record import Recorder
from app.core.store import Store
from app.core.sweep import run as sweep_run
from app.services.notifications import ConsoleNotifier, TelegramNotifier, describe, notifiers
from app.services.scanner import Scanner

from tests.fakes import planted_world, run
from tests.helpers_quotes import quote


class Outbox:
    def __init__(self):
        self.sent = []

    async def send(self, text):
        self.sent.append(text)
        return True


def scanner(tmp_path, world=None, **settings):
    clients = (world or planted_world()).clients()
    store = Store(folder=tmp_path / "data", seed=tmp_path / "seed")
    out = Scanner(Settings(scanner_mode="continuous", **settings), *clients, store=store)
    out.recorder = Recorder()
    outbox = Outbox()
    out.notifiers = [outbox]
    return out, outbox


def record(s, quotes, now, swept=1.0):
    run(s._record(Reading(quotes, {}), {"at": swept}, now))


def test_alerts_are_only_for_gaps_that_begin_later_and_are_big_enough(tmp_path):
    s, outbox = scanner(tmp_path, alert_min_profit=5.0)
    now = time.time()
    old = quote("old", profit=8, cost=192)
    record(s, [old], now)
    assert outbox.sent == []
    big, small = quote("big", profit=6, cost=94), quote("small", profit=4, cost=96)
    record(s, [old, big, small], now + 20)
    assert outbox.sent == [describe(big, now + 20)]
    record(s, [old, big, small], now + 40)
    assert len(outbox.sent) == 1


def test_the_history_is_saved_and_pulses_follow_sweeps(tmp_path):
    s, _ = scanner(tmp_path)
    now = time.time()
    record(s, [quote()], now, swept=1.0)
    record(s, [quote()], now + 20, swept=1.0)
    record(s, [quote()], now + 40, swept=2.0)
    history = run(s.store.load("history"))
    assert len(history["pulses"]) == 2 and history["episodes"][0]["seen"] == 3


def test_the_first_gap_after_a_quiet_first_reading_is_alerted(tmp_path):
    s, outbox = scanner(tmp_path, alert_min_profit=5.0)
    now = time.time()
    record(s, [quote(profit=-1)], now)  # the first reading: nothing open
    record(s, [quote(profit=8, cost=192)], now + 20)
    assert len(outbox.sent) == 1


def with_board(tmp_path, world):
    s, outbox = scanner(tmp_path, world)

    async def sweep():
        polymarket, kalshi = world.clients()
        return await sweep_run(polymarket, kalshi)

    s.store.save("board", run(sweep()).board)
    return s


def test_a_reading_of_the_board_records_the_gaps(tmp_path):
    s = with_board(tmp_path, planted_world())
    board = run(s._read_board())
    assert len(board["gaps"]) == 4 and len(board["held"]) == 1
    assert len(s.recorder.episodes) == 4
    assert s.health()["readings"] == 1


def test_a_request_before_the_first_sweep_is_not_a_reading_of_anything(tmp_path):
    s, _ = scanner(tmp_path, planted_world())
    assert run(s._read_board())["gaps"] == []
    # or everything the first sweep finds would be news, and set off an alert each
    assert s.recorder.since is None and not s._watching


def test_a_gap_across_exchanges_does_not_end_while_one_is_down(tmp_path):
    world = planted_world()
    s = with_board(tmp_path, world)
    run(s._read_board())
    [pair] = [e for e in s.recorder.episodes if e["kind"] == "pair"]
    world.down("k")
    s.pricer._last = {}  # as after more than 45 seconds without Kalshi
    run(s._read_board())
    assert pair["ended"] is None


def test_a_gap_missing_from_a_new_full_sweep_has_ended(tmp_path):
    s, _ = scanner(tmp_path)
    now = time.time()
    gone, stays = quote("gone"), quote("stays")
    reading = {"counts": {}, "errors": {}, "cut": 0, "baskets": [{"id": "stays"}]}
    run(s._record(Reading([gone, stays], {}), {"at": 1.0, "baskets": [{"id": "gone"}, {"id": "stays"}]}, now))
    run(s._record(Reading([stays], {}), {"at": 1.0, **reading}, now + 20))
    assert s.recorder.open_ids() == {"gone", "stays"}  # the same sweep says nothing new
    run(s._record(Reading([stays], {}), {"at": 2.0, **reading, "errors": {"kalshi": "down"}}, now + 40))
    assert s.recorder.open_ids() == {"gone", "stays"}
    run(s._record(Reading([stays], {}), {"at": 3.0, **reading}, now + 60))
    assert s.recorder.open_ids() == {"stays"}


def test_the_alert_text_says_what_to_buy_where_and_for_what():
    q = quote(profit=10, cost=90, venues=("polymarket", "kalshi"), ends=1000.0 + 3 * 86400, note="Rules differ.")
    assert describe(q, 1000.0).splitlines() == [
        "Title x",
        "Pay $90.00, get $100.00 back: $10.00 more, in 3 days",
        '- Polymarket: 100 x Yes on "Leg 0" up to 45.3c  https://example.test/0',
        '- Kalshi: 100 x No on "Leg 1" up to 45.3c  https://example.test/1',
        "The catch: Rules differ.",
    ]


def test_the_alert_text_for_money_back_at_once_and_many_legs():
    text = describe(quote(frees=True, fills=14), 1000.0)
    assert "$10.00 more, at once" in text and text.splitlines()[-1] == "- and 2 more"
    assert describe(quote(), 1000.0).splitlines()[1].endswith("$10.00 more")  # no known end


def test_telegram_is_used_only_with_both_settings():
    assert [type(n) for n in notifiers(Settings())] == [ConsoleNotifier]
    assert [type(n) for n in notifiers(Settings(telegram_bot_token="test-token"))] == [ConsoleNotifier]
    both = notifiers(Settings(telegram_bot_token="test-token", telegram_chat_id="1"))
    assert [type(n) for n in both] == [ConsoleNotifier, TelegramNotifier]
