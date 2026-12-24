import random

import pytest
from test_live import control, gap, place, row, started, state
from test_simulator import Fake, at, lap, T0

from lapcompare.faults import LEVELS, Faulty
from lapcompare.intake import Intake
from lapcompare.live import RaceState
from lapcompare.simulator import Message, Simulator


def busy_race():
    """Two cars, ten laps, with places, control messages and a position reading every second."""
    laps = [lap(n, i + 1, 200 + 90 * i + (n == 3)) for i in range(10) for n in (1, 3)]
    seconds = range(140, 1100)
    return Fake(laps=laps,
                stints=[{"driver_number": n, "stint_number": k + 1, "lap_start": 1 + 5 * k, "lap_end": 5 + 5 * k, "compound": c, "tyre_age_at_start": 0} for n in (1, 3) for k, c in enumerate(("SOFT", "HARD"))],
                position=[{"date": at(150 + 100 * i + n / 10), "driver_number": n, "position": 1 + (i + (n == 3)) % 2} for i in range(9) for n in (1, 3)],
                race_control=[{"date": at(s), "category": "SafetyCar", "flag": None, "scope": None, "message": m} for s, m in ((400, "SAFETY CAR DEPLOYED"), (500, "SAFETY CAR IN THIS LAP"))]
                + [{"date": at(199), "category": "SessionStatus", "flag": None, "scope": None, "message": "SESSION STARTED"}, {"date": at(600), "category": "Flag", "flag": "CLEAR", "scope": "Track", "message": "TRACK CLEAR"}],
                location=[{"date": at(s), "driver_number": n, "x": s, "y": 5, "z": 0} for s in seconds for n in (1, 3)])


def key(m):
    return m.topic, m.data["_id"]


def test_a_perfect_signal_changes_nothing():
    sim = Simulator(busy_race(), 1)
    assert list(Faulty(sim, "perfect").messages(sim.start)) == list(sim.messages(sim.start))


def test_a_bad_signal_repeats_delays_and_loses_messages_the_same_way_each_time():
    sim = Simulator(busy_race(), 1)
    clean = list(sim.messages(sim.start))
    first, again = (list(Faulty(sim, "bad", seed=4).messages(sim.start)) for _ in range(2))
    assert first == again
    keys = [key(m) for m in first]
    assert len(set(keys)) < len(keys)                                        # repeated
    assert len({key(m) for m in clean} - set(keys)) > 20                     # lost
    assert keys != sorted(keys, key=lambda k: k[1])                          # out of order
    assert [m.due for m in first] == sorted(m.due for m in first)            # but it arrives as time passes
    assert all(0 <= m.due - m.at <= LEVELS["bad"]["late_s"] for m in first)
    quiet = max(b.due - a.due for a, b in zip(first, first[1:]))
    assert quiet > 9                                                         # the line went dead for a while


def test_what_happened_before_the_start_arrives_whole():
    sim = Simulator(busy_race(), 1)
    begin = sim.lap_time(6)
    before = [key(m)[0] for m in Faulty(sim, "bad").messages(begin) if m.at <= begin]
    assert before == [m.topic for m in sim.messages(begin) if m.at <= begin]


def test_unknown_levels_are_refused():
    with pytest.raises(ValueError):
        Faulty(Simulator(busy_race(), 1), "awful")


def test_the_record_only_holds_what_was_known_by_then():
    sim = Simulator(busy_race(), 1)
    base = T0.timestamp()
    rows = sim.record(base + 200, base + 300)
    laps = {(m.data["driver_number"], m.data["lap_number"]): m.data for m in rows if m.topic == "v1/laps"}
    assert laps[1, 1]["lap_duration"] == 90 and laps[1, 2]["duration_sector_1"] is None       # one row a lap: the newest version
    assert "v1/location" not in {m.topic for m in rows}
    assert all("_id" not in m.data for m in rows)


def take(messages, record=lambda a, b: []):
    s = RaceState()
    intake = Intake(s, record)
    for m in messages:
        intake.receive(m)
    return s, intake


def msg(sent, topic, data, arrives=None, id=None):
    return Message(sent, "v1/" + topic, data | {"_id": id or int(sent * 1000), "_key": "k"}, arrives)


def test_a_repeated_message_counts_once():
    m = msg(5, "pit", {"driver_number": 1, "lap_number": 3, "date": "x", "lane_duration": 20.0})
    s, intake = take([m, m, msg(6, "pit", m.data | {"date": "y"})])
    assert len(s.news) == 2 and intake.counts["repeated"] == 1


def test_an_old_place_does_not_undo_a_newer_one():
    p = lambda sent, place, arrives=None: msg(sent, "position", {"driver_number": 1, "position": place, "date": str(sent)}, arrives)
    g = lambda sent, gap, arrives=None: msg(sent, "intervals", {"driver_number": 1, "gap_to_leader": gap, "interval": gap, "date": str(sent)}, arrives)
    s, intake = take([p(10, 2), g(11, 3.0), p(5, 7, 12), g(4, 9.0, 13)])
    assert (s.cars[1]["position"], s.cars[1]["gap"]) == (2, 3.0) and intake.counts["late"] == 2


def test_an_old_lap_or_tyre_update_does_not_undo_a_newer_one():
    l = lambda sent, n, time, arrives=None: msg(sent, "laps", {"driver_number": 1, "lap_number": n, "lap_duration": time}, arrives)
    t = lambda sent, stint, end, tyre, arrives=None: msg(sent, "stints", {"driver_number": 1, "stint_number": stint, "lap_start": 1 if stint == 1 else 6, "lap_end": end, "compound": tyre, "tyre_age_at_start": 0}, arrives)
    s, _ = take([l(10, 5, 90.0), l(20, 6, 91.0), l(5, 4, 95.0, 21), t(10, 1, 5, "SOFT"), t(30, 2, 7, "HARD"), t(25, 2, 6, "HARD", 31), t(9, 1, 4, "SOFT", 32)])
    car = s.cars[1]
    assert (car["lap"], car["last"], car["best"]) == (6, 91.0, 90.0)
    assert (car["tyre"], car["age"], car["stops"]) == ("hard", 1, 1)


def test_a_late_flag_does_not_bring_back_the_safety_car():
    s = state(control(10, "SAFETY CAR IN THIS LAP", "SafetyCar"), control(20, "TRACK CLEAR", flag="CLEAR"), control(5, "SAFETY CAR DEPLOYED", "SafetyCar"))
    assert s.snapshot()["status"] == "Racing"
    assert [n["text"] for n in s.snapshot()["news"]] == ["TRACK CLEAR", "SAFETY CAR IN THIS LAP", "SAFETY CAR DEPLOYED", "SESSION STARTED"]
    s = state(control(20, "RED FLAG", flag="RED"), control(5, "TRACK CLEAR", flag="CLEAR"))
    assert s.snapshot()["status"] == "Red flag"


def test_after_a_dead_line_the_missed_part_is_fetched_from_the_record():
    asked = []
    def record(since, until):
        asked.append((since, until))
        return [Message(20, "v1/position", {"driver_number": 1, "position": 4, "date": "20"})]
    ticks = [msg(t, "location", {"driver_number": 1, "date": str(t), "x": 1, "y": 1}) for t in (1, 2, 3, 40, 41)]
    s, intake = take([msg(1, "position", {"driver_number": 1, "position": 2, "date": "1"}, id=1), *ticks], record)
    assert s.cars[1]["position"] == 4
    assert asked[0][0] <= 3 and asked[0][1] == 40
    assert (intake.counts["outages"], intake.counts["recovered"]) == (1, 1)


def test_the_line_is_reported_dead_only_when_it_should_be():
    _, intake = take([msg(t, "location", {"driver_number": 1, "date": str(t), "x": 1, "y": 1}) for t in (1, 2, 3)])
    assert not intake.lost(6) and intake.lost(30)
    _, intake = take([msg(t, "position", {"driver_number": 1, "position": t, "date": str(t)}) for t in (1, 2, 3)])
    assert not intake.lost(30)                       # without car positions, quiet moments are normal


def test_a_race_over_a_bad_line_ends_up_the_same_as_a_clean_one():
    sim = Simulator(busy_race(), 1)
    clean, _ = take(sim.messages(sim.start), sim.record)
    for seed in range(8):
        bad, intake = take(Faulty(sim, "bad", seed=seed).messages(sim.start), sim.record)
        intake.check(sim.end + 30)
        a, b = clean.snapshot(), bad.snapshot()
        assert (a["order"], a["status"], a["fastest"], a["news"]) == (b["order"], b["status"], b["fastest"], b["news"]), seed
        assert intake.counts["recovered"] and intake.counts["repeated"] and intake.counts["late"] and intake.counts["outages"]


def test_the_last_gap_is_recovered_too():
    f = busy_race()
    f.tables["intervals"] = [{"date": at(400 + 150 * i), "driver_number": 3, "gap_to_leader": 1.0 + i, "interval": 1.0 + i} for i in range(5)]
    sim = Simulator(f, 1)
    base = T0.timestamp()
    assert [m.data["gap_to_leader"] for m in sim.record(base + 250, base + 650) if m.topic == "v1/intervals"] == [2.0]
    s, intake = take([m for m in sim.messages(sim.start) if not (m.topic == "v1/intervals" and m.at > base + 650)], sim.record)
    before = intake.counts["recovered"]
    intake.check(sim.end + 60)
    assert s.cars[3]["gap"] == 5.0 and intake.counts["recovered"] == before      # not counted: they refresh by themselves


def test_gaps_end_up_the_same_whatever_order_messages_arrive_in():
    from itertools import permutations
    p = lambda sent, place: msg(sent, "position", {"driver_number": 1, "position": place, "date": str(sent)})
    g = lambda sent, gap: msg(sent, "intervals", {"driver_number": 1, "gap_to_leader": gap, "interval": gap, "date": str(sent)})
    for messages, gap in (([p(1, 5), p(10, 4), g(20, 3.0), p(30, 4)], 3.0),        # 30 repeats the place: nothing changed
                          ([p(1, 5), g(20, 3.0), p(30, 4)], None),
                          ([p(1, 5), p(10, 4), g(20, 3.0), p(25, 5), g(30, 2.0)], 2.0)):
        for order in permutations(messages):
            assert take(order)[0].cars[1]["gap"] == gap, [m.at for m in order]


def with_track():
    race = busy_race()
    race.circuit = lambda url: None
    return race


class SlowSignal:
    """Plays two seconds of a race, then the next part takes half a second to load."""

    def __init__(self, sim, gap):
        self.sim, self.start, self.gap, self.level = sim, sim.start, gap, "perfect"

    def messages(self, start):
        import time
        for i in range(8):
            yield msg(start + 1 + i / 4, "location", {"driver_number": 1, "date": str(i), "x": 1, "y": 1})
        if not self.gap:
            time.sleep(.5)
        yield msg(start + 4 + self.gap, "location", {"driver_number": 1, "date": "z", "x": 1, "y": 1})


@pytest.mark.parametrize("gap, lost, loading", [(0, False, True), (60, True, False)])
def test_slow_loading_is_not_mistaken_for_a_lost_signal(gap, lost, loading):
    from lapcompare.live import Broadcast
    b = Broadcast(with_track(), 1, speed=40)
    b.signal = b.player.simulator = SlowSignal(b.simulator, gap)
    signals = [f["signal"] for f in b.frames(every=.05)]
    assert any(s["lost"] for s in signals) == lost
    assert any(s["loading"] for s in signals) == loading


def test_the_clock_never_goes_back_for_a_page_that_returns():
    from lapcompare.live import Broadcast
    b = Broadcast(with_track(), 1, speed=20)
    first = b.frames(every=.02)
    seen = [next(first)["t"] for _ in range(10)]
    b.shown = seen[-1] + 5              # it had been ahead of the data
    assert next(b.frames())["t"] >= seen[-1] + 5
    b.stop()
