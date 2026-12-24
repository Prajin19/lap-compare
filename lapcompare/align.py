"""Place a lap on the track outline so two laps can be compared point by point."""
import numpy as np


class Line:
    """A closed track outline. Coordinates come in decimetres, distances out in metres."""

    def __init__(self, xy):
        self.xy = np.asarray(xy, float) / 10
        self._step = np.roll(self.xy, -1, axis=0) - self.xy
        self._size = np.hypot(*self._step.T)
        self._start = np.concatenate([[0], np.cumsum(self._size)[:-1]])
        self.length = float(self._size.sum())

    def reversed(self):
        return Line(self.xy[::-1] * 10)

    def project(self, point, near=None):
        """Distance along the outline closest to a point.

        `near` keeps the answer within 15% of a lap of an expected distance, which
        matters where a circuit crosses itself or runs back alongside itself.
        """
        p = np.asarray(point, float) / 10
        u = ((p - self.xy) * self._step).sum(1) / np.maximum(self._size**2, 1e-9)
        u = np.clip(u, 0, 1)
        off = np.hypot(*(self.xy + u[:, None] * self._step - p).T)
        along = self._start + u * self._size
        if near is not None:
            far = np.abs(self.wrap(along - near)) > 0.15 * self.length
            if not far.all():
                off = np.where(far, np.inf, off)
        return float(along[off.argmin()] % self.length)

    def wrap(self, d):
        """Shortest signed way round for a difference in distance."""
        return (d + self.length / 2) % self.length - self.length / 2


def drive(t, speed_kmh, times):
    """Distance from adding up speed, including a row at each official time."""
    t = np.asarray(t, float)
    inside = t[(t > times[0]) & (t < times[-1])]
    tt = np.unique(np.concatenate([inside, times]))
    v = np.interp(tt, t, np.asarray(speed_kmh, float)) / 3.6
    return tt, np.concatenate([[0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(tt))])


def progress(t, speed_kmh, times, marks):
    """Distance at each moment, corrected to be at `marks` at the official `times`."""
    tt, d = drive(t, speed_kmh, times)
    return tt, np.interp(d, np.interp(times, tt, d), marks)


def clock_shift(a, b, times_a, times_b, marks):
    """Seconds by which car B's telemetry clock runs behind car A's.

    The feeds are usually within 0.1 s of each other, but a lap's published start
    time can be over 1 s out. Either way one car seems to brake and accelerate
    later at every corner. The best shift is the
    one that makes the two speed traces overlap most closely.
    """
    grid = np.linspace(marks[0], marks[-1], 1500)

    def mismatch(shift):
        traces = []
        for (t, v), times, part in ((a, times_a, shift / 2), (b, times_b, -shift / 2)):
            tt, s = progress(t + part, v, times, marks)
            traces.append(np.interp(np.interp(grid, s, tt), t + part, v))
        return np.mean((traces[0] - traces[1]) ** 2)

    rough = min(np.arange(-30, 31) * 0.1, key=lambda x: (mismatch(x), abs(x)))
    return float(min(rough + np.arange(-5, 6) * 0.02, key=lambda x: (mismatch(x), abs(x))))
