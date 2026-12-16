"""A circuit as a domain of the shared simulation clock (FC-S-017; the contract is ADR-P2, lekhagar core-contracts).

The clock, not the frame, decides how far a circuit moves: it calls ``advance_to(t)`` once a step, with ``t = n × h``,
and reads ``publish()`` afterwards. A domain is any object with those two calls (ADR-P2 § 8), so funground core's clock
can step a circuit beside a physics world without knowing what either is.

    domain = CircuitDomain(nano)          # or CircuitDomain(circuit)
    domain.advance_to(1 / 60)             # the clock's t: the circuit lands on it exactly
    domain.publish()["LED1.amps"]         # one value per quantity, SI units, overwritten each step

Names in ``publish()``: ``<part>.volts``, ``<part>.amps`` and ``<part>.watts`` for each part that has them,
``net.<net>.volts`` for each net (measured from GND), and ``time`` in seconds. Values are plain floats in SI units (V, A, W, s); a link to
another domain names its unit (ADR-P2 § 6). Nothing is published while the circuit cannot be solved: the Result says
why (a short, no ground), and a stale value is never passed on as a fresh one.
"""
from __future__ import annotations

from typing import Callable

QUANTITIES = ("volts", "amps", "watts")                # SI: V, A, W
TOLERANCE = 1e-9                                       # the clock's own: a step lands within this of n × h


class CircuitDomain:
    """One circuit (or a Nano and its circuit) stepped by the shared clock."""

    def __init__(self, source, on_step: Callable | None = None):
        self.nano = source if hasattr(source, "advance") and hasattr(source, "circuit") else None
        self.circuit = source.circuit if self.nano else source
        self.t = self.circuit.time
        self.on_step = on_step                         # called with each step's Result: a scope samples every step
        self.result = self.nano.result if self.nano else self.circuit.solve()

    def advance_to(self, t: float):
        """Move the circuit on to the clock's time ``t``, and land on it exactly. Time never goes back."""
        seconds = t - self.t
        if seconds < -TOLERANCE:
            raise ValueError(f"a circuit's time only goes forward: it is at {self.t!r} s, asked for {t!r} s")
        if seconds > 0:
            if self.nano:
                self.nano.advance(seconds)
                self.result = self.nano.result
            else:
                self.result = self.circuit.run(seconds)
        else:
            if self.nano:
                self.nano._solve()
                self.result = self.nano.result
            else:
                self.result = self.circuit.solve()
        # t = n × h is the clock's, never a sum of steps: the circuit takes it, so no rounding builds up over a run.
        self.circuit.time = self.t = t
        if self.on_step:
            self.on_step(self.result)
        return self.result

    def publish(self) -> dict[str, float]:
        """This step's values, in SI units: one per quantity, read by the clock and by other domains."""
        out = {"time": self.t}
        r = self.result
        if r is None or not r.ok:
            return out
        for p in self.circuit.parts:
            q = r.part(p.name)
            for quantity in QUANTITIES:
                if quantity in q:                      # each part says what it has: a knob's wiper, no watts of its own
                    out[f"{p.name}.{quantity}"] = float(q[quantity])
        for n in self.circuit.nets:
            out[f"net.{n}.volts"] = float(r.v(n))
        return out
