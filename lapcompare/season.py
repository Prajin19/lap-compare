"""Module 7: how teammates compare in qualifying across a season."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from statistics import median

from .source import DataError

ENOUGH = 5      # weekends together, and at least half the season, to be called the closest or furthest apart


def finished(source, year):
    """Sessions of a season that are over, each with its event's name, in order."""
    if year < 2023:
        raise DataError("Free data starts in 2023. Pick a later season.")
    done = datetime.now(timezone.utc) - timedelta(hours=2)
    places = {m["meeting_key"]: m["meeting_name"] for m in source.get("meetings", 43200, year=year)}
    return [s | {"event": places.get(s["meeting_key"], s["location"])} for s in source.get("sessions", 43200, year=year)
            if not s.get("is_cancelled") and datetime.fromisoformat(s["date_end"]) < done]


def _entries(results, people):
    """{team: [driver entry, ...]} for one session, for drivers who are in the results."""
    known, teams = {p["driver_number"]: p for p in people}, {}
    for r in results:
        p = known.get(r["driver_number"])
        if not p or not p.get("team_name"):
            continue
        name = p.get("name_acronym") or str(p["driver_number"])
        times = r["duration"] if isinstance(r.get("duration"), list) else []
        why = "was disqualified" if r.get("dsq") else "set no time" if not any(times) else "was not classified" if not r.get("position") else None
        # car numbers can change, so a person is known by name
        teams.setdefault(p["team_name"], []).append({"who": (p.get("full_name") or name).upper(), "name": name, "times": times, "position": r.get("position"), "why": why})
    return teams


def _typical(rounds):
    return median(r["gap"] for r in rounds)


def _pair(team, names, rounds, left_out):
    """One pair of teammates, turned round so that the driver ahead more often is A."""
    wins = [sum(r["winner"] == s for r in rounds) for s in "ab"]
    if wins[1] > wins[0] or (wins[0] == wins[1] and rounds and _typical(rounds) < 0):
        names, wins = names[::-1], wins[::-1]
        rounds = [r | {"gap": -r["gap"], "winner": "b" if r["winner"] == "a" else "a", "times": r["times"][::-1]} for r in rounds]
    return {"team": team, "a": {"name": names[0], "wins": wins[0]}, "b": {"name": names[1], "wins": wins[1]},
            "gap": round(_typical(rounds), 3) if rounds else None, "rounds": rounds, "left_out": left_out}


def season(source, year):
    sessions = sorted((s for s in finished(source, year) if s["session_name"] == "Qualifying"), key=lambda s: s["date_start"])
    if not sessions:
        raise DataError("No qualifying session has finished in this season yet. Pick an earlier season.")

    def load(job):
        path, key = job
        try:
            return source.get(path, session_key=key)
        except DataError:
            return None
    jobs = [(p, s["session_key"]) for s in sessions for p in ("session_result", "drivers")]
    with ThreadPoolExecutor(6) as pool:
        rows = dict(zip(jobs, pool.map(load, jobs)))

    pairs, best, failed, waiting = {}, {}, [], []
    events = [s["event"].removesuffix(" Grand Prix") for s in sessions]
    for i, s in enumerate(sessions):
        results, people = rows["session_result", s["session_key"]], rows["drivers", s["session_key"]]
        if not results or not people:
            (failed if results is None or people is None else waiting).append(events[i])
            continue
        for team, cars in _entries(results, people).items():
            places = [c["position"] for c in cars if c["position"]]
            if places:
                best.setdefault(team, []).append(min(places))
            if len(cars) != 2:
                continue
            a, b = sorted(cars, key=lambda c: c["who"])
            pair = pairs.setdefault((team, a["who"], b["who"]), {"names": [a["name"], b["name"]], "rounds": [], "left_out": []})
            shared = [j for j, (x, y) in enumerate(zip(a["times"], b["times"])) if x and y]
            why = [f"{c['name']} {c['why']}" for c in (a, b) if c["why"]]
            if why or not shared:
                pair["left_out"].append({"round": i, "event": events[i], "why": " and ".join(why) or "they shared no part"})
                continue
            x, y = a["times"][shared[-1]], b["times"][shared[-1]]
            ahead = x < y if x != y else a["position"] < b["position"]
            pair["rounds"].append({"round": i, "event": events[i], "session": s["session_key"], "part": f"Q{shared[-1] + 1}",
                                   "gap": round(y - x, 3), "winner": "a" if ahead else "b", "times": [x, y],
                                   # quicker in the last part they shared, but the other went on to a better place
                                   "placed_lower": ahead != (a["position"] < b["position"])})
    if len(failed) == len(sessions) or not pairs:
        raise DataError("This season could not be loaded. Try again in a minute.")

    out = [_pair(team, p["names"], p["rounds"], p["left_out"]) for (team, *_), p in pairs.items()]
    out.sort(key=lambda p: (median(best.get(p["team"], [99])), p["team"], -len(p["rounds"]) - len(p["left_out"])))

    story, headline = [], f"Teammates in {year} qualifying"
    ranked = sorted((p for p in out if len(p["rounds"]) >= max(ENOUGH, len(sessions) / 2)), key=lambda p: abs(p["gap"]))
    score = lambda p: (f"{p['a']['name']} was ahead {p['a']['wins']}–{p['b']['wins']}." if p["a"]["wins"] > p["b"]["wins"]
                       else f"They finished level at {p['a']['wins']}–{p['b']['wins']}.")
    if ranked:
        p = ranked[0]
        headline = f"{p['a']['name']} and {p['b']['name']} were the closest teammates"
        story.append(f"{p['a']['name']} and {p['b']['name']} were typically {abs(p['gap']):.3f} s apart. {score(p)}")
    if len(ranked) > 1:
        p = ranked[-1]
        story.append(f"{p['a']['name']} and {p['b']['name']} had the biggest gap, typically {abs(p['gap']):.3f} s. {score(p)}")
    notes = []
    odd = [f"{r['event']} ({p['b' if r['winner'] == 'a' else 'a']['name']} placed above {p[r['winner']]['name']})" for p in out for r in p["rounds"] if r["placed_lower"]]
    if odd:
        notes.append("Scores can differ from ones based on finishing places. On these weekends the driver who was slower here was placed higher, "
                     f"usually because the quicker one then set no time in the next part: {', '.join(odd)}.")
    if failed:
        notes.append(f"Could not be loaded, so not counted: {', '.join(failed)}. Show the season again to retry.")
    if waiting:
        notes.append(f"No result published yet: {', '.join(waiting)}.")
    return {"title": f"{year} season, qualifying", "headline": headline, "story": story, "rounds": events, "pairs": out, "notes": notes}
