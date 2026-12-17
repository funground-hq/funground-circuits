"""How long each capacitor takes to charge: its time constant, τ = R × C (story FC-S-028, CIR-12).

R is the resistance the capacitor *sees*: the resistance between its two legs with every source held still (a battery
or a pin's output as its own series resistance, which is a voltage source "held still"). For a capacitor charged
through one resistor from a pin that is that resistor plus the pin's 25 Ω; with a second resistor to ground it is the
two in parallel, which is why a divider charges a capacitor faster than its top resistor alone says.

::

     pin ──25 Ω──┬── R1 ──┬── C ── GND          R seen by C = (25 Ω + R1) ∥ R2
                 (held)   R2                      τ = R × C: 63 % of the way in τ, 99 % in 5 τ
                          GND

The answer is a line in ``Result.assumptions()``, because it is a simplification: it holds exactly only while nothing
in the circuit changes its resistance (a switch, an LDR's light, a pin changing mode) and only for parts that behave
like resistors. A diode or LED on the way is left out, and the line says so.
"""
from __future__ import annotations

from dataclasses import dataclass

from .solver import GROUND_NAMES

NO_PATH_OHMS = 1e11                    # more than this is no charging path: only the solver's tiny leaks
_LEAK = 1e-15                          # siemens to ground on every net, so a floating net does not stop the solve
_NONLINEAR = ("diode", "led")


@dataclass
class TimeConstant:
    """One capacitor's time constant."""

    capacitor: str
    farads: float
    ohms: float                        # the resistance the capacitor sees; inf with no path
    seconds: float                     # τ = ohms × farads; inf with no path
    left_out: tuple                    # parts on its nets that were not counted (diodes, LEDs)


class _Collector:
    """Stands in for the solver's stamp object: keeps every conductance, holds every source still."""

    step = None                        # steady state: capacitors are gaps (they are skipped anyway)
    method = "be"
    source_scale = 1.0

    def __init__(self):
        self.edges = []                # (a, b, siemens)

    def conductance(self, a, b, g):
        self.edges.append((a, b, g))

    def current(self, a, b, amps):     # a current source held still carries nothing
        pass

    def branch(self, part):
        return 0

    def source_branch(self, p, n, k, volts, ohms):
        self.edges.append((p, n, 1.0 / max(ohms, 1e-6)))


def _ground(net):
    return "GND" if net in GROUND_NAMES else net


def _resistance_between(edges, a, b):
    """Ohms between nets ``a`` and ``b`` of a resistor network (by nodal analysis: push 1 A in at a, out at b)."""
    a, b = _ground(a), _ground(b)
    if a == b:
        return 0.0
    nets = sorted({_ground(n) for e in edges for n in e[:2]} | {a, b} - {"GND"})
    index = {n: i for i, n in enumerate(nets)}
    size = len(nets)
    g = [[0.0] * size for _ in range(size)]
    for i in range(size):
        g[i][i] += _LEAK
    for x, y, s in edges:
        x, y = _ground(x), _ground(y)
        if x == y:
            continue
        for p, q in ((x, y), (y, x)):
            if p != "GND":
                g[index[p]][index[p]] += s
                if q != "GND":
                    g[index[p]][index[q]] -= s
    rhs = [0.0] * size
    if a != "GND":
        rhs[index[a]] += 1.0
    if b != "GND":
        rhs[index[b]] -= 1.0
    v = _solve(g, rhs)
    va = v[index[a]] if a != "GND" else 0.0
    vb = v[index[b]] if b != "GND" else 0.0
    return va - vb


def _solve(m, rhs):
    """Gaussian elimination with partial pivoting (the networks are a handful of nets)."""
    n = len(rhs)
    m = [row[:] + [r] for row, r in zip(m, rhs)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][c] * x[c] for c in range(r + 1, n))) / m[r][r]
    return x


def time_constants(circuit, t=0.0) -> list[TimeConstant]:
    """Every capacitor's time constant in ``circuit``, as its parts stand at time ``t``."""
    collector, nonlinear, capacitors = _Collector(), [], []
    for part in circuit.parts:
        if part.kind == "capacitor":
            capacitors.append(part)
        elif part.kind in _NONLINEAR:
            nonlinear.append(part)
        else:
            part.stamp(collector, None, t)
    found = []
    for cap in capacitors:
        ohms = _resistance_between(collector.edges, *cap.nodes)
        if ohms > NO_PATH_OHMS:
            ohms = float("inf")
        reach = _reach(collector.edges, cap.nodes)
        left_out = tuple(p.name for p in nonlinear if any(_ground(n) in reach for n in p.nodes))
        found.append(TimeConstant(cap.name, cap.farads, ohms, ohms * cap.farads, left_out))
    return found


def _reach(edges, start):
    """The nets joined to ``start`` through counted parts (ground stops the walk: everything touches it)."""
    seen = {_ground(n) for n in start} - {"GND"}
    todo = list(seen)
    while todo:
        net = todo.pop()
        for x, y, _ in edges:
            x, y = _ground(x), _ground(y)
            for p, q in ((x, y), (y, x)):
                if p == net and q != "GND" and q not in seen:
                    seen.add(q)
                    todo.append(q)
    return seen


def describe(tc: TimeConstant, si) -> str:
    """One assumption line: what τ is, how it was found, and where it does not hold."""
    if tc.ohms == float("inf"):
        return (f"{tc.capacitor}: nothing charges it (no resistor path between its legs), so it keeps whatever charge "
                f"it has")
    line = (f"{tc.capacitor}: τ = R × C = {si(tc.ohms, 'Ω')} × {si(tc.farads, 'F')} = {si(tc.seconds, 's')}. "
            f"It gets 63 % of the way to where it is going in one τ and 99 % in five. R is what {tc.capacitor} sees "
            f"with every source held still (an output pin as its 25 Ω); it holds while no switch, light or pin "
            f"changes")
    if tc.left_out:
        line += f"; {', '.join(tc.left_out)} {'is' if len(tc.left_out) == 1 else 'are'} left out, so it is rough"
    return line
