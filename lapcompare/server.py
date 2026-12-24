"""Local web server: `python -m lapcompare`."""
import argparse
import json
import os
import threading
from datetime import date
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .accuracy import report
from .compare import compare, extras
from .conditions import deleted_laps, tyre_for
from .demo import Demo
from .field import field
from .habits import habits
from .live import Broadcast
from .race import race
from .season import finished, season
from .source import DataError, Source

WEB = Path(__file__).parent / "web"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/race.js": ("race.js", "text/javascript"), "/field.js": ("field.js", "text/javascript"), "/habits.js": ("habits.js", "text/javascript"), "/season.js": ("season.js", "text/javascript"), "/accuracy.js": ("accuracy.js", "text/javascript"), "/share.js": ("share.js", "text/javascript"), "/live.js": ("live.js", "text/javascript"), "/wear.js": ("wear.js", "text/javascript"),
         "/replay.js": ("replay.js", "text/javascript"), "/replay-math.js": ("replay-math.js", "text/javascript"), "/style.css": ("style.css", "text/css")}


MOST_WATCHING, FASTEST = 4, 20       # in the public demo, for hosts with 512 MB and little processor time


def sessions(source, year):
    only = getattr(source, "only", None)        # the demo holds just a few
    found = [s for s in finished(source, year) if only is None or s["session_key"] in only]
    return [{"key": s["session_key"], "name": s["session_name"], "event": s["event"]} for s in found]


def driver_laps(source, session, driver):
    ready = getattr(source, "comparable", None)
    laps = source.get("laps", session_key=session)
    deleted = deleted_laps(extras(source, "race_control", session) or [], laps)
    stints = extras(source, "stints", session) or []
    return [{"lap": l["lap_number"], "time": l["lap_duration"], "deleted": (driver, l["lap_number"]) in deleted,
             "tyre": (tyre_for(stints, driver, l["lap_number"]) or {}).get("compound")}
            for l in laps if l["driver_number"] == driver and (ready is None or (session, driver, l["lap_number"]) in ready) and l.get("lap_duration") and l.get("date_start")]


def answer(source, path, q):
    number = lambda key: int(q[key]) if q.get(key) else None
    if path == "/api/about":
        return getattr(source, "about", None) or {"demo": False, "years": list(range(date.today().year, 2022, -1)), "note": ""}
    if path == "/api/sessions":
        return sessions(source, number("year"))
    if path == "/api/drivers":
        rows = {d["driver_number"]: d for d in source.get("drivers", session_key=number("session"))}
        return [{"number": n, "code": d.get("name_acronym") or str(n), "name": d.get("full_name") or str(n)} for n, d in rows.items()]
    if path == "/api/laps":
        return driver_laps(source, number("session"), number("driver"))
    if path == "/api/race":
        return race(source, number("session"), number("a"), number("b"))
    if path == "/api/field":
        return field(source, number("session"))
    if path == "/api/accuracy":
        return report()
    if path == "/api/season":
        return season(source, number("year"))
    if path == "/api/habits":
        return habits(source, number("session"), number("a"), number("b"))
    if path == "/api/compare":
        return compare(source, number("session"), number("a"), number("b"), number("lap_a"), number("lap_b"))
    return None


def handler(source, linger=20, most=None, fastest=float("inf")):
    watching = {}       # the races being watched now, by id
    places = threading.BoundedSemaphore(most) if most else None

    def make_room(race):
        """Gives the place back once the race has ended, however that happened."""
        def wait():
            race.wait()
            places.release()
        threading.Thread(target=wait, daemon=True).start()

    def end_if_nobody_returns(race):
        """A page that lost its connection has `linger` seconds to come back."""
        left = race.left = object()
        def end():
            if race.left is left:
                race.stop()
                watching.pop(race.id, None)
        timer = threading.Timer(linger, end)
        timer.daemon = True
        timer.start()

    class Handler(BaseHTTPRequestHandler):
        timeout = 30        # a visitor who sends nothing does not hold a connection open

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == "/api/live":
                return self.live({k: v[0] for k, v in parse_qs(url.query).items()})
            if url.path in FILES:
                name, kind = FILES[url.path]
                return self.reply(200, (WEB / name).read_bytes(), kind)
            try:
                data = answer(source, url.path, {k: v[0] for k, v in parse_qs(url.query).items()})
                status = 200 if data is not None else 404
            except DataError as e:
                status, data = 422, {"error": str(e)}
            except (ValueError, TypeError) as e:
                self.log_error("%r", e)
                status, data = 400, {"error": "Something in that selection could not be used. Pick another lap."}
            self.reply(status, json.dumps(data).encode(), "application/json")

        def do_POST(self):
            if self.path != "/api/live/set":
                return self.reply(404, b"{}", "application/json")
            try:
                asked = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1000)))
                race = watching[asked["id"]]
                if "speed" in asked:
                    race.player.speed = min(float(asked["speed"]), fastest)
                if "signal" in asked:
                    race.signal.level = asked["signal"]
                if asked.get("stop"):
                    race.stop()
                    watching.pop(race.id, None)
            except (KeyError, TypeError, ValueError):
                return self.reply(400, b'{"error": "That could not be changed. Start the race again."}', "application/json")
            self.reply(200, b"{}", "application/json")

        def live(self, q):
            """A race as a stream of events, for as long as the page is open."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            send = lambda kind, data: self.wfile.write(f"event: {kind}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n".encode())
            race = None
            try:
                if q.get("resume"):
                    race = watching.get(q["resume"])
                    if not race:
                        return send("gone", {})
                else:
                    if places and not places.acquire(blocking=False):
                        return send("problem", {"error": "The demo is busy: too many people are watching a race. Try again in a few minutes."})
                    try:
                        race = Broadcast(source, int(q["session"]), int(q["lap"]) if q.get("lap") else None, min(float(q.get("speed") or 1), fastest), q.get("signal") or "perfect")
                    except BaseException:
                        if places:
                            places.release()
                        raise
                    if places:
                        make_room(race)
                    watching[race.id] = race
                    send("hello", race.hello())
                for frame in race.frames():
                    send("frame", frame)
                if race.problem:
                    send("problem", {"error": race.problem})
                if race.over:       # and not just taken over by a page that came back
                    watching.pop(race.id, None)
            except DataError as e:
                send("problem", {"error": str(e)})
            except (KeyError, ValueError):
                send("problem", {"error": "Something in that selection could not be used. Pick another race."})
            except OSError:
                if race and race.id in watching:
                    end_if_nobody_returns(race)

        def reply(self, status, body, kind):
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def log_request(self, *args):
            pass

    return Handler


def main():
    p = argparse.ArgumentParser(description="Compare two F1 laps in your browser.")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT") or 8021))
    p.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets other computers in")
    p.add_argument("--demo", action="store_true", help="use only the bundled race weekend, without going online")
    p.add_argument("--no-browser", action="store_true", help="do not open the page")
    a = p.parse_args()
    try:
        source = Demo() if a.demo else Source(Path(__file__).parent.parent / "data")
    except DataError as e:
        raise SystemExit(str(e))
    server = ThreadingHTTPServer((a.host, a.port), handler(source, most=MOST_WATCHING, fastest=FASTEST) if a.demo else handler(source))
    url = f"http://localhost:{a.port}"
    print(f"Lap compare is running at {url} (Ctrl+C to stop)", flush=True)
    if not a.no_browser and a.host == "127.0.0.1":
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
