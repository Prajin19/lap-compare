from datetime import datetime, timedelta
import pytest
from lapcompare.race import caution, race
from lapcompare.source import DataError

T0 = datetime(2026, 12, 6, 13)
CODES = {1: "AAA", 2: "BBB", 3: "CCC"}


class Fake:
    """Each driver is a list of lap times. The feed's first lap reads 0.4 s long."""
    def __init__(self, times, stops=(), penalty=None, out=(), overtakes=(), control=(), name="Race"):
        self.times, self.stops, self.penalty = times, stops, penalty or {}
        self.out, self.overtakes, self.control, self.name = out, overtakes, control, name

    def when(self, driver, lap, into=0):
        return (T0 + timedelta(seconds=sum(self.times[driver][:lap - 1]) + into)).isoformat() + "+00:00"

    def get(self, path, *_, **q):
        if path == "sessions":
            return [{"session_key": 1, "meeting_key": 2, "session_name": self.name, "year": 2026}]
        if path == "meetings":
            return [{"meeting_name": "Test Grand Prix"}]
        if path == "drivers":
            return [{"driver_number": n, "name_acronym": CODES[n]} for n in self.times]
        if path == "laps":
            return [{"driver_number": d, "lap_number": i + 1, "lap_duration": t + (0.4 if i == 0 else 0), "date_start": self.when(d, i + 1)}
                    for d, ts in self.times.items() for i, t in enumerate(ts)]
        if path == "session_result":
            total = {d: sum(ts) + self.penalty.get(d, 0) for d, ts in self.times.items() if d not in self.out}
            order = sorted(total, key=lambda d: (-len(self.times[d]), total[d]))
            most = len(self.times[order[0]])
            rows = []
            for i, d in enumerate(order):
                lead = len(self.times[d]) == most
                rows.append({"driver_number": d, "position": i + 1, "number_of_laps": len(self.times[d]), "dnf": False,
                             "duration": total[d] if lead else None,
                             "gap_to_leader": total[d] - total[order[0]] if lead else "+1 LAP"})
            return rows + [{"driver_number": d, "position": None, "number_of_laps": len(self.times[d]), "dnf": True, "duration": None, "gap_to_leader": None} for d in self.out]
        if path == "pit":
            return [{"driver_number": d, "lap_number": n, "lane_duration": 22.0} for d, n in self.stops]
        if path == "position":
            return [{"driver_number": d, "position": i + 1, "date": T0.isoformat() + "+00:00"} for i, d in enumerate(self.times)]
        return {"overtakes": list(self.overtakes), "race_control": list(self.control)}.get(path, [])


def driver(r, n):
    return next(d for d in r["drivers"] if d["number"] == n)


def test_gaps_match_the_official_result():
    r = race(Fake({1: [90, 80, 80], 2: [91, 80, 80.5]}), 1)
    assert driver(r, 1)["gap"] == [0, 0, 0]
    assert driver(r, 2)["gap"] == pytest.approx([1, 1, 1.5])
    assert (r["a"], r["b"]) == (1, 2)
    assert r["headline"] == "AAA beat BBB by 1.500 s"


def test_positions_follow_the_order_over_the_line_and_start_from_the_grid():
    r = race(Fake({1: [92, 80, 78], 2: [91, 80, 81]}), 1)
    assert driver(r, 1)["positions"] == [2, 2, 1]
    assert (driver(r, 1)["grid"], driver(r, 2)["grid"]) == (1, 2)


def test_a_time_penalty_changes_the_result_but_not_the_gaps_on_track():
    r = race(Fake({1: [90, 80, 80], 2: [92, 80, 80], 3: [93, 80, 80]}, penalty={1: 5}), 1)
    assert driver(r, 1)["penalty"] == 5
    assert driver(r, 1)["gap"] == pytest.approx([-2, -2, -2])
    r = race(Fake({1: [90, 80, 80], 2: [92, 80, 80], 3: [93, 80, 80]}, penalty={1: 5}), 1, 2, 1)
    assert any("AAA crossed the line first" in s and "5 s penalty" in s for s in r["story"])


def test_lapped_and_retired_cars():
    r = race(Fake({1: [90, 80, 80], 2: [120, 110], 3: [91]}, out=[3]), 1, 1, 2)
    assert r["headline"] == "AAA beat BBB by 1 lap"
    assert driver(r, 2)["gap"] == pytest.approx([30, 60], abs=0.5)
    assert race(Fake({1: [90, 80, 80], 2: [120, 110], 3: [91]}, out=[3]), 1, 1, 3)["headline"] == "AAA finished; CCC retired after 1 lap"


def test_credits_an_earlier_stop():
    early = [90] + [80] * 4 + [100, 78, 78, 78, 80, 80, 80]       # stops on lap 6
    late = [89] + [80] * 4 + [80, 81, 81, 101, 79.5, 80, 80]      # stops on lap 9
    r = race(Fake({1: early, 2: late}, stops=[(1, 6), (2, 9)]), 1)
    assert "AAA got ahead for good on lap 9, having stopped 3 laps earlier." in r["story"]


def test_credits_a_pass_on_track_only_when_the_feed_has_one():
    times = {1: [91, 80, 80, 78, 80], 2: [90, 80, 80, 80, 80]}
    f = Fake(times)
    f.overtakes = [{"overtaking_driver_number": 1, "overtaken_driver_number": 2, "date": f.when(1, 4, 30), "position": 1}]
    r = race(f, 1)
    assert "AAA got ahead for good on lap 4, with a pass on track." in r["story"]
    assert r["passes"] == [{"lap": 4, "by": 1, "on": 2}]
    assert "AAA got ahead for good on lap 4." in race(Fake(times), 1)["story"]


def test_a_place_gained_while_the_other_car_stops_is_not_a_pass():
    f = Fake({1: [91, 80, 80, 80], 2: [90, 80, 100, 80]}, stops=[(2, 3)])
    f.overtakes = [{"overtaking_driver_number": 1, "overtaken_driver_number": 2, "date": f.when(1, 3, 75), "position": 1}]
    r = race(f, 1)
    assert r["passes"] == []
    assert "AAA got ahead for good on lap 3, when BBB stopped." in r["story"]


def test_ahead_throughout():
    assert "AAA was ahead of BBB at the end of every lap." in race(Fake({1: [90, 80, 80], 2: [91, 80, 80]}), 1)["story"]


def test_typical_pace_ignores_stops_and_cautions():
    control = [{"category": "SafetyCar", "message": "SAFETY CAR DEPLOYED", "lap_number": 10, "flag": None},
               {"category": "SafetyCar", "message": "SAFETY CAR IN THIS LAP", "lap_number": 11, "flag": None}]
    a = [90] + [80.0] * 14; b = [91] + [80.5] * 14
    b[9] = b[10] = a[9] = a[10] = 120; b[4] = 100
    r = race(Fake({1: a, 2: b}, stops=[(2, 5)], control=control), 1)
    assert "On clear laps AAA was typically 0.50 s a lap faster." in r["story"]


def test_caution_periods():
    m = lambda text, lap, cat="SafetyCar", flag=None: {"message": text, "lap_number": lap, "category": cat, "flag": flag}
    rows = [m("VSC DEPLOYED", 2), m("VSC ENDING", 2), m("SAFETY CAR DEPLOYED", 20), m("SAFETY CAR IN THIS LAP", 24), m("RED FLAG", 30, "Flag", "RED")]
    assert caution(rows, 50) == [{"kind": "Virtual safety car", "start": 2, "end": 2}, {"kind": "Safety car", "start": 20, "end": 24}, {"kind": "Red flag", "start": 30, "end": 30}]
    assert caution([m("SAFETY CAR DEPLOYED", 48)], 50)[0]["end"] == 50


def test_a_missing_lap_time_is_filled_from_the_start_times():
    f = Fake({1: [90, 80, 80, 80], 2: [91, 80, 80, 80]})
    real = f.get
    def get(path, *a, **q):
        rows = real(path, *a, **q)
        if path == "laps":
            rows[1] = rows[1] | {"lap_duration": None}
        return rows
    f.get = get
    assert driver(race(f, 1), 2)["gap"] == pytest.approx([1, 1, 1, 1], abs=0.01)


def test_plain_messages():
    with pytest.raises(DataError, match="race or sprint"):
        race(Fake({1: [90], 2: [91]}, name="Qualifying"), 1)
    with pytest.raises(DataError, match="two different"):
        race(Fake({1: [90], 2: [91]}), 1, 1, 1)
    f = Fake({1: [90], 2: [91]}); real = f.get
    f.get = lambda p, *a, **q: [] if p == "session_result" else real(p, *a, **q)
    with pytest.raises(DataError, match="result"):
        race(f, 1)


def test_a_virtual_safety_car_ends_when_the_real_one_comes_out():
    m = lambda text, lap: {"message": text, "lap_number": lap, "category": "SafetyCar", "flag": None}
    rows = [m("VSC DEPLOYED", 33), m("SAFETY CAR DEPLOYED", 33), m("SAFETY CAR IN THIS LAP", 38)]
    assert [(c["kind"], c["start"], c["end"]) for c in caution(rows, 52)] == [("Virtual safety car", 33, 33), ("Safety car", 33, 38)]


def test_the_race_includes_tyre_wear_or_says_why_not():
    r = race(Fake({1: [90, 80, 80], 2: [91, 80, 80]}), 1)
    assert r["wear"]["fuel"] is None and r["wear"]["reason"]
