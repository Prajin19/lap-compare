"""Module 13: how good are the pit stop predictions?

Every stop of a finished race is predicted from what was known 5 seconds before the car went
in, and compared with its place 20 seconds after it came out.

    python -m lapcompare.accuracy 2025 2026      scores the races that are not scored yet
"""
import argparse
import json
import os
import random
from pathlib import Path
from statistics import median

from .live import RaceState
from .pitstop import SETTLE_S, earlier_cost, rejoin
from .season import finished
from .simulator import Simulator
from .source import DataError, Source

RESULTS = Path(__file__).parent / "accuracy.json"
ASK_S = 5               # how long before the pit lane the prediction is made
FLAT_S = 22             # the "same cost everywhere" guess
TUNED = (9126, 9947, 11436)     # races looked at while the predictor was built: they are not proof
UNUSED = ("weather", "overtakes")
SLOW_BY_S = 3


def score(source, session):
    """Every stop of one race: what was predicted, what happened, and why some cannot be judged."""
    sim, state = Simulator(source, session, skip=UNUSED), RaceState()
    if sim.missing:
        raise DataError(f"Could not be loaded: {', '.join(sim.missing)}.")
    state.pits.before = earlier_cost(source, source.get("sessions", session_key=session)[0])
    rows = sim.record(float("-inf"), float("inf"), every=True)
    pits = [(m.at, m.data["driver_number"], m.data["lane_duration"], m.data.get("lap_number")) for m in rows if m.topic == "v1/pit" and m.data.get("lane_duration")]
    moments = sorted([(out - lane - ASK_S, 0, i) for i, (out, _, lane, _) in enumerate(pits)] + [(out + SETTLE_S, 1, i) for i, (out, *_) in enumerate(pits)])
    asked, stops, left_out = {}, [], {}

    def leave(why):
        left_out[why] = left_out.get(why, 0) + 1

    def ask(i, when):
        car = pits[i][1]
        now = state.snapshot()
        order = [c for c in now["order"] if not c["out"]]
        find = lambda found: next((r for r in found if r["number"] == car), None)
        said = find(now["pit"]["rejoin"])
        if not said:
            return leave(now["pit"]["why"] or "gap")
        asked[i] = {"name": said["name"], "lap": pits[i][3], "asked": round(when - sim.start), "now": said["place"] - said["lost"], "running": len(order),
                    "said": said["place"], "flat": find(rejoin(order, FLAT_S))["place"], "source": now["pit"]["cost"]["source"], "cost": now["pit"]["cost"]["seconds"]}

    def see(i, when):
        if i not in asked:
            return
        out, car, lane, _ = pits[i]
        begin = out - lane - ASK_S
        if any(a < when and (b is None or b > begin) for a, b in state.slow):
            return leave("slow")
        order = [c["number"] for c in state.snapshot()["order"] if not c["out"]]
        if car not in order:
            return leave("stopped")
        others = sum(c != car and o - l < when and o > begin for o, c, l, _ in pits)
        stops.append(asked[i] | {"seen": round(when - sim.start), "was": order.index(car) + 1, "others": others, "key": (car, out)})

    def reach(until):
        while moments and moments[0][0] <= until:
            when, kind, i = moments.pop(0)
            state.now = max(state.now, when)
            (see if kind else ask)(i, when)

    for m in rows:
        reach(m.at)
        state.apply(m)
    reach(float("inf"))
    state.pits.settle(sim.end + 600, state.slow)
    for s in stops:
        took = state.pits.taken(*s.pop("key"))
        s["slow_by"] = None if took is None else round(took - s.pop("cost"), 1)
        s.pop("cost", None)
    rain = any((m.data.get("compound") or "").upper() in ("INTERMEDIATE", "WET") for m in rows if m.topic == "v1/stints")
    return {"rain": rain, "stops": stops, "left_out": left_out}


def _count(stops, guess="said"):
    off = [abs(s[guess] - s["was"]) for s in stops]
    return {"stops": len(off), "exact": sum(o == 0 for o in off), "near": sum(o <= 1 for o in off)}


def _add_usual(races):
    """Adds the guess that a car loses the usual number of places, going only by stops already seen."""
    before = []
    for r in races:
        for s in r["stops"]:
            here = [o["was"] - o["now"] for o in r["stops"] if o["seen"] <= s["asked"]]
            known = here if len(here) >= 3 or not before else before
            s["usual"] = min(s["running"], s["now"] + round(median(known))) if known else s["now"]
        before += [s["was"] - s["now"] for s in r["stops"]]


def _range(races):
    """Where 95 of 100 repeats of this check would put the share within one place, if other races had been drawn."""
    chance, counts, shares = random.Random(1), [_count(r["stops"]) for r in races], []
    for _ in range(2000):
        drawn = chance.choices(counts, k=len(counts))
        if total := sum(c["stops"] for c in drawn):
            shares.append(100 * sum(c["near"] for c in drawn) / total)
    shares.sort()
    return [round(shares[int(len(shares) * q)], 1) for q in (.025, .975)] if shares else None


def _why(s):
    if s["others"]:
        return f"{s['others']} other{'s' * (s['others'] > 1)} stopped at the same time"
    if s["slow_by"] is not None and s["slow_by"] >= SLOW_BY_S:
        return f"The stop took {s['slow_by']:.0f} s longer than usual"
    return "Not explained"


def summary(races):
    """Everything the accuracy page shows."""
    races = [r | {"stops": [dict(s) for s in r["stops"]]} for r in sorted(races, key=lambda r: r["date"])]
    if not any(r["stops"] for r in races):
        raise DataError("No races have been scored yet. Run: python -m lapcompare.accuracy 2025")
    _add_usual(races)
    fair, tuned = [r for r in races if r["session"] not in TUNED], [r for r in races if r["session"] in TUNED]
    every = lambda rs: [s for r in rs for s in r["stops"]]
    stops, left_out, errors = every(fair), {}, {}
    for r in fair:
        for why, n in r["left_out"].items():
            left_out[why] = left_out.get(why, 0) + n
    for s in stops:
        off = s["said"] - s["was"]
        errors[off] = errors.get(off, 0) + 1
    misses = [{"race": f"{r['name']} {r['year']}", "session": r["session"], "year": r["year"], "name": s["name"], "lap": s["lap"], "now": s["now"], "said": s["said"], "was": s["was"],
               "off": abs(s["said"] - s["was"]), "why": _why(s)} for r in fair for s in r["stops"] if abs(s["said"] - s["was"]) > 1]
    return {"all": _count(stops) | {"races": len(fair)}, "tuned": _count(every(tuned)) | {"races": len(tuned)}, "range": _range(fair),
            "guesses": [{"name": n} | _count(stops, k) for n, k in (("This predictor", "said"), (f"Every stop costs {FLAT_S} s", "flat"), ("Loses the usual number of places", "usual"), ("Stays in the same place", "now"))],
            "company": [{"name": n} | _count([s for s in stops if low <= s["others"] <= high]) for n, low, high in (("Nobody else stopping", 0, 0), ("1 or 2 others stopping", 1, 2), ("3 or more others stopping", 3, 99))],
            "weather": [{"name": n} | _count(every(r for r in fair if r["rain"] == wet)) for n, wet in (("Dry races", False), ("Races with rain", True))],
            "errors": {str(k): errors[k] for k in sorted(errors)}, "left_out": left_out,
            "reasons": {w: sum(m["why"].startswith(p) == yes and (yes or m["why"] == "Not explained") for m in misses) for w, p, yes in (("slow", "The stop", True), ("unexplained", "The stop", False))}
            | {"others": sum("stopped at the same time" in m["why"] for m in misses)},
            "misses": sorted(misses, key=lambda m: -m["off"])[:15], "missed": len(misses),
            "races": [{"session": r["session"], "name": r["name"], "year": r["year"], "rain": r["rain"], "tuned": r["session"] in TUNED} | _count(r["stops"]) | {"left_out": sum(r["left_out"].values())} for r in races]}


def report(file=None):
    file = file or RESULTS
    return summary(json.loads(file.read_text("utf-8")) if file.exists() else [])


def update(source, years, file=RESULTS, again=False, say=lambda text: None):
    """Scores the races of these seasons that are not in the file yet, saving after each one."""
    done = {r["session"]: r for r in (json.loads(file.read_text("utf-8")) if file.exists() else [])}
    for year in years:
        for s in finished(source, year):
            key = s["session_key"]
            if s["session_name"] != "Race" or (key in done and not again):
                continue
            name = s["event"].removesuffix(" Grand Prix")
            try:
                r = {"session": key, "name": name, "year": year, "date": s["date_start"]} | score(source, key)
            except DataError as e:
                say(f"{name} {year}: left out. {e}")
                continue
            done[key] = r
            c = _count(r["stops"])
            say(f"{name} {year}: {c['stops']} stops, {c['exact']} exact, {c['near']} within one place")
            part = file.with_suffix(".part")
            part.write_text(json.dumps(sorted(done.values(), key=lambda r: r["date"]), separators=(",", ":"), ensure_ascii=False), "utf-8")
            os.replace(part, file)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m lapcompare.accuracy", description="Score the pit stop predictions on finished races.")
    parser.add_argument("years", type=int, nargs="+", metavar="year")
    parser.add_argument("--again", action="store_true", help="score races again that are already done")
    a = parser.parse_args(argv)
    say = lambda text: print(text, flush=True)
    try:
        update(Source(Path(__file__).parent.parent / "data"), a.years, again=a.again, say=say)
        r = report()
        n = r["all"]
        say(f"\n{n['near']} of {n['stops']} stops in {n['races']} races within one place ({100 * n['near'] / n['stops']:.0f}%), {n['exact']} exact.")
    except DataError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
