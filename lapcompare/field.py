"""Module 5: everyone's qualifying, by sector and by part."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .compare import extras
from .conditions import deleted_laps
from .source import DataError

SECTORS = [f"duration_sector_{i}" for i in (1, 2, 3)]
SAME_S = 0.0015


def is_qualifying(name):
    return "Qualifying" in name or "Shootout" in name


def _part_starts(messages):
    """When each part first got under way, e.g. {1: ..., 2: ..., 3: ...}."""
    starts = {}
    for m in messages:
        part = m.get("qualifying_phase")
        if part and "SESSION STARTED" in (m.get("message") or "").upper():
            when = datetime.fromisoformat(m["date"])
            starts[part] = min(when, starts.get(part, when))
    return starts


def _split(laps, starts):
    """{(driver, part): laps in order}, by when each lap began."""
    out = {}
    for l in sorted(laps, key=lambda l: l["lap_number"]):
        if l.get("date_start"):
            began = datetime.fromisoformat(l["date_start"])
            part = max((p for p, s in starts.items() if s <= began), default=None)
            if part:
                out.setdefault((l["driver_number"], part), []).append(l)
    return out


def _counted(laps, time, deleted):
    """The lap that set an official time."""
    same = [l for l in laps if l.get("lap_duration") and abs(l["lap_duration"] - time) < SAME_S]
    return min(same, key=lambda l: (l["driver_number"], l["lap_number"]) in deleted, default=None)


def _ideal(laps, best, time, deleted):
    """The three best sectors of one part added together.

    Left out: deleted laps, laps quicker than the official best (they cannot have
    counted), laps out of the pits, and final sectors that ended in the pits.
    """
    found = [[], [], []]
    for l, after in zip(laps, laps[1:] + [None]):
        quicker = l.get("lap_duration") and l["lap_duration"] < time - SAME_S
        if (l["driver_number"], l["lap_number"]) in deleted and l is not best or quicker or l.get("is_pit_out_lap"):
            continue
        to_pits = l is not best and (after is None or after.get("is_pit_out_lap"))
        for i, name in enumerate(SECTORS[:2] if to_pits else SECTORS):
            if l.get(name):
                found[i].append(l[name])
    return min(time, round(sum(map(min, found)), 3)) if all(found) else None


def _story(drivers, parts):
    out = []
    timed = [d for d in drivers if d["position"] and d["time"]]
    pole, second = timed[0], timed[1] if len(timed) > 1 else None
    if second and second["part"] == pole["part"] and second["sectors"] and max(second["sectors"]) > 0:
        worst = max(range(3), key=lambda i: second["sectors"][i])
        out.append(f"{second['name']} lost the most to {pole['name']} in sector {worst + 1}: {second['sectors'][worst]:.3f} s.")
    label = {p["part"]: p["label"] for p in parts}
    beat = [d for d in timed[1:] if d["part"] == pole["part"] and d["ideal"] and d["ideal"] < pole["time"]]
    if beat:
        d = min(beat, key=lambda d: d["ideal"])
        out.append(f"{d['name']}'s three best {label[d['part']]} sectors add up to {pole['time'] - d['ideal']:.3f} s less than {pole['name']}'s pole lap.")
    for i, p in enumerate(parts[:-1]):
        missed = [d for d in drivers if d["times"][i] and (d["times"][i]["margin"] or 0) < 0]
        if missed:
            d = max(missed, key=lambda d: d["times"][i]["margin"])
            out.append(f"{d['name']} missed {parts[i + 1]['label']} by {-d['times'][i]['margin']:.3f} s.")
    return out


def field(source, session):
    info = (source.get("sessions", session_key=session) or [None])[0]
    if info is None:
        raise DataError("That session was not found.")
    if not is_qualifying(info["session_name"]):
        raise DataError("Pick a qualifying session.")
    meeting = (source.get("meetings", meeting_key=info["meeting_key"]) or [{}])[0]
    with ThreadPoolExecutor(3) as pool:
        control = pool.submit(extras, source, "race_control", session)
        people, laps, results = (f.result() for f in [pool.submit(source.get, p, session_key=session) for p in ("drivers", "laps", "session_result")])
        control = control.result() or []
    results = [r for r in results if isinstance(r.get("duration"), list) and len(r["duration"]) == 3]
    if not any(t for r in results for t in r["duration"]):
        raise DataError("There is no result for this qualifying session yet. Pick another one.")

    names = {d["driver_number"]: d.get("name_acronym") or str(d["driver_number"]) for d in people}
    deleted, starts = deleted_laps(control, laps), _part_starts(control)
    split = _split(laps, starts)
    known = all(p in starts for p in (1, 2, 3) if any(r["duration"][p - 1] for r in results))
    own = {}
    for l in laps:
        own.setdefault(l["driver_number"], []).append(l)

    prefix = "SQ" if info["session_name"].startswith("Sprint") else "Q"
    order = {i: sorted(r["duration"][i] for r in results if r["duration"][i]) for i in range(3)}
    through = [16 if len(results) > 20 else 15, 10, None]
    parts = [{"part": i + 1, "label": f"{prefix}{i + 1}", "through": through[i]} for i in range(3)]

    def margin(i, time):
        """Seconds inside (+) or outside (-) the times that went through."""
        n = through[i]
        if n is None or len(order[i]) <= n:
            return None
        inside = time <= order[i][n - 1]
        return round((order[i][n] if inside else order[i][n - 1]) - time, 3)

    results.sort(key=lambda r: (r.get("position") is None, r.get("position") or 0))
    drivers = []
    for r in results:
        n, times = r["driver_number"], r["duration"]
        last = max((i for i in range(3) if times[i]), default=None)
        out = {"number": n, "name": names.get(n, str(n)), "position": r.get("position"), "part": None, "time": None, "lap": None, "gap": None,
               "sectors": None, "ideal": None, "lost": None, "would": None, "note": None,
               "times": [{"time": t, "margin": margin(i, t)} if t else None for i, t in enumerate(times)]}
        drivers.append(out)
        if last is None:
            out["note"] = "No time"
        else:
            time, pool = times[last], split.get((n, last + 1), []) if known else own.get(n, [])
            best = _counted(pool, time, deleted)
            out |= {"part": last + 1, "time": time, "lap": best and best["lap_number"], "_best": best}
            went_on = last < 2 and time <= order[last][min(through[last], len(order[last])) - 1]
            if went_on:
                out["note"] = f"No time in {parts[last + 1]['label']}"
            out["ideal"] = _ideal(pool, best, time, deleted) if known else None
            if out["ideal"]:
                out["lost"] = round(time - out["ideal"], 3)
                quicker = sum(x["duration"][last] < out["ideal"] for x in results if x is not r and x["duration"][last] and x.get("position"))
                if out["position"] and not went_on and quicker + 1 < out["position"]:
                    goes = last < 2 and quicker < through[last]
                    out["would"] = {"place": None if goes else quicker + 1, "through": goes}
        if r.get("dsq"):
            out["note"] = "Disqualified"
        elif out["time"] and not out["position"]:
            out["note"] = "Not classified"

    pole = next(d for d in drivers if d["time"])
    for d in drivers:
        best = d.pop("_best", None)
        if d["time"]:
            d["gap"] = round(d["time"] - pole["time"], 3)
            d["_s"] = [best.get(s) for s in SECTORS] if best else None
    top = pole["_s"]
    for d in drivers:
        s = d.pop("_s", None)
        if s and top and all(s) and all(top):
            d["sectors"] = [round(x - y, 3) for x, y in zip(s, top)]

    rivals = [d for d in drivers[1:] if d["position"] and d["part"] == pole["part"]]
    return {"title": f"{info.get('year')} {meeting.get('meeting_name', '')}, {info['session_name']}",
            "headline": f"{pole['name']} took pole" + (f" by {rivals[0]['gap']:.3f} s" if rivals else ""),
            "story": _story(drivers, parts), "parts": parts, "drivers": drivers,
            "notes": [] if known else ["The start of each part could not be loaded, so ideal laps are not shown."]}
