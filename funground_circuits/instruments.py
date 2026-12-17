"""Instruments: which way a current flows, a voltmeter between any two nets, and whether a part's limits are known.

Each one only reads a solved Result; none of them draws. ``Bench`` draws them, and a test or a print-out can use them
directly. The scope, the other instrument, is in scope.py. See docs/developer/Instruments.md.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import parts as P
from .solver import GROUND_NAMES

STILL_AMPS = 1e-9          # below a nanoamp a current has no direction worth drawing: an open switch leaks picoamps

BOARD = "the board"        # where a pin's current comes from (or goes back to)


@dataclass(frozen=True)
class Flow:
    """A current through one part: ``amps`` (never negative) from net ``source`` to net ``to``.

    ``source`` and ``to`` are None when less than STILL_AMPS flows: then there is no direction to show.
    """
    part: str
    amps: float
    source: str | None
    to: str | None

    @property
    def still(self):
        return self.source is None

    def __str__(self):
        if self.still:
            return "No current to speak of flows through %s." % self.part
        if self.source == BOARD:
            return "The current flows out of the board through pin %s." % self.to
        if self.to == BOARD:
            return "The current flows into the board through pin %s." % self.source
        return "The current flows through %s from %s to %s." % (self.part, self.source, self.to)


def flow(part, solution):
    """Which way the current through ``part`` flows in ``solution``, and how much (an average, for a switching pin).

    The sign of each part's reported amps has a meaning of its own (parts.py): for a two-ended part it is from its
    first net to its second; for a battery, out of its plus end; for a pin, out of the pin; for a potentiometer, from
    its first end into the wiper; for a transistor, into the collector (drain); for a regulator, out of its out end. This turns each into the same plain form: from one net to another.
    """
    amps = P.report(part, solution).get("amps", 0.0)
    if abs(amps) < STILL_AMPS:
        return Flow(part.name, abs(amps), None, None)
    if len(part.nodes) == 1:                          # a pin, or the Uno's L-light buffer: out of the board
        ends = (BOARD, part.nodes[0])
    elif isinstance(part, P.VoltageSource):
        ends = (part.nodes[1], part.nodes[0])          # inside a battery the current goes from minus to plus
    elif isinstance(part, (P.NPN, P.Darlington)):
        ends = (part.nodes[0], part.nodes[2])          # collector to emitter: the current the base switches
    elif isinstance(part, P.NMOS):
        ends = (part.nodes[0], part.nodes[2])          # drain to source
    elif isinstance(part, P.Servo):
        ends = (part.nodes[0], part.nodes[1])          # plus to gnd: what it draws from its supply
    elif isinstance(part, P.TMP36):
        ends = (part.nodes[0], part.nodes[2])          # vs to gnd
    elif isinstance(part, P.Ultrasonic):
        ends = (part.nodes[0], part.nodes[3])          # vcc to gnd
    elif isinstance(part, P.Regulator):
        ends = (part.nodes[0], part.nodes[2])          # in to out: the current it passes (its own draw goes to gnd)
    else:
        ends = (part.nodes[0], part.nodes[1])          # a potentiometer: its first end to the wiper
    source, to = ends if amps > 0 else ends[::-1]
    return Flow(part.name, abs(amps), source, to)


def rating_known(part):
    """Whether any limit of ``part`` is known. A part with none is never warned about, so the learner is told so."""
    r = part.rating
    return any(x is not None for x in (r.max_current, r.absolute_current, r.max_power))


def unknown_rating_note(part):
    """The sentence that says a part's limits are unknown, or "" when some limit is known."""
    if rating_known(part):
        return ""
    return ("No rating is known for %s, so nothing here will warn you if it is pushed too far; check its "
            "datasheet." % part.name)


class Voltmeter:
    """An ideal voltmeter (it draws no current) between two nets: ``plus`` minus ``minus``.

    The bench lets the learner move either lead to another net; ``read`` gives the volts, or None when either lead
    touches a net that nothing holds at a voltage (a floating net: a real meter there reads whatever it picks up).
    """

    def __init__(self, plus, minus="GND"):
        self.plus, self.minus = plus, minus

    def read(self, result):
        if result is None or not result.ok:
            return None
        floating = {q.part for q in result.problems if q.kind == "floating"}
        if self.plus in floating or self.minus in floating:
            return None
        return result.volts(self.plus, self.minus)

    def floating(self, result):
        """The leads (by net) that touch a floating net."""
        if result is None or not result.ok:
            return []
        floating = {q.part for q in result.problems if q.kind == "floating"}
        return [n for n in (self.plus, self.minus) if n in floating]

    def move(self, lead, nets):
        """Move ``lead`` ("plus" or "minus") to the next of ``nets``, round to the first; the other lead stays."""
        current = getattr(self, lead)
        k = nets.index(current) + 1 if current in nets else 0
        setattr(self, lead, nets[k % len(nets)])

    def __repr__(self):
        return "Voltmeter(%r, %r)" % (self.plus, self.minus)


def ground_first(nets):
    """``nets`` with GND (or the first ground name found) first, so a voltmeter's minus lead starts at ground."""
    grounds = [n for n in nets if n in GROUND_NAMES]
    return grounds[:1] + [n for n in nets if n not in GROUND_NAMES]


def capture(circuit, seconds, nets, every):
    """Move ``circuit`` on by ``seconds`` in steps of ``every``, and keep each net's voltage after each: a trace far
    finer than the scope's one sample a frame, for a spike that lasts microseconds (FC-S-041). Returns ``(times,
    {net: volts})``, the times on the circuit's own clock. A long capture at a fine step is slow: 100 steps take about
    a tenth of a second."""
    times, volts = [], {n: [] for n in nets}
    steps = max(1, round(seconds / every))
    for _ in range(steps):
        result = circuit.run(every)
        if not result.ok:
            raise ValueError("the circuit could not be solved: %s" % "; ".join(str(q) for q in result.problems))
        times.append(circuit.time)
        for n in nets:
            volts[n].append(result.v(n))
    return times, volts
