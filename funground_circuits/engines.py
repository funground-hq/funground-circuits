"""Which engine solves a circuit: this package's own (``native``) or Repath (``repath``).

A ``Circuit`` checks itself before solving and explains the answer after; in between, its engine answers three
questions, the same three the public API asks:

    steady(circuit)               -> Solution    solve(): the steady state (with PWM, the average over a period)
    instant(circuit)              -> Solution    now(): this moment, capacitors holding their charge
    run(circuit, seconds, step)   -> Solution    run(): time moves on (None when no time passed)

The engine is chosen when a circuit is made, from the environment variable ``FUNGROUND_CIRCUITS_ENGINE`` (``native``
unless it says ``repath``; FC-D-015). Story FC-S-011 (the Repath gate); design note docs/developer/Repath_Engine.md.
"""
from __future__ import annotations

import os

ENVIRONMENT_VARIABLE = "FUNGROUND_CIRCUITS_ENGINE"


class NativeEngine:
    """This package's own solver (solver.py): Modified Nodal Analysis, its own time steps and PWM averaging."""
    name = "native"

    def steady(self, circuit):
        return circuit._native_steady()

    def instant(self, circuit):
        return circuit._native_instant()

    def run(self, circuit, seconds, step):
        return circuit._native_run(seconds, step)


def make(name=None):
    """A new engine: ``name``, or the one the environment variable asks for, or native."""
    name = name or os.environ.get(ENVIRONMENT_VARIABLE, "native") or "native"
    if name == "native":
        return NativeEngine()
    if name == "repath":
        from .repath_engine import RepathEngine         # here: Repath is needed only when it is asked for
        return RepathEngine()
    raise ValueError("no engine %r (there are: native, repath); check %s" % (name, ENVIRONMENT_VARIABLE))
