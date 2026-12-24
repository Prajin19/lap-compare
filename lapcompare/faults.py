"""Module 11: damage a race's messages on purpose, the way a bad connection does."""
import heapq
import random
from dataclasses import replace

# shares of messages; `late_s` is the longest delay, and the line goes dead for `dead_s`, once every `every_s`
LEVELS = {
    "perfect": None,
    "patchy": {"repeat": .03, "delay": .10, "late_s": 3, "lose": .01, "every_s": None, "dead_s": None},
    "bad": {"repeat": .10, "delay": .30, "late_s": 8, "lose": .05, "every_s": (60, 150), "dead_s": (10, 25)},
}


class Faulty:
    """Stands in for a Simulator. `level` can change while the race plays."""

    def __init__(self, simulator, level="perfect", seed=1):
        self.simulator, self.seed, self.level = simulator, seed, level

    @property
    def start(self):
        return self.simulator.start

    @property
    def level(self):
        return self._level

    @level.setter
    def level(self, name):
        if name not in LEVELS:
            raise ValueError(f"unknown signal level {name!r}")
        self._level = name

    def messages(self, start):
        """Messages in the order they arrive. What happened before `start` arrives whole."""
        chance, waiting, n, dead = random.Random(self.seed), [], 0, None
        for m in self.simulator.messages(start):
            if m.at <= start:
                yield m
                continue
            while waiting and waiting[0][0] <= m.at:
                yield heapq.heappop(waiting)[2]
            rule = LEVELS[self._level]
            if not rule and not waiting:
                yield m
                continue
            if rule and rule["every_s"]:
                if dead is None or m.at > dead[1]:
                    begin = m.at + chance.uniform(*(rule["every_s"] if dead else (20, 40)))     # the first one soon
                    dead = begin, begin + chance.uniform(*rule["dead_s"])
            else:
                dead = None
            arrivals = [m.at]
            if rule:
                if chance.random() < rule["delay"]:
                    arrivals = [m.at + chance.uniform(0, rule["late_s"])]
                if chance.random() < rule["lose"]:
                    arrivals = []
                elif chance.random() < rule["repeat"]:
                    arrivals.append(m.at + chance.uniform(0, 2))
            for due in arrivals:
                if not (dead and dead[0] <= due < dead[1]):
                    n += 1
                    heapq.heappush(waiting, (due, n, m if due == m.at else replace(m, arrived=due)))
            while waiting and waiting[0][0] <= m.at:
                yield heapq.heappop(waiting)[2]
        while waiting:
            yield heapq.heappop(waiting)[2]
