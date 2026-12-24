from lapcompare.conditions import deleted_laps, differences, tyre_for, weather_at


def lap(driver, number, time):
    return {"driver_number": driver, "lap_number": number, "lap_duration": time}


def says(*messages):
    return [{"message": m} for m in messages]


LAPS = [lap(6, 14, 84.101), lap(6, 15, 102.395), lap(12, 5, 84.94), lap(12, 6, 104.642),
        lap(27, 3, 111.988), lap(27, 4, 317.17), lap(51, 8, 115.114), lap(51, 9, None)]


def test_matches_by_time_because_the_stated_lap_number_can_be_one_out():
    m = says("CAR 6 (HAD) TIME 1:24.101 DELETED - TRACK LIMITS AT TURN 1 LAP 15 19:05:02")
    assert deleted_laps(m, LAPS) == {(6, 14)}


def test_without_a_time_uses_the_offset_seen_in_this_session():
    m = says("CAR 12 (ANT) TIME 1:24.940 DELETED - TRACK LIMITS AT TURN 1 LAP 6 18:15:27",
             "CAR 51 (CAM) LAP DELETED - TRACK LIMITS AT TURN 2 LAP 9 18:15:53 (PIT)")
    assert deleted_laps(m, LAPS) == {(12, 5), (51, 8)}


def test_without_a_time_or_a_known_offset_nothing_is_guessed():
    m = says("CAR 51 (CAM) LAP DELETED - TRACK LIMITS AT TURN 2 LAP 9 18:15:53 (PIT)",
             "CAR 27 (HUL) LAP DELETED - TRACK LIMITS AT TURN 16 (NEXT LAP PIT)")
    assert deleted_laps(m, LAPS) == set()


def test_reinstated_laps_count_again():
    m = says("CAR 12 (ANT) TIME 1:24.940 DELETED - TRACK LIMITS AT TURN 1 LAP 6 18:15:27",
             "CAR 27 (HUL) LAP DELETED - TRACK LIMITS AT TURN 1 LAP 4 18:08:25",
             "CAR 27 (HUL) LAP 4 WILL BE REINSTATED")
    assert deleted_laps(m, LAPS) == {(12, 5)}


def test_same_time_twice_picks_the_lap_nearest_the_stated_number():
    laps = [lap(23, 5, 90.732), lap(23, 23, 90.732)]
    m = says("CAR 23 (ALB) TIME 1:30.732 DELETED - TRACK LIMITS AT TURN 1 LAP 23 17:38:04")
    assert deleted_laps(m, laps) == {(23, 23)}


def test_tyre_age_counts_from_the_start_of_the_stint():
    stints = [{"driver_number": 1, "lap_start": 1, "lap_end": 3, "compound": "HARD", "tyre_age_at_start": 0},
              {"driver_number": 1, "lap_start": 4, "lap_end": 6, "compound": "SOFT", "tyre_age_at_start": 3}]
    assert tyre_for(stints, 1, 5) == {"compound": "soft", "age": 4}
    assert tyre_for(stints, 1, 9) is None
    assert tyre_for([stints[0] | {"compound": None}], 1, 2) is None


def test_weather_is_the_nearest_reading_within_ten_minutes():
    row = lambda clock, t: {"date": f"2026-12-05T{clock}+00:00", "track_temperature": t, "air_temperature": 25, "rainfall": 0}
    rows = [row("15:00:00", 30.0), row("15:01:00", 31.0)]
    assert weather_at(rows, "2026-12-05T15:00:50+00:00") == {"track": 31.0, "air": 25, "rain": False}
    assert weather_at(rows, "2026-12-05T16:00:00+00:00") is None


def test_a_track_sensor_dropout_is_not_taken_for_a_temperature():
    row = lambda minute, t: {"date": f"2026-12-05T14:{minute}:00+00:00", "track_temperature": t, "air_temperature": 25, "rainfall": 0}
    rows = [row(m, 0.0 if m == 33 else 28.2) for m in range(30, 40)]
    assert weather_at(rows, "2026-12-05T14:33:05+00:00")["track"] == 28.2
    # a cold track, and one that really is cooling quickly, are kept
    assert weather_at([row(m, 3.0) for m in range(30, 40)], "2026-12-05T14:33:05+00:00")["track"] == 3
    assert weather_at([row(m, 40 - 2 * (m - 30)) for m in range(30, 40)], "2026-12-05T14:33:05+00:00")["track"] == 34


def test_says_when_two_laps_are_not_like_for_like():
    soft, old = {"compound": "soft", "age": 0}, {"compound": "soft", "age": 5}
    dry, hot, wet = ({"track": t, "air": 20, "rain": r} for t, r in ((30, False), (35, False), (30, True)))
    names = ("VER", "LEC")
    assert differences(names, (soft, soft), (dry, dry)) == []
    assert differences(names, (soft, old), (dry, dry)) == ["LEC's tyres were 5 laps older"]
    assert differences(names, (soft, {"compound": "hard", "age": 0}), (dry, dry)) == ["VER was on soft tyres and LEC on hard"]
    assert differences(names, (soft, soft), (dry, hot)) == ["the track was 5 °C hotter for LEC"]
    assert differences(names, (soft, soft), (wet, dry)) == ["it was raining for VER only"]
    assert differences(names, (None, soft), (None, dry)) == []
