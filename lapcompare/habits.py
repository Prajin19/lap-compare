"""Module 6: what each driver does differently on lap after lap."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .compare import extras
from .conditions import deleted_laps, tyre_for
from .explain import HOLE_S, braking_point, flat_out, split
from .many import together
from .source import DataError

LAPS, FEWEST = 5, 3         # laps used for each driver, and the fewest that will do
CLOSE = 1.015               # a lap this much slower than the best was not a full effort
SLOW_KMH, FAST_KMH = 130, 210
SHOWN_ON = 0.8              # share of laps that must show a habit
# 99% two-sided limits of Student's t, by degrees of freedom
T99 = {2: 9.92, 3: 5.84, 4: 4.60, 5: 4.03, 6: 3.71, 7: 3.50, 8: 3.36}
SMALLEST = {"brake": 8, "slow": 2, "power": 8, "top": 2}     # metres or km/h worth mentioning


def quick_laps(laps, driver, deleted):
    """A driver's quickest full-effort laps that stand, quickest first."""
    own = sorted((l for l in laps if l["driver_number"] == driver and l.get("lap_duration") and l.get("date_start")
                  and (driver, l["lap_number"]) not in deleted), key=lambda l: l["lap_duration"])
    return [l for l in own if l["lap_duration"] <= own[0]["lap_duration"] * CLOSE][:LAPS]


def _measure(trace, grid, part):
    """Brake point, slowest speed, full-throttle point and top speed; nan where unknown."""
    at, speed, step = grid[part], trace["speed"][part], trace["step"][part]
    low = speed.argmin()
    brake = braking_point(trace["brake"][part], speed, low)
    power = np.flatnonzero(trace["throttle"][part][low:] >= 95) + low
    sure = lambda i: step[i] < HOLE_S
    return {"brake": at[brake] if brake is not None and sure(brake) else np.nan,
            "slow": speed[low] if sure(low) else np.nan,
            "power": at[power[0]] if len(power) and power[0] > low and sure(power[0]) else np.nan,
            "top": speed.max()}


def _versus(corners):
    """Compare two drivers over some corners.

    `corners` holds, for each corner, (values on A's laps, values on B's laps). Each
    lap becomes one number: how far it was from typical, averaged over the corners.
    Laps are the unit because one lap's small position error affects all its corners.
    """
    kept = []
    for a, b in corners:
        if min(np.isfinite(a).mean(), np.isfinite(b).mean()) >= .7:
            typical = (np.nanmean(a) + np.nanmean(b)) / 2
            kept.append((a - typical, b - typical))
    if not kept:
        return None
    laps = []
    for side in (0, 1):
        values = np.array([k[side] for k in kept])
        seen = np.isfinite(values).sum(0)
        laps.append((np.nansum(values, 0)[seen > 0] / seen[seen > 0]))
    a, b = laps
    if min(len(a), len(b)) < 2:
        return None
    free = len(a) + len(b) - 2
    spread = np.sqrt((((a - a.mean())**2).sum() + ((b - b.mean())**2).sum()) / free * (1 / len(a) + 1 / len(b)))
    diff, middle = a.mean() - b.mean(), (a.mean() + b.mean()) / 2
    right = int(((a > middle) == (diff > 0)).sum() + ((b < middle) == (diff > 0)).sum())
    return {"diff": float(diff), "error": float(T99.get(free, 3.36) * spread), "laps": [right, len(a) + len(b)], "corners": len(kept)}


def find(corners, grid, traces_a, traces_b, names):
    """Differences between two drivers that hold up from lap to lap."""
    traces = traces_a + traces_b
    # both drivers count the same, however many laps each has
    average = (np.mean([t["speed"] for t in traces_a], 0) + np.mean([t["speed"] for t in traces_b], 0)) / 2
    parts = split(corners, grid, average, flat_out(corners, grid, traces))
    rows = []
    for label, start, end in parts:
        part = np.flatnonzero((grid >= start) & (grid <= end))
        facts = [[_measure(t, grid, part) for t in side] for side in (traces_a, traces_b)]
        rows.append({"label": label, "low": average[part].min(), "high": average[part].max(),
                     **{k: tuple(np.array([f[k] for f in side], float) for side in facts) for k in SMALLEST}})

    kinds = [("slow corners", [r for r in rows if r["low"] < SLOW_KMH]),
             ("medium-speed corners", [r for r in rows if SLOW_KMH <= r["low"] < FAST_KMH]),
             ("fast corners", [r for r in rows if r["low"] >= FAST_KMH])]
    looks = [(k, len(g) == 1 and g[0]["label"] or where, g) for where, g in kinds if g for k in ("brake", "slow", "power")]
    looks.append(("top", "the straights", [r for r in rows if r["high"] >= .9 * average.max()]))

    say = {"brake": lambda n, x, w: f"{n} brakes about {x:.0f} m later into {w}",
           "slow": lambda n, x, w: f"{n} carries about {x:.0f} km/h more through {w}",
           "power": lambda n, x, w: f"{n} is back to full throttle about {x:.0f} m earlier out of {w}",
           "top": lambda n, x, w: f"{n} reaches about {x:.0f} km/h more on {w}"}
    found, checked = [], []
    for what, where, group in looks:
        r = _versus([g[what] for g in group])
        if r is None:
            continue
        clear = abs(r["diff"]) >= max(SMALLEST[what], r["error"]) and r["laps"][0] >= SHOWN_ON * r["laps"][1]
        a_does_more = (r["diff"] > 0) != (what == "power")      # back to throttle sooner means a smaller distance
        checked.append({"what": what, "where": where, "corners": [g["label"] for g in group], "clear": bool(clear), "needed": float(max(SMALLEST[what], r["error"])),
                        "winner": "a" if a_does_more else "b", **r})
        if clear:
            found.append(checked[-1] | {"text": say[what](names[0 if a_does_more else 1], abs(r["diff"]), where) + "."})
    found.sort(key=lambda h: -abs(h["diff"]) / SMALLEST[h["what"]])
    return {"habits": found, "checked": checked}


def habits(source, session, a, b):
    if a == b:
        raise DataError("Pick two different drivers to look for habits.")
    info = (source.get("sessions", session_key=session) or [None])[0]
    if info is None:
        raise DataError("That session was not found.")
    meeting = (source.get("meetings", meeting_key=info["meeting_key"]) or [{}])[0]
    people = {d["driver_number"]: d for d in source.get("drivers", session_key=session)}
    names = {n: people.get(n, {}).get("name_acronym") or str(n) for n in (a, b)}
    with ThreadPoolExecutor(3) as pool:
        waiting = [pool.submit(extras, source, p, session) for p in ("race_control", "stints")]
        everyone = source.get("laps", session_key=session)
        control, stints = (w.result() or [] for w in waiting)
        circuit = source.circuit(meeting.get("circuit_info_url"))
    if not circuit or not circuit.get("x") or not circuit.get("corners"):
        raise DataError("There is no corner information for this circuit, so habits cannot be worked out.")

    def enough(n, laps):
        if len(laps) < FEWEST:
            raise DataError(f"{names[n]} has only {len(laps)} usable quick {'lap' if len(laps) == 1 else 'laps'} in this session. "
                            f"Habits need at least {FEWEST}. Try another session or driver.")
    deleted = deleted_laps(control, everyone)
    chosen = {n: quick_laps(everyone, n, deleted) for n in (a, b)}
    for n in (a, b):
        enough(n, chosen[n])
    laps = chosen[a] + chosen[b]
    placed = together(source, session, laps, names, np.column_stack([circuit["x"], circuit["y"]]))
    if placed is None:
        raise DataError("These laps could not be lined up on the track. Try another session.")
    line, start, grid, traces = placed
    used = {n: [(l, t) for l, t in zip(laps, traces) if t and l["driver_number"] == n] for n in (a, b)}
    for n in (a, b):
        enough(n, used[n])

    corners = [(c["number"], (line.project([c["trackPosition"]["x"], c["trackPosition"]["y"]]) - start) % line.length) for c in circuit["corners"]]
    tyres = {n: Counter((tyre_for(stints, n, l["lap_number"]) or {}).get("compound") for l, _ in used[n]).most_common(1)[0][0] for n in (a, b)}
    notes = []
    if all(tyres.values()) and tyres[a] != tyres[b]:
        notes.append(f"{names[a]}'s laps were mostly on {tyres[a]} tyres and {names[b]}'s on {tyres[b]}, which can look like a habit.")
    side = lambda n: {"number": n, "name": names[n], "laps": [{"lap": l["lap_number"], "time": l["lap_duration"]} for l, _ in used[n]]}
    teams = [people.get(n, {}).get("team_name") for n in (a, b)]
    return {"a": side(a), "b": side(b), "teammates": bool(teams[0]) and teams[0] == teams[1], "notes": notes,
            **find(corners, grid, [t for _, t in used[a]], [t for _, t in used[b]], [names[a], names[b]])}
