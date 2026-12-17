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



# An RC522 card reader module (an MFRC522 chip, FC-S-060, SPI): a 3.3 V part on SPI. Its registers are rfid.py's.
READER = {
    "min_volts": 2.5,             # datasheet: MFRC522, VDD 2.5 V to 3.6 V
    "max_volts": 3.6,
    "input_margin": 0.5,          # datasheet: MFRC522, an input takes at most VDD + 0.5 V
    "high_share": 0.7,            # datasheet: MFRC522, a HIGH on an input is at least 0.7 x VDD
    "amps": 0.026,                # typical: an RC522 module's listing, 13 to 26 mA at 3.3 V (the most taken)
    "miso_ohms": 50.0,            # assumed: MISO, a chip's output, behind 50 ohms
    "input_ohms": 1e8,            # assumed: an input, as the board's own pins are taken
}


@dataclass
class CardReader(Part):
    """An RC522 card reader module: an MFRC522 chip and its antenna, on SPI (SDA is its chip select), powered at
    3.3 V. A card held on it (``present``, an index into ``uids``) answers through the chip's registers, which
    ``board.spi_transfer`` reaches and ``rfid.MFRC522`` (a port of the Arduino library) drives.

    Its inputs take at most VCC + 0.5 V: an Uno's 5 V HIGH straight on SDA, SCK, MOSI or RST is over that, and is said
    so (a divider or a level shifter brings each down)."""
    uids: str = "DEADBEEF"
    present: int = -1
    kind = "rc522"
    terminals = ("vcc", "gnd", "sda", "sck", "mosi", "miso", "rst")
    fidelity = "simplified"
    assumptions = ("The MFRC522's registers, FIFO, CRC and timer as its datasheet has them, and MIFARE Classic cards "
                   "with 4-byte UIDs that answer REQA, WUPA, anticollision, SELECT and HLTA; no authentication, no "
                   "reading of blocks, one card at a time. Bytes on SPI take 2 µs each (a 4 MHz clock); a card's "
                   "answer comes after its bits at 106 kbit/s. It draws 26 mA from VCC (typical); VCC must be 2.5 V "
                   "to 3.6 V, an input reads HIGH at 0.7 of VCC, and takes at most VCC + 0.5 V; MISO drives behind "
                   "50 ohms, and each input is 100 megohms.")
    units = {"uids": ("", "the cards it knows, each UID in hex"),
             "present": ("", "which card is on it, counting from 0; -1 none")}
    sources = {"uids": ("ideal", "funground's default: one card"), "present": ("ideal", "funground's default: none")}
    model_values = (("uid_bytes", 4, "", 4), ("spi_byte_seconds", 2, "µs", 2e-6), ("spi_hertz", 4, "MHz", 4e6),
                    ("rf_bits_per_second", 106, "kbit/s", 106e3), ("amps", 26, "mA", 0.026),
                    ("min_volts", 2.5, "V", 2.5), ("max_volts", 3.6, "V", 3.6), ("high_share", 0.7, "", 0.7),
                    ("input_margin", 0.5, "V", 0.5), ("miso_ohms", 50, "Ω", 50.0), ("input_ohms", 100, "megohm", 1e8))
    unknowns = ("How far from the antenna a card is read is not known: a card here is on it or not.",
                "Cards that need authentication to be read, and cards with longer UIDs, are not modelled.",
                "Whether a real module survives a signal from a board at five volts for long is not known: it is "
                "said to be over its limit.",
                "Its interrupt pin, IRQ, is not modelled: a program polls the chip's registers.")

    def __post_init__(self):
        from .rfid import Chip
        self.chip = Chip(self)
        self.high_seen = {}                               # input -> volts a HIGH from the board reached, sending

    def __setattr__(self, name, value):
        if name == "present" and getattr(self, "present", value) != value and hasattr(self, "chip"):
            self.chip._card_key = None                    # taken off the antenna: the card loses its power and state
        super().__setattr__(name, value)

    def params(self):
        return {"uids": self.uids, "present": self.present}

    @property
    def cards(self):
        """The UIDs it knows, as bytes."""
        return [bytes.fromhex(u) for u in self.uids.split()]

    @property
    def card(self):
        """The UID of the card on it, or None."""
        cards = self.cards
        return cards[self.present] if 0 <= self.present < len(cards) else None

    def hold(self, which=None):
        """Put card ``which`` (an index, or a UID as hex) on the reader; None takes it away."""
        if isinstance(which, str):
            which = [c.hex().upper() for c in self.cards].index(which.upper())
        self.present = -1 if which is None else int(which)

    def resistors(self):
        vcc, gnd, sda, sck, mosi, miso, rst = self.nodes
        out = [("load", vcc, gnd, 3.3 / READER["amps"])]               # its 26 mA at 3.3 V
        out += [(what, net, gnd, READER["input_ohms"]) for what, net in (("sda", sda), ("sck", sck), ("mosi", mosi),
                                                                        ("rst", rst))]
        level = self.chip.miso_level
        if level is None:
            out.append(("miso", miso, gnd, READER["input_ohms"]))          # not chosen: MISO lets go
        else:
            out.append(("miso", vcc, miso, READER["miso_ohms"]) if level else ("miso", miso, gnd, READER["miso_ohms"]))
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        vcc, gnd = self.nodes[:2]
        v = _voltage(sol, vcc, gnd)
        return {"volts": v, "amps": v / self.resistors()[0][3], "watts": v * v / self.resistors()[0][3]}

    def warnings(self, sol):
        """(kind, message): VCC out of its range, or an input above VCC + 0.5 V."""
        vcc, gnd, sda, sck, mosi, miso, rst = self.nodes
        v = _voltage(sol, vcc, gnd)
        found = []
        if v > READER["max_volts"]:
            found.append(("over_rating", "%s's VCC is at %.2f V, more than the 3.6 V an MFRC522 takes (its "
                                         "datasheet): it is a 3.3 V part." % (self.name, v)))
        for label, net in (("SDA", sda), ("SCK", sck), ("MOSI", mosi), ("RST", rst)):
            vin = max(_voltage(sol, net, gnd), self.high_seen.get(label, 0.0))   # now, or while sending
            if vin > v + READER["input_margin"] + 1e-9:
                found.append(("over_rating", "%s's %s is at %.2f V, more than its VCC + 0.5 V (%.2f V), the most "
                                             "its inputs take (MFRC522 datasheet): bring a 5 V signal down with a "
                                             "divider or a level shifter." % (self.name, label, vin,
                                                                               v + READER["input_margin"])))
        return found


# A hobby servo (an SG90 kind, FC-S-060): it turns to the angle each pulse on its signal asks for, at its own speed.
SERVO = {
    "min_pulse": 544e-6,          # the Arduino Servo library's default: 0 degrees
    "max_pulse": 2400e-6,         # and 180 degrees
    "degrees_per_second": 600.0,  # typical: an SG90, 0.1 s for 60 degrees at 4.8 V
    "moving_amps": 0.2,           # typical: an SG90 turning with little load (assumed)
    "holding_amps": 0.01,         # typical: an SG90 standing still (assumed)
    "min_volts": 4.0,             # assumed: below this an SG90 (rated 4.8 V) does not turn
    "signal_ohms": 1e8,           # assumed: its signal input, as the board's own pins are taken
}


@dataclass
class Servo(Part):
    """A hobby servo: a motor, gears and a circuit that turns its arm to the angle each pulse asks for. A pulse comes
    every 20 ms; 544 µs asks for 0 degrees, 2400 µs for 180, as the Arduino Servo library makes them. The arm moves
    there at its own speed as the circuit's time goes on, drawing more current while it moves."""
    angle: float = 90.0
    kind = "servo"
    terminals = ("signal", "vcc", "gnd")
    fidelity = "simplified"
    assumptions = ("Its arm turns at 600 degrees a second towards the angle the last pulse asked for: a pulse of "
                   "544 µs asks for one end, 2400 µs for the other end 180 degrees away, and a straight line between. "
                   "It draws 200 mA from VCC while turning and 10 mA standing still, and does not turn with VCC under "
                   "4 V; without pulses it stays where it is. Its signal input is 100 megohms.")
    units = {"angle": ("°", "where its arm is")}
    sources = {"angle": ("ideal", "funground's default: half way")}
    model_values = (("degrees_per_second", 600, "", 600.0), ("min_pulse", 544, "µs", 544e-6),
                    ("max_pulse", 2400, "µs", 2400e-6), ("half_turn", 180, "", 180.0),
                    ("moving_amps", 200, "mA", 0.2), ("holding_amps", 10, "mA", 0.01), ("min_volts", 4, "V", 4.0),
                    ("signal_ohms", 100, "megohm", 1e8))
    unknowns = ("Servos differ in the pulses that make their ends: one may reach only part of the way, or strain "
                "against its stop.",
                "How much its arm is loaded is not known: a door bolt slows it and makes it draw more.",
                "The surge as it starts to move, which can reset a board on a weak supply, is not modelled.")

    def __post_init__(self):
        self.moving = False
        self.target = None

    def params(self):
        return {"angle": self.angle}

    def resistors(self):
        signal, vcc, gnd = self.nodes
        amps = SERVO["moving_amps"] if self.moving else SERVO["holding_amps"]
        return [("load", vcc, gnd, 5.0 / amps), ("signal", signal, gnd, SERVO["signal_ohms"])]

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        signal, vcc, gnd = self.nodes
        v = _voltage(sol, vcc, gnd)
        i = v / self.resistors()[0][3]
        return {"volts": v, "amps": i, "watts": v * i, "angle": self.angle}

    def asked(self, circuit):
        """The angle its signal's pulses ask for, or None when no pulses come (a pin that is not switching)."""
        pins = [p for p in circuit.parts if getattr(p, "kind", "") == "pin" and p.nodes[0] == self.nodes[0]]
        if not pins or pins[0].mode != "output" or pins[0].duty is None:
            return None
        pulse = pins[0].duty / pins[0].hertz
        share = (pulse - SERVO["min_pulse"]) / (SERVO["max_pulse"] - SERVO["min_pulse"])
        return min(180.0, max(0.0, 180.0 * share))

    def watch(self, result, seconds):
        """The circuit stayed as ``result`` for ``seconds``: turn towards the asked angle (the board calls this)."""
        self.target = self.asked(result.circuit)
        powered = result.ok and _voltage(result.solution, self.nodes[1], self.nodes[2]) >= SERVO["min_volts"]
        if self.target is None or not powered or abs(self.target - self.angle) < 1e-9:
            self.moving = False
            return
        self.moving = True
        step = SERVO["degrees_per_second"] * seconds
        gap = self.target - self.angle
        self.angle = self.target if abs(gap) <= step else self.angle + math.copysign(step, gap)

KINDS = {cls.kind: cls for cls in (Resistor, Switch, Potentiometer, LightSensor, VoltageSource, Diode, LED,
                                   Capacitor, CardReader, Servo)}
