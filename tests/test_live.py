import json
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

import pytest
from test_simulator import Fake, T0, at, lap

from lapcompare.live import Broadcast, RaceState
from lapcompare.server import handler
from lapcompare.simulator import Message, Player


def state(*messages, start=True):
    s = RaceState()
    for n, name in ((1, "NOR"), (3, "VER"), (4, "LAW")):
        s.apply(Message(0, "v1/drivers", {"driver_number": n, "name_acronym": name, "team_name": "T", "team_colour": "FF8000"}))
    if start:
        s.apply(Message(1, "v1/race_control", {"category": "SessionStatus", "flag": None, "scope": None, "message": "SESSION STARTED"}))
    for when, topic, data in messages:
        s.apply(Message(when, "v1/" + topic, data))
    return s


def control(when, message, category="Flag", flag=None, scope="Track", sector=None):
    return when, "race_control", {"category": category, "flag": flag, "scope": scope, "sector": sector, "message": message}


def place(when, n, p):
    return when, "position", {"driver_number": n, "position": p}


def gap(when, n, leader, ahead):
    return when, "intervals", {"driver_number": n, "gap_to_leader": leader, "interval": ahead}


def started(when, n, number, time=None):
    return when, "laps", {"driver_number": n, "lap_number": number, "lap_duration": time}


def row(s, name):
    return next(d for d in s.snapshot()["order"] if d["name"] == name)


def test_order_gaps_and_the_headline():
    s = state(place(2, 1, 2), place(2, 3, 1), gap(3, 3, 0.0, 0.0), gap(3, 1, 1.234, 1.234), place(2, 4, 3), gap(3, 4, "+1 LAP", 5.0), started(3, 3, 14))
    snap = s.snapshot()
    assert [d["name"] for d in snap["order"]] == ["VER", "NOR", "LAW"]
    assert (row(s, "NOR")["gap"], row(s, "LAW")["gap"], row(s, "VER")["gap"]) == (1.234, "1 lap", 0)
    assert snap["headline"] == "VER leads NOR by 1.2 s" and snap["lap"] == 14
    s.apply(Message(4, "v1/position", {"driver_number": 1, "position": 1}))
    s.apply(Message(4, "v1/position", {"driver_number": 3, "position": 2}))
    assert s.snapshot()["headline"] == "NOR leads VER"          # the old gap no longer applies


def test_lap_times_and_the_fastest_so_far():
    s = state(started(2, 1, 1, 95.0), started(3, 1, 2, 91.0), started(4, 1, 3), started(4, 3, 1, 92.0), started(5, 1, 3, 93.0))
    assert (row(s, "NOR")["last"], row(s, "NOR")["best"], row(s, "NOR")["lap"]) == (93.0, 91.0, 3)
    assert s.snapshot()["fastest"] == {"name": "NOR", "lap": 2, "time": 91.0}


def test_tyres_age_and_stops():
    stint = lambda when, n, first, last, tyre, age: (when, "stints", {"driver_number": 1, "stint_number": n, "lap_start": first, "lap_end": last, "compound": tyre, "tyre_age_at_start": age})
    s = state(stint(2, 1, 1, 1, "SOFT", 3), stint(3, 1, 1, 5, "SOFT", 3))
    assert (row(s, "NOR")["tyre"], row(s, "NOR")["age"], row(s, "NOR")["stops"]) == ("soft", 7, 0)
    s = state(stint(2, 1, 1, 5, "SOFT", 3), stint(4, 2, 6, 6, "HARD", 0))
    assert (row(s, "NOR")["tyre"], row(s, "NOR")["age"], row(s, "NOR")["stops"]) == ("hard", 0, 1)
    assert row(s, "VER")["tyre"] is None


@pytest.mark.parametrize("messages, expected", [
    ([], "Racing"),
    ([control(2, "VSC DEPLOYED", "SafetyCar")], "Virtual safety car"),
    ([control(2, "VIRTUAL SAFETY CAR DEPLOYED", "SafetyCar"), control(3, "SAFETY CAR DEPLOYED", "SafetyCar")], "Safety car"),
    ([control(2, "SAFETY CAR DEPLOYED", "SafetyCar"), control(3, "SAFETY CAR IN THIS LAP", "SafetyCar")], "Safety car ending"),
    ([control(2, "VSC DEPLOYED", "SafetyCar"), control(3, "VSC ENDING", "SafetyCar"), control(4, "TRACK CLEAR", flag="CLEAR")], "Racing"),
    ([control(2, "YELLOW IN TRACK SECTOR 5", flag="YELLOW", scope="Sector", sector=5)], "Yellow flag"),
    ([control(2, "YELLOW IN TRACK SECTOR 5", flag="YELLOW", scope="Sector", sector=5), control(3, "CLEAR IN TRACK SECTOR 5", flag="CLEAR", scope="Sector", sector=5)], "Racing"),
    ([control(2, "RED FLAG", flag="RED")], "Red flag"),
    ([control(2, "RED FLAG", flag="RED"), control(9, "SESSION RESUMED", "SessionStatus")], "Racing"),
    ([control(2, "CHEQUERED FLAG", flag="CHEQUERED"), control(3, "TRACK CLEAR", flag="CLEAR")], "Finished"),
])
def test_what_state_the_track_is_in(messages, expected):
    assert state(*messages).snapshot()["status"] == expected


def test_before_the_start():
    s = state(control(1, "GREEN LIGHT - PIT EXIT OPEN", flag="GREEN"), start=False)
    assert s.snapshot()["status"] == "Before the start"


def test_a_car_that_goes_silent_has_stopped_and_comes_last():
    going = [x for t in range(10, 400, 5) for x in (gap(t, 1, 0.0, 0.0), gap(t, 4, 9.0, 1.0))]
    laps = [started(10 + 90 * i, n, i + 1) for i in range(5) for n in (1, 4)]
    s = state(place(2, 1, 1), place(2, 3, 2), place(2, 4, 3), started(10, 3, 1), gap(60, 3, 2.0, 2.0), started(5, 1, 0, 90.0), *sorted(going + laps, key=lambda m: m[0]))
    assert [(d["name"], d["out"]) for d in s.snapshot()["order"]] == [("NOR", False), ("LAW", False), ("VER", True)]
    s.apply(Message(400, "v1/intervals", {"driver_number": 3, "gap_to_leader": 80.0, "interval": 60.0}))
    assert not row(s, "VER")["out"]                              # it was only a gap in the data


def test_nobody_is_called_out_under_a_red_flag_or_after_the_finish():
    for end in (control(100, "RED FLAG", flag="RED"), control(100, "CHEQUERED FLAG", flag="CHEQUERED")):
        s = state(place(2, 1, 1), place(2, 3, 2), started(5, 1, 1, 90.0), started(95, 1, 2), started(95, 3, 2), gap(99, 3, 2.0, 2.0), end, gap(900, 1, 0.0, 0.0))
        assert not row(s, "VER")["out"]


def test_news_leaves_out_the_small_things():
    s = state(started(2, 1, 1), (3, "overtakes", {"overtaking_driver_number": 1, "overtaken_driver_number": 3, "position": 1}),
              started(4, 1, 2), (5, "overtakes", {"overtaking_driver_number": 3, "overtaken_driver_number": 1, "position": 1}),
              control(6, "WAVED BLUE FLAG FOR CAR 4 (LAW)", flag="BLUE", scope="Driver"), control(7, "CLEAR IN TRACK SECTOR 4", flag="CLEAR", scope="Sector", sector=4),
              (8, "pit", {"driver_number": 4, "lap_number": 2, "lane_duration": 21.0, "stop_duration": 2.4}))
    assert [n["text"] for n in s.snapshot()["news"]] == ["LAW left the pits, 2.4 s stop", "VER moved ahead of NOR for P1", "SESSION STARTED"]


class Late:
    """A race whose second message takes ten seconds to download."""
    start = 0

    def __init__(self, clock):
        self.clock = clock

    def messages(self, start):
        yield Message(1, "v1/x", {})
        self.clock[0] += 10
        yield Message(2, "v1/x", {})
        yield Message(3, "v1/x", {})


def test_the_race_waits_when_data_is_late_instead_of_rushing():
    clock = [0.0]
    def wait(s):
        clock[0] += s
    p = Player(Late(clock), clock=lambda: clock[0], wait=wait)
    when = [clock[0] for _ in p.play()]
    assert when == pytest.approx([1, 11, 12])


class Whole(Fake):
    def __init__(self, circuit=True, **k):
        super().__init__(location=[{"date": at(s), "driver_number": n, "x": s, "y": n, "z": 0} for s in range(139, 360, 3) for n in (1, 3)] + [{"date": at(141), "driver_number": 4, "x": 0, "y": 0, "z": 0}], **k)
        self.tables["meetings"] = [{"meeting_key": 5, "meeting_name": "Test Grand Prix", "circuit_info_url": "u"}]
        self.round = circuit

    def circuit(self, url):
        return {"x": [0, 10, 10], "y": [0, 0, 10], "rotation": 45, "corners": [{"number": 1, "angle": 90, "trackPosition": {"x": 10, "y": 0}}]} if self.round else None


def test_a_broadcast_opens_with_the_track_and_sends_every_car_position_once():
    b = Broadcast(Whole(), 1, None, 100)
    hello = b.hello()
    assert hello["track"]["points"] == [[0, 0], [10, 0], [10, 10]] and hello["track"]["corners"][0]["number"] == 1
    assert "Test Grand Prix" in hello["title"] and hello["laps"] == 2
    frames = list(b.frames(every=.02))
    assert frames[-1]["done"]
    seen = [t for f in frames for t in f["cars"].get(1, [])[::3]]
    assert seen == sorted(set(seen)) and len(seen) == 73
    assert not any(4 in f["cars"] for f in frames)               # 0, 0 means no position
    times = [f["t"] for f in frames]
    assert times == sorted(times) and frames[0]["state"]["order"]
    assert Broadcast(Whole(circuit=False), 1, None, 100).hello()["track"] is None


@pytest.fixture
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Whole(), linger=.5))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def events(r):
    kind = None
    for line in r:
        line = line.decode().strip()
        if line.startswith("event: "):
            kind = line[7:]
        elif line.startswith("data: "):
            yield kind, json.loads(line[6:])


def test_the_stream_over_the_network(site):
    def speed(id, value):
        return urllib.request.urlopen(urllib.request.Request(f"{site}/api/live/set", json.dumps({"id": id, "speed": value}).encode(), {"Content-Type": "application/json"}), timeout=5)
    with urllib.request.urlopen(f"{site}/api/live?session=1&lap=2&speed=5", timeout=5) as r:
        assert r.headers["Content-Type"].startswith("text/event-stream")
        stream = events(r)
        kind, hello = next(stream)
        assert kind == "hello"
        assert next(stream)[0] == "frame"
        assert speed(hello["id"], 0).status == 200
        held = [f["t"] for _, f in (next(stream) for _ in range(4))]
        assert held[-1] == held[-2]                              # paused, and still in touch
        for bad in ((hello["id"], 1000), (hello["id"], "x"), ("nobody", 1)):
            with pytest.raises(urllib.error.HTTPError):
                speed(*bad)
    for _ in range(60):                                          # leaving the page ends the race here too
        if not [t for t in threading.enumerate() if t.name == "live-race"]:
            break
        time.sleep(.1)
    else:
        pytest.fail("the race kept running after the page was closed")


def test_problems_reach_the_page(site):
    with urllib.request.urlopen(f"{site}/api/live?session=1&lap=99", timeout=5) as r:
        assert next(events(r)) == ("problem", {"error": "Nobody started lap 99 in this race. The last lap was 2."})


def test_the_leader_behind_a_safety_car_has_not_stopped():
    # the leader's gap never changes, so nothing is sent; slow laps make it look worse
    quiet = [gap(t, n, 5.0, 1.0) for t in range(100, 260, 5) for n in (1,)]
    s = state(place(2, 3, 1), place(2, 1, 2), started(5, 1, 1, 90.0), started(95, 3, 2), started(96, 1, 2), gap(96, 3, 0.0, 0.0), control(100, "SAFETY CAR DEPLOYED", "SafetyCar"), *quiet)
    assert not row(s, "VER")["out"] and s.snapshot()["headline"].startswith("VER leads")


def test_a_sector_time_shows_a_car_is_still_going():
    s = state(place(2, 1, 1), place(2, 3, 2), started(5, 1, 1, 90.0), started(95, 3, 2), gap(96, 3, 2.0, 2.0), started(230, 3, 2), gap(250, 1, 0.0, 0.0))
    assert not row(s, "VER")["out"]


def test_the_end_does_not_claim_more_than_is_known():
    s = state(place(2, 3, 1), place(2, 1, 2), started(3, 3, 58), control(9, "CHEQUERED FLAG", flag="CHEQUERED"))
    assert s.snapshot()["headline"] == "VER crossed the line first"


def test_a_page_that_lost_its_connection_picks_up_the_same_race(site):
    with urllib.request.urlopen(f"{site}/api/live?session=1&speed=2&signal=bad", timeout=5) as r:
        stream = events(r)
        hello = next(stream)[1]
        before = next(stream)[1]
        assert before["signal"]["level"] == "bad"
    with urllib.request.urlopen(f"{site}/api/live?resume={hello['id']}", timeout=5) as r:
        kind, after = next(events(r))
        assert kind == "frame" and after["t"] >= before["t"] and after["state"]["order"]
        time.sleep(1)                                # longer than the wait for a page that never returns
        assert any(t.name == "live-race" for t in threading.enumerate())


def test_coming_back_too_late_is_said_plainly(site):
    with urllib.request.urlopen(f"{site}/api/live?resume=old", timeout=5) as r:
        assert next(events(r)) == ("gone", {})


@pytest.mark.parametrize("query", ["session=x", "", "session=1&signal=awful", "session=1&speed=900", "session=1&lap=x"])
def test_a_bad_address_gets_an_answer(site, query):
    with urllib.request.urlopen(f"{site}/api/live?{query}", timeout=5) as r:
        assert next(events(r))[0] == "problem"


def test_signal_can_change_and_the_race_can_be_ended(site):
    def set(**k):
        return urllib.request.urlopen(urllib.request.Request(f"{site}/api/live/set", json.dumps(k).encode()), timeout=5)
    with urllib.request.urlopen(f"{site}/api/live?session=1&speed=5", timeout=5) as r:
        stream = events(r)
        id = next(stream)[1]["id"]
        set(id=id, signal="patchy")
        next(stream)
        assert "patchy" in [next(stream)[1]["signal"]["level"] for _ in range(3)]
        with pytest.raises(urllib.error.HTTPError):
            set(id=id, signal="awful")
        set(id=id, stop=True)
        assert [f for _, f in stream][-1]["done"]


def test_last_years_pit_cost_arrives_while_the_race_already_plays(monkeypatch):
    import lapcompare.live as live
    ready = threading.Event()
    monkeypatch.setattr(live, "earlier_cost", lambda source, info: (ready.wait(5), {"seconds": 21.0, "stops": 30, "source": "2025"})[1])
    b = Broadcast(Whole(), 1, None, 1)
    assert b.state.pits.before is None
    ready.set()
    for _ in range(100):
        if b.state.pits.before:
            break
        time.sleep(.02)
    assert b.state.pits.before["seconds"] == 21


def test_a_race_plays_without_last_years_cost(monkeypatch):
    import lapcompare.live as live
    monkeypatch.setattr(live, "earlier_cost", lambda source, info: 1 / 0)
    assert list(Broadcast(Whole(), 1, None, 100).frames())[-1]["done"]
