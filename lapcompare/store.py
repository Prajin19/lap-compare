"""Module 14: every downloaded answer, compressed, in one database file."""
import contextlib
import hashlib
import json
import sqlite3
import threading
import time
import zlib
from pathlib import Path

MISSING = object()


class Store:
    """Answers by web address. Safe to use from many threads and from two copies of the app."""

    def __init__(self, path, read_only=False):
        self.path, self.read_only, self._lock = Path(path), read_only, threading.Lock()
        where = f"{self.path.resolve().as_uri()}?mode=ro&immutable=1" if read_only else str(self.path)
        self._db = sqlite3.connect(where, uri=read_only, timeout=30, check_same_thread=False, isolation_level=None)
        if not read_only:
            self._prepare()

    def _prepare(self):
        for attempt in range(100):          # another copy may be opening it at this moment, and this step does not wait by itself
            try:
                self._db.execute("pragma journal_mode = wal")
                break
            except sqlite3.OperationalError:
                if attempt == 99:
                    raise
                time.sleep(.05)
        self._db.execute("create table if not exists answers (key text primary key, url text not null, saved real not null, body blob not null) without rowid")
        self._db.execute("create table if not exists about (name text primary key, value text not null)")

    @staticmethod
    def key(url):
        return hashlib.sha256(url.encode()).hexdigest()[:24]

    def __len__(self):
        with self._lock:
            return self._db.execute("select count(*) from answers").fetchone()[0]

    def get(self, url, max_age=None):
        """The saved answer, or MISSING if there is none, it is older than `max_age` seconds, or it is damaged."""
        with self._lock:
            row = self._db.execute("select saved, body from answers where key = ?", (self.key(url),)).fetchone()
        if not row or (max_age is not None and time.time() - row[0] >= max_age):
            return MISSING
        try:
            return json.loads(zlib.decompress(row[1]))
        except (zlib.error, ValueError):
            return MISSING

    def put(self, url, data, saved=None):
        """Saves an answer. A full or locked disk is no reason to stop: it is then just not kept."""
        if self.read_only:
            return
        body = zlib.compress(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode(), 6)
        with contextlib.suppress(sqlite3.Error), self._lock:
            self._db.execute("insert or replace into answers values (?, ?, ?, ?)", (self.key(url), url, saved or time.time(), body))

    def about(self, name, value=None):
        """Reads a note about this database, or writes one."""
        with self._lock:
            if value is not None:
                self._db.execute("insert or replace into about values (?, ?)", (name, json.dumps(value)))
                return value
            row = self._db.execute("select value from about where name = ?", (name,)).fetchone()
        return row and json.loads(row[0])

    def close(self):
        """Leaves everything in the one file."""
        with self._lock:
            if not self.read_only:
                self._db.execute("pragma journal_mode = delete")
                self._db.execute("vacuum")
            self._db.close()
