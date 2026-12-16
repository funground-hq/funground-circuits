"""Which engine solves a circuit: Repath (``repath``, the default since FC-D-018) or this package's own (``native``,
the spike's solver, kept as a reference beside ngspice).

A ``Circuit`` checks itself before solving and explains the answer after; in between, its engine answers three
questions, the same three the public API asks:

    steady(circuit)               -> Solution    solve(): the steady state (with PWM, the average over a period)
    instant(circuit)              -> Solution    now(): this moment, capacitors holding their charge
    run(circuit, seconds, step)   -> Solution    run(): time moves on (None when no time passed)

The engine is chosen when a circuit is made, from the environment variable ``FUNGROUND_CIRCUITS_ENGINE`` (``repath``
unless it says ``native``; FC-D-015, FC-D-018). Stories FC-S-011 (the Repath gate) and FC-S-012 (Repath the default);
design note docs/developer/Repath_Engine.md.
"""
from __future__ import annotations

import os

ENVIRONMENT_VARIABLE = "FUNGROUND_CIRCUITS_ENGINE"
DEFAULT = "repath"


def chosen():
    """The engine's name that a circuit made now would get."""
    return os.environ.get(ENVIRONMENT_VARIABLE) or DEFAULT


class NativeEngine:
    """This package's own solver (solver.py): Modified Nodal Analysis, its own time steps and PWM averaging. The spike's
    solver (FC-01), kept as a reference: chosen only by asking for it (FC-D-018)."""
    name = "native"

    def steady(self, circuit):
        return circuit._native_steady()

    def instant(self, circuit):
        return circuit._native_instant()

    def run(self, circuit, seconds, step):
        return circuit._native_run(seconds, step)


def make(name=None):
    """A new engine: ``name``, or the one the environment variable asks for, or Repath."""
    name = name or chosen()
    if name == "native":
        return NativeEngine()
    if name == "repath":
        from .repath_engine import RepathEngine, binding   # here: the native reference needs no Repath
        try:
            binding()
        except ValueError as e:                           # at once, and never by falling back to the other engine
            raise ValueError("%s. To use the spike's own solver instead, set %s=native." % (e, ENVIRONMENT_VARIABLE)) \
                from None
        return RepathEngine()
    raise ValueError("no engine %r (there are: native, repath); check %s" % (name, ENVIRONMENT_VARIABLE))
