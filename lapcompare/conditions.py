"""Module 1: was the lap allowed to stand, on which tyres, and in what weather."""
import re
from collections import Counter
from datetime import datetime
from statistics import median

DELETED = re.compile(r"CAR (\d+) .*?(?:TIME (\d+):(\d+\.\d+)|LAP) DELETED(?:.*? LAP (\d+))?")
REINSTATED = re.compile(r"CAR (\d+) .*?LAP (\d+) .*REINSTATED")
OLDER_LAPS, HOTTER_C, WEATHER_S, DROPOUT_C = 3, 3, 600, 10


def deleted_laps(messages, laps):
    """{(driver number, lap number)} the stewards deleted and did not give back.

    The lap time identifies the lap. The number in the message is often one higher
    than in the lap data, so it is only used with the offset seen in this session.
    """
    times = {}
    for l in laps:
        if l.get("lap_duration"):
            times.setdefault(l["driver_number"], []).append((l["lap_number"], l["lap_duration"]))

    found, untimed, offsets = {}, [], Counter()   # found: (driver, stated lap) -> lap
    gone = set()
    texts = [m.get("message") or "" for m in messages]
    for text in texts:
        m = DELETED.search(text)
        if not m:
            continue
        driver, stated = int(m[1]), int(m[4]) if m[4] else None
        if not m[2]:
            if stated is not None:
                untimed.append((driver, stated))
            continue
        seconds = int(m[2]) * 60 + float(m[3])
        same = [n for n, t in times.get(driver, []) if abs(t - seconds) < 0.0015]
        if same:
            lap = min(same, key=lambda n: abs(n - (stated or n)))
            gone.add((driver, lap))
            if stated is not None:
                offsets[stated - lap] += 1
                found[driver, stated] = lap
    if offsets:
        offset = offsets.most_common(1)[0][0]
        for driver, stated in untimed:
            found[driver, stated] = stated - offset
            gone.add((driver, stated - offset))
    for text in texts:
        m = REINSTATED.search(text)
        if m:
            gone.discard((int(m[1]), found.get((int(m[1]), int(m[2])))))
    return gone


def tyre_for(stints, driver, lap):
    """Tyre type and its age in laps when this lap began, or None."""
    for s in reversed(stints):
        if s["driver_number"] == driver and s["lap_start"] <= lap <= (s.get("lap_end") or lap):
            if not s.get("compound") or s["compound"] == "UNKNOWN":
                return None
            return {"compound": s["compound"].lower(), "age": (s.get("tyre_age_at_start") or 0) + lap - s["lap_start"]}
    return None


def weather_at(rows, when):
    moment = datetime.fromisoformat(when)
    away = lambda r: abs((datetime.fromisoformat(r["date"]) - moment).total_seconds())
    rows = [r for r in rows if r.get("track_temperature") is not None]
    around = sorted(rows, key=away)[:7]
    if around:  # the track sensor drops out now and then and reports 0 °C
        usual = median(r["track_temperature"] for r in around)
        around = [r for r in around if abs(r["track_temperature"] - usual) <= DROPOUT_C]
    nearest = min(around, key=away, default=None)
    if nearest is None or away(nearest) > WEATHER_S:
        return None
    return {"track": nearest["track_temperature"], "air": nearest.get("air_temperature"), "rain": bool(nearest.get("rainfall"))}


def differences(names, tyres, weather):
    """Reasons the two laps are not like for like."""
    out = []
    if all(tyres):
        a, b = tyres
        if a["compound"] != b["compound"]:
            out.append(f"{names[0]} was on {a['compound']} tyres and {names[1]} on {b['compound']}")
        if abs(a["age"] - b["age"]) >= OLDER_LAPS:
            out.append(f"{names[a['age'] < b['age']]}'s tyres were {abs(a['age'] - b['age'])} laps older")
    if all(weather):
        a, b = weather
        if a["rain"] != b["rain"]:
            out.append(f"it was raining for {names[b['rain']]} only")
        if abs(a["track"] - b["track"]) >= HOTTER_C:
            out.append(f"the track was {abs(a['track'] - b['track']):.0f} °C hotter for {names[a['track'] < b['track']]}")
    return out
