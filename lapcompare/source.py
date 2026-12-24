"""Download from OpenF1 and MultiViewer, keeping every answer."""
import contextlib
import http.client
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path
from urllib.parse import urlencode

from .store import MISSING, Store

OPENF1 = "https://api.openf1.org/v1/"
PER_MINUTE = 30     # the free limit, along with 3 a second


class DataError(Exception):
    """A problem to show the user as it is worded."""


def _connect(address, timeout=None, source_address=None):
    """Try IPv4 first: a broken IPv6 route otherwise costs a full timeout per address."""
    error = OSError("no address found")
    for family, kind, proto, _, where in sorted(socket.getaddrinfo(*address, type=socket.SOCK_STREAM),
                                                key=lambda i: i[0] != socket.AF_INET):
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(timeout)
            sock.connect(where)
            return sock
        except OSError as e:
            sock.close()
            error = e
    raise error


class _Connection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _connect


class _Https(urllib.request.HTTPSHandler):
    def https_open(self, request):
        return self.do_open(_Connection, request)


_opener = urllib.request.build_opener(_Https)


def _fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "lap-compare/1.0"})
    try:
        with _opener.open(request, timeout=20) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, ""


class Source:
    def __init__(self, cache_dir, fetch=_fetch, pause=0.35):
        self.dir, self.fetch, self.pause = Path(cache_dir), fetch, pause
        self.dir.mkdir(parents=True, exist_ok=True)
        self.store, self._pace = Store(self.dir / "lapcompare.db"), threading.Lock()
        self._sent = deque(maxlen=PER_MINUTE)     # when the latest requests went out

    def get(self, path, max_age=None, **params):
        """Rows for an OpenF1 query. `max_age` in seconds; None keeps them for good."""
        query = urlencode(params)
        rows = self._load(OPENF1 + path + ("?" + query if query else ""), max_age) or []
        if path == "session_result":
            for r in rows:  # a few places are text, such as "RT" for retired
                place = r.get("position")
                r["position"] = int(place) if str(place).isdigit() else None
        return rows

    def circuit(self, url):
        """Track outline and corners, or None when there is none."""
        if not url:
            return None
        try:
            return self._load(url)
        except DataError:
            return None  # the comparison still works without corner numbers

    def _load(self, url, max_age=None):
        data = self.store.get(url, max_age)
        if data is not MISSING:
            return data
        old = self.dir / (Store.key(url) + ".json")         # answers used to be kept as one file each
        with contextlib.suppress(OSError, ValueError):
            saved = old.stat().st_mtime
            if max_age is None or time.time() - saved < max_age:
                data = json.loads(old.read_text("utf-8"))
                self.store.put(url, data, saved)
                return data
        data = self._download(url)
        if data:
            self.store.put(url, data)
        return data

    def _download(self, url):
        for attempt in range(6):
            time.sleep(self.pause * 15 * attempt)     # long enough in all for a full minute's limit to clear
            with self._pace:  # requests may overlap, but start no faster than the rate limit
                if len(self._sent) == PER_MINUTE:
                    time.sleep(max(0, self._sent[0] + 61 - time.monotonic()))
                time.sleep(self.pause)
                self._sent.append(time.monotonic())
            try:
                status, body = self.fetch(url)
            except OSError as e:
                raise DataError("Could not reach the F1 data service. Check your connection and try again.") from e
            if status == 404:
                return None
            if status == 200:
                try:
                    return json.loads(body)
                except ValueError as e:
                    raise DataError("The F1 data service sent an unreadable answer. Try again.") from e
            if status in (401, 403):
                raise DataError("The F1 data service is closed to free users while a session is live. Try again afterwards.")
            if status != 429 and status < 500:
                raise DataError(f"The F1 data service refused the request (error {status}).")
        raise DataError("The F1 data service is busy. Wait a minute and try again.")
