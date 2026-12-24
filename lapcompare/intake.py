"""Module 11: turn a damaged stream of messages back into a complete race.

Repeats are dropped by their content. Late messages are passed on, because `RaceState`
puts them in their place. Missing ones are found by comparing with the record: the same
tables, asked for the ordinary way, every half minute and after the line has been dead.
"""
import json

CHECK_S = 30        # how often to compare with the record
GRACE_S = 10        # newer messages may simply be on their way
DEAD_S = 8          # cars report about four times a second, so this much silence means trouble
QUIET_S = 120       # the same when there are no car positions


def _content(topic, data):
    if topic == "v1/location":
        return data["driver_number"], data["date"]
    return hash((topic, json.dumps({k: v for k, v in data.items() if k not in ("_id", "_key")}, sort_keys=True)))


class Intake:
    def __init__(self, state, record, start=float("-inf")):
        self.state, self.record, self.start = state, record, start
        self.counts = {"repeated": 0, "late": 0, "recovered": 0, "outages": 0}
        self._seen, self._newest = set(), float("-inf")
        self._last = self._checked = None       # when something last arrived; how far the record was compared
        self._cars = False

    def lost(self, now):
        """Whether the line seems dead."""
        return self._last is not None and now - self._last > (DEAD_S if self._cars else QUIET_S)

    def receive(self, m):
        """Takes one message, and says whether it was new."""
        if m.due > self.start:
            if self._checked is None:
                self._checked = m.due
            if self.lost(m.due):
                self.counts["outages"] += 1
                self._recover(m.due)
            elif m.due - self._checked >= CHECK_S + GRACE_S:
                self.check(m.due)
            self._last = m.due
            self._cars = self._cars or m.topic == "v1/location"
        content = _content(m.topic, m.data)
        if content in self._seen:
            self.counts["repeated"] += 1
            return False
        self._seen.add(content)
        if m.at < self._newest:
            self.counts["late"] += 1
        self._newest = max(self._newest, m.at)
        self.state.apply(m)
        return True

    def check(self, now):
        """Compares with the record, up to what must have arrived by now."""
        self._recover(now - GRACE_S)

    def _recover(self, until):
        if self._checked is None or until <= self._checked:
            return
        for m in self.record(self._checked, until):
            content = _content(m.topic, m.data)
            if content not in self._seen:
                self._seen.add(content)
                self.counts["recovered"] += m.topic != "v1/intervals"      # gaps refresh by themselves
                self.state.apply(m)
        self._checked = until
