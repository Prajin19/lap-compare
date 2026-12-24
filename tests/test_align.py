import numpy as np
import pytest
from lapcompare.align import Line, clock_shift, progress


def test_projects_onto_a_closed_line_in_metres():
    square = Line([[0, 0], [1000, 0], [1000, 1000], [0, 1000]])  # decimetres
    assert square.length == pytest.approx(400)
    assert square.project([500, 30]) == pytest.approx(50)
    assert square.project([0, 500]) == pytest.approx(350)


def test_near_picks_the_right_piece_where_the_track_crosses_itself():
    u = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    eight = Line(np.column_stack([5000 * np.sin(u), 5000 * np.sin(u) * np.cos(u)]))
    crossing = [0, 0]
    first = eight.project(crossing, near=0)
    second = eight.project(crossing, near=eight.length / 2)
    assert min(first, eight.length - first) < 5
    assert second == pytest.approx(eight.length / 2, abs=5)


def test_progress_hits_every_official_mark_and_never_goes_backwards():
    t = np.arange(-1, 92, 0.27)
    v = 200 + 90 * np.sin(t / 5)
    times, marks = [0, 27.5, 60.1, 90.3], [0, 1900, 3700, 5800]
    tt, s = progress(t, v, times, marks)
    assert np.interp(times, tt, s) == pytest.approx(marks)
    assert (np.diff(s) >= 0).all()
    assert (tt[0], tt[-1]) == (0, 90.3)


def test_speed_misreading_does_not_create_a_gap():
    t = np.arange(-1, 88, 0.1)
    v = 200 + 100 * np.sin(t / 4)
    times, marks = [0, 30, 60, 86], [0, 1700, 3400, 5000]
    grid = np.linspace(0, 5000, 1000)
    laps = [progress(t, v * k, times, marks) for k in (1, 1.003)]
    gap = np.interp(grid, laps[1][1], laps[1][0]) - np.interp(grid, laps[0][1], laps[0][0])
    assert abs(gap).max() < 0.001  # the original script shows 0.43 s here


def test_finds_a_clock_offset_between_two_cars():
    t = np.arange(-2, 88, 0.05)
    speed = lambda x: 200 + 100 * np.sin(x / 4)
    times, marks = [0, 30, 60, 86], [0, 1700, 3400, 5000]
    shift = clock_shift((t, speed(t)), (t, speed(t - 0.1)), times, times, marks)
    assert shift == pytest.approx(0.1, abs=0.021)
    assert clock_shift((t, speed(t)), (t, speed(t)), times, times, marks) == pytest.approx(0, abs=0.001)
