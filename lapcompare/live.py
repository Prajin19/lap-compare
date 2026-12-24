"""Module 10: the state of a race while it runs, and the stream that shows it.

`RaceState` only knows the messages it has been given, so it works the same for a replay
and for a real race.
"""
import threading
import time
import uuid
from bisect import insort
from datetime import datetime

from .faults import Faulty
from .pitstop import PitStops, earlier_cost, rejoin
from .intake import GRACE_S, Intake
from .simulator import Player, Simulator, describe
from .source import DataError

SILENT_S = 60       # a car without a timing update for this long may have stopped
NEWS = 40


def _gap(value):
    if isinstance(value, str):      # "+1 LAP"
        return value.strip("+ ").lower()
    return None if value is None else round(value, 3)


class RaceState:
    def __init__(self):
        self.now, self.cars, self._news = 0.0, {}, []
        self.fastest, self.started, self.finished, self.red = None, False, False, False
        self._safety, self._yellow = None, set()
        self._control = []      # every race control message, in order of time
        self._second = None     # when lap 2 began
        self.slow = []          # when the race was slowed or stopped: (from, to), `to` is None while it lasts
        self.pits = PitStops()

    def _car(self, number):
        return self.cars.setdefault(number, {"number": number, "name": str(number), "team": "", "colour": "", "position": None, "gap": None, "interval": None,
                                             "lap": 0, "last": None, "best": None, "tyre": None, "age": None, "stops": 0, "_heard": None, "_began": None,
                                             # when, or for what, the newest value was given: late messages must not undo it
                                             "_places": [], "_gapped": 0, "_gaps": (None, None), "_timed": 0, "_fitted": (0, 0)})

    def apply(self, m):
        self.now = max(self.now, m.at)
        handle = getattr(self, "_on_" + m.topic.removeprefix("v1/"), None)
        if handle:
            handle(m.at, m.data)

    def _on_drivers(self, at, d):
        self._car(d["driver_number"]).update(name=d.get("name_acronym") or str(d["driver_number"]), team=d.get("team_name") or "", colour=d.get("team_colour") or "")

    def _on_position(self, at, d):
        car = self._car(d["driver_number"])
        insort(car["_places"], (at, d["position"]), key=lambda p: p[0])
        car["position"] = car["_places"][-1][1]
        self._fit_gap(car)

    def _on_intervals(self, at, d):
        car = self._car(d["driver_number"])
        car["_heard"] = max(at, car["_heard"] or 0)
        if at >= car["_gapped"]:
            car.update(_gapped=at, _gaps=(_gap(d["gap_to_leader"]), _gap(d["interval"])))
            self._fit_gap(car)
        if isinstance(gap := _gap(d["gap_to_leader"]), (int, float)) and car["position"] != 1:
            self.pits.gap(at, car["number"], gap)
        self.pits.settle(self.now, self.slow)
        if car["position"] == 2:         # the leader's own gap is rarely sent
            for c in self.cars.values():
                if c["position"] == 1:
                    self.pits.gap(at, c["number"], 0.0)

    @staticmethod
    def _fit_gap(car):
        """A gap only applies if the car has not changed place since it was measured. This goes
        by when things happened, so the order they arrive in makes no difference."""
        places, i = car["_places"], len(car["_places"]) - 1
        while i > 0 and places[i - 1][1] == places[i][1]:
            i -= 1
        changed = places[i][0] if i > 0 else 0
        car["gap"], car["interval"] = car["_gaps"] if car["_gapped"] > changed else (None, None)

    def _on_laps(self, at, d):
        car = self._car(d["driver_number"])
        car["_heard"] = max(at, car["_heard"] or 0)
        number = d["lap_number"]
        began = datetime.fromisoformat(d["date_start"]).timestamp() if d.get("date_start") else at
        if number > car["lap"]:
            car.update(lap=number, _began=began)
        if number >= 2:
            self._second = min(began, self._second or began)
        if time := d["lap_duration"]:
            car["best"] = min(time, car["best"] or time)
            if number >= car["_timed"]:
                car.update(last=time, _timed=number)
            best = self.fastest
            if not best or (time, number, car["name"]) < (best["time"], best["lap"], best["name"]):
                self.fastest = {"name": car["name"], "lap": number, "time": time}

    def _on_stints(self, at, d):
        car, version = self._car(d["driver_number"]), (d["stint_number"], d["lap_end"])
        if version < car["_fitted"]:
            return
        car.update(_fitted=version, tyre=(d.get("compound") or "unknown").lower(), age=(d.get("tyre_age_at_start") or 0) + d["lap_end"] - d["lap_start"], stops=d["stint_number"] - 1)

    def _say(self, at, text, passing=False):
        """Adds news in its place by time, newest first."""
        insort(self._news, (at, text, passing))
        del self._news[:-5 * NEWS]

    @property
    def news(self):
        # passes on the first lap are left out: there are dozens
        shown = [n for n in self._news if not n[2] or (self._second and n[0] >= self._second)]
        return [{"at": at, "text": text} for at, text, _ in shown[:-NEWS - 1:-1]]

    def _names(self):
        return {n: c["name"] for n, c in self.cars.items()}

    def _on_pit(self, at, d):
        self._say(at, describe("v1/pit", d, self._names()))
        self.pits.stop(at, d["driver_number"], d.get("lane_duration"))

    def _on_overtakes(self, at, d):
        ahead, behind = self._car(d["overtaking_driver_number"]), self._car(d["overtaken_driver_number"])
        self._say(at, f"{ahead['name']} moved ahead of {behind['name']} for P{d['position']}", passing=True)

    def _on_race_control(self, at, d):
        if d.get("flag") != "BLUE" and not (d.get("flag") == "CLEAR" and d.get("scope") == "Sector"):
            self._say(at, d["message"])
        late = self._control and at < self._control[-1][0]
        insort(self._control, (at, d), key=lambda c: c[0])
        if late:        # work the flags out again from the beginning, in the right order
            self.started = self.finished = self.red = False
            self._safety, self._yellow, self.slow = None, set(), []
            for when, earlier in self._control:
                self._track(when, earlier)
        else:
            self._track(at, d)

    def _track(self, at, d):
        self._read_control(d)
        slowed, noted = bool(self._safety or self.red), bool(self.slow) and self.slow[-1][1] is None
        if slowed and not noted:
            self.slow.append((at, None))
        elif noted and not slowed:
            self.slow[-1] = (self.slow[-1][0], at)

    def _read_control(self, d):
        text, flag, scope = d["message"], d.get("flag"), d.get("scope")
        if d.get("category") == "SessionStatus":
            if "STARTED" in text or "RESUMED" in text:
                self.started, self.red, self._safety = True, False, None
                self._yellow.clear()
            elif "FINISHED" in text:
                self.finished = True
        elif d.get("category") == "SafetyCar":
            kind = "Virtual safety car" if "VSC" in text or "VIRTUAL" in text else "Safety car"
            self._safety = kind + (" ending" if "ENDING" in text or "IN THIS LAP" in text else "")
        elif flag == "RED":
            self.red = True
        elif flag == "CHEQUERED":
            self.finished = True
        elif scope == "Track" and flag in ("CLEAR", "GREEN"):
            self._safety = None
            self._yellow.clear()
        elif flag and "YELLOW" in flag:
            self._yellow.add(d.get("sector"))
        elif flag == "CLEAR":
            self._yellow.discard(d.get("sector"))

    @property
    def lap(self):
        return max((c["lap"] for c in self.cars.values()), default=0)

    @property
    def status(self):
        if self.finished:
            return "Finished"
        if self.red:
            return "Red flag"
        if not self.started:
            return "Before the start"
        return self._safety or ("Yellow flag" if self._yellow else "Racing")

    def _update_out(self):
        """Retirements are not announced: a stopped car simply goes silent."""
        for c in self.cars.values():
            # the leader's gap never changes, so silence means nothing there; a leader who stops soon loses the place
            if c["position"] == 1 or (c["_heard"] and self.now - c["_heard"] <= SILENT_S):
                c["_out"] = False
            elif self.started and not self.red and not self.finished and self.fastest and c["_began"]:
                c["_out"] = c.get("_out") or self.now - c["_began"] > 1.3 * self.fastest["time"]

    def _pit(self, order):
        """Where everyone would rejoin after a stop now, or why that cannot be said."""
        why = "over" if self.finished else "start" if not self.started or self.lap < 2 else "slow" if self._safety or self.red else None
        cost = None if why else self.pits.cost(self.now, self.slow)
        if not cost:
            return {"cost": None, "rejoin": [], "why": why or "unknown"}
        return {"cost": cost, "rejoin": rejoin([c | {"out": bool(c.get("_out"))} for c in order], cost["seconds"]), "why": None}

    def snapshot(self):
        self._update_out()
        order = sorted(self.cars.values(), key=lambda c: (c.get("_out", False), c["position"] or 99, c["number"]))
        headline = "Waiting for the first positions"
        if order and order[0]["position"]:
            headline = f"{order[0]['name']} {'crossed the line first' if self.finished and self.lap and order[0]['lap'] == self.lap else 'leads' if self.started else 'starts first'}"
            if self.started and not self.finished and len(order) > 1 and not order[1].get("_out"):
                gap = order[1]["gap"]
                headline += f" {order[1]['name']}" + (f" by {gap:.1f} s" if isinstance(gap, float) else f" by {gap}" if gap else "")
        return {"pit": self._pit(order), "status": self.status, "lap": self.lap, "headline": headline, "fastest": self.fastest, "news": self.news,
                "order": [{k: v for k, v in c.items() if k[0] != "_"} | {"out": bool(c.get("_out"))} for c in order]}


class Broadcast:
    """One page watching one race."""

    def __init__(self, source, session, lap=None, speed=1, signal="perfect"):
        self.id, self.state, self.problem = uuid.uuid4().hex, RaceState(), None
        self.simulator = source.simulator(session) if hasattr(source, "simulator") else Simulator(source, session)      # the demo shares it
        self.signal = Faulty(self.simulator, signal, seed=session)
        self.player = Player(self.signal, self.simulator.lap_time(lap) if lap else None, speed)
        self.intake = Intake(self.state, self.simulator.record, self.player.start)
        info = source.get("sessions", session_key=session)[0]
        meeting = (source.get("meetings", meeting_key=info["meeting_key"]) or [{}])[0]
        self.title = " ".join(str(x) for x in (info.get("year"), meeting.get("meeting_name")) if x) + f", {info['session_name']}"
        self.circuit = source.circuit(meeting.get("circuit_info_url"))
        self._cars, self._lock, self._done = {}, threading.Lock(), False
        threading.Thread(target=self._look_back, args=(source, info), daemon=True).start()
        self._sent, self._viewer = {}, 0        # the newest position sent for each car; who is watching
        self.shown = 0          # how far the page has got, in seconds
        self.ended = threading.Event()
        self.left = None        # set when the page went away
        self._thread = threading.Thread(target=self._run, daemon=True, name="live-race")

    def hello(self):
        c = self.circuit
        track = c and c.get("x") and {"points": [list(p) for p in zip(c["x"], c["y"])], "rotation": c.get("rotation") or 0,
                                      "corners": [{"number": k["number"], "angle": k.get("angle") or 0, "x": k["trackPosition"]["x"], "y": k["trackPosition"]["y"]} for k in c.get("corners") or []]}
        return {"id": self.id, "title": self.title, "track": track or None, "laps": self.simulator.laps, "speed": self.player.speed, "began": self.simulator.start}

    def _look_back(self, source, info):
        """Last year's cost of a stop. The race plays without it if it cannot be had."""
        try:
            self.state.pits.before = source.earlier_cost(info) if hasattr(source, "earlier_cost") else earlier_cost(source, info)
        except Exception:
            pass

    def _run(self):
        try:
            for m in self.player.play():
                with self._lock:
                    if self.intake.receive(m) and m.topic == "v1/location" and (m.data["x"] or m.data["y"]):
                        self._cars.setdefault(m.data["driver_number"], []).append((round(m.at - self.simulator.start, 2), m.data["x"], m.data["y"]))
            with self._lock:
                self.intake.check(self.simulator.end + GRACE_S)
        except Exception as e:
            self.problem = str(e) if isinstance(e, DataError) else "The replay stopped because of an error. Start it again."
            if not isinstance(e, DataError):
                raise
        finally:
            self._done = True
            self.ended.set()

    def frames(self, every=.2):
        """What changed since the last frame, about five times a second. Calling it again takes
        over from the page that watched before."""
        self._viewer += 1
        me, self.left = self._viewer, None
        if me == 1:
            self._thread.start()
        while not self.player.started and not self._done:
            time.sleep(.02)
        while me == self._viewer:
            done = self._done
            with self._lock:
                fresh, self._cars, cars = self._cars, {}, {}
                for n, path in fresh.items():       # late positions are put in order, or dropped when too late to draw
                    path = [p for p in sorted(path) if p[0] > self._sent.get(n, -1e9)]
                    if path:
                        self._sent[n] = path[-1][0]
                        cars[n] = [v for p in path for v in p]
                reached = min(self.player.now, self.state.now + 3 * max(1, self.player.speed))      # do not run ahead of late data
                self.shown = max(self.shown, round(reached - self.simulator.start, 2))
                silent = not done and not self.state.finished and self.intake.lost(self.player.now)
                frame = {"t": self.shown, "speed": self.player.speed, "cars": cars, "state": self.state.snapshot(), "done": done, "missing": list(self.simulator.missing),
                         "signal": {"level": self.signal.level, "lost": silent and self.player.waiting, "loading": silent and not self.player.waiting, **self.intake.counts}}
            yield frame
            if done:
                return
            time.sleep(every)

    def wait(self):
        """Returns once the race has ended or was stopped."""
        self.ended.wait()

    @property
    def over(self):
        return self._done

    def stop(self):
        self.player.stop()
        if self._thread.ident is None:      # it never began
            self.ended.set()
