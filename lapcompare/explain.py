"""Split a lap into corners and say who gained in each one, and how."""
import numpy as np

JOIN_M = 120        # corners closer than this are one section
EVEN_S = 0.02       # smaller changes are not worth naming a winner for
SLOW_KMH = 5        # the slowest point can fall between two readings
HOLE_S = 0.8        # readings further apart than this say nothing about a corner
FLAT_M = 60         # a corner is flat out when nobody lifts this close to it
TAP_KMH = 5         # braking that takes off less speed than this is only a tap
TOP_KMH = 3         # top speed is held long enough to be read more finely


def flat_out(corners, grid, traces):
    """Numbers of the corners taken without lifting on nearly every lap."""
    def flat(at, t):
        near = np.abs(grid - at) <= FLAT_M
        return t["throttle"][near].min() >= 95 and t["brake"][near].max() <= 50
    return {n for n, at in corners if np.mean([flat(at, t) for t in traces]) >= .8}


def split(corners, grid, speed, flat=()):
    """Sections as (label, start, end), cut at the fastest point between corners.

    A corner taken flat out is really part of a straight, so it gets no section of
    its own; it is named in the section it falls in.
    """
    corners = sorted(corners, key=lambda c: c[1])
    groups = []
    for number, at in [c for c in corners if c[0] not in flat] or corners:
        if groups and at - groups[-1][-1][1] < JOIN_M:
            groups[-1].append((number, at))
        else:
            groups.append([(number, at)])
    cuts = [float(grid[0])]
    for before, after in zip(groups, groups[1:]):
        between = np.flatnonzero((grid >= before[-1][1]) & (grid <= after[0][1]))
        cuts.append(float(grid[between[speed[between].argmax()]]))
    cuts.append(float(grid[-1]))
    own = {n for g in groups for n, _ in g}
    out = []
    for group, low, high in zip(groups, cuts, cuts[1:]):
        extra = [c for c in corners if c[0] not in own and (low <= c[1] < high or c[1] == high == cuts[-1])]
        out.append((_label([n for n, _ in sorted(group + extra, key=lambda c: c[1])]), low, high))
    return out


def _label(numbers):
    return f"Turn {numbers[0]}" if len(numbers) == 1 else f"Turns {numbers[0]}–{numbers[-1]}"


def braking_point(brake, speed, slowest):
    """Index where braking for a corner began, or None when it is not in view.

    A tap on the brake that does not slow the car is ignored.
    """
    on = np.concatenate([[False], brake[: slowest + 1] > 50, [False]])
    for begin, end in zip(np.flatnonzero(on[1:] & ~on[:-1]), np.flatnonzero(on[:-1] & ~on[1:])):
        if speed[begin] - speed[min(end, slowest)] >= TAP_KMH:
            return int(begin) if begin > 0 else None      # already braking at the edge
    return None


def _facts(trace, grid, part):
    at, speed, step = grid[part], trace["speed"][part], trace["step"][part]
    slow = speed.argmin()
    brake = braking_point(trace["brake"][part], speed, slow)
    power = np.flatnonzero(trace["throttle"][part][slow:] >= 95)
    def event(i):
        """Where something happened, and how far the car went between readings there."""
        return at[i], step[i] * speed[i] / 3.6
    return {
        "brake": None if brake is None else event(brake),
        # already on power at the slowest point means the real point is out of view
        "power": event(slow + power[0]) if len(power) and power[0] > 0 else None,
        "slow": speed.min(), "slow_known": step[slow] < HOLE_S, "top": speed.max(),
    }


def _later(x, y, error_m):
    """Metres by which event x came after y, or 0 when that is within the error."""
    if x is None or y is None or x[0] - y[0] <= error_m + max(x[1], y[1]):
        return 0
    return x[0] - y[0]


def explain(label, start, end, grid, gap, a, b, names, error_m):
    """Who gained between two points. A positive gain belongs to driver A.

    `error_m` is how far the two cars' positions may disagree.
    """
    part = np.flatnonzero((grid >= start) & (grid <= end))
    gain = float(gap[part[-1]] - gap[part[0]])
    out = {"label": label, "start": float(start), "end": float(end), "gain": gain, "winner": None}
    if abs(gain) < EVEN_S:
        return out | {"text": "Nothing in it."}
    out["winner"] = "a" if gain > 0 else "b"
    won, lost = (_facts(t, grid, part) for t in ((a, b) if gain > 0 else (b, a)))
    why = []
    if later := _later(won["brake"], lost["brake"], error_m):
        why.append(f"braked {later:.0f} m later")
    if won["slow_known"] and lost["slow_known"] and won["slow"] - lost["slow"] >= SLOW_KMH:
        why.append(f"was {won['slow'] - lost['slow']:.0f} km/h faster at the slowest point")
    if later := _later(lost["power"], won["power"], error_m):
        why.append(f"was back to full throttle {later:.0f} m earlier")
    if won["top"] - lost["top"] >= TOP_KMH:
        why.append(f"reached {won['top'] - lost['top']:.0f} km/h more at top speed")
    name = names[0] if gain > 0 else names[1]
    reason = " and ".join(why[:2]) if why else "small differences, no single cause"
    return out | {"text": f"{name} gained {abs(gain):.3f} s: {reason}."}
