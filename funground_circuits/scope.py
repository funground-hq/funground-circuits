"""An oscilloscope: it remembers the voltage at some nets over the last few seconds of the circuit's own time.

It knows nothing about drawing. ``Bench`` draws one; a test or a print-out can read ``trace(net)`` directly.

A **time base** (FC-S-028, CIR-12) is how a bench scope is set: so many seconds per division, ten divisions across.
With the shared clock (ADR-P2) a division is a whole number of the clock's steps, so every grid line falls on a step::

    time_base=0.1, clock h = 1/60 s  →  6 steps a division, 10 divisions = 1 s on screen
    |-----|-----|-----|-----|-----|-----|-----|-----|-----|-----|
    t = 6h   12h   18h  ...                  grid lines at whole multiples of 6h, in the circuit's own time
"""
from __future__ import annotations

import math
from collections import deque

DIVISIONS = 10                                             # across the screen, as on a bench oscilloscope


class Scope:
    """Remembers ``nets`` for the last ``seconds`` of circuit time. Call ``sample(result)`` after each step."""

    def __init__(self, nets, seconds=5.0, samples=600, time_base=None, step=None):
        """``time_base`` (seconds a division) sets ``seconds`` to ten of them. ``step`` is the shared clock's h: the
        time base is then rounded to a whole number of steps (at least one), and enough samples are kept for the whole
        screen at one a step."""
        self.nets = list(nets)
        self.step = step
        self.steps_per_division = None
        if time_base is not None:
            if not time_base > 0:
                raise ValueError(f"a scope's time base must be more than 0 seconds a division (it is {time_base!r})")
            if step is not None:
                self.steps_per_division = max(1, round(time_base / step))
                time_base = self.steps_per_division * step
            seconds = DIVISIONS * time_base
        self.time_base = time_base
        self.seconds = seconds
        if step is not None:
            samples = max(samples, math.ceil(seconds / step) + 2)
        self._points = {n: deque(maxlen=samples) for n in self.nets}
        self._last_time = None

    def sample(self, result):
        """Take one reading of every net from a solved Result (one that failed is skipped)."""
        if result is None or not result.ok:
            return
        t = result.solution.time
        if self._last_time is not None and t <= self._last_time:
            t = self._last_time + 1e-9                     # a steady state has no time of its own: keep order
        self._last_time = t
        for n in self.nets:
            self._points[n].append((t, result.v(n)))

    def trace(self, net):
        """[(time, volts), ...] for one net, oldest first, within the last ``seconds``."""
        points = self._points[net]
        if not points:
            return []
        start = points[-1][0] - self.seconds
        return [p for p in points if p[0] >= start]

    def at(self, net, t):
        """The reading of ``net`` taken at or just before circuit time ``t``, as (time, volts); None if none is kept.

        The scope never blends two readings: between samples it shows the last one taken, which is a voltage the
        circuit really had (the line drawn between them is only a guide for the eye).
        """
        found = None
        for point in self._points[net]:
            if point[0] > t:
                break
            found = point
        return found

    @property
    def last_time(self):
        """The circuit time of the newest reading, or None before the first."""
        return self._last_time

    def divisions(self):
        """The circuit times of the grid lines on screen now, oldest first: whole multiples of the time base (of
        ``steps_per_division`` × h, computed as the clock computes time, so a line and a step's sample agree to the
        bit). Empty without a time base or before the first sample."""
        if self.time_base is None or self._last_time is None:
            return []
        start, end = self._last_time - self.seconds, self._last_time
        if self.steps_per_division is not None:
            k, h = self.steps_per_division, self.step
            first = math.ceil(round(start / h, 9) / k)
            last = math.floor(round(end / h, 9) / k)
            return [(m * k) * h for m in range(max(first, 0), last + 1)]
        first = math.ceil(round(start / self.time_base, 9))
        last = math.floor(round(end / self.time_base, 9))
        return [m * self.time_base for m in range(max(first, 0), last + 1)]

    def label(self):
        """What the time base says on screen: "100 ms/div · 6 steps" with the clock, "100 ms/div" without."""
        if self.time_base is None:
            return "last %g s" % self.seconds
        text = _time(self.time_base) + "/div"
        if self.steps_per_division is not None:
            text += " · %d step%s" % (self.steps_per_division, "" if self.steps_per_division == 1 else "s")
        return text

    def clear(self):
        for points in self._points.values():
            points.clear()
        self._last_time = None


def _time(seconds):
    """0.1 → "100 ms", 2 → "2 s", 0.0005 → "500 µs"."""
    for factor, unit in ((1, "s"), (1e-3, "ms"), (1e-6, "µs")):
        if seconds >= factor * 0.9995:
            return "%.3g %s" % (seconds / factor, unit)
    return "%.3g ns" % (seconds / 1e-9)
