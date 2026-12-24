"""Compare two laps from one session."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import numpy as np

from .align import Line, clock_shift, drive, progress
from .conditions import deleted_laps, differences, tyre_for, weather_at
from .explain import explain, flat_out, split
from .source import DataError

SECTORS = ("duration_sector_1", "duration_sector_2", "duration_sector_3")
PAD_S = 4  # telemetry kept either side of a lap, to allow for a wrong start time


def _time(text):
    return datetime.fromisoformat(text).replace(tzinfo=None)


def pick_lap(laps, number, name, deleted=()):
    timed = [l for l in laps if l.get("lap_duration") and l.get("date_start")]
    if not timed:
        raise DataError(f"{name} has no timed lap in this session.")
    if number is None:
        standing = [l for l in timed if (l["driver_number"], l["lap_number"]) not in deleted]
        return min(standing or timed, key=lambda l: l["lap_duration"])
    for lap in timed:
        if lap["lap_number"] == number:
            return lap
    raise DataError(f"{name} has no time for lap {number}.")


def _sector_ends(lap):
    """Official time at the end of sectors 1 and 2; None where unknown."""
    s1, s2, s3 = (lap.get(k) for k in SECTORS)
    total = lap["lap_duration"]
    if s1 is None and s2 and s3:
        s1 = total - s2 - s3
    second = total - s3 if s3 else (s1 + s2 if s1 and s2 else None)
    return s1, second


def _telemetry(source, session, lap, name):
    start = _time(lap["date_start"])
    window = {"date>": (start - timedelta(seconds=PAD_S)).isoformat(),
              "date<": (start + timedelta(seconds=lap["lap_duration"] + PAD_S)).isoformat()}

    def rows(path, field):
        found = source.get(path, session_key=session, driver_number=lap["driver_number"], **window)
        by_time = {(_time(r["date"]) - start).total_seconds(): r for r in found if r.get(field) is not None}
        return np.array(sorted(by_time)), [by_time[t] for t in sorted(by_time)]

    t, car = rows("car_data", "speed")
    inside = (t >= 0) & (t <= lap["lap_duration"]) if len(t) else np.array([])
    if inside.sum() < 50:
        raise DataError(f"There is no telemetry for {name} on lap {lap['lap_number']}. Try another lap.")
    column = lambda key: np.array([r.get(key) or 0 for r in car], float)
    pt, places = rows("location", "x")
    return {"t": t, "speed": column("speed"), "throttle": np.clip(column("throttle"), 0, 100),
            "brake": column("brake"), "gear": column("n_gear"),
            "pt": pt, "xy": np.array([[r["x"], r["y"]] for r in places], float),
            "hole": float(np.diff(np.concatenate([[0], t[inside], [lap["lap_duration"]]])).max())}


def _places(line, tel, times):
    """Where on the outline a car was at each official time."""
    tt, d = drive(tel["t"], tel["speed"], times)
    first = None
    out = []
    for time in times:
        i = int(np.clip(np.searchsorted(tel["pt"], time), 1, len(tel["pt"]) - 1))
        near = None if first is None else first + np.interp(time, tt, d) / d[-1] * line.length
        before, after = (line.project(tel["xy"][k], near) for k in (i - 1, i))
        share = np.clip((time - tel["pt"][i - 1]) / (tel["pt"][i] - tel["pt"][i - 1]), 0, 1)
        out.append(before + line.wrap(after - before) * share)
        first = out[0] if first is None else first
    return np.array(out)


def _marks(line, tels, times, limit=100):
    """Shared distances of the timing lines, start point on the outline, disagreement in metres."""
    if all(len(t["pt"]) > 20 for t in tels):
        for outline in (line, line.reversed()):  # in case the outline runs backwards
            pa, pb = (_places(outline, t, x) for t, x in zip(tels, times))
            apart = outline.wrap(pb - pa)
            middle = pa + apart / 2
            start = middle[0]
            marks = np.concatenate([[0], (middle[1:-1] - start) % outline.length, [outline.length]])
            if (np.diff(marks) > 0.05 * outline.length).all() and abs(apart).max() < limit:
                return outline, marks, float(start), float(abs(apart).max())
    shares = []
    for tel, x in zip(tels, times):
        tt, d = drive(tel["t"], tel["speed"], x)
        shares.append(np.interp(x, tt, d) / d[-1])
    return line, np.mean(shares, axis=0) * line.length, None, float(abs(shares[0] - shares[1]).max() * line.length)


def _match_clocks(line, tels, times):
    """Undo the offset between the two telemetry clocks, in place."""
    outline, marks, start, _ = _marks(line, tels, times, limit=400)
    shift = clock_shift(*((t["t"], t["speed"]) for t in tels), *times, marks)
    share = (0.5, 0.5)
    if start is not None:
        # The outline begins at the start line, so the car that is further from it
        # when its lap starts is the one with the wrong clock.
        off = [abs(outline.wrap(_places(outline, t, x)[[0, -1]])).sum() for t, x in zip(tels, times)]
        if abs(shift) > 0.2:
            share = (1, 0) if off[0] > off[1] else (0, 1)
    for tel, part in zip(tels, (shift * share[0], -shift * share[1])):
        tel["t"], tel["pt"] = tel["t"] + part, tel["pt"] + part


def extras(source, path, session):
    """Useful but optional rows: None when they cannot be loaded."""
    try:
        return source.get(path, session_key=session)
    except DataError:
        return None


def compare(source, session, a, b, lap_a=None, lap_b=None):
    info = (source.get("sessions", session_key=session) or [None])[0]
    if info is None:
        raise DataError("That session was not found.")
    meeting = (source.get("meetings", meeting_key=info["meeting_key"]) or [{}])[0]
    people = {d["driver_number"]: d for d in source.get("drivers", session_key=session)}
    names = [people.get(n, {}).get("name_acronym") or str(n) for n in (a, b)]
    with ThreadPoolExecutor(3) as pool:
        waiting = [pool.submit(extras, source, p, session) for p in ("race_control", "stints", "weather")]
        everyone = source.get("laps", session_key=session)
        control, stints, weather = (w.result() for w in waiting)
    deleted = deleted_laps(control or [], everyone)
    laps = [pick_lap([l for l in everyone if l["driver_number"] == n], number, name, deleted)
            for n, number, name in zip((a, b), (lap_a, lap_b), names)]
    if a == b:
        if laps[0]["lap_number"] == laps[1]["lap_number"]:
            raise DataError("Pick two different drivers, or two different laps by the same driver.")
        names = [f"{n} lap {l['lap_number']}" for n, l in zip(names, laps)]
    with ThreadPoolExecutor(3) as pool:
        waiting = pool.submit(source.circuit, meeting.get("circuit_info_url"))
        tels = list(pool.map(lambda x: _telemetry(source, session, *x), zip(laps, names)))
        circuit = waiting.result()
    notes = []
    missing = [what for what, rows in (("Deleted laps", control), ("Tyres", stints), ("Weather", weather)) if rows is None]
    if missing:
        notes.append(f"{' and '.join(missing)} could not be loaded, so they are not taken into account.")
    tyres = [tyre_for(stints or [], l["driver_number"], l["lap_number"]) for l in laps]
    skies = [weather_at(weather or [], l["date_start"]) for l in laps]

    # official times both laps have
    ends = [_sector_ends(l) for l in laps]
    known = [i for i in (0, 1) if all(e[i] for e in ends)]
    times = [np.array([0, *(e[i] for i in known), l["lap_duration"]], float) for e, l in zip(ends, laps)]
    if len(known) < 2:
        notes.append("Some sector times are missing, so the gap inside the lap is less certain.")

    if circuit and circuit.get("x"):
        outline = np.column_stack([circuit["x"], circuit["y"]])
    else:
        circuit = None
        notes.append("No corner numbers for this circuit, so the lap is split by sector.")
        on_lap = (tels[0]["pt"] >= 0) & (tels[0]["pt"] <= laps[0]["lap_duration"]) if len(tels[0]["pt"]) else []
        if np.sum(on_lap) < 50:
            raise DataError("There is no track position data for this lap. Try another lap.")
        outline = tels[0]["xy"][on_lap]
    _match_clocks(Line(outline), tels, times)
    line, marks, start, apart = _marks(Line(outline), tels, times)
    if start is None:
        notes.append("Car positions are missing or unreliable here, so corner positions are approximate.")
        start = 0.0

    grid = np.unique(np.concatenate([np.linspace(0, line.length, 1001), marks]))
    traces, clocks = [], []
    for tel, x in zip(tels, times):
        tt, s = progress(tel["t"], tel["speed"], x, marks)
        clock = np.interp(grid, s, tt)
        clocks.append(clock)
        latest = np.clip(np.searchsorted(tel["t"], clock, side="right") - 1, 0, None)
        after = np.clip(latest + 1, 0, len(tel["t"]) - 1)
        traces.append({k: np.interp(clock, tel["t"], tel[k]) for k in ("speed", "throttle", "brake")}
                      | {"gear": tel["gear"][latest], "step": tel["t"][after] - tel["t"][latest]})
    gap = clocks[1] - clocks[0]

    # a brake or throttle reading can be one sample late, on top of the position disagreement
    sample = max(np.median(np.diff(t["t"])) * t["speed"].max() / 3.6 for t in tels)
    error = float(apart + sample)
    hole = max(t["hole"] for t in tels)
    if hole > 1.5:
        notes.append(f"The telemetry has a {hole:.1f} s hole, so part of the charts is a straight-line guess.")

    corners = [{"number": c["number"], "x": c["trackPosition"]["x"], "y": c["trackPosition"]["y"],
                "angle": c.get("angle", 0)}
               for c in (circuit or {}).get("corners", [])]
    for c in corners:
        c["distance"] = (line.project([c["x"], c["y"]]) - start) % line.length
    if corners:
        places = [(c["number"], c["distance"]) for c in corners]
        parts = split(places, grid, (traces[0]["speed"] + traces[1]["speed"]) / 2, flat_out(places, grid, traces))
    else:
        labels = ["Sector 1", "Sector 2", "Sector 3"] if len(known) == 2 else [f"Part {i + 1}" for i in range(len(marks) - 1)]
        parts = list(zip(labels, marks[:-1], marks[1:]))
    sections = [explain(*p, grid, gap, *traces, names, apart) for p in parts]

    around = (np.concatenate([line._start, [line.length]]) - start) % line.length
    xy = np.vstack([line.xy, line.xy[:1]]) * 10
    order = around[:-1].argsort()
    def side(n, name, lap, trace, tyre, sky, clock):
        return {"number": n, "name": name, "full_name": people.get(n, {}).get("full_name") or name,
                "team": people.get(n, {}).get("team_name"), "lap": lap["lap_number"], "time": lap["lap_duration"],
                "deleted": (n, lap["lap_number"]) in deleted, "tyre": tyre, "weather": sky, "clock": np.round(clock, 4).tolist(),
                "sectors": [lap.get(k) for k in SECTORS],
                **{k: np.round(v, 1).tolist() for k, v in trace.items() if k != "step"}}
    return {
        "title": f"{info.get('year')} {meeting.get('meeting_name', '')}, {info.get('session_name', '')}",
        "a": side(a, names[0], laps[0], traces[0], tyres[0], skies[0], clocks[0]), "b": side(b, names[1], laps[1], traces[1], tyres[1], skies[1], clocks[1]),
        "differences": differences(names, tyres, skies),
        "distance": np.round(grid, 2).tolist(), "gap": np.round(gap, 4).tolist(),
        "timing_lines": np.round(marks[1:], 2).tolist(), "sections": sections, "error_m": round(error),
        "track": {"rotation": (circuit or {}).get("rotation", 0), "corners": corners,
                  "points": [[*xy[i], float(around[i])] for i in order]},
        "notes": notes,
    }
