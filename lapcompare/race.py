"""Module 2: how a race unfolded, lap by lap."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from statistics import median

from .compare import extras
from .source import DataError
from .wear import wear

NEEDED = ("drivers", "laps", "session_result")
OPTIONAL = ("stints", "pit", "position", "overtakes", "race_control")
STOP_LAPS = 6       # stops further apart than this are not the same round of stops
PACE_LAPS = 5       # fewer clear laps than this say nothing about pace
PACE_S = 0.05


def _clock(row):
    return datetime.fromisoformat(row["date_start"]).timestamp()


def line_times(laps, results):
    """Race time at the end of every lap, for each driver, and any time penalties.

    Lap times are added up, then shifted to agree with the official finishing time.
    A mismatch far from everyone else's is a penalty added after the flag.
    """
    ends = {}
    for r in results:
        d, total, ends[r["driver_number"]] = r["driver_number"], 0.0, []
        for n in range(1, (r.get("number_of_laps") or 0) + 1):
            lap, after = laps.get((d, n)), laps.get((d, n + 1))
            if lap is None:
                break
            time = lap.get("lap_duration")
            if not time and after and lap.get("date_start") and after.get("date_start"):
                time = _clock(after) - _clock(lap)
            if not time:
                break
            total += time
            ends[d].append(total)
    over = {r["driver_number"]: ends[r["driver_number"]][-1] - r["duration"] for r in results
            if r.get("duration") and len(ends[r["driver_number"]]) == r["number_of_laps"]}
    usual = median(over.values()) if over else 0.0
    penalties = {}
    for d in ends:
        own = over.get(d, usual)
        if abs(own - usual) > 1:
            if usual - own > 1:
                penalties[d] = round(usual - own)
            own = usual
        ends[d] = [t - own for t in ends[d]]
    return ends, penalties


def caution(messages, last):
    """Laps run under a safety car, virtual safety car or red flag."""
    out, running = [], None
    for m in messages:
        text, lap = (m.get("message") or "").upper(), m.get("lap_number")
        if lap is None:
            continue
        if m.get("flag") == "RED":
            out.append({"kind": "Red flag", "start": lap, "end": lap})
        if m.get("category") != "SafetyCar":
            continue
        if "DEPLOYED" in text:
            kind = "Virtual safety car" if "VSC" in text or "VIRTUAL" in text else "Safety car"
            if running:
                running["end"] = max(lap, running["start"])
            running = {"kind": kind, "start": lap, "end": last}
            out.append(running)
        elif running and ("ENDING" in text or "IN THIS LAP" in text):
            running["end"] = max(lap, running["start"])
            running = None
    return out


def _passes(overtakes, laps, stops):
    """Places gained on track. The feed also lists places gained while a car is stopping."""
    out = []
    starts = {}
    for (d, n), l in laps.items():
        if l.get("date_start"):
            starts.setdefault(d, []).append((_clock(l), n))
    for o in overtakes:
        by, on, moment = o["overtaking_driver_number"], o["overtaken_driver_number"], datetime.fromisoformat(o["date"]).timestamp()
        lap = lambda d: max((n for t, n in starts.get(d, []) if t <= moment), default=0)
        mine, theirs = lap(by), lap(on)
        if mine < 2 or {theirs, theirs - 1} & stops.get(on, {}).keys():
            continue
        out.append({"lap": mine, "by": by, "on": on})
    return out


def _story(a, b, names, ends, laps, stops, passes, cautions, results, penalties):
    """Sentences about two drivers, each one backed by the numbers."""
    story = []
    ea, eb = ends[a], ends[b]
    both = min(len(ea), len(eb))
    if both:
        front, back = (a, b) if ea[both - 1] <= eb[both - 1] else (b, a)
        lead = [ends[front][i] < ends[back][i] for i in range(both)]
        since = next((i + 2 for i in range(both - 1, -1, -1) if not lead[i]), 1)
        level = results[a].get("number_of_laps") == results[b].get("number_of_laps")
        if level and front != a:
            why = f", but a {penalties[front]} s penalty put {names[a]} ahead" if front in penalties else ", but the official result puts " + names[a] + " ahead"
            story.append(f"{names[front]} crossed the line first{why}.")
        if since == 1:
            story.append(f"{names[front]} was ahead of {names[back]} at the end of every lap.")
        elif since <= both:
            mine = max((n for n in stops.get(front, {}) if n <= since), default=None)
            theirs = max((n for n in stops.get(back, {}) if n <= since), default=None)
            if any(p["by"] == front and p["on"] == back and p["lap"] in (since, since - 1) for p in passes):
                how = ", with a pass on track"
            elif theirs in (since, since - 1):
                early = theirs - mine if mine else 0
                how = (f", having stopped {early} {'lap' if early == 1 else 'laps'} earlier" if 0 < early <= STOP_LAPS
                       else f", when {names[back]} stopped")
            else:
                how = ""
            story.append(f"{names[front]} got ahead for good on lap {since}{how}.")
    slow = {n for c in cautions for n in range(c["start"], c["end"] + 2)}
    def clear(d):
        skip = slow | {1} | {n + i for n in stops.get(d, {}) for i in (0, 1)}
        return {n: laps[d, n]["lap_duration"] for n in range(1, len(ends[d]) + 1) if n not in skip and laps[d, n].get("lap_duration")}
    ca, cb = clear(a), clear(b)
    shared = sorted(ca.keys() & cb.keys())
    if len(shared) >= PACE_LAPS:
        faster = median(cb[n] - ca[n] for n in shared)
        story.append("On clear laps their typical pace was the same." if abs(faster) < PACE_S else
                     f"On clear laps {names[a if faster > 0 else b]} was typically {abs(faster):.2f} s a lap faster.")
    count = [len(stops.get(d, {})) for d in (a, b)]
    lost = [sum(stops.get(d, {}).values()) for d in (a, b)]
    if count[0] != count[1]:
        word = lambda n: f"{n} {'stop' if n == 1 else 'stops'}"
        story.append(f"{names[a]} made {word(count[0])} and {names[b]} {word(count[1])}.")
    elif count[0] and abs(lost[0] - lost[1]) >= 0.5:
        quick = a if lost[0] < lost[1] else b
        story.append(f"{names[quick]} spent {abs(lost[0] - lost[1]):.1f} s less in the pit lane.")
    return story


def _headline(a, b, names, results):
    ra, rb = results[a], results[b]
    gone = [d for d in (a, b) if results[d].get("dnf") or results[d].get("dns") or results[d].get("dsq")]
    laps = lambda n: f"{n} {'lap' if n == 1 else 'laps'}"
    if len(gone) == 2:
        return f"Neither {names[a]} nor {names[b]} finished"
    if gone:
        d = gone[0]
        other = b if d == a else a
        end = ("was disqualified" if results[d].get("dsq") else "did not start" if results[d].get("dns")
               else f"retired after {laps(results[d].get('number_of_laps') or 0)}")
        return f"{names[other]} finished; {names[d]} {end}"
    if ra.get("duration") and rb.get("duration"):
        return f"{names[a]} beat {names[b]} by {abs(rb['duration'] - ra['duration']):.3f} s"
    behind = (ra.get("number_of_laps") or 0) - (rb.get("number_of_laps") or 0)
    return f"{names[a]} beat {names[b]}" + (f" by {laps(behind)}" if behind > 0 else "")


def race(source, session, a=None, b=None):
    info = (source.get("sessions", session_key=session) or [None])[0]
    if info is None:
        raise DataError("That session was not found.")
    if info["session_name"] not in ("Race", "Sprint"):
        raise DataError("Pick a race or sprint to see the race view.")
    if a is not None and a == b:
        raise DataError("Pick two different drivers.")
    with ThreadPoolExecutor(3) as pool:
        more = {p: pool.submit(extras, source, p, session) for p in OPTIONAL}
        must = {p: pool.submit(source.get, p, session_key=session) for p in NEEDED}
        must = {p: f.result() for p, f in must.items()}
        more = {p: f.result() for p, f in more.items()}
    if not must["session_result"] or not must["laps"]:
        raise DataError("There is no result for this race yet. Pick another race.")

    results = {r["driver_number"]: r for r in must["session_result"]}
    order = sorted(results, key=lambda d: (results[d].get("position") or 99, -(results[d].get("number_of_laps") or 0)))
    names = {d: str(d) for d in order} | {p["driver_number"]: p.get("name_acronym") or str(p["driver_number"]) for p in must["drivers"]}
    a = a if a in results else next(d for d in order if d != b)
    b = b if b in results else next(d for d in order if d != a)
    first, second = sorted((a, b), key=order.index)

    laps = {(l["driver_number"], l["lap_number"]): l for l in must["laps"]}
    ends, penalties = line_times(laps, must["session_result"])
    total = max(map(len, ends.values()))
    leader = ends[order[0]]
    ranks = [sorted((d for d in order if len(ends[d]) > i), key=lambda d: ends[d][i]) for i in range(total)]

    stops = {}
    for p in more["pit"] or []:
        if p["lap_number"] <= len(ends.get(p["driver_number"], [])):
            stops.setdefault(p["driver_number"], {})[p["lap_number"]] = p.get("lane_duration") or p.get("pit_duration") or 0
    grid = {}
    for p in sorted(more["position"] or [], key=lambda p: p["date"]):
        grid.setdefault(p["driver_number"], p["position"])
    cautions = caution(more["race_control"] or [], total)
    passes = _passes(more["overtakes"] or [], laps, stops)

    def stints(d):
        return [{"start": s["lap_start"], "end": min(s.get("lap_end") or total, len(ends[d])), "compound": (s.get("compound") or "unknown").lower(),
                 "age": s.get("tyre_age_at_start") or 0}
                for s in more["stints"] or [] if s["driver_number"] == d and s.get("lap_start") and s["lap_start"] <= len(ends[d])]

    def status(d):
        r = results[d]
        return "disqualified" if r.get("dsq") else "did not start" if r.get("dns") else "retired" if r.get("dnf") else None

    missing = [what for what, key in (("Tyres", "stints"), ("Pit stops", "pit"), ("Overtakes", "overtakes"), ("Safety cars", "race_control")) if more[key] is None]
    meeting = (source.get("meetings", meeting_key=info["meeting_key"]) or [{}])[0]
    drivers = [{
        "number": d, "name": names[d], "position": results[d].get("position"), "status": status(d), "grid": grid.get(d),
        "penalty": penalties.get(d), "stints": stints(d), "stops": [{"lap": n, "time": t} for n, t in sorted(stops.get(d, {}).items())],
        "gap": [round(t - leader[i], 3) for i, t in enumerate(ends[d]) if i < len(leader)],
        "positions": [ranks[i].index(d) + 1 for i in range(len(ends[d]))],
        "times": [laps[d, i + 1].get("lap_duration") for i in range(len(ends[d]))],
    } for d in order]
    return {
        "title": f"{info.get('year')} {meeting.get('meeting_name', '')}, {info['session_name']}",
        "laps": total, "a": a, "b": b,
        "headline": _headline(first, second, names, results),
        "story": _story(first, second, names, ends, laps, stops, passes, cautions, results, penalties),
        "cautions": cautions, "passes": [p for p in passes if {p["by"], p["on"]} & {a, b}],
        "drivers": drivers, "wear": wear(drivers, cautions, total, a, b),
        "notes": [f"{' and '.join(missing)} could not be loaded, so they are not shown."] if missing else [],
    }
