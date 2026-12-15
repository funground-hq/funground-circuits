"""An oscilloscope: it remembers the voltage at some nets over the last few seconds of the circuit's own time.

It knows nothing about drawing. ``Bench`` draws one; a test or a print-out can read ``trace(net)`` directly.
"""
from __future__ import annotations

from collections import deque


class Scope:
    """Remembers ``nets`` for the last ``seconds`` of circuit time. Call ``sample(result)`` after each step."""

    def __init__(self, nets, seconds=5.0, samples=600):
        self.nets = list(nets)
        self.seconds = seconds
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

    def clear(self):
        for points in self._points.values():
            points.clear()
        self._last_time = None
