"""Module 9: play a finished race as if it were live.

Messages have the shape of OpenF1's live stream: a topic such as "v1/laps", and a row
with two extra fields. `_id` always rises, and rows sharing a `_key` are updates of the
same thing. Nothing is sent before it could have been known at the time.

    python -m lapcompare.simulator 2026 "abu dhabi" --lap 10 --speed 20
"""
import argparse
import sys
import threading
import time
import unicodedata
from bisect import bisect_right
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone

from .source import DataError, Source

BEFORE_S = 60       # how long before the race the replay begins
WINDOW_S = 300      # car positions are loaded this much at a time
DATED = ("position", "intervals", "race_control", "weather", "pit", "overtakes")


@dataclass(frozen=True)
class Message:
    at: float       # when it was sent, in seconds since 1970
    topic: str
    data: dict
    arrived: float | None = None        # when it was received, if that was later

    @property
    def due(self):
        return self.at if self.arrived is None else self.arrived


def _moment(text):
    return datetime.fromisoformat(text).timestamp()


def _in_background(work, *args):
    """Like a thread pool, but never holds up closing the app."""
    answer = Future()
    def run():
        try:
            answer.set_result(work(*args))
        except BaseException as e:
            answer.set_exception(e)
    threading.Thread(target=run, daemon=True).start()
    return answer


def _lap_updates(row, following):
    """(moment, row as it was known then) for one lap."""
    start, end = _moment(row["date_start"]), None
    if row["lap_duration"]:
        end = start + row["lap_duration"]
    elif following:
        end = max(start, _moment(following["date_start"]))
    hidden = {k: None for k in row if k.startswith(("duration_", "segments_")) or k in ("lap_duration", "i1_speed", "i2_speed", "st_speed")}
    known = row | hidden
    yield start, known
    passed = start
    for n in (1, 2):
        if not row[f"duration_sector_{n}"]:
            break       # when this line was crossed is unknown, so later ones wait for the end
        passed += row[f"duration_sector_{n}"]
        known = known | {k: row[k] for k in (f"duration_sector_{n}", f"segments_sector_{n}", f"i{n}_speed") if k in row}
        yield passed if end is None else min(passed, end), known
    if end is not None:
        yield end, row


def _stint_updates(stint, starts, exits):
    """A stint as it grows, first seen when the car leaves the pits."""
    driver, first = stint["driver_number"], stint["lap_start"]
    begun = starts.get((driver, first))
    if begun is None:
        return
    seen = max(begun, exits.get((driver, first - 1), begun))
    yield seen, stint | {"lap_end": first}
    for n in range(first + 1, (stint["lap_end"] or first) + 1):
        if (driver, n) in starts:
            yield max(seen, starts[driver, n]), stint | {"lap_end": n}


class Simulator:
    """The messages of one finished race or sprint."""

    def __init__(self, source, session, skip=()):
        self.source, self.session, self.missing = source, session, []
        info = (source.get("sessions", session_key=session) or [None])[0]
        if info is None:
            raise DataError("That session was not found.")
        if info["session_name"] not in ("Race", "Sprint"):
            raise DataError("Only a race or sprint can be replayed. Pick one of those.")
        with ThreadPoolExecutor(4) as pool:
            optional = {t: pool.submit(self._optional, t) for t in (*DATED, "stints") if t not in skip}
            drivers, laps = source.get("drivers", session_key=session), source.get("laps", session_key=session)
            tables = {t: f.result() for t, f in optional.items()}
        laps = [l for l in laps if l["date_start"]]
        if not laps:
            raise DataError("There are no laps for this race, so it cannot be replayed.")
        self.names = {d["driver_number"]: d.get("name_acronym") or str(d["driver_number"]) for d in drivers}
        self._starts = {(l["driver_number"], l["lap_number"]): _moment(l["date_start"]) for l in laps}
        self.start = min(self._starts.values()) - BEFORE_S

        rows = []       # (moment, topic, key, row)
        by_lap = {(l["driver_number"], l["lap_number"]): l for l in laps}
        for (driver, n), l in by_lap.items():
            rows += [(when, "laps", f"{driver}_{n}", row) for when, row in _lap_updates(l, by_lap.get((driver, n + 1)))]
        exits = {(p["driver_number"], p["lap_number"]): _moment(p["date"]) for p in tables["pit"] if p.get("date")}
        for s in tables.get("stints", ()):
            rows += [(when, "stints", f"{s['driver_number']}_{s['stint_number']}", row) for when, row in _stint_updates(s, self._starts, exits)]
        for topic in DATED:
            rows += [(_moment(r["date"]), topic, str(i), r) for i, r in enumerate(tables.get(topic, ())) if r.get("date")]
        rows.sort(key=lambda r: r[0])
        first = min(rows[0][0], self.start)
        self._rows = [(first, "sessions", str(session), info), *((first, "drivers", str(d["driver_number"]), d) for d in drivers), *rows]
        self.end = rows[-1][0]

    def _optional(self, topic):
        try:
            return self.source.get(topic, session_key=self.session)
        except DataError:
            self.missing.append(topic.replace("_", " "))
            return []

    @property
    def laps(self):
        return max(n for _, n in self._starts)

    def lap_time(self, n):
        """When the first car began lap `n`."""
        when = [t for (_, lap), t in self._starts.items() if lap == n]
        if not when:
            raise DataError(f"Nobody started lap {n} in this race. The last lap was {self.laps}.")
        return min(when)

    def _cars(self, begin, end):
        stamp = lambda s: datetime.fromtimestamp(s, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        try:
            rows = self.source.get("location", session_key=self.session, **{"date>": stamp(begin), "date<": stamp(end)})
        except DataError:
            if "car positions" not in self.missing:
                self.missing.append("car positions")
            return []
        timed = [(_moment(r["date"]), r) for r in rows]
        return [(t, "location", f"{int(t * 1000)}_{r['driver_number']}", r) for t, r in timed if begin <= t < min(end, self.end + 60)]

    def record(self, since, until, every=False):
        """What asking for the tables the ordinary way would give: rows from after `since`
        up to `until`, with only the newest version of a lap or stint and the newest gap of
        each car. `every` gives all versions, as they became known. Car positions are left
        out, because newer ones replace them at once."""
        found = {}
        low, high = (bisect_right(self._rows, t, key=lambda r: r[0]) for t in (since, until))
        for i, (when, topic, key, row) in enumerate(self._rows[low:high]):
            name = i if every else key if topic in ("laps", "stints") else row["driver_number"] if topic == "intervals" else i
            found[topic, name] = Message(when, f"v1/{topic}", row)
        return sorted(found.values(), key=lambda m: m.at)

    def messages(self, start=None):
        """Every message in order. Car positions from before `start` are left out."""
        start = self.start if start is None else start
        origin = int(self.start)        # fixed, so that saved windows are used again
        begin = origin + max(0, int(start - origin) // WINDOW_S) * WINDOW_S
        last_id, i = 0, 0
        coming = _in_background(self._cars, begin, begin + WINDOW_S)
        while begin <= self.end:
            end = begin + WINDOW_S
            cars = coming.result()
            if end <= self.end:     # fetch the next part while this one plays
                coming = _in_background(self._cars, end, end + WINDOW_S)
            batch = [r for r in cars if r[0] >= start]
            while i < len(self._rows) and self._rows[i][0] < end:
                batch.append(self._rows[i])
                i += 1
            # the opening rows come first even though they share a moment
            batch.sort(key=lambda r: (r[0], r[1] not in ("sessions", "drivers")))
            for when, topic, key, row in batch:
                last_id = max(last_id + 1, int(when * 1000))
                yield Message(when, f"v1/{topic}", row | {"_key": key, "_id": last_id})
            begin = end


class Player:
    """Hands out messages at the right moment. `speed` can change while it plays; 0 pauses."""

    def __init__(self, simulator, start=None, speed=1, clock=time.monotonic, wait=None):
        self.simulator, self.start = simulator, simulator.start if start is None else start
        self._clock, self._changed, self._lock = clock, threading.Event(), threading.Lock()
        self._wait = wait or self._sleep
        self._stopped, self._race, self._since = False, self.start, None
        self.waiting = False        # whether the next message is here and only its moment has to come
        self._speed = 1
        self.speed = speed

    def _sleep(self, seconds):
        self._changed.wait(seconds)
        self._changed.clear()

    @property
    def now(self):
        """The time in the race."""
        with self._lock:
            return self._race if self._since is None else self._race + (self._clock() - self._since) * self._speed

    @property
    def started(self):
        """Whether it has caught up and the clock is running."""
        return self._since is not None

    @property
    def speed(self):
        return self._speed

    @speed.setter
    def speed(self, value):
        if not 0 <= value <= 100:
            raise ValueError("speed must be between 0 and 100")
        now = self.now
        with self._lock:
            self._race, self._speed = now, value
            if self._since is not None:
                self._since = self._clock()
        self._changed.set()

    def stop(self):
        self._stopped = True
        self._changed.set()

    def play(self):
        for m in self.simulator.messages(self.start):
            if m.due > self.start and self._since is None:
                self._since = self._clock()       # start once the first data is here
            elif m.due > self.start and self.now - m.due > max(1, self._speed):
                with self._lock:                  # the data came late: go on from here, do not rush
                    self._race, self._since = m.due, self._clock()
            self.waiting = True
            while not self._stopped and m.due > self.start and (left := m.due - self.now) > 1e-6:
                self._wait(left / self._speed if self._speed else None)
            self.waiting = False
            if self._stopped:
                return
            yield m


def describe(topic, data, names):
    """One line for a person, or None for messages that are too small to mention."""
    who = lambda k="driver_number": names.get(data[k], str(data[k]))
    kind = topic.removeprefix("v1/")
    if kind == "laps" and data["lap_duration"]:
        return f"{who()} finished lap {data['lap_number']} in {int(data['lap_duration'] // 60)}:{data['lap_duration'] % 60:06.3f}"
    if kind == "pit":
        stop, lane = data.get("stop_duration"), data.get("lane_duration")
        return f"{who()} left the pits" + (f", {stop} s stop" if stop else f", {lane} s in the pit lane" if lane else "")
    if kind == "race_control":
        return f"Race control: {data['message']}"
    if kind == "overtakes":
        return f"{who('overtaking_driver_number')} passed {who('overtaken_driver_number')} for P{data['position']}"
    return None


def find_race(sessions, text, kind):
    """The one finished race whose name contains `text`, ignoring accents and capitals."""
    plain = lambda s: "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()
    found = [s for s in sessions if s["session_name"] == kind and plain(text) in plain(s["event"])]
    if not found:
        raise DataError(f'No finished {kind.lower()} matches "{text}" in that season.')
    if len(found) > 1:
        raise DataError(f"Several races match: {', '.join(s['event'] for s in found)}. Type more of the name.")
    return found[0]


def main(argv=None):
    from .season import finished
    parser = argparse.ArgumentParser(prog="python -m lapcompare.simulator", description="Play a finished race as if it were live.")
    parser.add_argument("year", type=int)
    parser.add_argument("race", help='part of its name, such as "abu dhabi"')
    parser.add_argument("--sprint", action="store_true", help="the sprint instead of the race")
    parser.add_argument("--speed", type=float, default=1, help="1 is real time, 20 is twenty times as fast")
    parser.add_argument("--lap", type=int, help="start at this lap")
    parser.add_argument("--seconds", type=float, help="stop after this many seconds")
    args = parser.parse_args(argv)
    if not 0 < args.speed <= 100:
        parser.error("--speed must be above 0 and at most 100")
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        source = Source("data")
        kind = "Sprint" if args.sprint else "Race"
        found = find_race(finished(source, args.year), args.race, kind)
        print(f"Loading the {args.year} {found['event']}.", flush=True)
        simulator = Simulator(source, found["session_key"])
        player = Player(simulator, simulator.lap_time(args.lap) if args.lap else None, args.speed)
        counts, began = Counter(), None
        for m in player.play():
            if m.at <= player.start:
                continue            # catching up on what happened before
            began = began or time.monotonic()
            if args.seconds and time.monotonic() - began > args.seconds:
                break
            counts[m.topic] += 1
            if line := describe(m.topic, m.data, simulator.names):
                print(datetime.fromtimestamp(m.at, timezone.utc).strftime("%H:%M:%S"), line, flush=True)
        print("Messages sent:", ", ".join(f"{t.removeprefix('v1/').replace('_', ' ')} {n:,}" for t, n in counts.most_common()))
        if simulator.missing:
            print("Could not be loaded:", ", ".join(simulator.missing))
    except DataError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
