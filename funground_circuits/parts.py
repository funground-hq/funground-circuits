"""The parts a circuit is made of: what each one is electrically, what it is rated for, and how sure the model is.

Every part has a kind (a stable type name), a name (unique in its circuit), named ends (terminals) and parameters with
units. A part's picture is not here: drawing is separate, so the same circuit can be shown as a schematic or a
breadboard. A part knows how to put itself into the solver's equations (``stamp``), and nothing else about the solver.

Models are simple on purpose and say so in ``fidelity``:

- ``ideal``: the textbook law, exactly (a resistor is V = I x R).
- ``simplified``: a real effect, reduced to a few numbers (an LED's curve from one forward voltage).
- ``typical``: numbers from a datasheet's typical values.

Every part also has a record (``records.py``, CIR-6): each value with its unit and where it came from, the numbers in
its ``assumptions``, and what the model does not know. The class attributes ``units``, ``sources``, ``model_values``
and ``unknowns`` feed it.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

THERMAL_VOLTAGE = 1.380649e-23 * 300.15 / 1.602176634e-19   # kT/q at 27 °C (25.865 mV), as SPICE uses
GMIN = 1e-12                     # a tiny leak (siemens) across every junction and open gap, so no node is ever cut off

# Forward voltage at 10 mA for each LED colour: typical 5 mm LEDs, rounded. Used to fit the LED's curve.
LED_FORWARD_VOLTS = {"red": 2.0, "orange": 2.05, "yellow": 2.1, "green": 2.2, "blue": 3.0, "white": 3.0}


@dataclass
class Rating:
    """What a part is rated for. A limit that is not known is None, and nothing is said about it."""
    max_current: float | None = None      # amps, the most it should carry for long
    absolute_current: float | None = None  # amps, beyond which damage is likely
    max_power: float | None = None        # watts
    source: str = ""                      # where the numbers come from
    label: str = "typical"                # how true they are: "typical" (a common part) or "datasheet" (this part's)


@dataclass
class Part:
    """One part. Subclasses set ``kind``, ``terminals`` and their parameters."""
    name: str
    nodes: tuple = ()                     # the net each terminal is joined to, in the order of ``terminals``
    kind = "part"
    terminals = ()
    fidelity = "ideal"
    assumptions = ""
    rating: Rating = field(default_factory=Rating)

    # --- the record (records.py): every value, where it came from, and what is not known ---------------------------
    units = {}            # parameter -> (unit, what it is); a parameter with no entry is shown as its name
    sources = {}          # parameter -> (label, where its default comes from), for a parameter the circuit's helper
                          # lets the learner leave out; any other value is "set in this circuit"
    model_values = ()     # (name, value, unit, si) for every number in ``assumptions``, as the sentence shows it
    unknowns = ()         # what the model does not know about the real part: one sentence each, with no numbers

    # --- the document -------------------------------------------------------------------------------------------
    def params(self) -> dict:
        return {}

    def record(self):
        """Every value of this part, where each came from, how true its model is and what is not known (CIR-6)."""
        from .records import record
        return record(self)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "name": self.name, "nodes": dict(zip(self.terminals, self.nodes)),
                "params": self.params()}

    # --- the solver -----------------------------------------------------------------------------------------------
    nonlinear = False
    branches = 0                          # extra unknowns: the current through each voltage source

    def stamp(self, s, x, t):
        """Add this part's equations to the system ``s``, linearised at the unknowns ``x``, at time step ``t``."""
        raise NotImplementedError

    def dc_paths(self):
        """Pairs of nodes that this part joins for direct current (for finding cut-off nodes)."""
        return []

    def report(self, sol) -> dict:
        """Voltages, current and power of this part in a solution."""
        return {}


def _voltage(sol, a, b):
    return sol.v(a) - sol.v(b)


def report(part, sol):
    """``part.report(sol)``; for an averaged answer (a switching pin), the time-weighted average of each piece's."""
    pieces = getattr(sol, "pieces", None)
    if not pieces:
        return part.report(sol)
    total = {}
    for weight, piece in pieces:
        for key, value in part.report(piece).items():
            total[key] = total.get(key, 0.0) + weight * value
    return total


def peak_amps(part, sol):
    """The largest current through ``part`` at any moment of ``sol`` (for an averaged answer, of any piece)."""
    pieces = getattr(sol, "pieces", None) or [(1.0, sol)]
    return max((abs(part.report(piece).get("amps", 0.0)) for _, piece in pieces), default=0.0)


@dataclass
class Resistor(Part):
    ohms: float = 1000.0
    kind = "resistor"
    terminals = ("a", "b")
    units = {"ohms": ("Ω", "resistance")}
    unknowns = ("Its tolerance is not known: the model takes the resistance as exact.",
                "It does not warm up: its resistance stays the same however much heat it makes.")
    rating: Rating = field(default_factory=lambda: Rating(max_power=0.25, source="a common 1/4 W resistor"))

    def params(self):
        return {"ohms": self.ohms}

    def stamp(self, s, x, t):
        s.conductance(self.nodes[0], self.nodes[1], 1.0 / self.ohms)

    def dc_paths(self):
        return [self.nodes]

    def report(self, sol):
        v = _voltage(sol, *self.nodes)
        i = v / self.ohms
        return {"volts": v, "amps": i, "watts": v * i}


@dataclass
class Switch(Part):
    """A switch: almost no resistance when closed, almost none of a path when open. ``momentary`` makes it a push
    button: on the bench it is closed only while it is held down."""
    closed: bool = False
    momentary: bool = False
    on_ohms: float = 0.01
    kind = "switch"
    terminals = ("a", "b")
    fidelity = "simplified"
    assumptions = "Closed is 0.01 ohms, open is a 1e12 ohm leak; it never bounces."
    units = {"closed": ("", "closed"), "momentary": ("", "a push button")}
    model_values = (("on_ohms", 0.01, "Ω", 0.01),)
    unknowns = ("How much current its contacts can take is not known.",)

    def params(self):
        return {"closed": self.closed, "momentary": self.momentary}

    def stamp(self, s, x, t):
        s.conductance(self.nodes[0], self.nodes[1], 1.0 / self.on_ohms if self.closed else GMIN)

    def dc_paths(self):
        return [self.nodes] if self.closed else []

    def report(self, sol):
        v = _voltage(sol, *self.nodes)
        i = v / self.on_ohms if self.closed else v * GMIN
        return {"volts": v, "amps": i, "watts": v * i}


@dataclass
class Potentiometer(Part):
    """A knob: a resistor with a third, sliding end. ``turn`` is 0 at end ``b`` and 1 at end ``a``."""
    ohms: float = 10000.0
    turn: float = 0.5
    kind = "potentiometer"
    terminals = ("a", "wiper", "b")
    units = {"ohms": ("Ω", "end-to-end resistance"), "turn": ("", "turn, from end b to end a")}
    sources = {"ohms": ("typical", "a common 10 kΩ knob"), "turn": ("ideal", "funground's default: half way")}
    unknowns = ("Its tolerance is not known: the model takes the resistance as exact.",
                "Its track is taken as perfectly even, with no wear and no crackle.")
    rating: Rating = field(default_factory=lambda: Rating(max_power=0.1, source="a small trimmer"))

    def params(self):
        return {"ohms": self.ohms, "turn": self.turn}

    def _halves(self):
        t = min(max(self.turn, 0.0), 1.0)
        floor = self.ohms * 1e-6                       # never exactly zero ohms
        return max(self.ohms * (1 - t), floor), max(self.ohms * t, floor)

    def stamp(self, s, x, t):
        upper, lower = self._halves()
        a, w, b = self.nodes
        s.conductance(a, w, 1.0 / upper)
        s.conductance(w, b, 1.0 / lower)

    def dc_paths(self):
        a, w, b = self.nodes
        return [(a, w), (w, b)]

    def report(self, sol):
        a, w, b = self.nodes
        upper, lower = self._halves()
        i = _voltage(sol, a, w) / upper
        v = _voltage(sol, a, b)
        return {"volts": v, "amps": i, "wiper_volts": sol.v(w),
                "watts": _voltage(sol, a, w) ** 2 / upper + _voltage(sol, w, b) ** 2 / lower}


@dataclass
class LightSensor(Part):
    """A light-dependent resistor (LDR, photoresistor): the more light, the less resistance.

    R = ``ohms_at_10_lux`` x (lux / 10) ^ -``gamma``, kept between 100 ohms and ``dark_ohms``. The numbers are those of
    a common GL5528 cell (8 to 20 kilohms at 10 lux, gamma about 0.7, 1 megohm in the dark). ``lux`` is the light on
    it: about 1 in a dark room, 300 at a desk, 10,000 or more in daylight.
    """
    lux: float = 300.0
    ohms_at_10_lux: float = 10000.0
    gamma: float = 0.7
    dark_ohms: float = 1e6
    kind = "light_sensor"
    terminals = ("a", "b")
    fidelity = "typical"
    assumptions = ("A GL5528-like LDR: R = 10 kilohms x (lux / 10)^-0.7, between 100 ohms and 1 megohm. It answers "
                   "light at once (a real one takes tens of milliseconds) and does not warm up.")
    rating: Rating = field(default_factory=lambda: Rating(max_power=0.1, source="GL5528 datasheet (100 mW)",
                                                         label="datasheet"))
    units = {"lux": ("lux", "light on it"), "ohms_at_10_lux": ("Ω", "resistance at 10 lux"),
             "gamma": ("", "gamma, how fast resistance falls with light"), "dark_ohms": ("Ω", "resistance in the dark")}
    sources = {"lux": ("typical", "funground's default: a desk"),
               "ohms_at_10_lux": ("datasheet", "GL5528 datasheet: 8 to 20 kΩ at 10 lux"),
               "gamma": ("datasheet", "GL5528 datasheet: about 0.7"),
               "dark_ohms": ("datasheet", "GL5528 datasheet: 1 MΩ in the dark")}
    model_values = (("ohms_at_10_lux", 10, "kΩ", 10000.0), ("reference_lux", 10, "lux", 10.0),
                    ("exponent", -0.7, "", -0.7), ("least_ohms", 100, "Ω", 100.0), ("dark_ohms", 1, "MΩ", 1e6))
    unknowns = ("This cell's own curve is not known: cells of the same type differ.",)

    def params(self):
        return {"lux": self.lux, "ohms_at_10_lux": self.ohms_at_10_lux, "gamma": self.gamma,
                "dark_ohms": self.dark_ohms}

    @property
    def ohms(self):
        if self.lux <= 0:
            return self.dark_ohms
        return min(self.dark_ohms, max(100.0, self.ohms_at_10_lux * (self.lux / 10.0) ** -self.gamma))

    def stamp(self, s, x, t):
        s.conductance(self.nodes[0], self.nodes[1], 1.0 / self.ohms)

    def dc_paths(self):
        return [self.nodes]

    def report(self, sol):
        v = _voltage(sol, *self.nodes)
        i = v / self.ohms
        return {"volts": v, "amps": i, "watts": v * i, "ohms": self.ohms}


@dataclass
class VoltageSource(Part):
    """A battery or a supply: holds ``volts`` between ``plus`` and ``minus``, behind ``ohms`` of its own."""
    volts: float = 5.0
    ohms: float = 0.0                                  # 0: ideal; a short across it is then reported, not solved
    kind = "battery"
    terminals = ("plus", "minus")
    branches = 1
    units = {"volts": ("V", "voltage"), "ohms": ("Ω", "internal resistance")}
    sources = {"ohms": ("ideal", "funground's default: none, an ideal source")}
    unknowns = ("How much charge it holds is not known, so it never runs down.",)

    def params(self):
        return {"volts": self.volts, "ohms": self.ohms}

    def stamp(self, s, x, t):
        p, n = self.nodes
        k = s.branch(self)
        s.source_branch(p, n, k, self.volts * s.source_scale, self.ohms)

    def dc_paths(self):
        return [self.nodes]

    def report(self, sol):
        i = -sol.branch_current(self)                  # the current that leaves the plus end into the circuit
        return {"volts": _voltage(sol, *self.nodes), "amps": i, "watts": _voltage(sol, *self.nodes) * i}


@dataclass
class Diode(Part):
    """A diode: Shockley's law I = Is (e^(V / n Vt) - 1), with a tiny leak. ``anode`` to ``cathode`` conducts."""
    saturation: float = 2.52e-9                        # Is, amps (1N4148-like)
    emission: float = 1.752                            # n
    kind = "diode"
    terminals = ("anode", "cathode")
    fidelity = "simplified"
    assumptions = ("Shockley's law, as Repath solves it, behind a few hundredths of an ohm (n x 26 mV per amp); no "
                   "breakdown, no heating and no capacitance. (The spike's native solver makes it straight beyond 1 A "
                   "instead.)")
    nonlinear = True
    rating: Rating = field(default_factory=lambda: Rating(max_current=0.2, absolute_current=0.3,
                                                         source="1N4148-like small-signal diode"))
    units = {"saturation": ("A", "saturation current Is"), "emission": ("", "emission coefficient n")}
    sources = {"saturation": ("typical", "a 1N4148-like diode"), "emission": ("typical", "a 1N4148-like diode")}
    model_values = (("thermal_volts", 26, "mV", THERMAL_VOLTAGE), ("native_knee_amps", 1, "A", 1.0))
    unknowns = ("The voltage at which it breaks down backwards is not known: nothing here warns about it.",)

    def params(self):
        return {"saturation": self.saturation, "emission": self.emission}

    @property
    def _nvt(self):
        return self.emission * THERMAL_VOLTAGE

    @property
    def _knee(self):
        """Above the voltage where the curve reaches 1 A, it carries on as a straight line (a real diode's own
        resistance would flatten it there), so a diode straight across a battery gives a large, finite answer."""
        return self._nvt * math.log(1.0 / self.saturation + 1.0)

    def current(self, v):
        nvt, v0 = self._nvt, self._knee
        if v > v0:
            return self.saturation * (math.exp(v0 / nvt) - 1) + self.saturation / nvt * math.exp(v0 / nvt) * (v - v0)
        return self.saturation * (math.exp(v / nvt) - 1)

    def slope(self, v):
        nvt = self._nvt
        return self.saturation / nvt * math.exp(min(v, self._knee) / nvt)

    def stamp(self, s, x, t):
        a, c = self.nodes
        v = s.limited_junction(self, x)
        g = self.slope(v) + GMIN
        i = self.current(v) + GMIN * v
        s.conductance(a, c, g)
        s.current(a, c, i - g * v)

    def critical_voltage(self):
        nvt = self._nvt
        return nvt * math.log(nvt / (math.sqrt(2) * self.saturation))

    def dc_paths(self):
        return [self.nodes]

    def report(self, sol):
        v = _voltage(sol, *self.nodes)
        i = sol.part_amps(self.name)
        if i is None:
            i = self.current(v) + GMIN * v
        return {"volts": v, "amps": i, "watts": v * i}


@dataclass
class LED(Diode):
    """A light-emitting diode. Its curve is fitted to the colour's forward voltage at 10 mA (``LED_FORWARD_VOLTS``)."""
    color: str = "red"
    forward_volts: float | None = None
    kind = "led"
    assumptions = ("Shockley's law with n = 2, fitted so the LED drops its colour's typical forward voltage at "
                   "10 mA. A few hundredths of an ohm in series, no reverse breakdown, no heating. Brightness is taken as "
                   "proportional to current.")
    rating: Rating = field(default_factory=lambda: Rating(max_current=0.020, absolute_current=0.030,
                                                         source="a typical 5 mm LED"))
    units = {"color": ("", "colour"), "forward_volts": ("V", "forward voltage at 10 mA")}
    sources = {"color": ("typical", "funground's default"),
               "forward_volts": ("typical", "a typical 5 mm LED of its colour")}
    model_values = (("emission", 2, "", 2.0), ("fit_amps", 10, "mA", 0.010))
    unknowns = ("How bright it is in light units is not known: only its share of the rated current.",
                "This LED's own forward voltage is not known: LEDs of one colour differ.")

    def __post_init__(self):
        self.forward_volts = self.forward_volts or LED_FORWARD_VOLTS.get(self.color, 2.0)
        self._fit()

    def _fit(self):
        """Fit Is so that the LED drops ``forward_volts`` at 10 mA (again whenever forward_volts is changed)."""
        self._fitted = self.forward_volts
        self.emission = 2.0
        self.saturation = 0.010 / math.exp(self.forward_volts / (self.emission * THERMAL_VOLTAGE))

    def stamp(self, s, x, t):
        if self.forward_volts != self._fitted:
            self._fit()
        super().stamp(s, x, t)

    def params(self):
        return {"color": self.color, "forward_volts": self.forward_volts}

    def brightness(self, sol):
        """0 for dark, 1 at the rated current; more than 1 means it is driven past its rating."""
        return max(0.0, report(self, sol)["amps"]) / self.rating.max_current


@dataclass
class Capacitor(Part):
    """A capacitor. For a steady state it is an open gap; over time it charges (trapezoidal steps, see Time_Steps.md)."""
    farads: float = 1e-6
    start_volts: float = 0.0
    kind = "capacitor"
    terminals = ("a", "b")
    fidelity = "ideal"
    units = {"farads": ("F", "capacitance"), "start_volts": ("V", "voltage at the start")}
    sources = {"start_volts": ("ideal", "funground's default: empty")}
    model_values = (("step_error", 0.1, "%", 0.001),)
    unknowns = ("Its tolerance and its leak are not known: the model takes it as exact and leak-free.",)
    assumptions = ("An ideal capacitor with no leak and no series resistance; Repath sizes the time steps so the "
                   "error in each stays under about 0.1 % (SPICE's usual tolerance). PWM into a capacitor: Repath's "
                   "steps do not stop at the pin's edges, so a small average current can be a few % off.")

    def __post_init__(self):
        self.volts = self.start_volts                  # the voltage at the end of the last accepted time step
        self.amps = 0.0                                # and the current into it (a to b) then

    def params(self):
        return {"farads": self.farads, "start_volts": self.start_volts}

    def stamp(self, s, x, t):
        a, b = self.nodes
        if s.step is None:                             # steady state: an open gap, with a leak
            s.conductance(a, b, GMIN)
            return
        g, held = self.companion(s.step, s.method, self.volts, self.amps)
        s.conductance(a, b, g)
        s.current(a, b, -held)

    def companion(self, step, method, volts, amps):
        """The step as a conductance g and a held current: the current into the capacitor is g·v − held.

        Backward Euler: i = C (v − v0) / h. Trapezoidal: i = 2C (v − v0) / h − i0 (the average of the old and new
        currents carries the charge), which is second-order accurate.
        """
        if method == "trap":
            g = 2.0 * self.farads / step
            return g, g * volts + amps
        g = self.farads / step
        return g, g * volts

    def accept(self, sol):
        v = _voltage(sol, *self.nodes)
        g, held = self.companion(sol.step, sol.method, self.volts, self.amps)
        self.volts, self.amps = v, g * v - held

    def report(self, sol):
        v = _voltage(sol, *self.nodes)
        measured = sol.part_amps(self.name)
        if measured is not None:
            return {"volts": v, "amps": measured, "watts": v * measured}
        if not sol.step:
            return {"volts": v, "amps": 0.0, "watts": 0.0}
        v0, i0 = sol.before.get(self.name, (v, 0.0))
        g, held = self.companion(sol.step, sol.method, v0, i0)
        i = g * v - held
        return {"volts": v, "amps": i, "watts": v * i}


HC595 = {"output_ohms": 30.0, "min_volts": 2.0, "high_share": 0.7, "low_share": 0.3}   # FC-S-047, at 5 V
HC595_INPUTS = ("ser", "srclk", "rclk", "oe", "srclr")


@dataclass
class ShiftRegister(Part):
    """A 74HC595 shift register: eight outputs, Q0 to Q7, from three of the board's pins. FC-S-047 (CIR-5).

    Each time SRCLK (its shift clock, pin 11) goes from LOW to HIGH, every bit moves one place along, from Q0 towards
    Q7, and Q0's place takes what SER (its data in, pin 14) is. Nothing shows yet: the eight bits wait in its shift
    register. When RCLK (its latch clock, pin 12) goes from LOW to HIGH, they are copied to its storage register, and
    Q0 to Q7 show them, together. OE (pin 13) LOW lets the outputs drive; HIGH lets them go (nothing drives them).
    SRCLR (pin 10) LOW empties the shift register. Q7S (pin 9) is the shift register's last bit, for a second chip's
    SER. Each output drives HIGH (to its VCC) or LOW (to its GND) behind ``output_ohms``."""
    output_ohms: float = HC595["output_ohms"]
    kind = "74hc595"
    outputs_may_be_unused = ("q0", "q1", "q2", "q3", "q4", "q5", "q6", "q7", "q7s")   # an output left unwired is fine
    terminals = ("vcc", "gnd", "ser", "srclk", "rclk", "oe", "srclr",
                 "q0", "q1", "q2", "q3", "q4", "q5", "q6", "q7", "q7s")
    fidelity = "simplified"
    assumptions = ("Simplified: its logic, at each solve. A clock's rise is seen when a solve finds it HIGH after one "
                   "that found it LOW, as when a program writes a pin: so nothing about timing is modelled. An input "
                   "is HIGH above 0.7 of its VCC and LOW below 0.3 of it, and between the two keeps what it was. Its "
                   "registers at power-up are a fixed pattern from its name, as a real one's are anything. Each "
                   "output is a switch to VCC or to GND behind 30 ohms. It does nothing below 2 V. Its "
                   "inputs draw nothing.")
    rating: Rating = field(default_factory=lambda: Rating(
        absolute_current=0.070, source="74HC595 datasheet: 70 mA through its VCC or its GND, absolute maximum",
        label="datasheet"))
    units = {"output_ohms": ("Ω", "each output's resistance, HIGH or LOW")}
    sources = {"output_ohms": ("typical", "its datasheet's typical output at 6 mA, about 30 Ω (rounded)")}
    model_values = (("high_share", 0.7, "", 0.7), ("low_share", 0.3, "", 0.3), ("output_ohms", 30, "Ω", 30.0),
                    ("min_volts", 2, "V", 2.0))
    unknowns = ("Its timing is not modelled: how fast it can be clocked, and how long an output takes to change.",
                "The limit of a single output is not checked, only all of them together through its VCC or GND.")

    def __post_init__(self):
        noise = random.Random(self.name)               # anything at power-up, but the same each run
        self.shift, self.storage = noise.getrandbits(8), noise.getrandbits(8)
        self._levels = None                            # its inputs at the last solve, HIGH or LOW
        self._next = None

    def params(self):
        return {"output_ohms": self.output_ohms}

    # --- what it is on the circuit ---------------------------------------------------------------------------------
    def drives(self):
        """(net, high) for every output driving now: Q0 to Q7 while OE lets them, and Q7S always."""
        if self._levels is not None and not self._levels["powered"]:
            return []
        out = [] if self._levels is not None and self._levels["oe"] else \
            [(self.nodes[7 + k], bool(self.storage >> k & 1)) for k in range(8)]
        return out + [(self.nodes[15], bool(self.shift >> 7 & 1))]

    def resistors(self):
        """Its parts on the circuit, as (suffix, a, b, ohms): a switch from each output to VCC or GND, and a tiny leak
        from each input."""
        vcc, gnd = self.nodes[:2]
        out = []
        driving = dict(self.drives())
        for k, what in enumerate(("q0", "q1", "q2", "q3", "q4", "q5", "q6", "q7", "q7s")):
            q = self.nodes[7 + k]
            high = driving.get(q)
            out.append((what + "h", q, vcc, self.output_ohms if high is True else 1.0 / GMIN))
            out.append((what + "l", q, gnd, self.output_ohms if high is False else 1.0 / GMIN))
        for k, what in enumerate(HC595_INPUTS):
            out.append((what, self.nodes[2 + k], gnd, 1.0 / GMIN))
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, ohms in self.resistors() if ohms < 1.0 / GMIN]

    def report(self, sol):
        """``volts``: VCC to GND; ``amps``: the larger of what flows in at VCC and out at GND, which its rating is
        for; ``source_amps`` and ``sink_amps``: each."""
        vcc, gnd = self.nodes[:2]
        source = sink = 0.0
        for net, high in self.drives():
            if high:
                source += _voltage(sol, vcc, net) / self.output_ohms
            else:
                sink += _voltage(sol, net, gnd) / self.output_ohms
        v = _voltage(sol, vcc, gnd)
        amps = max(source, sink)
        return {"volts": v, "amps": amps, "watts": v * amps, "source_amps": source, "sink_amps": sink}

    # --- its logic -------------------------------------------------------------------------------------------------
    def sense(self, sol):
        """Read its inputs from ``sol`` and work out what it does next (``commit`` does it), so that two chips clocked
        together both use what the other held before. True if its outputs will change."""
        vcc, gnd = self.nodes[:2]
        supply = _voltage(sol, vcc, gnd)
        last = self._levels or {}
        levels = {"powered": supply >= HC595["min_volts"]}
        for k, what in enumerate(HC595_INPUTS):
            v = _voltage(sol, self.nodes[2 + k], gnd)
            levels[what] = (True if v >= HC595["high_share"] * supply else
                            False if v <= HC595["low_share"] * supply else last.get(what, False))
        shift, storage = self.shift, self.storage
        if levels["powered"] and self._levels is not None:
            if levels["srclk"] and not last["srclk"] and levels["srclr"]:
                shift = (shift << 1 | levels["ser"]) & 0xFF
            if levels["rclk"] and not last["rclk"]:
                storage = shift if not (levels["srclk"] and not last["srclk"]) else self.shift
        if not levels["srclr"]:
            shift = 0
        self._next = (levels, shift, storage)
        return ((shift >> 7, storage, levels["oe"], levels["powered"]) !=
                (self.shift >> 7, self.storage, last.get("oe"), last.get("powered")))

    def commit(self):
        self._levels, self.shift, self.storage = self._next

    @property
    def outputs(self):
        """Q7 to Q0 as eight characters, 1 for HIGH, 0 for LOW, or "-" for each while OE lets them go."""
        if self._levels is not None and (self._levels["oe"] or not self._levels["powered"]):
            return "-" * 8
        return format(self.storage, "08b")


ULN2003 = {"input_ohms": 3.85 / 0.93e-3, "on_ohms": 0.9 / 0.1, "high_above": 2.4, "low_below": 1.0}   # FC-S-049


@dataclass
class DarlingtonArray(Part):
    """A ULN2003: seven switches to GND, each turned on by an input. FC-S-049 (CIR-5).

    An input HIGH (from a board pin) turns its output on: the output joins GND, so whatever hangs from a supply to it,
    a relay, a lamp or a stepper's coil, gets current. LOW turns it off: the output lets go. It takes the current to
    GND, never gives any. COM is where its clamp diodes join, to the load's supply."""
    input_ohms: float = ULN2003["input_ohms"]
    on_ohms: float = ULN2003["on_ohms"]
    kind = "uln2003"
    terminals = ("gnd", "com") + tuple("in%d" % k for k in range(1, 8)) + tuple("out%d" % k for k in range(1, 8))
    outputs_may_be_unused = tuple("out%d" % k for k in range(1, 8)) + ("com",)
    fidelity = "simplified"
    assumptions = ("Simplified: seven switches, each at each solve. An input is on above 2.4 V and off below 1 V, and "
                   "between the two keeps what it was. An input is a resistance to GND that draws its datasheet's "
                   "0.93 mA at 3.85 V. An output that is on is a resistance to GND that drops 0.9 V at 0.1 A, its "
                   "datasheet's typical; one that is off lets go. Its clamp diodes, to COM, are not modelled.")
    rating: Rating = field(default_factory=lambda: Rating(
        max_current=0.5, source="ULN2003 datasheet: 500 mA from each output", label="datasheet"))
    units = {"input_ohms": ("Ω", "each input's resistance to GND"),
             "on_ohms": ("Ω", "an output's resistance to GND when on")}
    sources = {"input_ohms": ("typical", "its datasheet: 0.93 mA at 3.85 V, typical"),
               "on_ohms": ("typical", "its datasheet: 0.9 V at 0.1 A, typical")}
    model_values = (("high_above", 2.4, "V", 2.4), ("low_below", 1, "V", 1.0), ("input_amps", 0.93, "mA", 0.93e-3),
                    ("input_volts", 3.85, "V", 3.85), ("drop", 0.9, "V", 0.9), ("at_amps", 0.1, "A", 0.1))
    unknowns = ("Its clamp diodes, which take a coil's kick when it is switched off, are not modelled.",
                "How its drop changes with current and temperature is not modelled.")

    def __post_init__(self):
        self._levels = None
        self._next = None

    def params(self):
        return {"input_ohms": self.input_ohms, "on_ohms": self.on_ohms}

    def on(self):
        """Which outputs are on now, OUT1 first."""
        return [bool(self._levels and self._levels[k]) for k in range(7)]

    def resistors(self):
        gnd = self.nodes[0]
        out = [("in%d" % (k + 1), self.nodes[2 + k], gnd, self.input_ohms) for k in range(7)]
        out += [("out%d" % (k + 1), self.nodes[9 + k], gnd, self.on_ohms if on else 1.0 / GMIN)
                for k, on in enumerate(self.on())]
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        """Its inputs to GND, and every output to GND whether on or not: an output let go is the chip's choice."""
        gnd = self.nodes[0]
        return [(n, gnd) for n in self.nodes[2:16]]

    def report(self, sol):
        """``amps``: the most any one output takes, which its rating is for; ``out1_amps`` ... each one's."""
        gnd = self.nodes[0]
        each = [_voltage(sol, self.nodes[9 + k], gnd) / self.on_ohms if on else 0.0 for k, on in enumerate(self.on())]
        out = {"volts": max(_voltage(sol, n, gnd) for n in self.nodes[9:16]), "amps": max(each),
               "watts": sum(_voltage(sol, self.nodes[9 + k], gnd) * a for k, a in enumerate(each))}
        out.update({"out%d_amps" % (k + 1): a for k, a in enumerate(each)})
        return out

    def sense(self, sol):
        gnd = self.nodes[0]
        last = self._levels or [False] * 7
        levels = []
        for k in range(7):
            v = _voltage(sol, self.nodes[2 + k], gnd)
            levels.append(True if v >= ULN2003["high_above"] else False if v <= ULN2003["low_below"] else last[k])
        self._next = levels
        return levels != last or self._levels is None

    def commit(self):
        self._levels = self._next


STEPPER = {"coil_ohms": 50.0, "half_steps_per_turn": 64 * 64, "min_step_seconds": 0.002, "held_amps": 0.02}


@dataclass
class Stepper(Part):
    """A 28BYJ-48 stepper motor: four coils from one common wire (red, to 5 V), and a gearbox. FC-S-049 (CIR-5).

    Its rotor turns to face whichever coils have current, A, B, C and D in turn round the circle: A alone, then A and B
    together, then B, ..., then D and A, each a half step. 4096 half steps (64 inside, geared down 64 times) turn its
    shaft once. It follows only a change of at most two half steps, and only if 2 ms have passed since its last step:
    faster, and it misses the step (``missed`` counts them). With no coil on, it holds nothing."""
    coil_ohms: float = STEPPER["coil_ohms"]
    kind = "28byj48"
    terminals = ("common", "a", "b", "c", "d")
    fidelity = "simplified"
    assumptions = ("Simplified: each coil a resistance (50 ohms); a coil with more than 20 mA is on. Its rotor turns "
                   "to the half step that the coils that are on point to, if that is at most two half steps away "
                   "and 2 ms of circuit time have passed since it last moved; otherwise it misses. 4096 half steps "
                   "a turn of its shaft (64 inside, geared down 64 times). Its coils' inductance, its torque and a load on "
                   "its shaft are not modelled.")
    units = {"coil_ohms": ("Ω", "each coil's resistance")}
    sources = {"coil_ohms": ("datasheet", "28BYJ-48 datasheet: 50 Ω a phase")}
    model_values = (("on_amps", 20, "mA", 0.02), ("reach", 2, "", 2.0), ("min_step", 2, "ms", 0.002),
                    ("half_steps", 4096, "", 4096.0), ("inside", 64, "", 64.0), ("gears", 64, "", 64.0),
                    ("coil_ohms", 50, "Ω", 50.0))
    unknowns = ("Its true gears are a little less than the datasheet's ratio, so a real turn takes a few half steps "
                "fewer than modelled.",
                "How fast it can really step depends on its load and supply; the time between steps here is a common "
                "safe figure, not this motor's.")

    def __post_init__(self):
        self.position = 0                              # half steps from where it started, + one way
        self.missed = 0
        self._moved_at = None
        self._target = None                            # the half step its coils last pointed to
        self._next = None

    def params(self):
        return {"coil_ohms": self.coil_ohms}

    @property
    def degrees(self):
        """Its shaft's angle from where it started."""
        return self.position * 360.0 / STEPPER["half_steps_per_turn"]

    def coils(self, sol):
        """Which coils, A to D, have current in ``sol``."""
        common = self.nodes[0]
        return [_voltage(sol, common, n) / self.coil_ohms > STEPPER["held_amps"] for n in self.nodes[1:]]

    def stamp(self, s, x, t):
        for n in self.nodes[1:]:
            s.conductance(self.nodes[0], n, 1.0 / self.coil_ohms)

    def dc_paths(self):
        return [(self.nodes[0], n) for n in self.nodes[1:]]

    def resistors(self):
        return [(what, self.nodes[0], n, self.coil_ohms) for what, n in zip("abcd", self.nodes[1:])]

    def report(self, sol):
        common = self.nodes[0]
        each = [_voltage(sol, common, n) / self.coil_ohms for n in self.nodes[1:]]
        v = max(_voltage(sol, common, n) for n in self.nodes[1:])
        return {"volts": v, "amps": sum(each), "watts": sum(_voltage(sol, common, n) * i
                                                             for n, i in zip(self.nodes[1:], each))}

    def sense(self, sol):
        """Turn to where its coils point, if it can (its moving changes nothing on the circuit: False)."""
        on = self.coils(sol)
        x = sum(math.cos(math.pi / 2 * k) for k in range(4) if on[k])
        y = sum(math.sin(math.pi / 2 * k) for k in range(4) if on[k])
        position, missed, moved, target = self.position, self.missed, self._moved_at, None
        if abs(x) > 1e-9 or abs(y) > 1e-9:
            target = round(math.atan2(y, x) / (math.pi / 4)) % 8
            delta = (target - position) % 8
            delta = delta - 8 if delta > 4 else delta
            now = getattr(sol, "time", 0.0)
            soon = moved is not None and now - moved < STEPPER["min_step_seconds"] - 1e-12
            if abs(delta) > 2:                         # too far ahead (or straight across): it cannot follow
                missed += target != self._target
            elif delta and not soon:                   # within reach: it turns, now or once 2 ms have passed
                position, moved = position + delta, now
        self._next = (position, missed, moved, target)
        return False

    def commit(self):
        self.position, self.missed, self._moved_at, self._target = self._next


KINDS = {cls.kind: cls for cls in (Resistor, Switch, Potentiometer, LightSensor, VoltageSource, Diode, LED,
                                   Capacitor, ShiftRegister, DarlingtonArray, Stepper)}
