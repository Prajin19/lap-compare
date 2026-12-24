import pytest
from lapcompare.source import DataError, Source


def test_caches_answers_on_disk(tmp_path):
    calls = []
    def fetch(url):
        calls.append(url)
        return 200, '[{"n": 1}]'
    for _ in range(2):
        assert Source(tmp_path, fetch, pause=0).get("laps", session_key=1) == [{"n": 1}]
    assert len(calls) == 1


def test_does_not_cache_empty_answers(tmp_path):
    answers = iter([(200, "[]"), (200, '[{"n": 1}]')])
    s = Source(tmp_path, lambda url: next(answers), pause=0)
    assert s.get("laps") == []
    assert s.get("laps") == [{"n": 1}]


def test_treats_not_found_as_no_data(tmp_path):
    s = Source(tmp_path, lambda url: (404, '{"detail":"No results found."}'), pause=0)
    assert s.get("laps") == []


def test_retries_when_rate_limited_then_explains(tmp_path):
    answers = iter([(429, ""), (200, '[{"n": 1}]')])
    assert Source(tmp_path / "a", lambda url: next(answers), pause=0).get("laps") == [{"n": 1}]
    with pytest.raises(DataError, match="busy"):
        Source(tmp_path / "b", lambda url: (429, ""), pause=0).get("laps")


def test_network_failure_is_a_plain_message(tmp_path):
    def fetch(url):
        raise OSError("boom")
    with pytest.raises(DataError, match="reach"):
        Source(tmp_path, fetch, pause=0).get("laps")


def test_missing_circuit_is_none(tmp_path):
    assert Source(tmp_path, lambda url: (404, ""), pause=0).circuit("https://x/1") is None
    assert Source(tmp_path, lambda url: (200, "{}"), pause=0).circuit(None) is None


def test_an_answer_that_cannot_be_saved_is_still_used(tmp_path):
    s = Source(tmp_path, lambda url: (200, '[{"n": 1}]'), pause=0)
    s.store._db.execute("drop table answers")
    s.store._db.execute("create table answers (key, url, saved, body, more not null)")
    assert s.get("laps") == [{"n": 1}]
    assert len(s.store) == 0


def test_a_finishing_place_that_is_not_a_number_means_no_place(tmp_path):
    rows = '[{"position": 1}, {"position": "RT"}, {"position": "3"}, {"position": null}]'
    s = Source(tmp_path, lambda url: (200, rows), pause=0)
    for _ in range(2):      # downloaded, then from disk
        assert [r["position"] for r in s.get("session_result", session_key=1)] == [1, None, 3, None]


def test_keeps_to_thirty_requests_in_any_minute(tmp_path, monkeypatch):
    now, sent = [0.0], []
    monkeypatch.setattr("lapcompare.source.time.monotonic", lambda: now[0])
    monkeypatch.setattr("lapcompare.source.time.sleep", lambda s: now.__setitem__(0, now[0] + s))
    s = Source(tmp_path, lambda url: sent.append(now[0]) or (200, '[{"n": 1}]'))
    for i in range(70):
        s.get("laps", session_key=i)
    assert all(later - first >= 60 for first, later in zip(sent, sent[30:]))
    assert sent[29] < 15        # a first burst is not held back
    assert sent[-1] < 150
