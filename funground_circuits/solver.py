"""The native solver: Modified Nodal Analysis in pure Python, so it runs unchanged in Play (Pyodide) and on a computer.

How it works, in four lines:

1. Every net except ground gets an unknown voltage; every voltage source gets an unknown current (its *branch*).
2. Each part adds its share to a system of equations ``A x = b`` (Kirchhoff's current law at every net, plus each
   source's voltage). This is called *stamping*.
3. Diodes and LEDs are curved, so the system is solved again and again, each time with the curve replaced by its
   tangent at the last answer (Newton's method), until the answer stops moving.
4. Over time, a capacitor becomes a resistor plus a current source that remembers its last voltage and current
   (trapezoidal steps; backward Euler for the first step after a change; docs/developer/Time_Steps.md).

The circuit is small (tens of nets), so a dense matrix and Gaussian elimination with partial pivoting are enough.
"""
from __future__ import annotations

import math

GROUND_NAMES = ("GND", "0", "gnd", "ground")


class SolveError(Exception):
    """The equations have no single answer (for example, a battery shorted by a wire) or Newton did not settle."""

    def __init__(self, message, kind="no_convergence"):
        super().__init__(message)
        self.kind = kind


class System:
    """The equations ``A x = b`` being built for one Newton iteration."""

    def __init__(self, nodes, branch_index, step, source_scale=1.0, last_junction=None, method="be"):
        self.index = nodes                    # net name -> row; ground is absent
        self.size = len(nodes) + len(branch_index)
        self.branch_index = branch_index
        self.A = [[0.0] * self.size for _ in range(self.size)]
        self.b = [0.0] * self.size
        self.step = step                      # None for a steady state, else seconds
        self.method = method                  # how capacitors step: "be" (backward Euler) or "trap" (trapezoidal)
        self.source_scale = source_scale
        self.last_junction = last_junction if last_junction is not None else {}
        self.limited = False                  # True when a junction voltage was held back: not settled yet

    def _row(self, net):
        return self.index.get(net)

    def conductance(self, a, b, g):
        i, j = self._row(a), self._row(b)
        A = self.A
        if i is not None:
            A[i][i] += g
        if j is not None:
            A[j][j] += g
        if i is not None and j is not None:
            A[i][j] -= g
            A[j][i] -= g

    def current(self, a, b, amps):
        """A fixed current ``amps`` flowing inside the part from ``a`` to ``b``."""
        i, j = self._row(a), self._row(b)
        if i is not None:
            self.b[i] -= amps
        if j is not None:
            self.b[j] += amps

    def branch(self, part):
        return self.branch_index[part.name]

    def source_branch(self, p, n, k, volts, ohms):
        """V(p) - V(n) - ohms x I = volts, where I flows from p through the source to n."""
        i, j = self._row(p), self._row(n)
        A = self.A
        if i is not None:
            A[i][k] += 1
            A[k][i] += 1
        if j is not None:
            A[j][k] -= 1
            A[k][j] -= 1
        A[k][k] -= ohms
        self.b[k] += volts

    def limited_junction(self, diode, x):
        """The junction voltage to linearise at: the last answer, held back from huge jumps (SPICE's pnjlim)."""
        a, c = diode.nodes
        ia, ic = self._row(a), self._row(c)
        vnew = (x[ia] if ia is not None else 0.0) - (x[ic] if ic is not None else 0.0)
        vold = self.last_junction.get(diode.name, 0.0)
        nvt = diode._nvt
        vcrit = diode.critical_voltage()
        raw = vnew
        if vnew > vcrit and abs(vnew - vold) > 2 * nvt:
            if vold > 0:
                arg = 1 + (vnew - vold) / nvt
                vnew = vold + nvt * math.log(arg) if arg > 0 else vcrit
            else:
                vnew = nvt * math.log(max(vnew / nvt, 1e-30))
        if abs(vnew - raw) > 1e-9:
            self.limited = True
        self.last_junction[diode.name] = vnew
        return vnew


def gauss_solve(A, b):
    """Solve A x = b by Gaussian elimination with partial pivoting. Raises SolveError if A is singular."""
    n = len(b)
    M = [row[:] + [b[r]] for r, row in enumerate(A)]
    row_size = [max(map(abs, row)) or 1.0 for row in M]      # "nearly zero" is judged against each row's own size
    for col in range(n):
        pivot, best = col, abs(M[col][col])
        for r in range(col + 1, n):
            a = abs(M[r][col])
            if a > best:
                pivot, best = r, a
        if best < 1e-14 * row_size[pivot]:
            raise SolveError("the equations have no single answer", kind="singular")
        if pivot != col:
            M[col], M[pivot] = M[pivot], M[col]
            row_size[col], row_size[pivot] = row_size[pivot], row_size[col]
        pr = M[col]
        inv = 1.0 / pr[col]
        nonzero = [c for c in range(col, n + 1) if pr[c]]    # circuit matrices are mostly zeros: skip them
        for r in range(col + 1, n):
            row = M[r]
            f = row[col] * inv
            if f:
                for c in nonzero:
                    row[c] -= f * pr[c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        row = M[r]
        s = row[n]
        for c in range(r + 1, n):
            s -= row[c] * x[c]
        x[r] = s / row[r]
    return x


class Solution:
    """The answer for one moment: every net's voltage and every source's current."""

    def __init__(self, index, branch_index, x, time, step, iterations, before=None, method="be", parts=None):
        self._index, self._branch, self.x = index, branch_index, x
        self.time, self.step, self.iterations, self.method = time, step, iterations, method
        self.before = before or {}            # each capacitor's (volts, amps) at the start of the step
        self.switched = {p.name: p.forced for p in parts if getattr(p, "duty", None) is not None} if parts else {}

    def v(self, net):
        if net in GROUND_NAMES:
            return 0.0
        row = self._index.get(net)
        if row is None:
            raise KeyError("no net %r in this solution (was it added after the circuit was solved?)" % net)
        return self.x[row]

    def branch_current(self, part):
        return self.x[self._branch[part.name]]

    def part_amps(self, name):
        """A part's current as the engine measured it, or None when it is to be worked out from the voltages (always
        None here: the native engine's parts work theirs out; Repath's answers measure some, repath_engine.py)."""
        return None

    @property
    def voltages(self):
        return {net: self.x[row] for net, row in self._index.items()}


class AveragedSolution(Solution):
    """The time average of several answers (``pieces``: (weight, Solution), weights adding up to 1).

    For a circuit with a switching pin (PWM): voltages are averaged here; a part's volts, amps and watts are averaged
    piece by piece by ``parts.report``, because an LED's average current is not its current at the average voltage.
    """

    def __init__(self, pieces):
        last = pieces[-1][1]
        x = [sum(w * s.x[i] for w, s in pieces) for i in range(len(last.x))]
        super().__init__(last._index, last._branch, x, last.time, last.step, sum(s.iterations for _, s in pieces),
                         last.before, last.method)
        self.switched = last.switched
        self.pieces = pieces


def solve(parts, step=None, x0=None, time=0.0, junctions=None, max_iterations=150, cache=None, method="be"):
    """Solve the circuit made of ``parts`` once: a steady state (``step`` None) or one time step of ``step`` seconds.

    ``x0`` is where Newton starts (the last answer, for speed). ``junctions`` keeps each diode's last voltage between
    calls. ``cache`` (a dict the caller keeps while nothing in the circuit changes, as ``Circuit.run`` does between
    its steps) holds the fixed parts' share of the equations, so only diodes and capacitors are stamped each time.
    ``method`` is how capacitors take the step: "be" (backward Euler) or "trap" (trapezoidal; see Time_Steps.md).
    Returns a Solution. If Newton does not settle, it tries again ramping the sources up from zero.
    """
    nets = []
    for p in parts:
        for net in p.nodes:
            if net not in GROUND_NAMES and net not in nets:
                nets.append(net)
    index = {net: i for i, net in enumerate(nets)}
    branch_index = {}
    for p in parts:
        if p.branches:
            branch_index[p.name] = len(nets) + len(branch_index)
    size = len(nets) + len(branch_index)
    nonlinear = any(p.nonlinear for p in parts)
    junctions = {} if junctions is None else junctions
    before = {p.name: (p.volts, p.amps) for p in parts if hasattr(p, "accept")}

    def varies(p):                                     # stamped afresh each time: curves, memories, switching pins
        return p.nonlinear or hasattr(p, "accept") or getattr(p, "duty", None) is not None

    changing = [p for p in parts if varies(p)]
    fixed = [p for p in parts if not varies(p)]

    def base(scale):
        key = scale                                    # fixed parts do not depend on the step or the method
        if cache is not None and cache.get("key") == key:
            return cache["A"], cache["b"]
        s = System(index, branch_index, step, scale, junctions, method)
        for p in fixed:
            p.stamp(s, None, time)
        for row in index.values():                    # a 1e-12 S leak from every net to GND, as SPICE does: a part
            s.A[row][row] += 1e-12                     # joined to nothing else still has an answer (and is "floating")
        if cache is not None:
            cache.update(key=key, A=s.A, b=s.b)
        return s.A, s.b

    def newton(x, scale, limit):
        A0, b0 = base(scale)
        for it in range(1, limit + 1):
            s = System(index, branch_index, step, scale, junctions, method)
            s.A, s.b = [row[:] for row in A0], b0[:]
            for p in changing:
                p.stamp(s, x, time)
            new = gauss_solve(s.A, s.b)
            if not nonlinear:
                return new, it
            worst = max((abs(a - b) - (1e-6 + 1e-4 * abs(a)) for a, b in zip(new, x[:size])), default=-1)
            x = new
            if worst <= 0 and (it > 1 or warm) and not s.limited:   # a warm start may already be the answer
                return x, it
        raise SolveError("Newton's method did not settle in %d tries" % limit)

    warm = x0 is not None and len(x0) == size
    x = list(x0) if warm else [0.0] * size
    try:
        x, iterations = newton(x, 1.0, max_iterations)
    except SolveError as e:
        if e.kind == "singular" or not nonlinear:
            raise
        x, iterations, total = [0.0] * size, 0, 0             # source stepping: 10 %, 20 %, ... 100 %
        junctions.clear()
        for k in range(1, 11):
            x, iterations = newton(x, k / 10, max_iterations)
            total += iterations
        iterations = total
    return Solution(index, branch_index, x, time, step, iterations, before, method, parts)
