from datetime import datetime, timedelta

import pytest

from lapcompare.field import field
from lapcompare.source import DataError

T0 = datetime(2025, 7, 5, 14)
FIELD = 20


def base(driver, part):
    """Everyone's time: driver 1 is quickest, each next driver 0.1 s slower, each part 0.5 s quicker."""
    return round(90 + driver * .1 - part * .5, 3)


class Fake:
    """Twenty drivers, three parts. In each part a driver leaves the pits, sets a time and returns."""
    def __init__(self, name="Qualifying", edit=None, control=None, failing=(), count=FIELD):
        self.name, self.failing, self.laps, self.results = name, failing, [], []
        self.control = control or []
        for d in range(1, count + 1):
            reached = 3 if d <= 10 else 2 if d <= 15 else 1
            times = [base(d, p) if p <= reached else None for p in (1, 2, 3)]
            for p in range(1, reached + 1):
                n = (p - 1) * 3
                self.add(d, n + 1, p, 0, None, (None, 50, 40), out=True)
                self.add(d, n + 2, p, 120, times[p - 1])
                self.add(d, n + 3, p, 220, 130, (45, 45, 40))
            self.results.append({"driver_number": d, "position": d, "duration": times, "dsq": False, "dns": False, "dnf": False})
        if edit:
            edit(self)

    def add(self, d, n, part, after, time, sectors=None, out=False):
        sectors = sectors or (30, 30, round(time - 60, 3))
        self.laps.append({"driver_number": d, "lap_number": n, "lap_duration": time, "is_pit_out_lap": out,
                          "date_start": (T0 + timedelta(minutes=(part - 1) * 30, seconds=after)).isoformat() + "+00:00",
                          **{f"duration_sector_{i + 1}": s for i, s in enumerate(sectors)}})

    def lap(self, d, n):
        return next(l for l in self.laps if (l["driver_number"], l["lap_number"]) == (d, n))

    def get(self, path, *_, **q):
        if path in self.failing:
            raise DataError("no")
        if path == "sessions":
            return [{"session_key": 1, "meeting_key": 2, "session_name": self.name, "year": 2025}]
        if path == "meetings":
            return [{"meeting_name": "Test Grand Prix"}]
        if path == "drivers":
            return [{"driver_number": r["driver_number"], "name_acronym": f"D{r['driver_number']}"} for r in self.results]
        if path == "race_control":
            return [{"qualifying_phase": p, "message": "SESSION STARTED", "date": (T0 + timedelta(minutes=(p - 1) * 30)).isoformat() + "+00:00"}
                    for p in (1, 2, 3)] + self.control
        return {"laps": self.laps, "session_result": self.results}[path]


def who(r, d):
    return next(x for x in r["drivers"] if x["number"] == d)


def test_gap_to_pole_splits_into_sectors_that_add_up():
    def edit(f):
        f.lap(1, 8).update(duration_sector_1=29.9, duration_sector_2=30.1)
    r = field(Fake(edit=edit), 1)
    two = who(r, 2)
    assert r["drivers"][0]["name"] == "D1" and r["headline"] == "D1 took pole by 0.100 s"
    assert (two["part"], two["lap"], two["gap"]) == (3, 8, .1)
    assert two["sectors"] == pytest.approx([.1, -.1, .1])
    assert all(sum(d["sectors"]) == pytest.approx(d["gap"], abs=.002) for d in r["drivers"])


def test_uses_the_time_that_set_the_position_not_an_earlier_part():
    r = field(Fake(), 1)
    assert [who(r, d)["part"] for d in (10, 11, 15, 16)] == [3, 2, 2, 1]
    assert who(r, 16)["time"] == base(16, 1)


def test_margins_to_the_cut():
    r = field(Fake(), 1)
    assert [p["label"] for p in r["parts"]] == ["Q1", "Q2", "Q3"]
    assert [p["through"] for p in r["parts"]] == [15, 10, None]
    assert who(r, 15)["times"][0]["margin"] == pytest.approx(.1)       # safe
    assert who(r, 16)["times"][0]["margin"] == pytest.approx(-.1)      # missed
    assert who(r, 1)["times"][1]["margin"] == pytest.approx(1.0)
    assert who(r, 1)["times"][2]["margin"] is None and who(r, 16)["times"][1] is None


def test_twenty_two_cars_send_sixteen_through():
    assert field(Fake(count=22), 1)["parts"][0]["through"] == 16


def test_ideal_lap_joins_the_best_sectors_of_the_same_part():
    def edit(f):
        f.add(5, 20, 3, 400, None, (29.7, 30.2, None))       # given up after two sectors
        f.lap(5, 5).update(duration_sector_2=20)             # Q2: must not count towards Q3
    five = who(field(Fake(edit=edit), 1), 5)
    assert five["ideal"] == pytest.approx(base(5, 3) - .3)
    assert five["lost"] == pytest.approx(.3)
    assert five["would"] == {"place": 2, "through": False}


def test_an_ideal_lap_that_beats_the_cut_goes_through_instead_of_getting_a_place():
    def edit(f):
        f.add(17, 20, 1, 400, None, (29.7, None, None))
    d = who(field(Fake(edit=edit), 1), 17)
    assert d["would"] == {"place": None, "through": True}


def test_no_better_place_means_nothing_to_report():
    d = who(field(Fake(), 1), 7)
    assert d["lost"] == 0 and d["would"] is None


def test_deleted_laps_and_laps_quicker_than_the_official_best_are_left_out():
    def edit(f):
        f.add(5, 20, 3, 400, 87.0, (28, 29, 30))             # deleted, named in a message
        f.add(6, 20, 3, 400, 87.1, (28, 29, 30.1))           # deleted, but the message names no lap
    control = [{"message": "CAR 5 (D5) TIME 1:27.000 DELETED - TRACK LIMITS AT TURN 1 LAP 20", "date": "2025-07-05T15:10:00+00:00"}]
    r = field(Fake(edit=edit, control=control), 1)
    assert who(r, 5)["lost"] == 0 and who(r, 6)["lost"] == 0


def test_a_last_sector_that_ends_in_the_pits_or_starts_there_is_left_out():
    def edit(f):
        f.lap(5, 9)["duration_sector_3"] = 20                # the lap back to the pits
        f.lap(5, 7)["duration_sector_2"] = 20                # the lap out of the pits
        f.add(5, 10, 3, 500, None, (None, 50, 40), out=True)
    assert who(field(Fake(edit=edit), 1), 5)["lost"] == 0


def test_the_last_lap_of_a_part_is_treated_as_a_lap_back_to_the_pits():
    def edit(f):
        f.lap(16, 3)["duration_sector_3"] = 20
    assert who(field(Fake(edit=edit), 1), 16)["lost"] == 0


def test_reaching_q3_without_a_time_there():
    def edit(f):
        f.results[9]["duration"][2] = None
        f.laps = [l for l in f.laps if not (l["driver_number"] == 10 and l["lap_number"] > 6)]
    ten = who(field(Fake(edit=edit), 1), 10)
    assert ten["part"] == 2 and ten["note"] == "No time in Q3" and ten["would"] is None


def test_disqualified_and_timeless_drivers_come_last():
    def edit(f):
        f.results[3].update(position=None, dsq=True)
        f.results[19].update(duration=[None, None, None])
    r = field(Fake(edit=edit), 1)
    assert [d["number"] for d in r["drivers"]][-1] == 4 and who(r, 4)["note"] == "Disqualified"
    assert who(r, 20)["time"] is None and who(r, 20)["note"] == "No time"


def test_missing_messages_still_give_times_but_no_ideal_laps():
    r = field(Fake(failing=("race_control",)), 1)
    assert who(r, 2)["gap"] == .1 and who(r, 2)["ideal"] is None and r["notes"]


def test_sprint_qualifying_uses_its_own_names():
    assert field(Fake(name="Sprint Qualifying"), 1)["parts"][0]["label"] == "SQ1"


def test_story_says_where_pole_was_won_and_who_just_missed():
    def edit(f):
        f.add(3, 20, 3, 400, None, (29.6, None, None))
    story = " ".join(field(Fake(edit=edit), 1)["story"])
    assert "D2 lost the most to D1 in sector 3" in story
    assert "D3's three best Q3 sectors add up to 0.200 s less than D1's pole lap" in story
    assert "missed Q2 by 0.100 s" in story and "missed Q3 by 0.100 s" in story


def test_other_sessions_and_missing_results_are_refused():
    with pytest.raises(DataError, match="qualifying"):
        field(Fake(name="Race"), 1)
    with pytest.raises(DataError, match="result"):
        field(Fake(edit=lambda f: f.results.clear()), 1)


def test_a_time_without_a_place_is_called_not_classified():
    def edit(f):
        f.results[15]["position"] = None
    r = field(Fake(edit=edit), 1)
    assert r["drivers"][-1]["number"] == 16 and who(r, 16)["note"] == "Not classified"
