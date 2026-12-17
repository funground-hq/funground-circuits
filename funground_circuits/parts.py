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


DS3231 = {"pullup_ohms": 4700.0, "supply_ohms": 45000.0, "celsius": 25.0}  # FC-S-043: a ZS-042 module, at 5 V


def _bcd(n):
    return ((n // 10) << 4) | (n % 10)


def _from_bcd(b):
    return (b >> 4) * 10 + (b & 0x0F)


@dataclass
class RealTimeClock(Part):
    """A DS3231 real-time clock module (the ZS-042 kind, with a coin cell): a chip that keeps the date and time and
    gives them over I2C at address 0x68, as numbers in its registers. Wire VCC, GND, SDA to A4 and SCL to A5. The
    module carries its own 4.7 kilohm pull-ups on SDA and SCL. FC-S-043 (CIR-5).

    Its registers, as its datasheet numbers them: 0 seconds, 1 minutes, 2 hours, 3 day of the week (1 to 7), 4 date,
    5 month, 6 year (00 to 99), each in BCD (binary-coded decimal: each decimal digit in four bits, so 59 is 0x59);
    7 to 13 its two alarms; 14 control; 15 status; 16 aging; 17 and 18 its temperature (whole degrees, then quarters)."""
    time: str = "2026-01-01 00:00:00"                  # the date and time it holds at the circuit's time ``set_at``
    weekday: int = 1                                   # its register 3 at that moment: 1 to 7, whatever the program says
    set_at: float = 0.0
    celsius: float = DS3231["celsius"]
    pullup_ohms: float = DS3231["pullup_ohms"]
    supply_ohms: float = DS3231["supply_ohms"]
    address = 0x68
    min_volts = 2.3                                    # its datasheet's lowest VCC
    kind = "ds3231"
    model_name = "DS3231"
    terminals = ("vcc", "gnd", "sda", "scl")
    fidelity = "simplified"
    assumptions = ("Simplified: a register-level I2C device, at address 0x68. Its time is the circuit's own clock "
                   "counted on from the moment it was set, exactly: a real DS3231 drifts by up to 2 ppm (about a "
                   "minute a year). Its temperature is whatever ``celsius`` says, in quarters of a degree; a real one "
                   "measures itself to within 3 degrees. Its alarms' registers keep what is written, but no alarm ever "
                   "goes off. The bus is register by register, not bit by bit: no timing, no clock stretching. The "
                   "module's 4.7 kilohm pull-ups and its draw (45 kilohms, about 110 microamps at 5 V) are on the "
                   "circuit.")
    units = {"time": ("", "date and time held"), "weekday": ("", "day of the week (its register 3)"),
             "set_at": ("s", "circuit time it held that"), "celsius": ("°C", "temperature it reports"),
             "pullup_ohms": ("Ω", "pull-ups on SDA and SCL"), "supply_ohms": ("Ω", "its own draw, as a resistance")}
    sources = {"time": ("ideal", "funground's default: a new year"),
               "weekday": ("ideal", "funground's default"),
               "set_at": ("ideal", "funground's default: the start"),
               "celsius": ("typical", "funground's default: a room"),
               "pullup_ohms": ("typical", "a ZS-042 module's pull-ups (assumed)"),
               "supply_ohms": ("datasheet", "DS3231 datasheet: 110 µA standby at 5 V, typical")}
    model_values = (("address", 0x68, "", 0x68), ("min_volts", 2.3, "V", 2.3), ("drift", 2, "ppm", 2e-6), ("drift_a_year", 1, "minute", 60.0),
                    ("temperature_accuracy", 3, "°C", 3.0), ("pullup_ohms", 4.7, "kΩ", DS3231["pullup_ohms"]),
                    ("supply_ohms", 45, "kΩ", DS3231["supply_ohms"]), ("standby", 110, "µA", 110e-6),
                    ("supply", 5, "V", 5.0), ("default_year", 2026, "", 2026.0), ("midnight", 0, "", 0.0),
                    ("register", 3, "", 3.0))
    unknowns = ("Its drift is not modelled: it keeps the circuit's time exactly.",
                "The memory chip on the same module is not modelled, so nothing answers at its address.")

    def __post_init__(self):
        self.pointer = 0                               # the register the next read or write starts at
        self.registers = [0] * 19
        self.registers[14] = 0x1C                      # control at power-up (datasheet): INTCN and RS2, RS1 set
        self.registers[15] = 0x88                      # status at power-up: OSF (it has stopped) and EN32kHz
        self.hour_mode = 0                             # register 2's bit 6 as last written: 0 is 24-hour

    def params(self):
        return {"time": self.time, "weekday": self.weekday, "set_at": self.set_at, "celsius": self.celsius}

    def stamp(self, s, x, t):
        vcc, gnd, sda, scl = self.nodes
        s.conductance(vcc, gnd, 1.0 / self.supply_ohms)
        s.conductance(vcc, sda, 1.0 / self.pullup_ohms)
        s.conductance(vcc, scl, 1.0 / self.pullup_ohms)

    def dc_paths(self):
        vcc, gnd, sda, scl = self.nodes
        return [(vcc, gnd), (vcc, sda), (vcc, scl)]

    def report(self, sol):
        """``volts``: VCC to GND; ``amps``: what it draws, and its pull-ups give, from VCC."""
        vcc, gnd, sda, scl = self.nodes
        v = _voltage(sol, vcc, gnd)
        i = v / self.supply_ohms + (_voltage(sol, vcc, sda) + _voltage(sol, vcc, scl)) / self.pullup_ohms
        return {"volts": v, "amps": i, "watts": v * i}

    # --- the chip, register by register --------------------------------------------------------------------------
    def now(self, circuit_time):
        """The date and time it holds at ``circuit_time``: a ``datetime``, and its day-of-week register."""
        import datetime
        start = datetime.datetime.fromisoformat(self.time)
        elapsed = datetime.timedelta(seconds=int(circuit_time - self.set_at + 1e-9))
        moment = start + elapsed
        days = (moment.date() - start.date()).days
        return moment, (self.weekday - 1 + days) % 7 + 1

    def _set(self, moment, weekday, circuit_time):
        self.time, self.weekday, self.set_at = moment.isoformat(sep=" "), weekday, circuit_time

    def read_register(self, register, circuit_time):
        moment, weekday = self.now(circuit_time)
        if register == 0:
            return _bcd(moment.second)
        if register == 1:
            return _bcd(moment.minute)
        if register == 2:
            if not self.hour_mode:
                return _bcd(moment.hour)
            twelve = moment.hour % 12 or 12
            return 0x40 | (0x20 if moment.hour >= 12 else 0) | _bcd(twelve)
        if register == 3:
            return weekday
        if register == 4:
            return _bcd(moment.day)
        if register == 5:
            return _bcd(moment.month)
        if register == 6:
            return _bcd(moment.year % 100)
        if register == 17:
            return int(math.floor(self.celsius)) & 0xFF
        if register == 18:
            return (int(round((self.celsius - math.floor(self.celsius)) * 4)) & 3) << 6
        return self.registers[register]

    def write_register(self, register, byte, circuit_time):
        moment, weekday = self.now(circuit_time)
        try:
            if register == 0:
                moment = moment.replace(second=_from_bcd(byte & 0x7F))
            elif register == 1:
                moment = moment.replace(minute=_from_bcd(byte & 0x7F))
            elif register == 2:
                self.hour_mode = (byte >> 6) & 1
                if self.hour_mode:
                    hour = _from_bcd(byte & 0x1F) % 12 + (12 if byte & 0x20 else 0)
                else:
                    hour = _from_bcd(byte & 0x3F)
                moment = moment.replace(hour=hour)
            elif register == 3:
                weekday = (byte & 0x07) or 1
            elif register == 4:
                moment = moment.replace(day=_from_bcd(byte & 0x3F))
            elif register == 5:
                moment = moment.replace(month=_from_bcd(byte & 0x1F))
            elif register == 6:
                moment = moment.replace(year=2000 + _from_bcd(byte))
            elif register == 15:                       # OSF can only be cleared; the flags are the chip's own
                self.registers[15] = (self.registers[15] & byte & 0x80) | (byte & 0x7B) | (self.registers[15] & 0x04)
                return
            elif register in (17, 18):
                return                                 # its temperature is read-only
            else:
                self.registers[register] = byte
                return
        except ValueError:                             # a date that does not exist (31 in a short month): kept as was
            return
        self._set(moment, weekday, circuit_time)

    def i2c_write(self, data, circuit_time):
        """A write transfer after its address: the first byte sets the register pointer, the rest are written from
        there, the pointer moving on (and wrapping after the last). Always acknowledged."""
        if not data:
            return
        self.pointer = data[0] % len(self.registers)
        for byte in data[1:]:
            self.write_register(self.pointer, byte & 0xFF, circuit_time)
            self.pointer = (self.pointer + 1) % len(self.registers)

    def i2c_read(self, count, circuit_time):
        out = []
        for _ in range(count):
            out.append(self.read_register(self.pointer, circuit_time))
            self.pointer = (self.pointer + 1) % len(self.registers)
        return out


BACKPACK = {"pullup_ohms": 4700.0, "logic_ohms": 3300.0, "backlight_ohms": 250.0, "byte_seconds": 9 / 100e3,
            "min_volts": 2.7, "contrast": 0.85, "faint_drive": 3.5, "clear_drive": 4.0}   # FC-S-053, at 5 V


@dataclass
class LcdBackpack(Part):
    """A 16x2 LCD with an I2C backpack: a PCF8574 port expander soldered to its back, so two wires (SDA, SCL) drive it
    instead of six. FC-S-053 (CIR-5).

    Each byte written to the PCF8574 at ``address`` (0x27; 0x3F for the PCF8574A kind) sets its eight pins, wired as
    on nearly every backpack: P0 RS, P1 R/W, P2 E, P3 the backlight, P4 to P7 the LCD's D4 to D7. The LCD's controller
    is ``hd44780.Hd44780`` (ported from Repath), which takes a half byte each time E falls. Each byte takes 90 us on a
    100 kHz bus (nine clocks), counted from the start of its transfer. ``contrast`` is the backpack's trimmer: the
    share of VCC the glass is driven with."""
    address: int = 0x27
    contrast: float = BACKPACK["contrast"]
    pullup_ohms: float = BACKPACK["pullup_ohms"]
    min_volts = BACKPACK["min_volts"]
    kind = "lcd_i2c"
    terminals = ("vcc", "gnd", "sda", "scl")
    fidelity = "simplified"
    assumptions = ("Simplified: a register-level I2C device: each byte written sets the PCF8574's pins at once, 90 "
                   "microseconds apart, as at 100 kHz, and the LCD's controller (Repath's HD44780 model) sees them. "
                   "Its pins wake HIGH, as a PCF8574's do, so the backlight is on. A read gives its pins, with D4 to "
                   "D7 from the controller while it drives them. The glass shows its dots when the trimmer gives 4 V "
                   "or more, faintly from 3.5 V. The module's 4.7 kilohm pull-ups are on the circuit; its draw is 3.3 "
                   "kilohms (1.5 mA at 5 V), and 250 ohms more while the backlight is on (20 mA at 5 V). It does "
                   "nothing below 2.7 V, and its controller is not reset when power comes back.")
    units = {"address": ("", "its I2C address"), "contrast": ("", "its trimmer: the share of VCC on the glass"),
             "pullup_ohms": ("Ω", "pull-ups on SDA and SCL")}
    sources = {"address": ("typical", "a PCF8574T backpack's address with A0 to A2 open"),
               "contrast": ("typical", "the trimmer set where text reads (assumed)"),
               "pullup_ohms": ("typical", "a backpack's pull-ups (assumed)")}
    model_values = (("address", 0x27, "", 0x27), ("other_address", 0x3F, "", 0x3F), ("byte_time", 90, "µs", 90e-6),
                    ("bus", 100, "kHz", 100e3), ("clocks", 9, "", 9.0), ("pullup_ohms", 4.7, "kΩ", 4700.0),
                    ("logic_ohms", 3.3, "kΩ", 3300.0), ("draw", 1.5, "mA", 0.0015), ("backlight_ohms", 250, "Ω", 250.0),
                    ("backlight", 20, "mA", 0.02), ("supply", 5, "V", 5.0), ("min_volts", 2.7, "V", 2.7),
                    ("clear_drive", 4, "V", 4.0), ("faint_drive", 3.5, "V", 3.5), ("bit", 7, "", 7.0),
                    ("bit_zero", 0, "", 0.0))
    unknowns = ("How dark its dots are for a turn of its trimmer differs between modules: set it on the real one.",
                "Some backpacks wire the PCF8574's pins to the LCD in another order; this is the common one.")

    def __post_init__(self):
        from .hd44780 import Hd44780
        self.port = 0xFF                               # a PCF8574's pins wake HIGH
        self.controller = Hd44780()

    def params(self):
        return {"address": self.address, "contrast": self.contrast}

    @property
    def backlight(self):
        return bool(self.port & 0x08)

    # --- what it is on the circuit ---------------------------------------------------------------------------------
    def resistors(self):
        vcc, gnd, sda, scl = self.nodes
        out = [("logic", vcc, gnd, BACKPACK["logic_ohms"]), ("sda", vcc, sda, self.pullup_ohms),
               ("scl", vcc, scl, self.pullup_ohms)]
        if self.backlight:
            out.append(("backlight", vcc, gnd, BACKPACK["backlight_ohms"]))
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        vcc = self.nodes[0]
        v = _voltage(sol, vcc, self.nodes[1])
        i = sum(_voltage(sol, a, b) / ohms for _, a, b, ohms in self.resistors() if a == vcc)
        return {"volts": v, "amps": i, "watts": v * i}

    # --- the chip, byte by byte -------------------------------------------------------------------------------------
    def i2c_write(self, data, circuit_time):
        """A write transfer after its address: each byte sets its pins, one after another (90 us each)."""
        for k, byte in enumerate(data):
            self.port = byte & 0xFF
            at = circuit_time + (k + 2) * BACKPACK["byte_seconds"]      # its address byte, then this one
            self.controller.set_pins(bool(byte & 1), bool(byte & 2), bool(byte & 4), byte & 0xF0, at)

    def i2c_read(self, count, circuit_time):
        """Its pins, ``count`` times: D4 to D7 from the LCD while a read holds E HIGH, else what was last written."""
        driving = self.controller.output()
        value = self.port if driving is None else (self.port & 0x0F) | (driving & self.port & 0xF0)
        return [value] * count

    # --- what it shows ---------------------------------------------------------------------------------------------
    def shade(self, supply):
        """How dark its lit dots show, 0 to 1, with ``supply`` volts across VCC and GND."""
        if supply < self.min_volts:
            return 0.0
        lit = (supply * self.contrast - BACKPACK["faint_drive"]) / (BACKPACK["clear_drive"] - BACKPACK["faint_drive"])
        return min(1.0, max(0.0, lit))

    def text(self, supply=5.0):
        """Its two lines as a person could read them, with ``supply`` volts on it: blank while it shows nothing."""
        if self.shade(supply) < 0.5:
            return [" " * 16, " " * 16]
        return self.controller.text()

    def screen(self):
        return self.controller.screen()


KINDS = {cls.kind: cls for cls in (Resistor, Switch, Potentiometer, LightSensor, VoltageSource, Diode, LED,
                                   Capacitor, RealTimeClock, LcdBackpack)}
