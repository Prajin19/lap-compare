import numpy as np
import pytest
from lapcompare.wear import wear

LAPS = 50


def field(rates={"soft": .09, "medium": .04}, fuel=.05, noise=.1, count=10, stops=None, seed=3, name=lambda i: f"D{i}"):
    """Drivers who each run soft then medium, stopping on different laps."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(count):
        stop = stops(i) if stops else 14 + 2 * i
        parts = [("soft", 1, stop), ("medium", stop + 1, LAPS)]
        times = []
        for n in range(1, LAPS + 1):
            c, start, _ = parts[n > stop]
            times.append(90 + i * .1 + (.5 if c == "medium" else 0) + rates[c] * (n - start) - fuel * n + rng.normal(0, noise)
                         + (20 if n in (stop, stop + 1) else 0) + (6 if n == 1 else 0))
        out.append({"number": i, "name": name(i), "times": times, "stops": [{"lap": stop, "time": 22}],
                    "stints": [{"start": s, "end": e, "compound": c, "age": 0} for c, s, e in parts]})
    return out


def test_separates_fuel_from_wear():
    r = wear(field(), [], LAPS, 0, 9)
    assert r["fuel"]["per_lap"] == pytest.approx(.05, abs=.01)
    typical = {c["compound"]: c["rate"] for c in r["compounds"]}
    assert typical == pytest.approx({"soft": .09, "medium": .04}, abs=.012)
    for s in r["stints"]:
        assert abs(s["rate"] - {"soft": .09, "medium": .04}[s["compound"]]) <= s["error"] + .01


def test_points_leave_out_stops_the_first_lap_and_cautions():
    r = wear(field(), [{"kind": "Safety car", "start": 5, "end": 6}], LAPS, 0, 1)
    laps = [p["lap"] for p in r["stints"][0]["points"]]
    assert laps == [2, 3, 4, 8, 9, 10, 11, 12, 13]   # stopped on 14; lap 7 follows the caution
    assert r["stints"][0]["points"][0]["age"] == 1


def test_refuses_a_wet_race():
    cars = field()
    cars[4]["stints"][0]["compound"] = "intermediate"
    r = wear(cars, [], LAPS, 0, 1)
    assert r["fuel"] is None and r["stints"] == [] and "wet" in r["reason"]


def test_refuses_when_everyone_ran_the_same_stints():
    one = field()
    for d in one:
        d["stops"], d["stints"] = [], [{"start": 1, "end": LAPS, "compound": "soft", "age": 0}]
    r = wear(one, [], LAPS, 0, 1)
    assert r["fuel"] is None and "stints" in r["reason"]


def test_refuses_when_the_field_is_too_noisy_to_agree():
    assert wear(field(noise=1.2, count=4), [], LAPS, 0, 1)["fuel"] is None


def test_short_stints_are_listed_without_a_rate():
    r = wear(field(stops=lambda i: 5 if i == 0 else 14 + 2 * i), [], LAPS, 0, 1)
    assert r["stints"][0]["rate"] is None and r["stints"][1]["rate"] is not None


def test_one_slow_lap_does_not_change_the_rate():
    cars = field(noise=.03)
    before = wear(cars, [], LAPS, 9, 0)["stints"][0]["rate"]
    cars[9]["times"][20] += 2.5
    assert wear(cars, [], LAPS, 9, 0)["stints"][0]["rate"] == pytest.approx(before, abs=.01)


def test_compares_the_same_tyre_only_when_the_difference_beats_the_error():
    cars = field(noise=.03)
    assert wear(cars, [], LAPS, 0, 9)["story"] == []
    stop = cars[9]["stops"][0]["lap"]
    for n in range(stop + 2, LAPS + 1):
        cars[9]["times"][n - 1] += .08 * (n - stop - 1)
    story = wear(cars, [], LAPS, 0, 9)["story"]
    assert len(story) == 1 and story[0].startswith("D9 lost time faster than D0 on medium tyres")


def test_a_field_average_needs_three_drivers():
    cars = field(rates={"soft": .09, "medium": .04, "hard": .02})
    for d in cars[:2]:
        d["stints"][1]["compound"] = "hard"
    assert [c["compound"] for c in wear(cars, [], LAPS, 0, 1)["compounds"]] == ["soft", "medium"]
