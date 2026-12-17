"""A circuit: parts joined at named nets, kept apart from any picture of it.

A net is just a name: every terminal given the same name is joined. ``"GND"`` is the reference (0 V). The circuit can
be saved as a plain dictionary (JSON) and loaded again, and solved by any backend that takes it.
"""
from __future__ import annotations

import math

from . import engines
from . import parts as P
from .instruments import flow, rating_known, unknown_rating_note
from .solver import GROUND_NAMES, AveragedSolution, SolveError, solve

SCHEMA = "funground-circuits/1"

# Time steps (docs/developer/Time_Steps.md). After anything changes, a tiny backward Euler step, then trapezoidal
# steps sized so each one's error estimate stays under REL_TOL of the voltage plus ABS_TOL.
FIRST_STEP = 1e-7        # seconds: the first step after a change, far shorter than any hobby circuit's time constant
MIN_STEP = 1e-9          # a step is never rejected below this
MAX_STEP = 1.0           # seconds
REL_TOL, ABS_TOL = 1e-3, 1e-4
GROW, SHRINK = 4.0, 0.25 # the most a step may grow or shrink at once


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
        self._stepping = None             # what run() remembers between calls: see _start_or_continue
        self.engine = engines.make()      # what solves it: native or repath (docs/developer/Repath_Engine.md)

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
        if hasattr(part, "watch"):                     # a part that moves with time (a servo) is told of it
            self.__dict__.setdefault("watchers", []).append(part)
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

    def mpu6050(self, vcc, gnd, sda, scl, pitch=0.0, roll=0.0, ad0=False, noise=False, gyro_bias=0.0, seed=0,
                on="", at_mm=0.0, name=None):
        """An MPU-6050 motion sensor module (GY-521) at I2C address 0x68 (0x69 with ``ad0``): tilt it with ``pitch``
        and ``roll`` (degrees), turn it with ``part.turn`` (degrees a second about x, y, z). It starts asleep.
        ``noise`` adds its datasheet noise to every reading (from ``seed``); ``gyro_bias`` (°/s) offsets its turning.
        ``on`` names a servo whose load it rides on, ``at_mm`` from its shaft: it then leans and turns with the load."""
        return self.add(P.MotionSensor6050(name or self._auto("IMU"), pitch=pitch, roll=roll, ad0=ad0, noise=noise,
                                           gyro_bias=gyro_bias, seed=seed, on=on, at_mm=at_mm), vcc, gnd, sda, scl)

    def clock_module(self, vcc, gnd, sda, scl, time="2026-01-01 00:00:00", name=None):
        """A DS3231 real-time clock module at I2C address 0x68, holding ``time`` ("YYYY-MM-DD hh:mm:ss") now. Its
        SDA and SCL go to the board's A4 and A5; read and set it with ``board.i2c_read`` and ``board.i2c_write``."""
        return self.add(P.RealTimeClock(name or self._auto("RTC"), time=time, set_at=self.time), vcc, gnd, sda, scl)

    def potentiometer(self, a, wiper, b, ohms=10000, turn=0.5, name=None):
        return self.add(P.Potentiometer(name or self._auto("POT"), ohms=ohms, turn=turn), a, wiper, b)

    def capacitor(self, a, b, farads, start_volts=0.0, name=None):
        return self.add(P.Capacitor(name or self._auto("C"), farads=farads, start_volts=start_volts), a, b)

    def npn(self, collector, base, emitter, name=None):
        """An NPN transistor (2N3904-like): a small base current switches a larger one from collector to emitter."""
        return self.add(P.NPN(name or self._auto("Q")), collector, base, emitter)

    def nmos(self, drain, gate, source, threshold=2.1, name=None):
        """An N-channel MOSFET (2N7000-like): a gate voltage above ``threshold`` switches drain to source."""
        return self.add(P.NMOS(name or self._auto("M"), threshold=threshold), drain, gate, source)

    def regulator(self, inp, gnd, out, volts=5.0, name=None):
        """A linear regulator (7805-like): holds ``out`` at ``volts`` above ``gnd`` while ``inp`` is high enough."""
        return self.add(P.Regulator(name or self._auto("U"), volts=volts), inp, gnd, out)

    def piezo(self, a, b, farads=20e-9, name=None):
        """A passive piezo buzzer (a 27 mm disc): play it with ``board.tone(pin, hertz)``."""
        return self.add(P.Piezo(name or self._auto("PZ"), farads=farads), a, b)

    def servo(self, plus, gnd, signal, load="moving", angle=90.0, mass_g=0.0, arm_mm=0.0, upright=90.0,
              inertia_g_cm2=0.0, name=None):
        """A hobby servo (SG90-like): ``load`` is "idle", "moving" or "stalled" (its arm held). Turn it with
        ``board.servo_write(pin, degrees)``: its arm, at ``angle``, turns as the board's time goes on, carrying
        ``mass_g`` grams at ``arm_mm`` from its shaft (straight above it at ``upright`` degrees), with
        ``inertia_g_cm2`` of the load's own about its centre (``funground_circuits.body`` gives all three)."""
        return self.add(P.Servo(name or self._auto("SERVO"), load=load, angle=angle, mass_g=mass_g, arm_mm=arm_mm,
                                upright=upright, inertia_g_cm2=inertia_g_cm2), plus, gnd, signal)

    def tmp36(self, vs, out, gnd, celsius=25.0, name=None):
        """A TMP36 temperature sensor: ``out`` is 0.5 V plus 10 mV per degree Celsius."""
        return self.add(P.TMP36(name or self._auto("TEMP"), celsius=celsius), vs, out, gnd)

    def records(self, board=False):
        """Every part's record (``Part.record``); the board's own parts too with ``board=True``."""
        return [p.record() for p in self.parts if board or not getattr(p, "board_part", False)]

    def card(self, board=False):
        """The parts' records as text, for printing: each value, where it came from, and what is not known."""
        return "\n\n".join(str(r) for r in self.records(board))

    def __getitem__(self, name):
        for p in self.parts:
            if p.name == name:
                return p
        raise KeyError(name)

    def remove(self, name):
        part = self[name]
        self.parts.remove(part)
        if part in getattr(self, "watchers", ()):
            self.watchers.remove(part)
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
            from .board import BOARDS                  # here, not at the top: board imports this module
            board = BOARDS.get(data["board"].get("type"))
            if board is None:
                raise ValueError("unknown board %r: known boards are %s" % (data["board"].get("type"),
                                                                            ", ".join(sorted(BOARDS))))
            board.from_dict(c, data["board"])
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
        """The steady state (what the meters settle on, with capacitors fully charged or left as they are).

        With a switching pin (PWM) it is the average over one period, as a meter shows it.
        """
        problems = self._check_before_solving()
        if any(p.kind in ("short", "no_ground") for p in problems):
            return Result(self, None, problems)
        try:
            sol = self.engine.steady(self)
        except SolveError as e:
            return Result(self, None, problems + [Problem(e.kind, None, str(e))])
        self.last = Result(self, sol, problems)
        return self.last

    def _native_steady(self):
        sol = self._averaged() if self._switching() else solve(self.parts, None, self._x, self.time, self._junctions)
        self._x = sol.x
        return sol

    def now(self):
        """Solve for this instant without moving time: capacitors hold their charge (a 1 ns step), nothing is kept.

        A switching pin is taken as it is at this instant when capacitors remember the past; without capacitors
        nothing does, and the answer is the average over a period, as for ``solve()``.
        """
        if not any(hasattr(p, "accept") for p in self.parts):
            return self.solve()
        problems = self._check_before_solving()
        if any(p.kind in ("short", "no_ground") for p in problems):
            return Result(self, None, problems)
        try:
            sol = self.engine.instant(self)
        except SolveError as e:
            return Result(self, None, problems + [Problem(e.kind, None, str(e))])
        self.last = Result(self, sol, problems)
        return self.last

    def _native_instant(self):
        for p in self._switching():
            p.forced = p.high_at(self.time)
        sol = solve(self.parts, 1e-9, self._x, self.time, self._junctions)
        self._x = sol.x
        return sol

    def run(self, seconds, step=None):
        """Move the circuit on by ``seconds`` of its own time. Returns the last Result.

        Capacitors charge. With no capacitor it is the same as ``solve()``. The steps are chosen from the circuit
        (short while things change fast, long once they settle; docs/developer/Time_Steps.md). Give ``step`` to force
        equal steps of that size instead. With a switching pin (PWM) the run stops at every edge, and the Result is
        the average over the run, as a meter shows it.
        """
        problems = self._check_before_solving()
        if any(p.kind in ("short", "no_ground") for p in problems):
            return Result(self, None, problems)
        caps = [p for p in self.parts if hasattr(p, "accept")]
        if not caps:                                   # nothing remembers the past: one steady state is the answer
            self.time += max(0.0, seconds)
            return self.solve()
        if seconds <= 0:                               # no time passes: the answer for now, and nothing remembered
            return self.now()
        try:
            sol = self.engine.run(self, seconds, step)
        except SolveError as e:
            return Result(self, None, problems + [Problem(e.kind, None, str(e))])
        if sol is None:
            return self.now()
        self.last = Result(self, sol, problems)
        return self.last

    def _native_run(self, seconds, step):
        """The native engine's ``run``: our own steps (Time_Steps.md) and PWM edges (PWM.md). Returns the Solution for
        the run (an average with a switching pin), or None when no step was taken."""
        caps = [p for p in self.parts if hasattr(p, "accept")]
        switching = self._switching()
        st = self._start_or_continue(caps)
        end = self.time + seconds
        cache = {}                                     # nothing is rewired during one run: reuse the fixed equations
        sol, pieces = None, []
        fixed = step is not None
        if fixed:
            count = max(1, round(seconds / step))
            st["h"] = seconds / count
        while end - self.time > 1e-12 * max(1.0, abs(end)):
            left = end - self.time
            h = min(st["h"], left, MAX_STEP)
            if left - h < 1e-3 * h:                # do not leave a sliver for the last step
                h = left
            edge = min((p.next_edge(self.time) for p in switching), default=None)
            at_edge = edge is not None and edge - self.time <= h * (1 + 1e-9)
            if at_edge:
                h = edge - self.time               # stop exactly at the edge: the pin switches there
            for p in switching:                    # each pin as it is through this step (taken at its middle)
                p.forced = p.high_at(self.time + h / 2)
            method = "trap" if len(st["history"]) > 1 else "be"
            sol = solve(self.parts, h, self._x, self.time + h, self._junctions, cache=cache, method=method)
            volts = [_cap_volts(sol, c) for c in caps]
            ratio = _error_ratio(st["history"], self.time + h, volts) if method == "trap" and not fixed else None
            if ratio is not None and ratio > 1.0 and h > MIN_STEP * 1.001:   # at the floor, accept what it gives
                st["h"] = max(MIN_STEP, h * max(SHRINK, 0.9 * ratio ** (-1 / 3)))   # too big: try again smaller
                continue
            self.time += h
            self._x = sol.x
            for c in caps:
                c.accept(sol)
            if switching:                          # the step's average: its start and end, as trapezoids do
                state = tuple(p.forced for p in switching)
                start = st.get("end")
                if start is not None and start[1] == state:
                    pieces += [(h / 2, start[0]), (h / 2, sol)]
                else:                              # just after an edge: the step is 0.1 µs; its end will do
                    pieces.append((h, sol))
                st["end"] = (sol, state)
            st["steps"] += 1
            if at_edge:                            # the pin switches: a change, as between runs
                st["history"] = [(self.time, volts)]
                for c in caps:
                    c.amps = 0.0
                if not fixed:
                    st["h"] = FIRST_STEP
                continue
            st["history"] = (st["history"] + [(self.time, volts)])[-3:]
            if fixed:
                continue
            if len(st["history"]) == 2:            # just after a change: guess the next step from where it is going
                st["h"] = self._step_after_change(caps, st["history"], h)
            elif h >= st["h"]:                     # a step cut short by the end of the run says nothing new
                grow = 2.0 if ratio is None else min(GROW, 0.9 * max(ratio, 1e-12) ** (-1 / 3))
                st["h"] = min(MAX_STEP, max(MIN_STEP, h * grow))
        st["signature"] = self._signature()
        if sol is None:
            return None
        if pieces:
            total = sum(w for w, _ in pieces)
            sol = AveragedSolution([(w / total, piece) for w, piece in pieces])
        return sol

    def model_note(self, part):
        """What ``part``'s model assumes, as this circuit's engine solves it: the part's own words, unless the engine
        solves that kind differently (engines.NativeEngine.assumptions). The model a learner is told about is the model
        that made the numbers."""
        return getattr(self.engine, "assumptions", {}).get(part.kind, part.assumptions)

    def _switching(self):
        """Parts that switch by themselves as time passes (a pin doing PWM)."""
        return [p for p in self.parts if getattr(p, "duty", None) is not None]

    def _averaged(self, solve_state=None):
        """The steady state averaged over the switching: one solve for each different combination of on and off,
        weighted by how much of the time it holds. Exact when nothing remembers the past.

        ``solve_state(remembered)`` solves one combination (the pins' ``forced`` are set); the native solver's by default.

        Pins at the same frequency start each period together (as one timer drives them), so their combinations come
        from walking one period's edges. Pins at different frequencies (a Nano's timers run at 976.5625 and 490.196 Hz,
        255 : 128) drift past each other, so they are taken as independent: the weights multiply.
        """
        switching = self._switching()
        groups = {}
        for i, p in enumerate(switching):
            groups.setdefault(round(p.hertz, 6), []).append(i)
        weights = {(): 1.0}
        for members in groups.values():
            pins = [switching[i] for i in members]
            period = pins[0].period
            cuts = sorted({0.0, period, *[p.duty * period for p in pins]})
            local = {}
            for a, b in zip(cuts, cuts[1:]):
                state = tuple(p.high_at((a + b) / 2) for p in pins)
                local[state] = local.get(state, 0.0) + (b - a) / period
            weights = {old + tuple(zip(members, state)): w * v for old, w in weights.items()
                       for state, v in local.items()}
        pieces, x = [], {}
        remembered = getattr(self, "_x_by_state", {})
        for combo, weight in weights.items():
            if weight <= 0:
                continue
            state = tuple(high for _, high in sorted(combo))
            for p, high in zip(switching, state):
                p.forced = high
            if solve_state is None:
                sol = solve(self.parts, None, remembered.get(state), self.time, self._junctions)
            else:
                sol = solve_state(remembered.get(state))
            x[state] = sol.x
            pieces.append((weight, sol))
        self._x_by_state = x
        for p in switching:
            p.forced = None
        return AveragedSolution(pieces)

    def _step_after_change(self, caps, history, h):
        """The step after the first tiny one: a tenth of the shortest time constant, estimated as how far each
        capacitor still has to go (to the steady state) over how fast it is moving now. Trapezoidal steps of a tenth
        of a time constant err by about 0.01 % each; the error estimate takes over two steps later."""
        (t0, v0), (t1, v1) = history
        try:
            settled = solve(self.parts, None, self._x, self.time, self._junctions)
        except SolveError:
            return 2.0 * h
        tau = MAX_STEP * 10
        for c, a, b in zip(caps, v0, v1):
            to_go = abs(_cap_volts(settled, c) - b)
            speed = abs(b - a) / (t1 - t0)
            if to_go > ABS_TOL and speed > 0:
                tau = min(tau, to_go / speed)
        return min(MAX_STEP, max(2.0 * h, tau / 10))

    def _signature(self):
        """Everything a learner or a sketch can change: when it differs from the last run's, a step starts afresh."""
        return (self.revision, tuple((p.name, p.nodes, repr(sorted(p.params().items())), p.state())
                                     for p in self.parts))

    def _start_or_continue(self, caps):
        """The stepping state, kept between runs while nothing changes; started afresh when anything has changed."""
        st = self._stepping
        if st is None or st["signature"] != self._signature():
            st = self._stepping = {"signature": None, "h": FIRST_STEP, "steps": 0, "end": None,
                                   "history": [(self.time, [c.volts for c in caps])]}
            for c in caps:
                c.amps = 0.0                           # the old current is not the new one: backward Euler first
        return st


DROPOUT_SAG = 0.05     # volts: a regulator whose output is this far below its own is said to have dropped out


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


def _driver(circuit, net):
    """The board's pin on ``net``, or None."""
    return next((q for q in circuit.parts if q.kind == "pin" and q.nodes[0] == net), None)


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(hertz):
    """The nearest note to ``hertz`` (A4 is 440 Hz), as "A4"."""
    midi = round(69 + 12 * math.log2(hertz / 440.0))
    return "%s%d" % (NOTE_NAMES[midi % 12], midi // 12 - 1)


def _explain_piezo(p, circuit, peak):
    nets = set(p.nodes)                        # its own nets, and those one resistor away (a series resistor)
    nets |= {n for q in circuit.parts if isinstance(q, P.Resistor) and nets & set(q.nodes) for n in q.nodes}
    pins = [q for q in (_driver(circuit, n) for n in sorted(nets)) if q is not None and q.duty is not None]
    if not pins:
        return ("%s is still: nothing switches it, so it is silent. Play it with tone(pin, hertz) on the pin it is "
                "joined to." % p.name)
    q = pins[0]
    return ("%s is driven by %s at %s, so it sounds near %s; each edge charges or empties its %s, a spike of up "
            "to %s." % (p.name, q.name, _si(q.hertz, "Hz"), note_name(q.hertz), _si(p.farads, "F"),
                        _si(peak, "A")))


def _explain_servo(p, r, circuit):
    q = _driver(circuit, p.nodes[2])
    angle = P.servo_angle(q)
    told = ("%s's pulses tell it to turn to %d degrees" % (q.name, round(angle)) if angle is not None else
            "nothing sends it servo pulses, so it holds where it is")
    turning = ", turning to %.0f" % p.target if p.moving and p.target is not None else ""
    arm = "Its arm is at %.0f degrees%s" % (p.angle, turning)
    if p.held:
        arm += ", held so it cannot turn"
    elif p.mass_g and p.arm_mm:
        arm += (", carrying %g g at %g mm, leaning %.1f degrees (gravity pulls with %s, %d%% of the most it can push)"
                % (p.mass_g, p.arm_mm, p.lean, _si(abs(p.gravity_torque()), "N·m"),
                   round(100 * abs(p.gravity_torque()) / P.SERVO["stall_newton_metres"])))
    return ("%s is %s: %s. %s. It draws %s from its %s supply." % (p.name, p.load, told, arm, _si(r["amps"], "A"),
                                                                  _si(r["volts"], "V")))


def _explain_switch(p, r):
    """A transistor or a MOSFET in words: off, fully on (a closed switch), or in between."""
    on = abs(r["amps"]) >= 1e-6
    if isinstance(p, P.NPN):
        held = "%s into its base (%s across base and emitter)" % (_si(r["base_amps"], "A"), _si(r["base_volts"], "V"))
        if not on:
            return "%s is off: with %s, nothing flows from collector to emitter." % (p.name, held)
        if r["volts"] < 0.3:
            return ("%s is switched fully on (saturated) by %s: %s flows from collector to emitter with only %s "
                    "across it, so the load, not the transistor, sets the current." % (p.name, held,
                                                                                       _si(r["amps"], "A"),
                                                                                       _si(r["volts"], "V")))
        return ("%s is part-way on: %s lets %s flow from collector to emitter, %d times the base current, with %s "
                "across it." % (p.name, held, _si(r["amps"], "A"), round(r["amps"] / r["base_amps"]),
                                _si(r["volts"], "V")))
    gate = "%s on its gate (its threshold is %s)" % (_si(r["gate_volts"], "V"), _si(p.threshold, "V"))
    if not on:
        return "%s is off: with %s, nothing flows from drain to source." % (p.name, gate)
    return ("%s is on with %s: %s flows from drain to source with %s across it, as if it were %s."
            % (p.name, gate, _si(r["amps"], "A"), _si(r["volts"], "V"), _si(r["volts"] / r["amps"], "Ω")))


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
        return P.report(self.circuit[name], self.solution)

    def amps(self, name):
        """An ammeter in series with one part (an ideal one: no resistance of its own)."""
        return self.part(name)["amps"]

    def flow(self, name):
        """Which way the current through one part flows, from which net to which, and how much (instruments.Flow)."""
        return flow(self.circuit[name], self.solution)

    def _diagnose(self):
        found = []
        ends = {}
        for p in self.circuit.parts:
            for t, n in zip(p.terminals, p.nodes):
                ends.setdefault(n, []).append((p, t))
        for n, touching in ends.items():
            if len(touching) == 1 and n not in GROUND_NAMES and not getattr(touching[0][0], "board_part", False):
                p, t = touching[0]
                if isinstance(p, P.NMOS) and t == "gate":
                    found.append(Problem("open", p.name, "The gate of %s (net %s) is joined to nothing, so nothing "
                                         "sets its voltage: a real MOSFET left like this turns on or off by itself, "
                                         "from whatever charge it picks up. Join the gate to a pin, with a resistor "
                                         "from it to GND." % (p.name, n)))
                    continue
                found.append(Problem("open", p.name, "The %s end of %s (net %s) is not joined to anything, so no "
                                     "current can flow through %s (an open circuit)." % (t, p.name, n, p.name)))
        floating = set(self.circuit.floating_nets())
        for n in sorted(floating):
            found.append(Problem("floating", n, "%s is not joined to anything that sets its voltage (an open "
                                                "circuit). A meter there reads whatever it picks up." % n))
        switching = hasattr(self.solution, "pieces")
        for p in self.circuit.parts:
            r = P.report(p, self.solution)
            if not r:
                continue
            amps, watts = abs(r["amps"]), abs(r["watts"])
            rt = p.rating
            peak = P.peak_amps(p, self.solution) if switching else amps
            if switching and rt.absolute_current and peak > rt.absolute_current >= amps:
                found.append(Problem("over_rating", p.name, "%s carries %s while a switching pin is on (%s on "
                                     "average), more than its absolute maximum of %s (%s). Ratings are for the "
                                     "current at any moment, not the average." % (p.name, _si(peak, "A"),
                                     _si(amps, "A"), _si(rt.absolute_current, "A"), rt.source)))
            elif rt.absolute_current and amps > rt.absolute_current:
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
            if isinstance(p, P.TMP36) and not P.TMP36_RANGE[0] <= r["supply_volts"] <= P.TMP36_RANGE[1]:
                low = r["supply_volts"] < P.TMP36_RANGE[0]
                found.append(Problem("unpowered" if low else "over_rating", p.name, "%s has %s on its supply; it "
                                     "works from %s to %s (its datasheet). %s" % (
                                         p.name, _si(r["supply_volts"], "V"), _si(P.TMP36_RANGE[0], "V"),
                                         _si(P.TMP36_RANGE[1], "V"),
                                         "A real one would give no useful reading: this model's reading is not "
                                         "what it would give." if low else "A real one would likely be damaged.")))
            if isinstance(p, P.Regulator) and r["in_volts"] > 0 and p.volts - r["volts"] > DROPOUT_SAG:
                found.append(Problem("dropout", p.name, "%s gives only %s, not %s: its input is %s, less than %s "
                                     "above its output (its dropout), so it cannot hold the output up. Give it a "
                                     "higher input." % (p.name, _si(r["volts"], "V"), _si(p.volts, "V"),
                                                        _si(r["in_volts"], "V"), _si(p.dropout, "V"))))
        return found

    def explain(self, name):
        """One or two sentences about a part, made from the numbers in this result."""
        p = self.circuit[name]
        r = P.report(p, self.solution)
        if isinstance(p, P.Resistor):
            text = ("%s (%s) has %s across it, so %s flows through it (I = V / R), turning %s into heat."
                    % (name, _si(p.ohms, "Ω"), _si(r["volts"], "V"), _si(r["amps"], "A"), _si(r["watts"], "W")))
        elif isinstance(p, P.LED):
            text = ("%s drops %s and carries %s: %d%% of its rated current." % (
                name, _si(r["volts"], "V"), _si(r["amps"], "A"), round(100 * p.brightness(self.solution))))
        elif isinstance(p, P.VoltageSource):
            text = "%s gives %s into the circuit at %s." % (name, _si(r["amps"], "A"), _si(r["volts"], "V"))
        elif isinstance(p, P.RealTimeClock):
            moment, weekday = p.now(self.circuit.time)
            sda, scl = p.nodes[2:4]
            text = ("%s, a DS3231 at I2C address 0x68, holds %s (day %d of the week). It is powered with %s and draws "
                    "%s, its pull-ups included." % (name, moment.isoformat(sep=" "), weekday, _si(r["volts"], "V"),
                                                    _si(r["amps"], "A")))
            if (sda, scl) != ("A4", "A5"):
                text += (" Its SDA is on %s and its SCL on %s, so a board cannot reach it: they go to A4 and A5."
                         % (sda, scl))
        elif isinstance(p, P.MotionSensor6050):
            ax, ay, az, _, gx, gy, gz = p.raw()
            if p.asleep:
                text = ("%s, an MPU-6050 at I2C address 0x%02X, is asleep, as it starts: every measurement reads 0 "
                        "until a program writes 0 to its register 0x6B." % (name, p.address))
            else:
                text = ("%s, an MPU-6050 at I2C address 0x%02X, is tilted %g° nose up and %g° right side down, so "
                        "gravity reads %d, %d and %d along its x, y and z axes; it is turning at %g, %g and %g °/s."
                        % (name, p.address, p.pitch, p.roll, ax, ay, az, *p.turn))
            if tuple(p.nodes[2:4]) != ("A4", "A5"):
                text += (" Its SDA is on %s and its SCL on %s, so a board cannot reach it: they go to A4 and A5."
                         % tuple(p.nodes[2:4]))
        elif isinstance(p, P.LightSensor):
            text = ("%s sees %g lux, so its resistance is %s; %s flows through it with %s across it."
                    % (name, p.lux, _si(p.ohms, "Ω"), _si(r["amps"], "A"), _si(r["volts"], "V")))
        elif isinstance(p, P.Potentiometer):
            text = ("%s is turned %d%% of the way; its wiper sits at %s." % (name, round(100 * p.turn),
                                                                            _si(r["wiper_volts"], "V")))
        elif isinstance(p, P.Switch):
            text = "%s is %s: %s flows through it." % (name, "closed" if p.closed else "open", _si(r["amps"], "A"))
        elif isinstance(p, (P.NPN, P.NMOS)):
            text = _explain_switch(p, r)
        elif isinstance(p, P.Piezo):
            text = _explain_piezo(p, self.circuit, P.peak_amps(p, self.solution))
        elif isinstance(p, P.Servo):
            text = _explain_servo(p, r, self.circuit)
        elif isinstance(p, P.TMP36):
            text = ("%s is at %g °C, so its output is %s (0.5 V and 10 mV a degree); it draws %s from its %s supply."
                    % (name, p.celsius, _si(r["volts"], "V"), _si(r["amps"], "A"), _si(r["supply_volts"], "V")))
        elif isinstance(p, P.Regulator):
            text = ("%s takes %s at %s and gives %s at %s; the difference, %s, becomes heat in it."
                    % (name, _si(r["in_amps"], "A"), _si(r["in_volts"], "V"), _si(r["amps"], "A"),
                       _si(r["volts"], "V"), _si(r["watts"], "W")))
        else:
            text = "%s: %s across, %s through." % (name, _si(r["volts"], "V"), _si(r["amps"], "A"))
        notes = [str(q) for q in self.problems if q.part == name]
        unknown = unknown_rating_note(p) if not getattr(p, "board_part", False) else ""
        return " ".join([text] + notes + ([unknown] if unknown else []))

    def table(self):
        """Every part's volts, amps and watts as a text table, for printing when there is no bench to look at."""
        if not self.ok:
            return "Not solved: " + "; ".join(str(q) for q in self.problems)
        rows = [("part", "kind", "volts", "amps", "watts")]
        for p in self.circuit.parts:
            if getattr(p, "board_part", False) and not p.kind == "pin":
                continue
            r = P.report(p, self.solution)
            rows.append((p.name, p.kind, _si(r["volts"], "V"), _si(r["amps"], "A"), _si(r["watts"], "W")))
        widths = [max(len(row[k]) for row in rows) for k in range(5)]
        lines = ["  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip() for row in rows]
        lines.insert(1, "  ".join("-" * w for w in widths))
        lines += ["! " + str(q) for q in self.problems]
        unrated = [p.name for p in self.circuit.parts if not getattr(p, "board_part", False) and not rating_known(p)]
        if unrated:
            lines.append("? No rating is known for %s, so nothing warns if %s pushed too far."
                         % (", ".join(unrated), "it is" if len(unrated) == 1 else "they are"))
        return "\n".join(lines)

    def assumptions(self):
        """Every simplification behind this result, one line per kind of part."""
        seen = {}
        for p in self.circuit.parts:
            said = self.circuit.model_note(p)
            if said and p.kind not in seen:
                seen[p.kind] = "%s (%s): %s" % (p.kind, p.fidelity, said)
        return list(seen.values())


def _cap_volts(sol, cap):
    a, b = cap.nodes
    return (0.0 if a in GROUND_NAMES else sol.v(a)) - (0.0 if b in GROUND_NAMES else sol.v(b))


def _error_ratio(history, t, volts):
    """The trapezoidal step's error estimate over what is allowed (above 1: too big), or None without four points.

    The error of a trapezoidal step of length h is about h³/12 times the third derivative of the voltage; the third
    divided difference of the last four points is about a sixth of that derivative, so the error is h³ · |dd3| / 2.
    """
    if len(history) < 3:
        return None
    points = history[-3:] + [(t, volts)]
    h = t - points[-2][0]
    worst = 0.0
    for k in range(len(volts)):
        ts = [p[0] for p in points]
        vs = [p[1][k] for p in points]
        d1 = [(vs[i + 1] - vs[i]) / (ts[i + 1] - ts[i]) for i in range(3)]
        d2 = [(d1[i + 1] - d1[i]) / (ts[i + 2] - ts[i]) for i in range(2)]
        d3 = (d2[1] - d2[0]) / (ts[3] - ts[0])
        error = h ** 3 * abs(d3) / 2.0
        allowed = REL_TOL * max(abs(vs[-1]), abs(vs[-2])) + ABS_TOL
        worst = max(worst, error / allowed)
    return worst
