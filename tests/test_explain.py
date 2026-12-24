import numpy as np
import pytest
from lapcompare.explain import explain, split

GRID = np.arange(0, 1001, 5.0)


def trace(brake_at=400, slowest=100, full_at=700, top=300, step=0.0):
    speed = np.interp(GRID, [0, brake_at, 550, full_at, 1000], [top - 20, top, slowest, slowest + 80, top])
    return {"speed": speed, "brake": ((GRID >= brake_at) & (GRID < 540)) * 100.0,
            "step": np.full(len(GRID), step), "throttle": np.where((GRID < brake_at) | (GRID >= full_at), 100.0, 0.0)}


def test_sections_cover_the_lap_and_join_close_corners():
    grid = np.arange(0, 3001, 5.0)
    speed = np.interp(grid, [0, 500, 1000, 1400, 2000, 3000], [280, 90, 300, 310, 100, 300])
    parts = split([(1, 480), (2, 560), (3, 2000)], grid, speed)
    assert [p[0] for p in parts] == ["Turns 1–2", "Turn 3"]
    assert parts[0][1] == 0 and parts[-1][2] == 3000
    assert parts[0][2] == parts[1][1] == pytest.approx(1400)


def run(a, b, change, error=20):
    gap = np.linspace(0, change, len(GRID))
    return explain("Turn 4", 0, 1000, GRID, gap, a, b, ("VER", "LEC"), error)


def test_names_who_gained_and_why():
    r = run(trace(400), trace(450), -0.08)
    assert r["gain"] == pytest.approx(-0.08)
    assert r["winner"] == "b"
    assert r["text"].startswith("LEC gained 0.080 s")
    assert "braked 50 m later" in r["text"]


def test_does_not_claim_a_braking_difference_within_the_error():
    assert "brak" not in run(trace(400), trace(415), -0.08)["text"]


def test_reports_corner_speed():
    assert "15 km/h" in run(trace(slowest=115), trace(slowest=100), 0.05)["text"]


def test_never_credits_the_gainer_with_the_other_drivers_advantage():
    text = run(trace(450), trace(400), -0.05)["text"]
    assert text.startswith("LEC gained") and "brak" not in text


def test_tiny_difference_is_called_even():
    r = run(trace(400), trace(450), 0.004)
    assert r["winner"] is None and "Nothing in it" in r["text"]


def test_makes_no_claim_from_a_hole_in_the_telemetry():
    text = run(trace(400, slowest=100, step=1.9), trace(450, slowest=115), -0.08)["text"]
    assert "brak" not in text and "slowest" not in text


def test_a_tap_on_the_brake_that_does_not_slow_the_car_is_not_the_braking_point():
    tapped = trace(400)
    tapped["brake"][(GRID >= 150) & (GRID < 175)] = 100
    assert "brak" not in run(tapped, trace(400), -0.08)["text"]
    assert "braked 50 m later" in run(tapped, trace(450), -0.08)["text"]
