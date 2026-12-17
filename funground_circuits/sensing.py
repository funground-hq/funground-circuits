"""Sensors as their datasheets describe them: what they can measure, how noisy they are, how fast they answer (CIR-16).

A real sensor is not a perfect window on the world. Three things stand between the world and its reading:

- **its range**: past its limits it does not keep counting; it stops (saturates) the way the real part does, which
  is not always at a round number;
- **its noise**: two readings of the same thing differ a little;
- **its response time**: when the world changes, the reading follows, but not at once.

Each sensor part says all three with figures, each labelled ``datasheet`` (its maker's sheet says so) or ``typical``
(what such parts usually do, or what is assumed, when no sheet gives it). They are off by default, so a lesson that
sets a value and reads it gets that value, as before: ``noise=True`` and ``respond=True`` turn them on. The noise is
drawn from ``seed``, so a run can be repeated, one draw for each moment of the circuit's own time, the same however
often it is read in that moment (the MPU-6050's pattern, #60).

This module is the arithmetic they share: :class:`Figure`, :func:`saturate`, :class:`Lag` and :class:`Noise`.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

LABELS = ("datasheet", "typical")


@dataclass(frozen=True)
class Figure:
    """One number a sensor's model uses: its value and unit, ``datasheet`` or ``typical``, and where it comes from."""
    value: float
    unit: str
    label: str
    source: str

    def __post_init__(self):
        if self.label not in LABELS:
            raise ValueError("a figure is datasheet or typical, not %r" % (self.label,))

    def __str__(self):
        return "%g %s (%s: %s)" % (self.value, self.unit, self.label, self.source)


def saturate(value, low, high):
    """``value`` kept between ``low`` and ``high``: a reading past a sensor's range stops at its edge."""
    return min(high, max(low, value))


class Lag:
    """A first-order response: the output follows its input with a time constant, ``rise`` going up and ``fall``
    going down (the same if ``fall`` is not given). After one time constant it has come 63 % of the way; after five,
    more than 99 %.

    ``follow(target, time)`` moves it on to the circuit time ``time``, towards ``target`` (taken as held since the
    last call), and returns where it is. The first call starts it settled on its target."""

    SETTLED = 1e-6                                 # this close to its target (relatively), it is there

    def __init__(self, rise, fall=None):
        if rise <= 0 or (fall is not None and fall <= 0):
            raise ValueError("a time constant is more than zero")
        self.rise, self.fall = rise, rise if fall is None else fall
        self.value = None
        self.time = None

    def follow(self, target, time):
        if self.value is None or self.time is None or time < self.time:
            self.value, self.time = target, time   # the first look, or time went back (a new run): settled
            return self.value
        tau = self.rise if target > self.value else self.fall
        self.value = target + (self.value - target) * math.exp(-(time - self.time) / tau)
        if abs(self.value - target) <= self.SETTLED * max(1.0, abs(target)):
            self.value = target
        self.time = time
        return self.value

    def settled(self, target):
        return self.value is None or self.value == target

    def reset(self):
        self.value = self.time = None


class Noise:
    """Gaussian noise from a seed: one draw for each moment of the circuit's time (``at(time, rms)``), the same for
    every look at that moment, a fresh one when time has moved on."""

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.time = None
        self.draw = 0.0

    def at(self, time, rms=1.0):
        if time is None or time != self.time:
            self.draw = self.rng.gauss(0.0, 1.0)
            self.time = time
        return self.draw * rms
