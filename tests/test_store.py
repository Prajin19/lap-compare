import json
import os
import sqlite3
import threading

from lapcompare.source import Source
from lapcompare.store import MISSING, Store

U = "https://api.openf1.org/v1/laps?session_key=1"


def test_keeps_an_answer_with_its_address_and_age(tmp_path):
    s = Store(tmp_path / "a.db")
    assert s.get(U) is MISSING
    s.put(U, [{"n": "é"}])
    assert Store(tmp_path / "a.db").get(U) == [{"n": "é"}]
    assert s.get(U, max_age=60) == [{"n": "é"}] and s.get(U, max_age=-1) is MISSING
    s.put(U, [])
    assert s.get(U) == [] and len(s) == 1


def test_is_much_smaller_than_the_text(tmp_path):
    rows = [{"date": f"2026-01-01T00:00:{i % 60:02}", "driver_number": 1, "x": i, "y": 5, "z": 0} for i in range(20000)]
    Store(tmp_path / "a.db").put(U, rows)
    assert sum(f.stat().st_size for f in tmp_path.iterdir()) < len(json.dumps(rows)) / 4


def test_old_files_are_taken_over_and_left_in_place(tmp_path):
    old = tmp_path / (Store.key(U) + ".json")
    old.write_text('[{"n": 7}]', "utf-8")
    os.utime(old, (1000, 1000))
    s = Source(tmp_path, lambda url: 1 / 0, pause=0)
    assert s.get("laps", session_key=1) == [{"n": 7}]
    assert old.exists() and len(s.store) == 1
    old.unlink()
    assert s.get("laps", session_key=1) == [{"n": 7}]
    assert s.store.get(U, max_age=3600) is MISSING          # it keeps its real age


def test_a_damaged_entry_counts_as_missing(tmp_path):
    s = Store(tmp_path / "a.db")
    s.put(U, [1])
    with sqlite3.connect(tmp_path / "a.db") as db:
        db.execute("update answers set body = x'00'")
    assert s.get(U) is MISSING


def test_many_threads_and_two_copies_of_the_app_can_share_it(tmp_path):
    failed = []
    def work(n):
        try:
            s = Store(tmp_path / "a.db")
            for i in range(15):
                s.put(f"{U}&{n}={i}", [n, i])
                assert s.get(f"{U}&{n}={i}") == [n, i]
        except Exception as e:
            failed.append(e)
    threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not failed and len(Store(tmp_path / "a.db")) == 90


def test_a_read_only_store_cannot_be_changed(tmp_path):
    first = Store(tmp_path / "a.db")
    first.put(U, [1])
    first.close()                       # everything is now in the one file
    assert [f.name for f in tmp_path.iterdir()] == ["a.db"]
    s = Store(tmp_path / "a.db", read_only=True)
    s.put(U, [2])
    assert s.get(U) == [1]
