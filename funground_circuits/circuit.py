"""A circuit: parts joined at named nets, kept apart from any picture of it.

A net is just a name: every terminal given the same name is joined. ``"GND"`` is the reference (0 V). The circuit can
be saved as a plain dictionary (JSON) and loaded again, and solved by any backend that takes it.
"""
from __future__ import annotations

from . import parts as P
from .solver import GROUND_NAMES, SolveError, solve

SCHEMA = "funground-circuits/1"


class Circuit:
    """A circuit document. Add parts with the helpers (``resistor``, ``led``, ...); then ``solve()`` or ``run()``."""

    def __init__(self, name="circuit"):
        self.name = name
        self.parts: list[P.Part] = []
        self.time = 0.0
        self._x = None
        self._junctions = {}
        self.last = None
        self.board = None                 # a simulated board wired in (board.Nano), if any
        self.revision = 0                 # counts parts added and removed, so a board knows its answer is stale

    # --- building -----------------------------------------------------------------------------------------------
    def add(self, part, *nodes):
        if nodes:
            part.nodes = tuple(nodes)
        if len(part.nodes) != len(part.terminals):
            raise ValueError("%s %r needs %d ends (%s), got %d"
                             % (part.kind, part.name, len(part.terminals), ", ".join(part.terminals), len(part.nodes)))
        if any(p.name == part.name for p in self.parts):
            raise ValueError("there is already a part called %r" % part.name)
        self.parts.append(part)
        self._x = None
        self.revision += 1
        return part

    def _auto(self, prefix):
        n = 1
        names = {p.name for p in self.parts}
        while "%s%d" % (prefix, n) in names:
            n += 1
        return "%s%d" % (prefix, n)

    def resistor(self, a, b, ohms, name=None):
        return self.add(P.Resistor(name or self._auto("R"), ohms=ohms), a, b)

    def led(self, anode, cathode, color="red", forward_volts=None, name=None):
        return self.add(P.LED(name or self._auto("LED"), color=color, forward_volts=forward_volts), anode, cathode)

    def diode(self, anode, cathode, name=None):
        return self.add(P.Diode(name or self._auto("D")), anode, cathode)

    def battery(self, plus, minus, volts, ohms=0.0, name=None):
        return self.add(P.VoltageSource(name or self._auto("B"), volts=volts, ohms=ohms), plus, minus)

    def switch(self, a, b, closed=False, name=None):
        return self.add(P.Switch(name or self._auto("S"), closed=closed), a, b)

    def button(self, a, b, name=None):
        """A push button: a switch that is closed only while it is held (on the bench, while the mouse holds it)."""
        return self.add(P.Switch(name or self._auto("BTN"), momentary=True), a, b)

    def light_sensor(self, a, b, lux=300.0, name=None):
        return self.add(P.LightSensor(name or self._auto("LDR"), lux=lux), a, b)

    def potentiometer(self, a, wiper, b, ohms=10000, turn=0.5, name=None):
        return self.add(P.Potentiometer(name or self._auto("POT"), ohms=ohms, turn=turn), a, wiper, b)

    def capacitor(self, a, b, farads, start_volts=0.0, name=None):
        return self.add(P.Capacitor(name or self._auto("C"), farads=farads, start_volts=start_volts), a, b)

    def __getitem__(self, name):
        for p in self.parts:
            if p.name == name:
                return p
        raise KeyError(name)

    def remove(self, name):
        self.parts.remove(self[name])
        self._x = None
        self.revision += 1

    @property
    def nets(self):
        found = []
        for p in self.parts:
            for n in p.nodes:
                if n not in found:
                    found.append(n)
        return found

    # --- the document -------------------------------------------------------------------------------------------
    def to_dict(self):
        data = {"schema": SCHEMA, "name": self.name,
                "parts": [p.to_dict() for p in self.parts if not getattr(p, "board_part", False)]}
        if self.board is not None:
            data["board"] = self.board.to_dict()
        return data

    @classmethod
    def from_dict(cls, data):
        if data.get("schema") != SCHEMA:
            raise ValueError("not a %s document: %r" % (SCHEMA, data.get("schema")))
        c = cls(data.get("name", "circuit"))
        for d in data["parts"]:
            kind = P.KINDS[d["kind"]]
            part = kind(d["name"], **d.get("params", {}))
            c.add(part, *(d["nodes"][t] for t in kind.terminals))
        if "board" in data:
            from .board import Nano                    # here, not at the top: board imports this module
            if data["board"].get("type") != "nano":
                raise ValueError("unknown board %r" % data["board"].get("type"))
            Nano.from_dict(c, data["board"])
        return c

    # --- solving --------------------------------------------------------------------------------------------------
    def _check_before_solving(self):
        """Problems that make the equations meaningless, found from the wiring alone."""
        problems = []
        if not any(n in GROUND_NAMES for n in self.nets):
            problems.append(Problem("no_ground", None, "Nothing is joined to GND, so no voltage has a reference."))
        for p in self.parts:
            if isinstance(p, P.VoltageSource) and p.ohms == 0 and self._joined(p.nodes[0], p.nodes[1], without=p):
                problems.append(Problem(
                    "short", p.name, "%s is shorted: its two ends are joined by wire or a closed switch, so an ideal "
                    "source would push an unlimited current. A real battery would get hot and its voltage would "
                    "fall." % p.name))
        return problems

    def _joined(self, a, b, without=None):
        """Are nets a and b joined by (almost) zero-ohm paths: closed switches?"""
        links = {}
        for p in self.parts:
            if p is not without and isinstance(p, P.Switch) and p.closed:
                x, y = p.nodes
                links.setdefault(x, set()).add(y)
                links.setdefault(y, set()).add(x)
        if a == b or (a in GROUND_NAMES and b in GROUND_NAMES):
            return True
        seen, todo = {a}, [a]
        while todo:
            n = todo.pop()
            for m in links.get(n, ()):
                if m == b or (m in GROUND_NAMES and b in GROUND_NAMES):
                    return True
                if m not in seen:
                    seen.add(m)
                    todo.append(m)
        return False

    def floating_nets(self):
        """Nets with no path for direct current to GND: their voltage is not decided by the circuit."""
        links = {}
        for p in self.parts:
            for a, b in p.dc_paths():
                links.setdefault(a, set()).add(b)
                links.setdefault(b, set()).add(a)
        reached = set()
        todo = [g for g in GROUND_NAMES if g in self.nets]
        reached.update(todo)
        while todo:
            n = todo.pop()
            for m in links.get(n, ()):
                if m not in reached:
                    reached.add(m)
                    todo.append(m)
        return [n for n in self.nets if n not in reached and n not in GROUND_NAMES]

    def solve(self):
        """The steady state (what the meters settle on, with capacitors fully charged or left as they are)."""
        problems = self._check_before_solving()
        if any(p.kind in ("short", "no_ground") for p in problems):
            return Result(self, None, problems)
        try:
            sol = solve(self.parts, None, self._x, self.time, self._junctions)
        except SolveError as e:
            return Result(self, None, problems + [Problem(e.kind, None, str(e))])
        self._x = sol.x
        self.last = Result(self, sol, problems)
        return self.last

    def now(self):
        """Solve for this instant without moving time: capacitors hold their charge (a 1 ns step), nothing is kept."""
        if not any(hasattr(p, "accept") for p in self.parts):
            return self.solve()
        problems = self._check_before_solving()
        if any(p.kind in ("short", "no_ground") for p in problems):
            return Result(self, None, problems)
        try:
            sol = solve(self.parts, 1e-9, self._x, self.time, self._junctions)
        except SolveError as e:
            return Result(self, None, problems + [Problem(e.kind, None, str(e))])
        self._x = sol.x
        self.last = Result(self, sol, problems)
        return self.last

    def run(self, seconds, step=1e-3):
        """Move the circuit on by ``seconds`` of its own time, in steps of ``step`` seconds. Returns the last Result."""
        problems = self._check_before_solving()
        if any(p.kind in ("short", "no_ground") for p in problems):
            return Result(self, None, problems)
        caps = [p for p in self.parts if hasattr(p, "accept")]
        if not caps:                                   # nothing remembers the past: one steady state is the answer
            self.time += seconds
            return self.solve()
        steps = max(1, round(seconds / step))
        h = seconds / steps
        sol = None
        cache = {}                                     # nothing is rewired during one run: reuse the fixed equations
        try:
            for _ in range(steps):
                self.time += h
                sol = solve(self.parts, h, self._x, self.time, self._junctions, cache=cache)
                self._x = sol.x
                for c in caps:
                    c.accept(sol)
        except SolveError as e:
            return Result(self, None, problems + [Problem(e.kind, None, str(e))])
        self.last = Result(self, sol, problems)
        return self.last


class Problem:
    """Something worth telling the learner, with the kind kept separate from the words."""

    def __init__(self, kind, part, message):
        self.kind, self.part, self.message = kind, part, message

    def __repr__(self):
        return "Problem(%r, %r)" % (self.kind, self.part)

    def __str__(self):
        return self.message


def _si(value, unit):
    """12.2 mA, 4.5 V, 23.2 kΩ, 5 pA: a number with the prefix that keeps it between 1 and 1000, three figures."""
    a = abs(value)
    if a < 1e-12:                                      # below a picoamp or picovolt: rounding, not a reading
        return "0 %s" % unit
    for factor, prefix in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")):
        if a >= factor * 0.9995:
            return "%.3g %s%s" % (value / factor, prefix, unit)
    return "%.3g f%s" % (value / 1e-15, unit)


class Result:
    """What the solver found, and what it means: voltages, currents, power, problems and explanations."""

    def __init__(self, circuit, solution, problems):
        self.circuit, self.solution = circuit, solution
        self.problems = list(problems)
        self.ok = solution is not None
        if self.ok:
            self.problems += self._diagnose()

    def v(self, net):
        """The voltage at a net, measured from GND."""
        return self.solution.v(net)

    def volts(self, a, b="GND"):
        """A voltmeter between two nets (an ideal one: it draws no current)."""
        return self.solution.v(a) - self.solution.v(b)

    def part(self, name):
        """The volts across, amps through and watts in one part."""
        return self.circuit[name].report(self.solution)

    def amps(self, name):
        """An ammeter in series with one part (an ideal one: no resistance of its own)."""
        return self.part(name)["amps"]

    def _diagnose(self):
        found = []
        ends = {}
        for p in self.circuit.parts:
            for t, n in zip(p.terminals, p.nodes):
                ends.setdefault(n, []).append((p, t))
        for n, touching in ends.items():
            if len(touching) == 1 and n not in GROUND_NAMES and not getattr(touching[0][0], "board_part", False):
                p, t = touching[0]
                found.append(Problem("open", p.name, "The %s end of %s (net %s) is not joined to anything, so no "
                                     "current can flow through %s (an open circuit)." % (t, p.name, n, p.name)))
        floating = set(self.circuit.floating_nets())
        for n in sorted(floating):
            found.append(Problem("floating", n, "%s is not joined to anything that sets its voltage (an open "
                                                "circuit). A meter there reads whatever it picks up." % n))
        for p in self.circuit.parts:
            r = p.report(self.solution)
            if not r:
                continue
            amps, watts = abs(r["amps"]), abs(r["watts"])
            rt = p.rating
            if rt.absolute_current and amps > rt.absolute_current:
                rated = " the %s it is rated for and" % _si(rt.max_current, "A") if rt.max_current else ""
                found.append(Problem("over_rating", p.name, "%s carries %s, more than%s its absolute maximum of %s "
                                     "(%s). A real one would likely be damaged; this model does not show the damage."
                                     % (p.name, _si(amps, "A"), rated, _si(rt.absolute_current, "A"), rt.source)))
            elif rt.max_current and amps > rt.max_current:
                found.append(Problem("over_rating", p.name, "%s carries %s, more than the %s it is rated for (%s)."
                                     % (p.name, _si(amps, "A"), _si(rt.max_current, "A"), rt.source)))
            if rt.max_power and watts > rt.max_power:
                found.append(Problem("over_rating", p.name, "%s turns %s into heat, more than its %s rating (%s)."
                                     % (p.name, _si(watts, "W"), _si(rt.max_power, "W"), rt.source)))
            if isinstance(p, P.Diode) and r["volts"] < -1.0 and not (set(p.nodes) & floating):
                found.append(Problem("reversed", p.name, "%s is reverse biased: its cathode is %s above its anode, "
                                     "so only %s flows. %s conducts only from anode (+) to cathode (-)."
                                     % (p.name, _si(-r["volts"], "V"), _si(abs(r["amps"]), "A"),
                                        "An LED" if p.kind == "led" else "A diode")))
        return found

    def explain(self, name):
        """One or two sentences about a part, made from the numbers in this result."""
        p = self.circuit[name]
        r = p.report(self.solution)
        if isinstance(p, P.Resistor):
            text = ("%s (%s) has %s across it, so %s flows through it (I = V / R), turning %s into heat."
                    % (name, _si(p.ohms, "Ω"), _si(r["volts"], "V"), _si(r["amps"], "A"), _si(r["watts"], "W")))
        elif isinstance(p, P.LED):
            text = ("%s drops %s and carries %s: %d%% of its rated current." % (
                name, _si(r["volts"], "V"), _si(r["amps"], "A"), round(100 * p.brightness(self.solution))))
        elif isinstance(p, P.VoltageSource):
            text = "%s gives %s into the circuit at %s." % (name, _si(r["amps"], "A"), _si(r["volts"], "V"))
        elif isinstance(p, P.LightSensor):
            text = ("%s sees %g lux, so its resistance is %s; %s flows through it with %s across it."
                    % (name, p.lux, _si(p.ohms, "Ω"), _si(r["amps"], "A"), _si(r["volts"], "V")))
        elif isinstance(p, P.Potentiometer):
            text = ("%s is turned %d%% of the way; its wiper sits at %s." % (name, round(100 * p.turn),
                                                                            _si(r["wiper_volts"], "V")))
        elif isinstance(p, P.Switch):
            text = "%s is %s: %s flows through it." % (name, "closed" if p.closed else "open", _si(r["amps"], "A"))
        else:
            text = "%s: %s across, %s through." % (name, _si(r["volts"], "V"), _si(r["amps"], "A"))
        notes = [str(q) for q in self.problems if q.part == name]
        return " ".join([text] + notes)

    def table(self):
        """Every part's volts, amps and watts as a text table, for printing when there is no bench to look at."""
        if not self.ok:
            return "Not solved: " + "; ".join(str(q) for q in self.problems)
        rows = [("part", "kind", "volts", "amps", "watts")]
        for p in self.circuit.parts:
            if getattr(p, "board_part", False) and not p.kind == "pin":
                continue
            r = p.report(self.solution)
            rows.append((p.name, p.kind, _si(r["volts"], "V"), _si(r["amps"], "A"), _si(r["watts"], "W")))
        widths = [max(len(row[k]) for row in rows) for k in range(5)]
        lines = ["  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip() for row in rows]
        lines.insert(1, "  ".join("-" * w for w in widths))
        lines += ["! " + str(q) for q in self.problems]
        return "\n".join(lines)

    def assumptions(self):
        """Every simplification behind this result, one line per kind of part."""
        seen = {}
        for p in self.circuit.parts:
            if p.assumptions and p.kind not in seen:
                seen[p.kind] = "%s (%s): %s" % (p.kind, p.fidelity, p.assumptions)
        return list(seen.values())
