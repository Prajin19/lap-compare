import pytest
from test_live import control, state
from test_faults import msg

from lapcompare.simulator import Message
from lapcompare.pitstop import PitStops, rejoin


def race(cost=20.0, exit=130, lane=25, others=(2, 3, 4)):
    """Car 1 stops and leaves the pits at 130; the others drive on, 5 s apart."""
    p = PitStops()
    for t in range(60, 200, 4):
        for i, n in enumerate(others):
            p.gap(t, n, 5.0 * i)
        p.gap(t, 1, 12.0 + (cost if t >= exit else 0))
    p.stop(exit, 1, lane)
    return p


def test_the_cost_is_the_time_lost_to_cars_that_did_not_stop():
    c = race().cost(200)
    assert c["seconds"] == pytest.approx(20) and (c["stops"], c["source"]) == (1, "race")


def test_a_leader_who_stops_too_does_not_spoil_it():
    p = PitStops()
    for t in range(60, 200, 4):
        for n in (2, 3, 4, 5):                    # everyone's gap shrinks by 20 s when the leader stops at 110
            p.gap(t, n, 30.0 + n - (20 if t >= 110 else 0))
        p.gap(t, 1, 40.0 + (20 if t >= 130 else 0) - (20 if t >= 110 else 0))
    p.stop(130, 1, 25)
    assert p.cost(200)["seconds"] == pytest.approx(20)


def test_the_cost_is_not_known_until_the_car_is_back_up_to_speed():
    p = race()
    assert p.cost(135) is None and p.cost(181)["stops"] == 1


def test_stops_while_the_race_is_slowed_are_left_out():
    assert race().cost(200, slow=[(100, 120)]) is None
    assert race().cost(200, slow=[(100, None)]) is None
    assert race().cost(200, slow=[(20, 60)])["stops"] == 1


def test_one_bad_stop_does_not_move_the_cost_much():
    p = race()
    for n, (exit, cost) in enumerate(((330, 21.0), (530, 45.0), (730, 20.5)), 10):
        for t in range(exit - 70, exit + 60, 4):
            for i, o in enumerate((2, 3, 4)):
                p.gap(t, o, 5.0 * i)
            p.gap(t, n, 12.0 + (cost if t >= exit else 0))
        p.stop(exit, n, 25)
    assert p.cost(900)["seconds"] == pytest.approx(20.75) and p.cost(900)["stops"] == 4


def test_last_years_cost_is_used_until_this_race_has_enough_stops():
    p = race()
    p.before = {"seconds": 23.0, "stops": 30, "source": "2025"}
    assert p.cost(200)["source"] == "2025"
    p.enough = 1
    assert p.cost(200)["source"] == "race"


def test_a_stop_told_twice_or_without_a_time_counts_once_or_not_at_all():
    p = race()
    p.stop(130, 1, 25)
    p.stop(131, 2, None)
    assert p.cost(200)["stops"] == 1


def car(n, gap, interval=None, out=False):
    return {"number": n, "name": f"C{n}", "gap": gap, "interval": interval, "out": out, "position": n}


ORDER = [car(1, None), car(2, 4.0, 4.0), car(3, 15.0, 11.0), car(4, 21.5, 6.5), car(5, 40.0, 18.5)]


def test_where_each_car_would_rejoin():
    r = {x["number"]: x for x in rejoin(ORDER, 20)}
    assert (r[1]["place"], r[1]["lost"], r[1]["ahead"], r[1]["behind"]) == (3, 2, {"name": "C3", "gap": 5.0}, {"name": "C4", "gap": 1.5})
    assert (r[2]["place"], r[2]["ahead"]["name"], r[2]["ahead"]["gap"], r[2]["behind"]["name"]) == (4, "C4", 2.5, "C5")
    assert (r[5]["place"], r[5]["lost"], r[5]["behind"]) == (5, 0, None)


def test_lapped_and_stopped_cars():
    order = [*ORDER, car(6, "+1 LAP", 3.0), car(7, "+1 LAP", "+1 LAP"), car(8, 5.0, 5.0, out=True)]
    r = {x["number"]: x for x in rejoin(order, 20)}
    assert set(r) == {1, 2, 3, 4, 5, 6}                # 6 follows 5 by 3 s; nobody knows where 7 is
    assert r[5]["behind"] is None or r[5]["ahead"]["name"] == "C6"
    assert r[1]["place"] == 3


def test_nothing_is_predicted_without_gaps():
    assert rejoin([car(1, None), car(2, None)], 20) == [] and rejoin([], 20) == []


def test_the_race_state_predicts_only_while_racing():
    position = lambda n, p: msg(1, "position", {"driver_number": n, "position": p, "date": "1"})
    gap = lambda t, n, g: msg(t, "intervals", {"driver_number": n, "gap_to_leader": g, "interval": g, "date": str(t)})
    lap = msg(5, "laps", {"driver_number": 1, "lap_number": 3, "lap_duration": None})
    s = state()
    for m in (position(1, 1), position(2, 2), gap(6, 2, 4.0), lap):
        s.apply(m)
    s.pits.before = {"seconds": 20.0, "stops": 9, "source": "2025"}
    p = s.snapshot()["pit"]
    assert p["cost"]["seconds"] == 20 and [(r["name"], r["place"]) for r in p["rejoin"]] == [("NOR", 2), ("2", 2)]
    say = lambda *a, **k: s.apply(Message(*control(*a, **k)))
    say(20, "SAFETY CAR DEPLOYED", "SafetyCar")
    assert s.snapshot()["pit"] == {"cost": None, "rejoin": [], "why": "slow"}
    s.pits.before = None
    say(30, "TRACK CLEAR", flag="CLEAR")
    assert s.slow == [(20, 30)]
    assert s.snapshot()["pit"]["why"] == "unknown"


def test_cars_still_in_the_pit_lane_are_not_used_for_comparison():
    p = PitStops()
    for t in range(60, 260, 4):
        p.gap(t, 1, 12.0 + (20 if t >= 130 else 0))
        for i, n in enumerate((2, 3, 4)):
            p.gap(t, n, 5.0 * i)
        for i, n in enumerate((5, 6, 7, 8, 9)):         # five more go in just behind, and are losing time at 150
            p.gap(t, n, 30.0 + i + min(20, max(0, t - 135)))
    p.stop(130, 1, 25)
    for i, n in enumerate((5, 6, 7, 8, 9)):
        p.stop(160 + i, n, 25)
    assert p.cost(155) is None
    assert p.cost(181)["seconds"] == pytest.approx(20)


def test_while_few_stops_are_known_the_quickest_counts():
    p = race(cost=33.0)
    for t in range(260, 460, 4):
        for i, o in enumerate((2, 3, 4)):
            p.gap(t, o, 5.0 * i)
        p.gap(t, 9, 12.0 + (20 if t >= 330 else 0))
    p.stop(330, 9, 25)
    assert p.cost(500)["seconds"] == pytest.approx(20)


def test_last_years_cost_comes_from_its_whole_race():
    from test_live import Whole
    from test_simulator import at, lap
    from lapcompare.pitstop import earlier_cost
    race = Whole(laps=[lap(n, i + 1, 200 + 90 * i) for i in range(20) for n in (1, 3, 4, 5)],
                 position=[{"date": at(150), "driver_number": n, "position": i} for i, n in enumerate((1, 3, 4, 5), 1)],
                 pit=[{"date": at(400), "driver_number": 5, "lap_number": 3, "lane_duration": 25.0}],
                 intervals=[{"date": at(t), "driver_number": n, "gap_to_leader": g + (20 if n == 5 and t >= 400 else 0), "interval": 1.0} for t in range(200, 1900, 4) for n, g in ((3, 2.0), (4, 5.0), (5, 9.0))])
    asked = []
    real = race.get
    race.get = lambda path, **q: (asked.append((path, q)), real(path, **q))[1]
    c = earlier_cost(race, {"year": 2026, "circuit_key": 70})
    assert asked[0] == ("sessions", {"year": 2025, "circuit_key": 70, "session_name": "Race"})
    assert c == {"seconds": pytest.approx(20), "stops": 1, "source": "2025"}
    race.tables["sessions"] = []
    assert earlier_cost(race, {"year": 2023, "circuit_key": 70}) is None


def test_stops_passed_over_when_jumping_ahead_are_measured_too():
    s = state()
    for n in (1, 2, 3, 4, 5):
        s.apply(msg(2, "position", {"driver_number": n, "position": n, "date": "2"}))
    for t in range(60, 1400, 4):                    # no snapshot is taken on the way
        for n in (2, 3, 4, 5):
            g = 3.0 * n + (20 if n == 5 and t >= 130 else 0)
            s.apply(msg(t, "intervals", {"driver_number": n, "gap_to_leader": g, "interval": 1.0, "date": str(t)}))
        if t == 132:
            s.apply(msg(130, "pit", {"driver_number": 5, "lap_number": 2, "lane_duration": 25.0, "date": "130"}))
    assert s.pits.cost(1400) == {"seconds": pytest.approx(20), "stops": 1, "source": "race"}
