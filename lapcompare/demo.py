"""Module 14: a small copy of the data, for showing the app in public.

    python -m lapcompare.demo        collects one race weekend into demo/demo.db
    python -m lapcompare --demo      runs the app from it, without ever going online

A public copy that downloaded data would use up the data service's limit for everyone.
"""
import threading
from pathlib import Path
from urllib.parse import urlencode

from .source import OPENF1, DataError, Source
from .store import MISSING, Store

FILE = Path(__file__).parent.parent / "demo" / "demo.db"
NOT_HERE = "This is not part of the demo, which holds one race weekend. Run Lap compare on your own computer to see every race since 2023."


def _address(path, q):
    query = urlencode(q)
    return OPENF1 + path + ("?" + query if query else "")


class Recorder(Source):
    """An ordinary source that also copies every answer into a demo database."""

    def __init__(self, cache_dir, file, **k):
        super().__init__(cache_dir, **k)
        file = Path(file)
        file.parent.mkdir(parents=True, exist_ok=True)
        self.part = file.with_suffix(".part")
        self.part.unlink(missing_ok=True)
        self.file, self.out = file, Store(self.part)

    def _load(self, url, max_age=None):
        data = super()._load(url, max_age)
        self.out.put(url, data)
        return data

    def keep(self, path, rows, **q):
        self.out.put(_address(path, q), rows)

    def finish(self, **about):
        for name, value in about.items():
            self.out.about(name, value)
        self.out.close()
        self.part.replace(self.file)


class Demo(Source):
    """Answers only from the demo database."""

    def __init__(self, file=FILE):
        if not Path(file).exists():
            raise DataError("There is no demo data yet. Make it with: python -m lapcompare.demo")
        self.store, self._lock, self._loaded = Store(file, read_only=True), threading.Lock(), {}
        self.only = set(self.store.about("sessions"))
        self.comparable = {tuple(x) for x in self.store.about("laps")}         # (session, driver, lap) that can be compared
        self.about = {"demo": True, "years": self.store.about("years"), "note": self.store.about("note")}

    def _load(self, url, max_age=None):
        data = self.store.get(url)
        if data is MISSING:
            raise DataError(NOT_HERE)
        return data

    def _once(self, name, make):
        with self._lock:
            if name not in self._loaded:
                self._loaded[name] = make()
            return self._loaded[name]

    def simulator(self, session):
        """One loaded race for all visitors: it is large, and nothing changes it."""
        from .simulator import Simulator
        return self._once(("race", session), lambda: Simulator(self, session))

    def earlier_cost(self, info):
        from .pitstop import earlier_cost
        return self._once(("cost", info["session_key"]), lambda: earlier_cost(self, info))


def collect(year=2026, event="Abu Dhabi", cache="data", file=FILE, say=print):
    """Asks for everything the pages need for one weekend, and keeps the answers."""
    from .compare import compare
    from .conditions import deleted_laps
    from .field import field
    from .habits import habits
    from .live import Broadcast
    from .pitstop import earlier_cost
    from .race import race
    from .season import finished, season
    source = Recorder(cache, file)
    weekend = {s["session_name"]: s for s in finished(source, year) if event in s["event"] and s["session_name"] in ("Qualifying", "Race")}
    qualifying, run = weekend["Qualifying"]["session_key"], weekend["Race"]["session_key"]
    title = f"{weekend['Race']['event']} {year}"
    say(f"{title}: qualifying")
    order = [r["driver_number"] for r in sorted(source.get("session_result", session_key=qualifying), key=lambda r: r["position"] or 99)]
    field(source, qualifying)
    ready = []
    for session in (qualifying, run):
        for path in ("drivers", "stints"):
            source.get(path, session_key=session)
        laps = source.get("laps", session_key=session)
        deleted, mine = deleted_laps(source.get("race_control", session_key=session), laps), []
        for n in order:
            timed = [l for l in laps if l["driver_number"] == n and l.get("lap_duration") and l.get("date_start") and (n, l["lap_number"]) not in deleted]
            if timed:
                best = min(timed, key=lambda l: l["lap_duration"])["lap_number"]
                other = mine[0] if mine else None
                try:
                    compare(source, session, n, other[1] if other else order[1], best, other and other[2])
                    mine.append((session, n, best))
                except DataError as e:
                    say(f"  car {n}: {e}")
        say(f"  {len(mine)} fastest laps from {'qualifying' if session == qualifying else 'the race'}")
        ready += mine
    say("qualifying habits")
    for n in order[1:]:         # each driver's quick laps are the same whoever they are compared with
        try:
            habits(source, qualifying, order[0], n)
        except DataError as e:
            say(f"  {e}")
    say("race")
    race(source, run, order[0], order[1])
    live = Broadcast(source, run)
    for _ in live.simulator.messages():
        pass
    if live.simulator.missing:
        raise DataError(f"Could not be loaded: {', '.join(live.simulator.missing)}. Run this again.")
    earlier_cost(source, source.get("sessions", session_key=run)[0])
    say("season")
    season(source, year)
    source.finish(sessions=[qualifying, run], laps=ready, years=[year],
                  note=f"This demo holds one race weekend, the {title}, and never goes online. Run it on your own computer to see every race since 2023.")
    say(f"{file}: {Path(file).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    try:
        collect(cache=Path(__file__).parent.parent / "data")
    except DataError as e:
        raise SystemExit(str(e))
