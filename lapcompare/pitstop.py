"""Module 12: where would a driver rejoin after stopping for tyres now?

The cost of a stop is measured from the stops already made in this race: how much time the
car lost to cars that did not stop. Until there are enough, last year's race here is used.
"""
from bisect import bisect_right, insort
from statistics import median

SETTLE_S = 20       # after leaving the pits, the gap needs this long to be up to date
OTHERS_S = 30      # a stop is announced when the car leaves the pits, so wait this long to know who else was in there
ENTRY_S = 3         # cars already slow down just before the pit lane
KEEP_S = 400        # how much of each car's gap to remember
OLD_S = 45          # a gap older than this says nothing


class PitStops:
    enough = 3      # stops needed before this race is trusted over last year's, and for a median: a stop can
                    # go badly but hardly ever too well, so with fewer the quickest is the best guess

    def __init__(self, before=None):
        self.before = before
        self._gaps, self._waiting, self._costs, self._stops = {}, {}, {}, {}

    def gap(self, at, car, seconds):
        past = self._gaps.setdefault(car, [])
        insort(past, (at, seconds))
        if past[0][0] < at - 2 * KEEP_S:
            del past[:bisect_right(past, (at - KEEP_S,))]

    def stop(self, at, car, lane):
        """A car left the pits at `at` after `lane` seconds."""
        if lane and (car, at) not in self._costs:
            self._waiting[car, at] = lane
            self._stops.setdefault(car, []).append(at)

    def gap_at(self, car, when):
        past = self._gaps.get(car, [])
        i = bisect_right(past, (when, float("inf")))
        return past[i - 1][1] if i and when - past[i - 1][0] <= OLD_S else None

    def _measure(self, car, left, lane):
        """Seconds lost to the cars that did not stop."""
        begin, end = left - lane - ENTRY_S, left + SETTLE_S
        change = lambda n: None if None in (a := self.gap_at(n, begin), b := self.gap_at(n, end)) else b - a
        own = change(car)
        others = [c for n in self._gaps if n != car and not any(begin - SETTLE_S < t < end + OTHERS_S for t in self._stops.get(n, ())) and (c := change(n)) is not None]
        return own - median(others) if own is not None and len(others) >= 3 else None

    def settle(self, now, slow=()):
        """Measures the stops that are far enough in the past. `slow` holds the times the race was slowed."""
        for (car, at), lane in list(self._waiting.items()):
            if now >= at + SETTLE_S + OTHERS_S:
                del self._waiting[car, at]
                begin, end = at - lane - ENTRY_S, at + SETTLE_S
                hindered = any(a < end and (b is None or b > begin) for a, b in slow)
                self._costs[car, at] = None if hindered else self._measure(car, at, lane)

    def taken(self, car, at):
        """What the stop that ended at `at` really cost, or None if it could not be measured."""
        return self._costs.get((car, at))

    def cost(self, now, slow=()):
        """What a stop costs at racing speed, or None."""
        self.settle(now, slow)
        known = [c for c in self._costs.values() if c is not None]
        if self.before and len(known) < self.enough:
            return self.before
        return {"seconds": median(known) if len(known) >= self.enough else min(known), "stops": len(known), "source": "race"} if known else None


def _behind_leader(order):
    """Seconds behind the leader for each car, where that is known."""
    total, last = {}, None
    for i, c in enumerate(order):
        if i == 0:
            last = 0.0
        elif isinstance(c["gap"], (int, float)):
            last = c["gap"]
        elif c["gap"] and isinstance(c["interval"], (int, float)) and last is not None:       # a lap down
            last += c["interval"]
        else:
            last = None
        if last is not None:
            total[c["number"]] = last
    return total


def rejoin(order, cost):
    """For each car, its place and neighbours if it stopped now and nobody else did."""
    order = [c for c in order if not c["out"]]
    total, found = _behind_leader(order), []
    if len(total) < 2:
        return found
    for i, c in enumerate(order):
        if c["number"] not in total:
            continue
        back = total[c["number"]] + cost
        rest = [(total[o["number"]], o["name"]) for o in order if o is not c and o["number"] in total]
        ahead = max((r for r in rest if r[0] <= back), default=None)
        behind = min((r for r in rest if r[0] > back), default=None)
        place = 1 + sum(r[0] <= back for r in rest)
        found.append({"number": c["number"], "name": c["name"], "place": place, "lost": place - (i + 1),
                      "ahead": ahead and {"name": ahead[1], "gap": round(back - ahead[0], 1)},
                      "behind": behind and {"name": behind[1], "gap": round(behind[0] - back, 1)}})
    return found


def earlier_cost(source, info):
    """What a stop cost in last year's race at the same track, or None."""
    from .live import RaceState
    from .simulator import Message, Simulator
    year = info["year"] - 1
    past = [s for s in source.get("sessions", year=year, circuit_key=info["circuit_key"], session_name="Race") if not s.get("is_cancelled")]
    if not past:
        return None
    sim, state = Simulator(source, past[-1]["session_key"], skip=("weather", "overtakes", "stints")), RaceState()
    for m in sim.record(float("-inf"), float("inf"), every=True):
        state.apply(m)
    found = state.pits.cost(sim.end + 60, state.slow)
    return found and found | {"source": str(year)}
