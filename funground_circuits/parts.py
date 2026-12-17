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


# A DS18B20 temperature sensor on a 1-Wire bus (FC-S-055, ONEW). Numbers from Maxim's DS18B20 datasheet unless marked.
DS18B20 = {
    "celsius": 22.0,              # funground's default: a room
    "min_celsius": -55.0,         # datasheet: its range
    "max_celsius": 125.0,
    "power_on_celsius": 85.0,     # datasheet: the temperature register at power-up, before a conversion
    "bits": 12,                   # datasheet: the resolution at power-up
    "convert_seconds": {9: 0.09375, 10: 0.1875, 11: 0.375, 12: 0.75},   # datasheet: tCONV, at most
    "error_celsius": 0.5,         # datasheet: ±0.5 °C from -10 to +85 °C
    "min_volts": 3.0,             # datasheet: VDD 3.0 to 5.5 V
    "standby_ohms": 5e6,          # datasheet: standby about 1 µA at 5 V
    "pullup_ohms": 4700.0,        # datasheet's figure: 4.7 kilohms from DQ to VDD
    "family": 0x28,               # datasheet: its family code, the first byte of every address
}
DEVICE_DISCONNECTED_C = -127.0    # what the DallasTemperature library gives for a sensor that does not answer


def _crc8(data):
    """The Dallas/Maxim CRC-8 (x^8 + x^5 + x^4 + 1, bits least first), as an address's last byte."""
    crc = 0
    for byte in data:
        for _ in range(8):
            mix = (crc ^ byte) & 1
            crc >>= 1
            if mix:
                crc ^= 0x8C
            byte >>= 1
    return crc


@dataclass
class TemperatureProbe(Part):
    """A DS18B20 digital temperature sensor (FC-S-055, ONEW): three legs, VDD, DQ and GND, and a 64-bit address of
    its own, so many can share one wire, DQ, with one pull-up (4.7 kilohms to VDD) for them all.

    The board asks every sensor on the wire to convert (``board.ds18b20_request``), waits up to 750 ms at 12 bits, then
    reads each one by its address (``board.ds18b20_read``). ``celsius`` is what it feels; ``converted`` is the last
    temperature it worked out, 85 °C from power-up until its first conversion. ``serial`` makes its address (none:
    from its name). ``module=True``: on a breakout board with its own 4.7 kilohm pull-up."""
    celsius: float = DS18B20["celsius"]
    bits: int = DS18B20["bits"]
    converted: float = DS18B20["power_on_celsius"]
    serial: int | None = None
    module: bool = False
    pullup_ohms: float = DS18B20["pullup_ohms"]
    standby_ohms: float = DS18B20["standby_ohms"]
    min_volts = DS18B20["min_volts"]
    kind = "ds18b20"
    terminals = ("vdd", "dq", "gnd")
    fidelity = "simplified"
    assumptions = ("Simplified: a protocol-level one-wire device, read at the level of whole commands, not bits. A "
                   "conversion takes its datasheet's longest time, 750 ms at 12 bits and half as long for each bit "
                   "less, down to 93.75 ms at 9; it measures what it feels when asked, exactly, with none of its "
                   "error (up to 0.5 °C), rounded to its step (0.0625 °C at 12 bits, 0.5 °C at 9) and kept in its "
                   "range (-55 to 125 °C). Until its first conversion it reads 85 °C. A read by address takes the "
                   "board 12 ms of circuit time (a reset, the address, nine bytes back, about 70 µs a bit). On the "
                   "circuit: its standby draw (5 megohms, 1 µA at 5 V; the 1 mA it draws converting is not on the "
                   "circuit) and, on a module, its 4.7 kilohm pull-up on DQ. Parasite power (VDD to GND) is not "
                   "modelled: it needs 3 V or more on VDD.")
    units = {"celsius": ("°C", "temperature it feels"), "bits": ("bits", "its resolution, 9 to 12"),
             "converted": ("°C", "the last temperature it worked out"),
             "serial": ("", "the 48 bits of its address after the family code"),
             "module": ("", "on a breakout board, with a pull-up on DQ"),
             "pullup_ohms": ("Ω", "a module's pull-up on DQ"), "standby_ohms": ("Ω", "its standby draw, as a resistance")}
    sources = {"celsius": ("typical", "funground's default: a room"),
               "bits": ("datasheet", "its resolution at power-up"),
               "converted": ("datasheet", "its temperature register at power-up"),
               "serial": ("ideal", "funground's default: made from its name"),
               "module": ("typical", "the bare sensor, or a waterproof probe, with a pull-up of your own"),
               "pullup_ohms": ("datasheet", "the pull-up its datasheet shows"),
               "standby_ohms": ("datasheet", "its standby current, about 1 µA")}
    model_values = (("convert_ms_12", 750, "ms", 0.75), ("bits_12", 12, "bits", 12), ("convert_ms_9", 93.75, "ms",
                    0.09375), ("bits_9", 9, "bits", 9), ("error_celsius", 0.5, "°C", 0.5),
                    ("step_12", 0.0625, "°C", 0.0625), ("step_9", 0.5, "°C", 0.5),
                    ("min_celsius", -55, "°C", -55.0), ("max_celsius", 125, "°C", 125.0),
                    ("power_on_celsius", 85, "°C", 85.0), ("read_ms", 12, "ms", 0.012), ("bytes", 9, "", 9),
                    ("bit_us", 70, "µs", 70e-6), ("standby_ohms", 5, "MΩ", 5e6), ("standby", 1, "µA", 1e-6),
                    ("supply", 5, "V", 5.0), ("converting", 1, "mA", 1e-3), ("pullup_ohms", 4.7, "kΩ", 4700.0),
                    ("min_volts", 3, "V", 3.0))
    unknowns = ("Its own error, within its datasheet's limit, is not modelled: a real one reads a little off, and "
                "each one by a different amount.",
                "How long it takes to follow a change of temperature is not modelled: a real one, in a probe, lags.",
                "The wire's length and the bits' timing are not modelled: a long wire with too weak a pull-up fails "
                "on a real board and not here.")

    def __post_init__(self):
        self.done_at = None                            # circuit time its conversion in progress ends
        self.pending = None                            # what that conversion will give

    def params(self):
        out = {"celsius": self.celsius, "bits": self.bits, "converted": self.converted, "module": self.module}
        if self.serial is not None:
            out["serial"] = self.serial
        return out

    @property
    def address(self):
        """Its 64-bit address as the eight bytes it sends, family code first and CRC last."""
        serial = self.serial if self.serial is not None else _name_serial(self.name)
        body = [DS18B20["family"]] + [(serial >> (8 * k)) & 0xFF for k in range(6)]
        return bytes(body + [_crc8(body)])

    @property
    def address_text(self):
        """Its address as the DallasTemperature examples print it: eight bytes in hex, family code first."""
        return " ".join("%02X" % b for b in self.address)

    @property
    def step(self):
        """The smallest change it can show: 0.0625 °C at 12 bits, doubling for each bit less."""
        return 0.5 / 2 ** (self.bits - 9)

    @property
    def convert_seconds(self):
        return DS18B20["convert_seconds"][self.bits]

    def measure(self):
        """What a conversion now gives: what it feels, kept in its range and rounded to its step."""
        c = min(DS18B20["max_celsius"], max(DS18B20["min_celsius"], self.celsius))
        return round(c / self.step) * self.step

    def scratchpad(self):
        """The nine bytes a Read Scratchpad sends: temperature (sixteenths of a °C, low byte first), TH, TL, the
        configuration (its resolution), three reserved bytes, and their CRC."""
        raw = int(round(self.converted * 16)) & 0xFFFF
        config = 0x1F | ((self.bits - 9) << 5)
        body = [raw & 0xFF, raw >> 8, 0x4B, 0x46, config, 0xFF, 0x0C, 0x10]
        return bytes(body + [_crc8(body)])

    # --- what it is on the circuit ---------------------------------------------------------------------------------
    def resistors(self):
        vdd, dq, gnd = self.nodes
        out = [("standby", vdd, gnd, self.standby_ohms)]
        if self.module:
            out.append(("pullup", vdd, dq, self.pullup_ohms))
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        vdd, dq, gnd = self.nodes
        v = _voltage(sol, vdd, gnd)
        i = v / self.standby_ohms + (_voltage(sol, vdd, dq) / self.pullup_ohms if self.module else 0.0)
        return {"volts": v, "amps": i, "watts": v * i}


def _name_serial(name):
    """48 bits made from a part's name, so a circuit's sensors keep their addresses from run to run."""
    import zlib
    data = name.encode("utf-8")
    return (zlib.crc32(data) << 16 | zlib.crc32(data[::-1]) & 0xFFFF) & 0xFFFFFFFFFFFF


KINDS = {cls.kind: cls for cls in (Resistor, Switch, Potentiometer, LightSensor, VoltageSource, Diode, LED,
                                   Capacitor, TemperatureProbe)}
