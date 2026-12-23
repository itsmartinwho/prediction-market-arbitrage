"""The history of gaps."""
import pytest

from app.core.record import KEEP_DAYS, KEEP_EPISODES, Recorder, has_catch, is_gap

from tests.helpers_quotes import quote

T = 1_000_000.0


def note(recorder, quotes, at, read=None, pulse=False):
    return recorder.note(quotes, {q.basket.id for q in quotes} if read is None else read, at, pulse=pulse)


def test_a_gap_opens_grows_and_ends():
    recorder = Recorder()
    [opened] = note(recorder, [quote(profit=2, cost=98)], T)
    assert (opened["first"], opened["last"], opened["ended"], opened["seen"], opened["profit"]) == (T, T, None, 1, 2)
    assert note(recorder, [quote(profit=5, cost=195)], T + 20) == []
    assert note(recorder, [quote(profit=1, cost=49)], T + 40) == []
    [episode] = recorder.episodes
    # the biggest profit and its cost are kept, and the best edge (5 / 200)
    assert (episode["profit"], episode["cost"], episode["edge"], episode["seen"]) == (5, 195, 0.025, 3)
    note(recorder, [quote(profit=-1)], T + 60)
    assert episode["ended"] == T + 60 and episode["last"] == T + 40


def test_a_gap_that_closed_while_nobody_looked_ends_when_it_was_last_seen():
    recorder = Recorder()
    [opened] = note(recorder, [quote(profit=2, cost=98)], T)
    note(recorder, [quote(profit=2, cost=98)], T + 20)
    note(recorder, [quote(profit=-1)], T + 40 * 60)
    assert opened["ended"] == T + 20


def test_a_gap_grown_too_good_to_be_true_has_not_closed():
    recorder = Recorder()
    [opened] = note(recorder, [quote(profit=10, cost=90)], T)
    note(recorder, [quote(profit=30, cost=70)], T + 20)
    assert opened["ended"] is None and opened["last"] == T + 20
    assert (opened["profit"], opened["seen"]) == (10, 1)  # a likely misread adds nothing to its size
    note(recorder, [quote(profit=-1)], T + 40)
    assert opened["ended"] == T + 40


def test_a_gap_first_seen_too_good_to_be_true_is_not_written_down():
    recorder = Recorder()
    assert note(recorder, [quote(profit=30, cost=70)], T) == [] and recorder.episodes == []


@pytest.mark.parametrize("later, same", [(29 * 60, True), (31 * 60, False)])
def test_a_gap_back_within_thirty_minutes_is_the_same_gap(later, same):
    recorder = Recorder()
    note(recorder, [quote()], T)
    note(recorder, [quote(profit=-1)], T + 1)
    began = note(recorder, [quote()], T + later)
    assert (began == []) is same
    assert len(recorder.episodes) == (1 if same else 2)
    assert recorder.episodes[-1]["ended"] is None


def test_a_gap_that_could_not_be_read_neither_grows_nor_ends():
    recorder = Recorder()
    note(recorder, [quote()], T)
    note(recorder, [], T + 20, read=set())
    [episode] = recorder.episodes
    assert (episode["ended"], episode["last"], episode["seen"]) == (None, T, 1)


@pytest.mark.parametrize("kind, profit, gap", [
    ("pair", 12, True), ("pair", 13, False), ("order", 13, False),
    ("every", 8, True), ("every", 9, False), ("against", 9, False),
])  # fmt: skip
def test_a_gap_too_good_to_believe_is_not_recorded(kind, profit, gap):
    # back is 100, so the edge is profit / 100
    q = quote(profit=profit, cost=100 - profit, kind=kind)
    assert is_gap(q) is gap
    recorder = Recorder()
    note(recorder, [q], T)
    assert len(recorder.episodes) == int(gap)


def test_a_few_cents_of_rounding_is_not_a_gap():
    assert not is_gap(quote(profit=0.04))
    assert is_gap(quote(profit=0.06))


def test_pulses_count_the_gaps_of_a_reading():
    recorder = Recorder()
    both = quote("a", profit=2, cost=98, venues=("polymarket", "kalshi"), note="They count ties apart.")
    one = quote("b", profit=6, cost=94)
    note(recorder, [both, one, quote("c", profit=-1)], T, pulse=True)
    note(recorder, [both], T + 1)  # no pulse asked for
    assert recorder.pulses == [[round(T), 2, 1, 8.0, 0.06]]


def test_a_difference_between_rules_is_a_catch_only_when_both_exchanges_are_used():
    across, note = ("polymarket", "kalshi"), "They count ties apart."
    assert has_catch(quote(venues=across, note=note))
    assert not has_catch(quote(venues=across))
    assert not has_catch(quote(note=note))
    # a late result only hurts who bought YES on Polymarket (here the first leg)
    late, turned = quote(venues=across), quote(venues=("kalshi", "polymarket"))
    late.basket.late = turned.basket.late = "April 19, 2027"
    assert has_catch(late) and not has_catch(turned)
    [episode] = Recorder().note([quote(venues=across, note=note)], {"x"}, T)
    assert episode["catch"] is True


def old_episode(id, last, ended):
    return {"id": id, "first": last, "last": last, "ended": ended}


def test_old_gaps_and_pulses_are_trimmed_but_open_ones_stay():
    long_ago = T - (KEEP_DAYS + 1) * 86400
    saved = {"episodes": [old_episode("open", long_ago, None), old_episode("done", long_ago, long_ago)], "pulses": [[long_ago, 1, 0, 1, 0.1]]}
    recorder = Recorder(saved)
    note(recorder, [], T)
    assert [e["id"] for e in recorder.episodes] == ["open"] and recorder.pulses == []


def test_no_more_than_a_set_number_of_gaps_are_kept():
    count = int(KEEP_EPISODES * 1.2) + 1
    episodes = [old_episode(str(i), T - count + i, T) for i in range(count)]
    episodes[0]["ended"] = None  # the oldest, but still open
    recorder = Recorder({"episodes": episodes})
    note(recorder, [], T)
    assert len(recorder.episodes) == KEEP_EPISODES
    assert recorder.episodes[0]["id"] == "0" and recorder.episodes[-1]["id"] == str(count - 1)


def test_history_survives_saving_and_loading():
    recorder = Recorder()
    note(recorder, [quote()], T, pulse=True)
    again = Recorder(recorder.to_dict())
    assert again.to_dict() == recorder.to_dict()
    assert note(again, [quote()], T + 20) == []
