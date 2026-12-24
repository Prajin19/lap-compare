"""Put many laps from one session on one shared track, so they can be averaged."""
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .align import Line, clock_shift, progress
from .compare import _places, _sector_ends, _telemetry
from .source import DataError

FAR_M = 40      # a lap this far from the others at a timing line is not usable


def _wrapped_middle(line, values):
    return values[0] + np.median([line.wrap(v - values[0]) for v in values], axis=0)


def together(source, session, laps, names, outline):
    """Traces of several laps on one grid of distances.

    Returns (line, start, grid, traces). A trace is None where a lap could not be used.
    """
    def load(lap):
        first, second = _sector_ends(lap)
        if not (first and second):
            return None
        try:
            tel = _telemetry(source, session, lap, names[lap["driver_number"]])
        except DataError:
            return None
        return (tel, np.array([0, first, second, lap["lap_duration"]], float)) if len(tel["pt"]) > 20 else None

    with ThreadPoolExecutor(6) as pool:
        loaded = list(pool.map(load, laps))
    good = [i for i, l in enumerate(loaded) if l]
    if len(good) < 2:
        return None
    line = Line(outline)
    order = _places(line, *loaded[good[0]])
    if line.wrap(order[1] - order[0]) % line.length > line.wrap(order[2] - order[0]) % line.length:
        line = line.reversed()

    # The outline starts at the start line: the lap that begins nearest to it has the truest clock.
    places = {i: _places(line, *loaded[i]) for i in good}
    base = min(good, key=lambda i: abs(line.wrap(places[i][[0, -1]])).sum())
    middle = _wrapped_middle(line, [places[i] for i in good])
    marks = np.concatenate([[0], (middle[1:-1] - middle[0]) % line.length, [line.length]])
    if not (np.diff(marks) > 0.05 * line.length).all():
        return None
    tel0, times0 = loaded[base]
    for i in good:
        if i != base:
            tel, times = loaded[i]
            shift = clock_shift((tel0["t"], tel0["speed"]), (tel["t"], tel["speed"]), times0, times, marks)
            tel["t"], tel["pt"] = tel["t"] - shift, tel["pt"] - shift
    places = {i: _places(line, *loaded[i]) for i in good}
    middle = _wrapped_middle(line, [places[i] for i in good])
    start = float(middle[0])
    marks = np.concatenate([[0], (middle[1:-1] - start) % line.length, [line.length]])

    grid, traces = np.linspace(0, line.length, 1001), [None] * len(laps)
    for i in good:
        tel, times = loaded[i]
        if abs(line.wrap(places[i] - middle)).max() > FAR_M:
            continue
        tt, s = progress(tel["t"], tel["speed"], times, marks)
        clock = np.interp(grid, s, tt)
        after = np.clip(np.searchsorted(tel["t"], clock, side="right"), 1, len(tel["t"]) - 1)
        traces[i] = {k: np.interp(clock, tel["t"], tel[k]) for k in ("speed", "throttle", "brake")} | {
            "step": tel["t"][after] - tel["t"][after - 1], "clock": clock, "off": float(abs(line.wrap(places[i] - middle)).max())}
    return line, start, grid, traces
