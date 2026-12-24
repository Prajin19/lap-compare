"""Module 3: how fast tyres wore, once the effect of burning fuel is taken out.

Within one stint a tyre ages exactly as fast as fuel burns off, so one stint can
never tell the two apart. Different drivers stop on different laps, though, so the
whole field together can: at the same lap, tyres of many ages are on track.
"""
import numpy as np

SLICKS = {"soft", "medium", "hard"}
MIN_LAPS = 8            # clear laps needed before a stint gets a rate
FIT_LAPS = 6            # and before it helps estimate the fuel effect
FIELD_DRIVERS = 3       # drivers needed on a tyre before it gets a field average
FUEL_ERROR = 0.015      # s a lap; beyond this the field does not agree well enough
OUTLIER_S = 3.0
RESAMPLES = 30


def _clear_laps(d, slow):
    """(lap, tyre age, lap time) for each stint, without stops, lap 1 or cautions."""
    skip = slow | {1} | {s["lap"] + i for s in d["stops"] for i in (0, 1)}
    for s in d["stints"]:
        rows = [(n, s["age"] + n - s["start"], d["times"][n - 1])
                for n in range(s["start"], min(s["end"], len(d["times"])) + 1) if n not in skip and d["times"][n - 1]]
        if rows:
            usual = np.median([r[2] for r in rows])
            rows = [r for r in rows if abs(r[2] - usual) < OUTLIER_S]
        yield s, np.array(rows, float).reshape(-1, 3)


def _fit(stints):
    """Time gained per lap from fuel, and wear per lap for each tyre.

    Lap time = driver + tyre + wear x age - fuel x lap, solved for the whole field at
    once, with slow laps given less weight. Returns None when it cannot be solved.
    """
    drivers, tyres = (sorted({s[i] for s in stints}) for i in (0, 1))
    size = len(drivers) + 2 * len(tyres)
    blocks = []
    for driver, tyre, rows in stints:
        x = np.zeros((len(rows), size))
        x[:, drivers.index(driver)] = 1
        if tyres.index(tyre):
            x[:, len(drivers) + tyres.index(tyre) - 1] = 1
        x[:, len(drivers) + len(tyres) - 1 + tyres.index(tyre)] = rows[:, 1]
        x[:, -1] = rows[:, 0]
        blocks.append(x)
    x, y = np.vstack(blocks), np.concatenate([s[2][:, 2] for s in stints])
    if np.linalg.matrix_rank(x) < size:
        return None
    weight = np.ones(len(y))
    for _ in range(10):
        wx = x * weight[:, None]
        answer = np.linalg.solve(wx.T @ x, wx.T @ y)
        off = np.abs(y - x @ answer)
        limit = 2.2 * np.median(off) + 1e-9
        weight = np.minimum(1, limit / np.maximum(off, 1e-9))
    return -answer[-1], dict(zip(tyres, answer[len(drivers) + len(tyres) - 1:-1]))


def _spread(stints):
    """How much the answer moves when the field is redrawn, driver by driver."""
    by_driver = {}
    for s in stints:
        by_driver.setdefault(s[0], []).append(s)
    pool, draw, fits = list(by_driver.values()), np.random.default_rng(0), []
    for _ in range(RESAMPLES):
        picks = draw.integers(len(pool), size=len(pool))
        got = _fit([(i, tyre, rows) for i, p in enumerate(picks) for _, tyre, rows in pool[p]])
        if got:
            fits.append(got)
    if len(fits) < RESAMPLES / 2:
        return np.inf, {}
    tyres = {t for f in fits for t in f[1]}
    return np.std([f[0] for f in fits]), {t: np.std([f[1][t] for f in fits if t in f[1]]) for t in tyres}


def _slope(age, time):
    """Middle slope between all pairs of laps, and twice its standard error."""
    i, j = np.triu_indices(len(age), 1)
    apart = age[j] - age[i]
    slope = np.median((time[j] - time[i])[apart > 0] / apart[apart > 0])
    level = np.median(time - slope * age)
    off = time - level - slope * age
    # neighbouring laps share traffic, so they count for less than independent laps
    linked = np.clip(np.sum(off[1:] * off[:-1]) / max(np.sum(off**2), 1e-9), 0, .8)
    scatter = 1.48 * np.median(np.abs(off)) * np.sqrt((1 + linked) / (1 - linked))
    return slope, level, 2 * scatter / np.sqrt(np.sum((age - age.mean()) ** 2))


def _none(reason):
    return {"fuel": None, "reason": reason, "stints": [], "compounds": [], "story": []}


def wear(drivers, cautions, total, a, b):
    """Tyre wear for drivers `a` and `b`, using every driver to estimate the fuel effect."""
    if any(s["compound"] in ("intermediate", "wet") for d in drivers for s in d["stints"]):
        return _none("Tyre wear is not estimated for a race with wet tyres, because the track changes faster than the tyres do.")
    slow = {n for c in cautions for n in range(c["start"], c["end"] + 2)}
    clear = {d["number"]: list(_clear_laps(d, slow)) for d in drivers}
    field = [(n, s["compound"], rows) for n, stints in clear.items() for s, rows in stints
             if s["compound"] in SLICKS and len(rows) >= FIT_LAPS]
    fitted = _fit(field) if len(field) >= 4 else None
    if fitted is None:
        return _none("Tyre wear cannot be estimated here: the stints were too few or too alike to separate wear from fuel.")
    fuel, rates = fitted
    fuel_error, rate_errors = _spread(field)
    if fuel_error > FUEL_ERROR or fuel < -FUEL_ERROR:
        return _none("Tyre wear cannot be estimated here: the field's stints do not agree well enough on the effect of fuel.")

    names = {d["number"]: d["name"] for d in drivers}
    stints = []
    for n in (a, b):
        for s, rows in clear[n]:
            if s["compound"] not in SLICKS:
                continue
            lap, age, time = rows.T
            level = time - fuel * (total - lap)      # as if every lap had the fuel load of the last one
            out = {"driver": n, "compound": s["compound"], "start": s["start"], "end": s["end"], "rate": None, "error": None, "line": None,
                   "points": [{"lap": int(l), "age": int(g), "time": round(float(t), 3), "level": round(float(v), 3)} for l, g, t, v in zip(lap, age, time, level)]}
            if len(rows) >= MIN_LAPS:
                rate, base, error = _slope(age, level)
                out |= {"rate": round(float(rate), 4), "error": round(float(np.hypot(error, 2 * fuel_error)), 4),
                        "line": [[float(g), round(float(base + rate * g), 3)] for g in (age.min(), age.max())]}
            stints.append(out)

    story = []
    for tyre in ("soft", "medium", "hard"):
        best = [max((s for s in stints if s["driver"] == n and s["compound"] == tyre and s["rate"] is not None),
                    key=lambda s: len(s["points"]), default=None) for n in (a, b)]
        if all(best):
            more, less = sorted(best, key=lambda s: -s["rate"])
            if more["rate"] - less["rate"] > np.hypot(more["error"], less["error"]):
                story.append(f"{names[more['driver']]} lost time faster than {names[less['driver']]} on {tyre} tyres: "
                             f"about {more['rate']:.2f} s a lap against {max(less['rate'], 0):.2f} s.")
    return {"fuel": {"per_lap": round(float(fuel), 4), "error": round(float(2 * fuel_error), 4)}, "reason": None, "stints": stints, "story": story,
            "compounds": [{"compound": t, "rate": round(float(rates[t]), 4), "error": round(float(2 * rate_errors.get(t, 0)), 4)}
                          for t in ("soft", "medium", "hard") if len({f[0] for f in field if f[1] == t}) >= FIELD_DRIVERS]}
