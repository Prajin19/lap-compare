import threading
import time
from datetime import datetime, timedelta

import pytest

from lapcompare.simulator import Player, Simulator, describe, find_race
from lapcompare.source import DataError

T0 = datetime.fromisoformat("2026-12-06T13:00:00+00:00")


def at(s):
    return (T0 + timedelta(seconds=s)).isoformat()


def lap(driver, n, start, s1=30.0, s2=40.0, s3=20.0, total=90.0):
    return {"driver_number": driver, "lap_number": n, "date_start": at(start), "duration_sector_1": s1, "duration_sector_2": s2, "duration_sector_3": s3,
            "lap_duration": total, "i1_speed": 280, "i2_speed": 300, "st_speed": 320, "is_pit_out_lap": False,
            "segments_sector_1": [2049], "segments_sector_2": [2049], "segments_sector_3": [2051]}


class Fake:
    def __init__(self, failing=(), kind="Race", **tables):
        self.failing, self.asked = failing, []
        self.tables = {"sessions": [{"session_key": 1, "session_name": kind, "meeting_key": 5, "date_start": at(0), "date_end": at(7200)}],
                       "drivers": [{"driver_number": 1, "name_acronym": "NOR"}, {"driver_number": 3, "name_acronym": "VER"}],
                       "laps": [lap(1, 1, 200), lap(1, 2, 290), lap(3, 1, 200, total=91.0, s3=21.0)]} | tables

    def get(self, path, max_age=None, **q):
        self.asked.append((path, q))
        if path in self.failing:
            raise DataError("busy")
        rows = self.tables.get(path, [])
        if path == "location":
            low, high = (datetime.fromisoformat(q[k] + "+00:00") for k in ("date>", "date<"))
            rows = [r for r in rows if low <= datetime.fromisoformat(r["date"]) <= high]     # the service includes both ends
        return rows


def feed(topic=None, **k):
    return [m for m in Simulator(Fake(**k), 1).messages() if topic in (None, m.topic)]


def after(m):
    return round(m.at - T0.timestamp(), 3)


def test_a_lap_is_filled_in_as_it_is_driven():
    updates = [m for m in feed("v1/laps") if m.data["_key"] == "1_1"]
    shown = [(after(m), m.data["duration_sector_1"], m.data["duration_sector_2"], m.data["duration_sector_3"], m.data["lap_duration"]) for m in updates]
    assert shown == [(200, None, None, None, None), (230, 30, None, None, None), (270, 30, 40, None, None), (290, 30, 40, 20, 90)]
    assert [m.data["segments_sector_3"] for m in updates] == [None, None, None, [2051]]
    assert [m.data["i2_speed"] for m in updates] == [None, None, 300, 300]
    assert [m.data["st_speed"] for m in updates] == [None, None, None, 320]


def test_a_missing_sector_waits_for_the_end_of_the_lap():
    updates = feed("v1/laps", laps=[lap(1, 1, 200, s1=None)])
    assert [after(m) for m in updates] == [200, 290]
    assert updates[-1].data["duration_sector_2"] == 40


def test_a_lap_that_was_never_finished_stays_unfinished():
    updates = feed("v1/laps", laps=[lap(1, 1, 200, s2=None, s3=None, total=None)])
    assert [after(m) for m in updates] == [200, 230]
    assert updates[-1].data["lap_duration"] is None


def test_a_lap_without_a_time_ends_when_the_next_one_starts():
    updates = feed("v1/laps", laps=[lap(1, 1, 200, s1=None, total=None), lap(1, 2, 295)])
    assert [(after(m), m.data["duration_sector_2"]) for m in updates if m.data["lap_number"] == 1] == [(200, None), (295, 40)]


def test_messages_are_in_order_with_rising_ids():
    everything = feed(location=[{"date": at(s), "driver_number": 1, "x": s, "y": 0, "z": 0} for s in (150, 250, 440, 700)],
                      weather=[{"date": at(-50), "track_temperature": 30}, {"date": at(460), "track_temperature": 31}])
    assert [m.at for m in everything] == sorted(m.at for m in everything)
    ids = [m.data["_id"] for m in everything]
    assert all(b > a for a, b in zip(ids, ids[1:]))
    assert [m.topic for m in everything[:3]] == ["v1/sessions", "v1/drivers", "v1/drivers"]
    assert sum(m.topic == "v1/location" for m in everything) == 3      # 440 s is on the edge of two parts, and 700 s is after the race


def test_the_stored_rows_are_not_changed():
    f = Fake()
    list(Simulator(f, 1).messages())
    assert f.tables["laps"][0] == lap(1, 1, 200)


def test_a_stint_only_reveals_the_laps_so_far():
    stints = [{"driver_number": 1, "stint_number": 1, "lap_start": 1, "lap_end": 1, "compound": "SOFT"}, {"driver_number": 1, "stint_number": 2, "lap_start": 2, "lap_end": 3, "compound": "HARD"}]
    laps = [lap(1, 1, 200), lap(1, 2, 290), lap(1, 3, 380)]
    pit = [{"driver_number": 1, "lap_number": 1, "date": at(310), "lane_duration": 21}]
    seen = [(after(m), m.data["compound"], m.data["lap_end"]) for m in feed("v1/stints", stints=stints, laps=laps, pit=pit)]
    assert seen == [(200, "SOFT", 1), (310, "HARD", 2), (380, "HARD", 3)]      # new tyres are seen at the pit exit


def test_starting_later_in_the_race():
    f = Fake(location=[{"date": at(s), "driver_number": 1, "x": s, "y": 0, "z": 0} for s in (150, 250, 295)])
    s = Simulator(f, 1)
    assert s.start - T0.timestamp() == 140                         # a minute before the race starts
    assert s.lap_time(2) - T0.timestamp() == 290
    with pytest.raises(DataError, match="lap 9"):
        s.lap_time(9)
    got = list(s.messages(s.lap_time(2)))
    assert [m.data["x"] for m in got if m.topic == "v1/location"] == [295]     # old car positions are no use
    assert sum(m.topic == "v1/laps" and m.at < s.lap_time(2) for m in got) == 6   # but everything else is caught up


def test_positions_that_cannot_be_loaded_are_reported_and_the_rest_still_plays():
    s = Simulator(Fake(failing=("location", "weather")), 1)
    assert any(m.topic == "v1/laps" for m in s.messages())
    assert "weather" in s.missing and "car positions" in s.missing


def test_only_races_can_be_replayed():
    with pytest.raises(DataError, match="race or sprint"):
        Simulator(Fake(kind="Qualifying"), 1)
    with pytest.raises(DataError, match="no laps"):
        Simulator(Fake(laps=[]), 1)


class Clock:
    def __init__(self):
        self.now, self.on_wait = 0.0, None

    def wait(self, seconds):
        if self.on_wait:
            self.on_wait(seconds)
        if seconds is not None:
            self.now += seconds


def player(speed):
    clock, s = Clock(), Simulator(Fake(), 1)
    return clock, Player(s, start=s.start, speed=speed, clock=lambda: clock.now, wait=clock.wait), s


@pytest.mark.parametrize("speed", [1, 20])
def test_plays_at_the_chosen_speed(speed):
    clock, p, s = player(speed)
    for m in p.play():
        assert clock.now == pytest.approx(max(0, m.at - s.start) / speed, abs=1e-6)


def test_speed_can_change_and_pause_part_way():
    clock, p, s = player(1)
    heard = {}
    for m in p.play():
        heard[after(m)] = clock.now
        if after(m) == 200:
            p.speed = 10
    assert heard[200] == pytest.approx(60) and heard[230] == pytest.approx(63)

    clock, p, s = player(1)
    waits = []
    def on_wait(seconds):
        waits.append(seconds)
        if seconds is None:        # paused: someone presses play five seconds later
            clock.now += 5
            p.speed = 1
    clock.on_wait = on_wait
    for m in p.play():
        if after(m) == 200:
            p.speed = 0
        if after(m) == 230:
            assert clock.now == pytest.approx(60 + 5 + 30)
    assert waits.count(None) == 1


def test_stop_ends_the_replay():
    _, p, _ = player(1)
    n = 0
    for _ in p.play():
        n += 1
        if n == 4:
            p.stop()
    assert n == 4


def test_speed_must_make_sense():
    with pytest.raises(ValueError):
        player(-1)


def test_lines_a_person_can_read():
    names = {1: "NOR", 3: "VER"}
    said = lambda topic, **data: describe(f"v1/{topic}", data, names)
    assert said("laps", driver_number=1, lap_number=4, lap_duration=89.348) == "NOR finished lap 4 in 1:29.348"
    assert said("laps", driver_number=1, lap_number=4, lap_duration=None) is None
    assert said("pit", driver_number=3, lap_number=14, lane_duration=21.4, stop_duration=2.5) == "VER left the pits, 2.5 s stop"
    assert said("pit", driver_number=3, lap_number=14, lane_duration=21.4, stop_duration=None) == "VER left the pits, 21.4 s in the pit lane"
    assert said("race_control", message="GREEN FLAG") == "Race control: GREEN FLAG"
    assert said("overtakes", overtaking_driver_number=1, overtaken_driver_number=3, position=2) == "NOR passed VER for P2"
    assert said("location", driver_number=1) is None


def test_a_race_is_found_without_accents_or_capitals():
    events = [{"event": e, "session_name": k} for e in ("São Paulo Grand Prix", "Monaco Grand Prix") for k in ("Race", "Sprint")]
    assert find_race(events, "sao paulo", "Race") == events[0]
    assert find_race(events, "SÃO", "Sprint") == events[1]
    with pytest.raises(DataError, match="Several races match: São Paulo Grand Prix, Monaco Grand Prix"):
        find_race(events, "grand", "Race")
    with pytest.raises(DataError, match="No finished race matches"):
        find_race(events, "spa", "Race")


def test_leaving_early_does_not_wait_for_the_next_download():
    release, waiting = threading.Event(), threading.Event()
    class Slow(Fake):
        def get(self, path, *a, **q):
            if path == "location" and "13:07" in q["date>"]:
                waiting.set()
                release.wait(20)
            return super().get(path, *a, **q)
    messages = Simulator(Slow(weather=[{"date": at(900), "track_temperature": 30}]), 1).messages()
    next(messages)
    assert waiting.wait(5)
    began = time.monotonic()
    messages.close()
    assert time.monotonic() - began < 1
    assert not [t for t in threading.enumerate() if t is not threading.main_thread() and not t.daemon]   # would hold up closing the app
    release.set()
