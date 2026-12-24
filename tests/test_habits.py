from datetime import datetime, timedelta

import numpy as np
import pytest

from lapcompare.explain import flat_out, split
from lapcompare.habits import find, habits, quick_laps
from lapcompare.many import together
from lapcompare.source import DataError

GRID = np.arange(0, 5001, 5.0)
CORNERS = [(1, 600), (2, 1600), (3, 2600), (4, 3600), (5, 4500)]
SLOWEST = [80, 90, 100, 230, 240]                  # three slow corners and two fast ones


def lap(rng, later=0.0, extra=0.0, fast_extra=0.0, sooner=0.0, noise=1.0, top=300):
    """Speed, throttle and brake for a lap with five corners, with random lap-to-lap changes."""
    speed, brake, throttle = np.full(len(GRID), float(top)), np.zeros(len(GRID)), np.full(len(GRID), 100.0)
    for (_, at), slow in zip(CORNERS, SLOWEST):
        b = at - 100 + later + rng.normal(0, 6 * noise)
        p = at + 80 - sooner + rng.normal(0, 6 * noise)
        low = slow + (fast_extra if slow > 200 else extra) + rng.normal(0, 1.5 * noise)
        near = (GRID >= b) & (GRID <= p + 200)
        speed[near] = np.interp(GRID[near], [b, at, p, p + 200], [top, low, low + 30, top])
        brake[(GRID >= b) & (GRID < at)] = 100
        throttle[(GRID >= b) & (GRID < p)] = 0
    return {"speed": speed, "brake": brake, "throttle": throttle, "step": np.full(len(GRID), .25)}


def pair(a={}, b={}, n=5, seed=1):
    rng = np.random.default_rng(seed)
    return find(CORNERS, GRID, [lap(rng, **a) for _ in range(n)], [lap(rng, **b) for _ in range(n)], ("NOR", "VER"))


def texts(r):
    return [h["text"] for h in r["habits"]]


def test_finds_later_braking():
    found = texts(pair(b={"later": 40}))
    assert any(t.startswith("VER brakes about ") and "later into slow corners" in t for t in found)
    assert not any("NOR brakes" in t for t in found)


def test_finds_more_speed_through_fast_corners_only():
    found = texts(pair(a={"fast_extra": 12}))
    assert any(t.startswith("NOR carries about 1") and "through fast corners" in t for t in found)
    assert not any("slow corners" in t for t in found)


def test_finds_earlier_throttle_and_higher_top_speed():
    found = texts(pair(a={"sooner": 40}, b={"top": 308}))
    assert any("NOR is back to full throttle" in t and "earlier" in t for t in found)
    assert any("VER reaches about 8 km/h more on the straights" in t for t in found)


def test_says_how_many_laps_showed_it():
    h = pair(b={"later": 40})["habits"][0]
    assert h["laps"] == [10, 10] and h["winner"] == "b"


def test_the_same_driver_twice_almost_never_has_habits():
    found = sum(len(pair(seed=s)["habits"]) for s in range(60))
    assert found <= 4


def test_one_odd_lap_is_not_a_habit():
    rng = np.random.default_rng(4)
    a, b = [lap(rng) for _ in range(5)], [lap(rng) for _ in range(4)] + [lap(rng, later=90, extra=20)]
    assert find(CORNERS, GRID, a, b, ("NOR", "VER"))["habits"] == []


def test_readings_in_a_telemetry_hole_are_ignored():
    rng = np.random.default_rng(5)
    a, b = [lap(rng) for _ in range(5)], [lap(rng, later=40) for _ in range(5)]
    for t in b:
        t["step"][:] = 2.0
    assert not [t for t in texts(find(CORNERS, GRID, a, b, ("NOR", "VER"))) if "brakes" in t or "carries" in t]


def test_flat_out_corners_join_the_section_they_are_in():
    rng = np.random.default_rng(6)
    traces = [lap(rng), lap(rng)]
    corners = [*CORNERS, (9, 1150)]                # no braking or lifting here
    flat = flat_out(corners, GRID, traces)
    assert flat == {9}
    parts = split(corners, GRID, traces[0]["speed"], flat)
    assert len(parts) == 5 and parts[0][1] == 0 and parts[-1][2] == GRID[-1]
    assert sum("9" in p[0] for p in parts) == 1


def test_a_corner_only_one_driver_takes_flat_keeps_its_own_section():
    rng = np.random.default_rng(6)
    a, b = lap(rng), lap(rng)
    a["throttle"][(GRID > 1140) & (GRID < 1160)] = 60
    assert flat_out([(9, 1150)], GRID, [a, b]) == set()


def test_a_lap_that_is_all_flat_out_still_splits_by_corner():
    trace = {"speed": np.full(len(GRID), 300.0), "throttle": np.full(len(GRID), 100.0), "brake": np.zeros(len(GRID))}
    assert len(split(CORNERS, GRID, trace["speed"], flat_out(CORNERS, GRID, [trace]))) == 5


def row(driver, n, time):
    return {"driver_number": driver, "lap_number": n, "lap_duration": time, "date_start": "2025-01-01T10:00:00+00:00"}


def test_quick_laps_are_close_to_the_best_and_stand():
    laps = [row(1, i, t) for i, t in enumerate([80, 80.5, 81, 81.05, 81.1, 81.15, 95, None, 79])]
    assert [l["lap_number"] for l in quick_laps(laps, 1, {(1, 8)})] == [0, 1, 2, 3, 4]
    assert len(quick_laps([row(1, 1, 80), row(1, 2, 81.5)], 1, set())) == 1


T0, R = datetime(2025, 3, 1, 10), 800.0
LENGTH = 2 * np.pi * R


class Fake:
    """A circular track. Every lap has its own start time; `late` moves one lap's stated start."""
    def __init__(self, count=4, late=None, broken=()):
        self.late, self.broken, self.laps = late or {}, broken, []
        for d in (1, 16):
            for i in range(count):
                total = 80 + i * .1
                start = T0 + timedelta(minutes=5 * i + (60 if d == 16 else 0))
                self.laps.append({"driver_number": d, "lap_number": i + 1, "lap_duration": total, "_start": start,
                                  "date_start": (start + timedelta(seconds=self.late.get((d, i + 1), 0))).isoformat() + "+00:00",
                                  **{f"duration_sector_{k + 1}": round(total * s, 3) for k, s in enumerate((.3, .4, .3))}})

    def circuit(self, url):
        u = np.linspace(0, 2 * np.pi, 300, endpoint=False)
        return {"x": list(R * 10 * np.cos(u)), "y": list(R * 10 * np.sin(u)),
                "corners": [{"number": i + 1, "trackPosition": {"x": R * 10 * np.cos(a), "y": R * 10 * np.sin(a)}} for i, a in enumerate((1, 3, 5))]}

    def get(self, path, *_, **q):
        if path == "sessions":
            return [{"session_key": 1, "meeting_key": 2, "session_name": "Qualifying", "year": 2025}]
        if path == "meetings":
            return [{"meeting_name": "Test Grand Prix", "circuit_info_url": "x"}]
        if path == "drivers":
            return [{"driver_number": 1, "name_acronym": "VER", "team_name": "RB"}, {"driver_number": 16, "name_acronym": "LEC", "team_name": "Fer"}]
        if path == "laps":
            return self.laps
        if path in ("race_control", "stints"):
            return []
        begin = datetime.fromisoformat(q["date>"])
        l = min((l for l in self.laps if l["driver_number"] == q["driver_number"]), key=lambda l: abs(l["_start"] - begin))
        if (l["driver_number"], l["lap_number"]) in self.broken:
            return []
        out = []
        for t in np.arange(-6, l["lap_duration"] + 6, .25):
            when = l["_start"] + timedelta(seconds=float(t))
            if not begin <= when <= datetime.fromisoformat(q["date<"]):
                continue
            u = t / l["lap_duration"]
            done, pace = u + .03 * np.sin(6 * np.pi * u), 1 + .18 * np.pi * np.cos(6 * np.pi * u)
            out.append({"date": when.isoformat() + "+00:00", "x": R * 10 * np.cos(2 * np.pi * done), "y": R * 10 * np.sin(2 * np.pi * done),
                        "speed": pace * LENGTH / l["lap_duration"] * 3.6, "throttle": 100 if pace > .7 else 20, "brake": 100 if pace < .6 else 0, "n_gear": 8})
        return out


def outline():
    c = Fake().circuit("")
    return np.column_stack([c["x"], c["y"]])


@pytest.mark.parametrize("flip", [False, True])
def test_laps_land_on_the_same_track_even_when_one_start_time_is_wrong(flip):
    f = Fake(late={(1, 2): 1.0, (16, 3): -1.0})
    line, start, grid, traces = together(f, 1, f.laps, {1: "VER", 16: "LEC"}, outline()[::-1] if flip else outline())
    speeds = np.array([t["speed"] for t in traces])
    assert np.ptp(speeds, axis=0).max() < 12
    assert max(t["off"] for t in traces) < 15


def test_a_lap_without_telemetry_is_skipped():
    f = Fake(broken={(1, 2)})
    traces = together(f, 1, f.laps, {1: "VER", 16: "LEC"}, outline())[3]
    assert [t is None for t in traces] == [False, True] + [False] * 6


def test_full_answer_lists_the_laps_used():
    r = habits(Fake(), 1, 1, 16)
    assert [len(r[s]["laps"]) for s in "ab"] == [4, 4] and r["habits"] == []
    assert r["a"]["name"] == "VER" and r["teammates"] is False


def test_problems_are_plain_messages():
    with pytest.raises(DataError, match="two different"):
        habits(Fake(), 1, 1, 1)
    with pytest.raises(DataError, match="VER has only 2"):
        habits(Fake(count=2), 1, 1, 16)
    with pytest.raises(DataError, match="LEC has only 2"):
        habits(Fake(broken={(16, 1), (16, 2)}), 1, 1, 16)


def test_a_brake_tap_on_a_straight_does_not_hide_a_habit():
    rng = np.random.default_rng(7)
    a, b = [lap(rng) for _ in range(5)], [lap(rng, later=40) for _ in range(5)]
    a[0]["brake"][(GRID >= 1200) & (GRID < 1230)] = 100
    r = find(CORNERS, GRID, a, b, ("NOR", "VER"))
    assert any("VER brakes about" in t and "slow corners" in t for t in texts(r))
