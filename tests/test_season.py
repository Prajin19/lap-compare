import pytest

from lapcompare.season import season
from lapcompare.source import DataError

TEAMS = {1: ("NOR", "McLaren"), 2: ("PIA", "McLaren"), 3: ("VER", "Red Bull"), 4: ("LAW", "Red Bull"), 5: ("TSU", "Racing Bulls"), 6: ("HAD", "Racing Bulls")}


def times(*t):
    return [*t, None, None, None][:3]


class Fake:
    """Rounds are {driver: [Q1, Q2, Q3]}. `teams` changes who drives where from a given round."""
    def __init__(self, rounds, teams=None, edit=None, failing=(), extra=()):
        self.rounds, self.teams, self.edit, self.failing, self.extra = rounds, teams or {}, edit or {}, failing, list(extra)

    def get(self, path, *_, **q):
        if path == "meetings":
            return [{"meeting_key": i, "meeting_name": f"Round {i} Grand Prix"} for i in range(len(self.rounds) + 5)]
        if path == "sessions":
            rows = [{"session_key": 100 + i, "meeting_key": i, "session_name": "Qualifying", "location": "X",
                     "date_start": f"2025-03-{i + 1:02}T10:00:00+00:00", "date_end": f"2025-03-{i + 1:02}T11:00:00+00:00"} for i in range(len(self.rounds))]
            return rows[::-1] + self.extra
        i = q["session_key"] - 100
        if (path, i) in self.failing:
            raise DataError("busy")
        if path == "drivers":
            who = TEAMS | {n: v for start, change in self.teams.items() if i >= start for n, v in change.items()}
            return [{"driver_number": n, "name_acronym": c, "full_name": c + " Full", "team_name": t} for n, (c, t) in who.items() if n in self.rounds[i]]
        rows = self.rounds[i]
        key = lambda n: next(((-j, rows[n][j]) for j in (2, 1, 0) if rows[n][j]), (1, 0))
        out = [{"driver_number": n, "position": p + 1, "duration": rows[n], "dsq": False} for p, n in enumerate(sorted(rows, key=key))]
        for r in out:
            r.update(self.edit.get((i, r["driver_number"]), {}))
        return out


def team(r, name):
    return [p for p in r["pairs"] if p["team"] == name]


def test_scores_and_the_typical_gap():
    f = Fake([{1: times(80, 79, 78.0), 2: times(80, 79, 78.1)}, {1: times(80, 79, 78.3), 2: times(80, 79, 78.0)}, {1: times(80, 79, 78.0), 2: times(80, 79, 79.5)}])
    p, = team(season(f, 2025), "McLaren")
    assert (p["a"]["name"], p["a"]["wins"], p["b"]["name"], p["b"]["wins"]) == ("NOR", 2, "PIA", 1)
    assert p["gap"] == pytest.approx(.1)                       # the 1.5 s day does not distort it
    assert [r["gap"] for r in p["rounds"]] == pytest.approx([.1, -.3, 1.5])
    assert [r["round"] for r in p["rounds"]] == [0, 1, 2] and p["rounds"][0]["session"] == 100


def test_the_driver_who_leads_comes_first():
    p, = team(season(Fake([{1: times(81), 2: times(80)}]), 2025), "McLaren")
    assert p["a"]["name"] == "PIA" and p["rounds"][0]["gap"] == pytest.approx(1)


def test_uses_the_last_part_both_set_a_time_in():
    f = Fake([{1: times(80, 79.0, 78), 2: times(80.4, 79.2)}, {1: times(80, 79), 2: times(80.3)}])
    p, = team(season(f, 2025), "McLaren")
    assert [(r["part"], r["gap"]) for r in p["rounds"]] == [("Q2", pytest.approx(.2)), ("Q1", pytest.approx(.3))]


def test_no_time_or_no_place_is_left_out_and_listed():
    f = Fake([{1: times(80), 2: times(None)}, {1: times(80), 2: times(80.1)}, {1: times(80), 2: times(80.1)}], edit={(2, 1): {"position": None, "dsq": True}})
    p, = team(season(f, 2025), "McLaren")
    assert len(p["rounds"]) == 1
    assert [(x["event"], x["why"]) for x in p["left_out"]] == [("Round 0", "PIA set no time"), ("Round 2", "NOR was disqualified")]


def test_a_swap_makes_new_pairs_and_follows_the_person():
    r = season(Fake([{3: times(80), 4: times(81), 5: times(82), 6: times(82.1)}] * 3,
                    teams={1: {4: ("LAW", "Racing Bulls"), 5: ("TSU", "Red Bull")}}), 2025)
    red = {(p["a"]["name"], p["b"]["name"]): len(p["rounds"]) for p in team(r, "Red Bull")}
    assert red == {("VER", "LAW"): 1, ("VER", "TSU"): 2}
    assert len(team(r, "Racing Bulls")) == 2
    assert [len(p["rounds"]) for p in team(r, "Red Bull")] == [2, 1]      # the longer pairing first


def test_the_same_person_with_another_number_is_still_one_person():
    f = Fake([{1: times(80), 2: times(81)}, {1: times(80), 9: times(81)}], teams={1: {9: ("PIA", "McLaren")}})
    p, = team(season(f, 2025), "McLaren")
    assert len(p["rounds"]) == 2


def test_an_exact_tie_goes_to_the_better_place():
    p, = team(season(Fake([{1: times(80), 2: times(80)}]), 2025), "McLaren")
    assert (p["a"]["name"], p["a"]["wins"], p["b"]["wins"], p["rounds"][0]["winner"]) == ("NOR", 1, 0, "a")


def test_quickest_teams_come_first():
    r = season(Fake([{3: times(82), 4: times(82.5), 1: times(80), 2: times(81)}]), 2025)
    assert [p["team"] for p in r["pairs"]] == ["McLaren", "Red Bull"]


def test_a_round_that_cannot_be_loaded_is_named_and_the_rest_still_works():
    r = season(Fake([{1: times(80), 2: times(81)}] * 3, failing={("session_result", 1)}), 2025)
    assert len(team(r, "McLaren")[0]["rounds"]) == 2
    assert any("Round 1" in n for n in r["notes"])


def test_a_round_without_results_yet_is_named():
    f = Fake([{1: times(80), 2: times(81)}, {}])
    assert any("Round 1" in n for n in season(f, 2025)["notes"])


def test_sprint_cancelled_and_future_sessions_are_ignored():
    row = {"session_key": 190, "meeting_key": 1, "location": "X", "date_start": "2025-04-01T10:00:00+00:00", "date_end": "2025-04-01T11:00:00+00:00"}
    extra = [row | {"session_name": "Sprint Qualifying"}, row | {"session_name": "Qualifying", "is_cancelled": True},
             row | {"session_name": "Qualifying", "date_end": "2999-01-01T11:00:00+00:00"}]
    assert len(season(Fake([{1: times(80), 2: times(81)}], extra=extra), 2025)["rounds"]) == 1


def test_story_names_the_closest_and_the_most_one_sided_pairs():
    rounds = [{1: times(80), 2: times(80.05), 3: times(80), 4: times(80.9)}] * 5
    r = season(Fake(rounds), 2025)
    assert r["headline"] == "NOR and PIA were the closest teammates"
    assert r["story"] == ["NOR and PIA were typically 0.050 s apart. NOR was ahead 5–0.",
                          "VER and LAW had the biggest gap, typically 0.900 s. VER was ahead 5–0."]


def test_short_pairings_do_not_make_the_headline():
    r = season(Fake([{1: times(80), 2: times(80.05)}] * 2), 2025)
    assert "2025" in r["headline"] and r["story"] == []


def test_problems_are_plain_messages():
    with pytest.raises(DataError, match="2023"):
        season(Fake([]), 2022)
    with pytest.raises(DataError, match="finished"):
        season(Fake([]), 2025)
    with pytest.raises(DataError, match="could not be loaded"):
        season(Fake([{1: times(80), 2: times(81)}], failing={("drivers", 0)}), 2025)


def test_flags_a_weekend_where_the_quicker_driver_was_placed_lower():
    f = Fake([{1: times(80, 79.0), 2: times(80, 79.1, 78)}, {1: times(80), 2: times(81)}])
    r = season(f, 2025)
    p, = team(r, "McLaren")
    assert [(x["winner"], x["placed_lower"]) for x in p["rounds"]] == [("a", True), ("a", False)]
    assert any("Round 0" in n and "PIA" in n for n in r["notes"])


def test_a_pair_needs_half_the_season_to_make_the_headline():
    short = {3: times(80), 4: times(80.01)}
    rounds = [{1: times(80), 2: times(80.05), **(short if i < 6 else {3: times(80)})} for i in range(14)]
    assert season(Fake(rounds), 2025)["headline"].startswith("NOR and PIA")
