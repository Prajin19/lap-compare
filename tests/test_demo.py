import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest
from test_live import Whole, events
from test_simulator import at

from lapcompare.demo import Demo, Recorder
from lapcompare.server import answer, handler
from lapcompare.simulator import Simulator
from lapcompare.source import DataError, Source
from lapcompare.store import Store


def bundle(tmp_path, pages, only=(1,), laps=()):
    """A demo database holding whatever `pages` asks a pretend service for."""
    race = Whole()
    race.tables["sessions"][0] |= {"year": 2026, "circuit_key": 7, "location": "Test", "is_cancelled": False}
    r = Recorder(tmp_path / "data", tmp_path / "demo.db")
    r.downloaded = []
    def get(path, max_age=None, **q):
        rows = race.get(path, **q)
        r.keep(path, rows, **q)
        return rows
    r.get, r.circuit = get, lambda url: None
    pages(r)
    r.finish(sessions=list(only), laps=[list(x) for x in laps], years=[2026], note="One weekend.")
    return Demo(tmp_path / "demo.db")


def whole_race(source):
    source.get("sessions", 43200, year=2026)
    source.get("meetings", 43200, year=2026)
    source.get("meetings", meeting_key=5)
    list(Simulator(source, 1).messages())


def test_the_recorder_copies_every_answer_it_passes_on(tmp_path):
    r = Recorder(tmp_path / "data", tmp_path / "demo.db", fetch=lambda url: (404, "") if "weather" in url else (200, '[{"n": 1}]'), pause=0)
    assert r.get("laps", session_key=1) == [{"n": 1}] and r.get("weather", session_key=1) == [] and r.circuit("https://x/c") == [{"n": 1}]
    r.finish(sessions=[1], laps=[], years=[2026], note="")
    d = Demo(tmp_path / "demo.db")
    assert d.get("laps", session_key=1) == [{"n": 1}] and d.get("weather", session_key=1) == [] and d.circuit("https://x/c") == [{"n": 1}]


def test_the_demo_never_goes_online(tmp_path, monkeypatch):
    d = bundle(tmp_path, whole_race)
    monkeypatch.setattr("lapcompare.source._fetch", lambda url: 1 / 0)
    d.fetch = lambda url: 1 / 0
    with pytest.raises(DataError, match="demo"):
        d.get("laps", session_key=99)
    assert d.circuit("https://x/none") is None


def test_the_demo_lists_only_what_it_holds(tmp_path):
    d = bundle(tmp_path, lambda s: (whole_race(s), s.get("laps", session_key=1), s.get("stints", session_key=1), s.get("race_control", session_key=1)), laps=[(1, 1, 2)])
    assert [s["key"] for s in answer(d, "/api/sessions", {"year": "2026"})] == [1]
    assert [l["lap"] for l in answer(d, "/api/laps", {"session": "1", "driver": "1"})] == [2]
    assert answer(d, "/api/laps", {"session": "1", "driver": "3"}) == []
    about = answer(d, "/api/about", {})
    assert about == {"demo": True, "years": [2026], "note": "One weekend."}
    d.only = set()
    assert answer(d, "/api/sessions", {"year": "2026"}) == []


def test_the_full_app_says_it_is_not_a_demo(tmp_path):
    about = answer(Source(tmp_path), "/api/about", {})
    assert about["demo"] is False and about["years"][-1] == 2023 and about["years"] == sorted(about["years"], reverse=True)


@pytest.fixture
def site(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(bundle(tmp_path, whole_race), linger=.2, most=2))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_a_race_plays_in_the_demo(site):
    with urllib.request.urlopen(f"{site}/api/live?session=1&speed=100", timeout=10) as r:
        kinds = [(k, d) for k, d in events(r)]
    assert kinds[0][0] == "hello" and kinds[-1][1]["done"] and kinds[-1][1]["missing"] == []


def test_the_public_demo_does_not_play_faster_than_the_page_offers(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(bundle(tmp_path, whole_race), linger=.2, fastest=20))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/api/live"
    try:
        with urllib.request.urlopen(f"{url}?session=1&speed=100", timeout=5) as r:
            said = events(r)
            id = next(said)[1]["id"]
            assert next(said)[1]["speed"] == 20
            for asked, played in ((5, 5), (100, 20)):
                urllib.request.urlopen(urllib.request.Request(f"{url}/set", json.dumps({"id": id, "speed": asked}).encode(), {"Content-Type": "application/json"}), timeout=5).close()
                assert any(next(said)[1]["speed"] == played for _ in range(5))
    finally:
        server.shutdown()


def test_visitors_share_one_loaded_race(tmp_path):
    d = bundle(tmp_path, whole_race)
    assert d.simulator(1) is d.simulator(1)


def test_too_many_visitors_are_told_so_and_places_free_up(site):
    url = f"{site}/api/live?session=1&speed=1"
    a, b = urllib.request.urlopen(url, timeout=5), urllib.request.urlopen(url, timeout=5)
    assert next(events(a))[0] == next(events(b))[0] == "hello"
    with urllib.request.urlopen(url, timeout=5) as c:
        kind, said = next(events(c))
        assert kind == "problem" and "busy" in said["error"]
    a.close()
    for _ in range(50):
        time.sleep(.1)
        with urllib.request.urlopen(url, timeout=5) as c:
            if next(events(c))[0] == "hello":
                break
    else:
        pytest.fail("the place never came free")
    b.close()


def test_a_visitor_who_leaves_before_the_start_gives_the_place_back(tmp_path):
    from lapcompare.live import Broadcast
    race = Broadcast(bundle(tmp_path, whole_race), 1)
    race.stop()                 # its page was closed before the first frame
    done = threading.Thread(target=race.wait, daemon=True)
    done.start()
    done.join(1)
    assert not done.is_alive()


def test_pages_cannot_be_read_as_another_kind_of_file(site):
    with urllib.request.urlopen(f"{site}/", timeout=5) as r:
        assert r.headers["X-Content-Type-Options"] == "nosniff"
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(f"{site}/../store.py", timeout=5)
    assert e.value.code == 404
