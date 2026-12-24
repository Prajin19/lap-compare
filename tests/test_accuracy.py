import json

import pytest
from test_live import Whole
from test_simulator import at, lap

from lapcompare import accuracy
from lapcompare.accuracy import score, summary, update
from lapcompare.source import DataError

CARS = (1, 3, 4, 5, 6)


def race(stops=((400, 4, 20.0),), control=(), tables={}):
    """Five cars, 8 s apart. Each stop is (when it left the pits, car, seconds lost)."""
    base = {n: 8.0 * i for i, n in enumerate(CARS)}
    gap = lambda n, t: base[n] + sum(c for e, m, c in stops if m == n and t >= e)
    times = range(150, 1900, 4)
    place = lambda n, t: 1 + sorted(CARS, key=lambda c: gap(c, t)).index(n)
    positions, last = [], {}
    for t in times:
        for n in CARS:
            if last.get(n) != place(n, t):
                last[n] = place(n, t)
                positions.append({"date": at(t), "driver_number": n, "position": last[n]})
    r = Whole(laps=[lap(n, i + 1, 200 + 90 * i) for i in range(19) for n in CARS], position=positions,
              intervals=[{"date": at(t + .5), "driver_number": n, "gap_to_leader": gap(n, t), "interval": 1.0} for t in times for n in CARS],
              pit=[{"date": at(e), "driver_number": n, "lap_number": 3, "lane_duration": 25.0} for e, n, _ in stops],
              race_control=[{"date": at(199), "category": "SessionStatus", "flag": None, "scope": None, "message": "SESSION STARTED"}, *control], **tables)
    r.tables["drivers"] = [{"driver_number": n, "name_acronym": f"D{n}"} for n in CARS]
    r.tables["sessions"][0] |= {"year": 2025, "circuit_key": 7, "location": "Test"}
    return r


@pytest.fixture(autouse=True)
def last_year(monkeypatch):
    monkeypatch.setattr(accuracy, "earlier_cost", lambda source, info: {"seconds": 20.0, "stops": 30, "source": "2024"})


def test_a_stop_is_scored_against_where_the_car_really_was():
    s = score(race(), 1)
    (stop,) = s["stops"]
    assert (stop["name"], stop["now"], stop["said"], stop["was"], stop["others"]) == ("D4", 3, 5, 5, 0)       # 16 s back, then 36: behind both others
    assert stop["slow_by"] == pytest.approx(0, abs=.1) and s["rain"] is False and s["left_out"] == {}


def test_a_slow_stop_is_recognised():
    (stop,) = score(race(((400, 3, 29.0),)), 1)["stops"]
    assert (stop["said"], stop["was"]) == (4, 5) and stop["slow_by"] == pytest.approx(9, abs=.1)


def test_others_stopping_at_the_same_time_are_counted():
    a, b = score(race(((400, 3, 20.0), (410, 4, 20.0))), 1)["stops"]
    assert (a["others"], b["others"]) == (1, 1)


def test_stops_that_cannot_be_judged_are_counted_not_hidden(monkeypatch):
    say = lambda s, m: {"date": at(s), "category": "SafetyCar", "flag": None, "scope": None, "message": m}
    s = score(race(((600, 3, 20.0),), [say(500, "SAFETY CAR DEPLOYED")]), 1)
    assert s["stops"] == [] and s["left_out"] == {"slow": 1}
    s = score(race(((600, 3, 20.0),), [say(590, "SAFETY CAR DEPLOYED")]), 1)      # it came out during the stop
    assert s["stops"] == [] and s["left_out"] == {"slow": 1}
    monkeypatch.setattr(accuracy, "earlier_cost", lambda source, info: None)
    assert score(race(), 1)["left_out"] == {"unknown": 1}


def test_rain_is_known_from_the_tyres():
    stint = {"driver_number": 1, "stint_number": 1, "lap_start": 1, "lap_end": 5, "compound": "INTERMEDIATE", "tyre_age_at_start": 0}
    assert score(race(tables={"stints": [stint]}), 1)["rain"] is True


def stop(said, was, now=5, flat=None, others=0, asked=100, slow_by=0.0, name="NOR"):
    return {"name": name, "lap": 9, "asked": asked, "seen": asked + 50, "now": now, "running": 20, "said": said, "was": was, "flat": flat or said, "others": others, "slow_by": slow_by, "source": "race"}


def scored(stops, session=1, name="Testland", year=2025, rain=False, left_out={}):
    return {"session": session, "name": name, "year": year, "date": f"{year}-01-{session % 28 + 1:02}", "rain": rain, "stops": stops, "left_out": left_out}


def test_the_summary_adds_up():
    s = summary([scored([stop(8, 8), stop(8, 9)], left_out={"slow": 2}), scored([stop(8, 11, others=4)], 2, rain=True, left_out={"slow": 1, "start": 1})])
    assert s["all"] == {"stops": 3, "exact": 1, "near": 2, "races": 2}
    assert [(g["name"], g["stops"], g["near"]) for g in s["company"]] == [("Nobody else stopping", 2, 2), ("1 or 2 others stopping", 0, 0), ("3 or more others stopping", 1, 0)]
    assert [(g["name"], g["stops"]) for g in s["weather"]] == [("Dry races", 2), ("Races with rain", 1)]
    assert s["left_out"] == {"slow": 3, "start": 1}
    assert s["misses"][0]["off"] == 3 and s["misses"][0]["race"] == "Testland 2025" and len(s["misses"]) == 1
    assert s["errors"] == {"-3": 1, "-1": 1, "0": 1}           # minus: rejoined lower than predicted


def test_races_used_to_build_the_predictor_are_kept_apart():
    s = summary([scored([stop(8, 8)]), scored([stop(8, 12)], accuracy.TUNED[0])])
    assert s["all"]["stops"] == 1 and s["tuned"] == {"stops": 1, "exact": 0, "near": 0, "races": 1}
    assert [r["tuned"] for r in s["races"]] == [False, True] or [r["tuned"] for r in s["races"]] == [True, False]


def test_the_simple_guesses_only_use_what_was_known():
    early = scored([stop(9, 9, now=5, asked=0)], 1)                         # lost 4
    later = scored([stop(9, 7, now=5, asked=0), stop(9, 7, now=5, asked=10), stop(9, 7, now=5, asked=20), stop(9, 7, now=5, asked=100), stop(9, 7, now=19, asked=101)], 2)
    guesses = {g["name"]: g for g in summary([later, early])["guesses"]}
    usual = guesses["Loses the usual number of places"]
    # first race: nothing known, so no change (0 of 1); second: 5+4=9 until three stops there are seen, then 5+2=7; the last cannot be lower than P20
    assert usual["exact"] == 1 and usual["stops"] == 6
    assert guesses["Stays in the same place"]["exact"] == 0


def test_the_range_is_about_whole_races_and_is_the_same_each_time():
    races = [scored([stop(8, 8 if i % 4 else 12)] * 5, i) for i in range(1, 21)]
    s = summary(races)
    low, high = s["range"]
    assert low < 75 < high and high - low > 20 and summary(races)["range"] == [low, high]


def test_reasons_for_misses():
    s = summary([scored([stop(5, 9, others=3), stop(5, 9, slow_by=6.0), stop(5, 8), stop(5, 9, slow_by=None)])])
    assert [m["why"] for m in s["misses"]] == ["3 others stopped at the same time", "The stop took 6 s longer than usual", "Not explained", "Not explained"]


def test_no_results_yet():
    with pytest.raises(DataError, match="accuracy"):
        summary([])


def test_results_are_kept_and_only_new_races_are_scored(tmp_path, monkeypatch):
    file, asked = tmp_path / "a.json", []
    rows = [{"session_key": k, "session_name": n, "event": f"{k} Grand Prix", "date_start": f"2025-0{k}-01"} for k, n in ((1, "Race"), (2, "Qualifying"), (3, "Race"), (4, "Race"))]
    monkeypatch.setattr(accuracy, "finished", lambda source, year: rows)
    def fake(source, session):
        asked.append(session)
        if session == 4:
            raise DataError("busy")
        return {"rain": False, "stops": [], "left_out": {}}
    monkeypatch.setattr(accuracy, "score", fake)
    update(None, [2025], file)
    assert asked == [1, 3, 4] and [r["session"] for r in json.loads(file.read_text("utf-8"))] == [1, 3]
    update(None, [2025], file)
    assert asked == [1, 3, 4, 4]                  # only the one that failed is tried again
    update(None, [2025], file, again=True)
    assert asked[4:] == [1, 3, 4] and len(json.loads(file.read_text("utf-8"))) == 2


def test_the_page_gets_the_report_or_a_plain_reason(tmp_path, monkeypatch):
    from lapcompare.server import answer
    monkeypatch.setattr(accuracy, "RESULTS", tmp_path / "a.json")
    with pytest.raises(DataError, match="lapcompare.accuracy"):
        answer(None, "/api/accuracy", {})
    (tmp_path / "a.json").write_text(json.dumps([scored([stop(8, 8)])]), "utf-8")
    assert answer(None, "/api/accuracy", {})["all"]["near"] == 1
