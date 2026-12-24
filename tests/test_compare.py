from datetime import datetime, timedelta
import numpy as np
import pytest
from lapcompare.compare import compare, pick_lap
from lapcompare.server import answer
from lapcompare.source import DataError

T0 = datetime(2023, 9, 2, 15)
R = 800.0  # a circular track, in metres
LENGTH = 2 * np.pi * R


class Fake:
    """The same lap at two paces, with speed sensors that disagree.

    `late` moves driver 1's official start time away from the telemetry clock.
    """
    late = 0.0
    more_laps, extras = [], {}

    def __init__(self, **change):
        self.laps = {1: self.lap(1, 80.0), 16: self.lap(16, 80.4)}
        self.no_position = self.no_car = self.no_circuit = False
        self.__dict__.update(change)

    @staticmethod
    def lap(n, total):
        return {"driver_number": n, "lap_number": 5, "date_start": T0.isoformat() + "+00:00", "lap_duration": total,
                "duration_sector_1": round(total * .3, 3), "duration_sector_2": round(total * .4, 3),
                "duration_sector_3": round(total * .3, 3), "is_pit_out_lap": False}

    def circuit(self, url):
        if self.no_circuit:
            return None
        u = np.linspace(0, 2 * np.pi, 300, endpoint=False)
        return {"x": list(R * 10 * np.cos(u)), "y": list(R * 10 * np.sin(u)), "rotation": 0,
                "corners": [{"number": i + 1, "trackPosition": {"x": R * 10 * np.cos(a), "y": R * 10 * np.sin(a)}}
                            for i, a in enumerate((1.0, 3.0, 5.0))]}

    def get(self, path, **q):
        n = q.get("driver_number")
        if path == "sessions":
            return [{"session_key": 1, "meeting_key": 2, "session_name": "Qualifying", "year": 2023}]
        if path == "meetings":
            return [{"meeting_name": "Test Grand Prix", "circuit_info_url": "https://x"}]
        if path == "drivers":
            return [{"driver_number": 1, "name_acronym": "VER", "full_name": "Max VERSTAPPEN", "team_name": "RB"},
                    {"driver_number": 16, "name_acronym": "LEC", "full_name": "Charles LECLERC", "team_name": "Fer"}]
        if path == "laps":
            return [l for l in self.laps.values() if l] + self.more_laps
        if path in ("race_control", "stints", "weather"):
            if self.extras is None:
                raise DataError("busy")
            return self.extras.get(path, [])
        total = self.laps[n]["lap_duration"] if self.laps[n] else 80.0
        out = []
        early = self.late if n == 1 else 0
        for t in np.arange(-5, total + 5, 0.25):
            row = {"date": (T0 + timedelta(seconds=float(t - early))).isoformat() + "+00:00"}
            u = t / total
            done, pace = u + .03 * np.sin(6 * np.pi * u), 1 + .18 * np.pi * np.cos(6 * np.pi * u)
            if path == "location":
                if self.no_position:
                    return []
                a = 2 * np.pi * done
                row |= {"x": R * 10 * np.cos(a), "y": R * 10 * np.sin(a)}
            else:
                if self.no_car:
                    return []
                row |= {"speed": pace * LENGTH / total * 3.6 * (1.004 if n == 16 else 1), "throttle": 104, "brake": 0, "n_gear": 8}
            out.append(row)
        return out


def official_gaps(r):
    return [r["gap"][int(np.abs(np.array(r["distance"]) - m).argmin())] for m in r["timing_lines"]]


@pytest.mark.parametrize("change", [{}, {"no_position": True}, {"no_circuit": True}])
def test_gap_matches_official_times_and_sections_add_up(change):
    r = compare(Fake(**change), 1, 1, 16)
    assert official_gaps(r) == pytest.approx([0.12, 0.28, 0.4], abs=0.002)
    assert r["gap"][-1] == pytest.approx(0.4)
    assert sum(z["gain"] for z in r["sections"]) == pytest.approx(0.4)
    assert max(r["a"]["throttle"]) == 100


def test_names_corners_or_falls_back_to_sectors():
    assert [z["label"] for z in compare(Fake(), 1, 1, 16)["sections"]] == ["Turn 1", "Turn 2", "Turn 3"]
    assert [z["label"] for z in compare(Fake(no_circuit=True), 1, 1, 16)["sections"]] == ["Sector 1", "Sector 2", "Sector 3"]


def test_one_missing_sector_is_recovered():
    f = Fake()
    f.laps[16]["duration_sector_2"] = None
    assert official_gaps(compare(f, 1, 1, 16)) == pytest.approx([0.12, 0.28, 0.4], abs=0.002)


def test_two_missing_sectors_still_match_at_the_finish_and_say_so():
    f = Fake()
    f.laps[16]["duration_sector_1"] = f.laps[16]["duration_sector_2"] = None
    r = compare(f, 1, 1, 16)
    assert r["gap"][-1] == pytest.approx(0.4)
    assert any("sector" in n for n in r["notes"])


def test_problems_are_plain_messages():
    with pytest.raises(DataError, match="two different"):
        compare(Fake(), 1, 1, 1)
    with pytest.raises(DataError, match="LEC has no timed lap"):
        f = Fake(); f.laps[16] = None; compare(f, 1, 1, 16)
    with pytest.raises(DataError, match="telemetry"):
        compare(Fake(no_car=True), 1, 1, 16)
    with pytest.raises(DataError, match="lap 9"):
        compare(Fake(), 1, 1, 16, lap_b=9)


def test_pick_lap_ignores_untimed_laps():
    slow, fast = Fake.lap(1, 81), Fake.lap(1, 80)
    none = Fake.lap(1, 79) | {"lap_duration": None}
    assert pick_lap([slow, none, fast], None, "VER") is fast


@pytest.mark.parametrize("late", [0, 0.1, 1.0, -1.0])
def test_a_wrong_start_time_does_not_create_a_gap(late):
    r = compare(Fake(late=late), 1, 1, 16)
    assert official_gaps(r) == pytest.approx([0.12, 0.28, 0.4], abs=0.002)
    assert min(r["gap"]) > -0.05 and max(r["gap"]) < 0.45  # the gap only ever grows, to 0.4
    assert np.abs(np.array(r["a"]["speed"]) - r["b"]["speed"]).max() < 12
    assert r["error_m"] < 40


QUICK = Fake.lap(1, 79.5) | {"lap_number": 8}
DELETED = [{"message": "CAR 1 (VER) TIME 1:19.500 DELETED - TRACK LIMITS AT TURN 1 LAP 9 18:02:48"}]


def test_fastest_skips_a_deleted_lap_but_it_can_still_be_picked():
    f = Fake(more_laps=[QUICK], extras={"race_control": DELETED})
    r = compare(f, 1, 1, 16)
    assert r["a"]["lap"] == 5 and not r["a"]["deleted"]
    r = compare(f, 1, 1, 16, lap_a=8)
    assert r["a"]["lap"] == 8 and r["a"]["deleted"]


def test_only_deleted_laps_falls_back_to_one_and_labels_it():
    f = Fake(extras={"race_control": [{"message": "CAR 1 (VER) TIME 1:20.000 DELETED - TRACK LIMITS AT TURN 1 LAP 6 18:02:48"}]})
    assert compare(f, 1, 1, 16)["a"]["deleted"]


def test_tyres_and_weather_reach_the_result():
    stint = {"lap_start": 1, "lap_end": 9, "tyre_age_at_start": 0}
    f = Fake(extras={"stints": [stint | {"driver_number": 1, "compound": "SOFT"}, stint | {"driver_number": 16, "compound": "HARD"}],
                     "weather": [{"date": T0.isoformat() + "+00:00", "track_temperature": 40, "air_temperature": 25, "rainfall": 0}]})
    r = compare(f, 1, 1, 16)
    assert r["a"]["tyre"] == {"compound": "soft", "age": 4} and r["b"]["weather"]["track"] == 40
    assert r["differences"] == ["VER was on soft tyres and LEC on hard"]


def test_still_compares_when_the_extra_data_cannot_be_loaded():
    r = compare(Fake(extras=None), 1, 1, 16)
    assert r["a"]["tyre"] is None and any("could not be loaded" in n for n in r["notes"])


def test_lap_list_marks_deleted_laps():
    rows = answer(Fake(more_laps=[QUICK], extras={"race_control": DELETED}), "/api/laps", {"session": "1", "driver": "1"})
    assert [(r["lap"], r["deleted"]) for r in rows] == [(5, False), (8, True)]


def test_gives_each_car_a_clock_that_agrees_with_the_gap():
    r = compare(Fake(), 1, 1, 16)
    a, b = np.array(r["a"]["clock"]), np.array(r["b"]["clock"])
    assert len(a) == len(b) == len(r["distance"])
    assert (a[0], b[0], a[-1], b[-1]) == (0, 0, 80.0, 80.4)
    assert (np.diff(a) >= 0).all()
    assert b - a == pytest.approx(np.array(r["gap"]), abs=0.002)
