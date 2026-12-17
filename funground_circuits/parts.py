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

SOIL = {"dry_ohms": 1e6, "wet_ohms": 5e3}                       # FC-S-042: typical, from readings people report
PIR = {"out_volts": 3.3, "out_ohms": 1000.0, "supply_ohms": 100e3}   # HC-SR501 (FC-S-042)
SOUND = {"pullup_ohms": 10e3, "on_ohms": 60.0, "supply_ohms": 1250.0}  # an LM393 sound module (FC-S-042)
RELAY = {"ohms": 70.0, "henries": 0.2, "pull_in": 3.75, "drop_out": 0.5, "contact_ohms": 0.1}  # SRD-05VDC-SL-C

# Forward voltage at 10 mA for each LED colour: typical 5 mm LEDs, rounded. Used to fit the LED's curve.
LED_FORWARD_VOLTS = {"red": 2.0, "orange": 2.05, "yellow": 2.1, "green": 2.2, "blue": 3.0, "white": 3.0}

# A battery's typical capacity by its voltage: (what it is, milliamp-hours). Alkaline cells at a low steady draw (about
# 25 mA), from makers' datasheets, rounded down; a heavy draw gets less out of them. A battery of any other voltage
# has no typical capacity: give it one with ``mah=``.
TYPICAL_BATTERIES = {1.5: ("one AA alkaline cell", 2500.0), 3.0: ("two AA alkaline cells", 2500.0),
                     4.5: ("three AA alkaline cells", 2500.0), 6.0: ("four AA alkaline cells", 2500.0),
                     9.0: ("a 9 V (PP3) alkaline battery", 550.0)}


@dataclass
class Rating:
    """What a part is rated for. A limit that is not known is None, and nothing is said about it."""
    max_current: float | None = None      # amps, the most it should carry for long
    absolute_current: float | None = None  # amps, beyond which damage is likely
    max_power: float | None = None        # watts
    max_volts: float | None = None        # volts across it (collector to emitter, drain to source, backwards for a
                                          # diode) beyond which it breaks down
    source: str = ""                      # where the numbers come from
    label: str = "typical"                # how true they are: "typical" (a common part) or "datasheet" (this part's)


@dataclass
class Part:
    """One part. Subclasses set ``kind``, ``terminals`` and their parameters."""
    name: str
    nodes: tuple = ()                     # the net each terminal is joined to, in the order of ``terminals``
    kind = "part"
    model_name = ""                       # the type it is modelled on, for words ("2N2222"); "" for none
    peak_volts = None                     # the highest voltage across it in the last run with a coil (FC-S-040)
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

    def record_params(self) -> dict:
        """The parameters a record shows: ``params()``, and any value the part works out when it is not given."""
        return self.params()

    def source_of(self, key):
        """(label, where the default of ``key`` comes from), or (None, None): ``sources``, unless it depends on more."""
        return self.sources.get(key, (None, None))

    def record_unknowns(self):
        """What is not known about this part: ``unknowns``, and anything that depends on its values."""
        return self.unknowns

    def state(self):
        """What the part is doing now that is not in its document (an echo HIGH): a change starts a new run."""
        return None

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
class SoilProbe(Part):
    """A soil moisture probe: two bare prongs pushed into the soil (the YL-69 / FC-28 kind). Water carries current, so
    the wetter the soil, the lower the resistance between them. Wire it like the light sensor: in a divider with a
    10 kilohm resistor, into A0. FC-S-042 (CIR-5)."""
    moisture: float = 0.5                              # 0: bone dry (or in the air), 1: standing in water
    dry_ohms: float = SOIL["dry_ohms"]
    wet_ohms: float = SOIL["wet_ohms"]
    kind = "soil_probe"
    terminals = ("a", "b")
    fidelity = "typical"
    assumptions = ("A resistance that falls with moisture, evenly on a log scale: 1 megohm dry, 5 kilohms standing "
                   "in water. Numbers typical of the readings people report with a 10 kilohm divider at 5 V (assumed, "
                   "not one maker's). Soil is not a resistor: it also polarises and corrodes the prongs, which a "
                   "steady current makes worse; none of that is modelled.")
    units = {"moisture": ("", "how wet, 0 dry to 1 in water"), "dry_ohms": ("Ω", "resistance dry"),
             "wet_ohms": ("Ω", "resistance in water")}
    sources = {"moisture": ("typical", "funground's default: halfway"),
               "dry_ohms": ("typical", "readings people report with a 10 kΩ divider (assumed)"),
               "wet_ohms": ("typical", "readings people report with a 10 kΩ divider (assumed)")}
    model_values = (("dry_ohms", 1, "MΩ", SOIL["dry_ohms"]), ("wet_ohms", 5, "kΩ", SOIL["wet_ohms"]),
                    ("divider", 10, "kΩ", 10000.0), ("supply", 5, "V", 5.0))
    unknowns = ("This probe's own curve and this soil's are not known: both differ a good deal.",
                "Corrosion of its prongs is not modelled: a probe left powered all the time wears away.")

    def params(self):
        return {"moisture": self.moisture, "dry_ohms": self.dry_ohms, "wet_ohms": self.wet_ohms}

    @property
    def ohms(self):
        m = min(1.0, max(0.0, self.moisture))
        return self.dry_ohms * (self.wet_ohms / self.dry_ohms) ** m

    def stamp(self, s, x, t):
        s.conductance(self.nodes[0], self.nodes[1], 1.0 / self.ohms)

    def dc_paths(self):
        return [self.nodes]

    def report(self, sol):
        v = _voltage(sol, *self.nodes)
        i = v / self.ohms
        return {"volts": v, "amps": i, "watts": v * i, "ohms": self.ohms}


class _Module(Part):
    """A sensor module with three pins, VCC, OUT and GND, whose output is digital: its own draw between VCC and GND
    (``supply_ohms``), and an output stage between OUT and GND. ``_stage()`` gives (volts, ohms) to drive OUT behind,
    each from GND, plus the pull-up to VCC (ohms or None)."""
    terminals = ("vcc", "out", "gnd")

    def _stage(self):
        raise NotImplementedError

    @property
    def active(self):
        raise NotImplementedError

    def stamp(self, s, x, t):
        vcc, out, gnd = self.nodes
        s.conductance(vcc, gnd, 1.0 / self.supply_ohms)
        volts, ohms, pullup = self._stage()
        s.conductance(out, gnd, 1.0 / ohms)
        if volts:
            s.current(gnd, out, volts * s.source_scale / ohms)
        if pullup:
            s.conductance(vcc, out, 1.0 / pullup)

    def dc_paths(self):
        vcc, out, gnd = self.nodes
        return [(vcc, gnd), (out, gnd)]

    def report(self, sol):
        """``volts``: VCC to GND; ``amps``: what it draws from VCC; ``out``: OUT to GND; ``active``: sensing."""
        vcc, out, gnd = self.nodes
        v, vo = _voltage(sol, vcc, gnd), _voltage(sol, out, gnd)
        volts, ohms, pullup = self._stage()
        i = v / self.supply_ohms + ((v - vo) / pullup if pullup else 0.0)
        return {"volts": v, "amps": i, "watts": v * i, "out": vo, "active": self.active}


@dataclass
class MotionSensor(_Module):
    """A PIR motion sensor module (HC-SR501): it sees the warmth of a body moving across it, and its OUT pin goes to
    3.3 V while it does. ``motion``: whether something is moving in front of it now. FC-S-042 (CIR-5)."""
    motion: bool = False
    out_volts: float = PIR["out_volts"]
    out_ohms: float = PIR["out_ohms"]
    supply_ohms: float = PIR["supply_ohms"]
    kind = "pir"
    model_name = "HC-SR501"
    fidelity = "simplified"
    assumptions = ("Simplified: OUT is 3.3 V while ``motion`` is set and 0 V otherwise, behind 1 kilohm, at once. A "
                   "real HC-SR501 keeps OUT high for its hold time after the motion (set by a knob, a few seconds and "
                   "up), then ignores motion for about 2.5 s, and needs up to a minute to settle after power-up. Its "
                   "own draw is a 100 kilohm resistor, 50 microamps at 5 V.")
    units = {"motion": ("", "something moving in front of it"), "out_volts": ("V", "OUT when it sees motion"),
             "out_ohms": ("Ω", "resistance behind OUT"), "supply_ohms": ("Ω", "its own draw, as a resistance")}
    sources = {"motion": ("ideal", "funground's default: nothing moving"),
               "out_volts": ("datasheet", "HC-SR501 datasheet: 3.3 V high, 0 V low"),
               "out_ohms": ("typical", "a small module's output (assumed)"),
               "supply_ohms": ("datasheet", "HC-SR501 datasheet: under 50 µA standing, at 5 V")}
    model_values = (("out_volts", 3.3, "V", PIR["out_volts"]), ("low", 0, "V", 0.0),
                    ("out_ohms", 1, "kΩ", PIR["out_ohms"]), ("supply_ohms", 100, "kΩ", PIR["supply_ohms"]),
                    ("standing", 50, "µA", 50e-6), ("supply", 5, "V", 5.0), ("blocking", 2.5, "s", 2.5))
    unknowns = ("Its hold time is not modelled: OUT follows ``motion`` exactly, so a program that waits for OUT to "
                "fall sees it fall the moment the motion stops.",
                "How far and how wide it sees is not modelled: there is no room, only ``motion``.")

    def params(self):
        return {"motion": self.motion}

    @property
    def active(self):
        return bool(self.motion)

    def _stage(self):
        return (self.out_volts if self.motion else 0.0), self.out_ohms, None


@dataclass
class SoundSensor(_Module):
    """A sound sensor module (a microphone, an LM393 comparator and a knob to set how loud is loud). Its digital OUT
    changes while the sound is louder than the knob's setting: a clap. ``loud``: whether it hears that now. Modules
    differ in which way OUT goes; this one goes LOW on a sound (``low_when_loud``). FC-S-042 (CIR-5)."""
    loud: bool = False
    low_when_loud: bool = True
    pullup_ohms: float = SOUND["pullup_ohms"]
    on_ohms: float = SOUND["on_ohms"]
    supply_ohms: float = SOUND["supply_ohms"]
    kind = "sound_sensor"
    model_name = "LM393 sound module"
    fidelity = "simplified"
    assumptions = ("Simplified: OUT is the LM393's open-collector output with the module's 10 kilohm pull-up to VCC; "
                   "pulled down behind 60 ohms while it signals, at once. ``loud`` stands for a sound over the knob's "
                   "setting: there is no microphone, no knob and no level, and a real clap is a burst of a few tens of "
                   "milliseconds that makes OUT flicker. Its own draw (comparator and power light) is a 1.25 kilohm "
                   "resistor, 4 mA at 5 V.")
    units = {"loud": ("", "hearing a sound over its setting"), "low_when_loud": ("", "OUT goes LOW on a sound"),
             "pullup_ohms": ("Ω", "pull-up on OUT"), "on_ohms": ("Ω", "comparator's output, pulling down"),
             "supply_ohms": ("Ω", "its own draw, as a resistance")}
    sources = {"loud": ("ideal", "funground's default: quiet"),
               "low_when_loud": ("typical", "the common three-pin LM393 module (others go HIGH)"),
               "pullup_ohms": ("typical", "the module's pull-up resistor (assumed)"),
               "on_ohms": ("datasheet", "LM393 datasheet: 250 mV at 4 mA, about 60 Ω"),
               "supply_ohms": ("typical", "comparator and power light (assumed)")}
    model_values = (("pullup_ohms", 10, "kΩ", SOUND["pullup_ohms"]), ("on_ohms", 60, "Ω", SOUND["on_ohms"]),
                    ("supply_ohms", 1.25, "kΩ", SOUND["supply_ohms"]), ("draw", 4, "mA", 4e-3),
                    ("supply", 5, "V", 5.0), ("saturation", 250, "mV", 0.25), ("at", 4, "mA", 4e-3))
    unknowns = ("How loud counts as loud is not modelled: the knob on a real module sets it, and it drifts.",
                "Which way this module's OUT goes is not known for sure: check it, and set ``low_when_loud``.")

    def params(self):
        return {"loud": self.loud, "low_when_loud": self.low_when_loud}

    @property
    def active(self):
        return bool(self.loud)

    def _stage(self):
        pulling_down = self.loud == self.low_when_loud
        return 0.0, (self.on_ohms if pulling_down else 1.0 / GMIN), self.pullup_ohms


@dataclass
class VoltageSource(Part):
    """A battery or a supply: holds ``volts`` between ``plus`` and ``minus``, behind ``ohms`` of its own.

    A battery holds ``mah`` milliamp-hours; left out, a typical capacity for its voltage (``TYPICAL_BATTERIES``), if
    there is one. The simulation never runs it down: ``Result.battery_life`` says how long it would last."""
    volts: float = 5.0
    ohms: float = 0.0                                  # 0: ideal; a short across it is then reported, not solved
    mah: float | None = None
    kind = "battery"
    terminals = ("plus", "minus")
    branches = 1
    units = {"volts": ("V", "voltage"), "ohms": ("Ω", "internal resistance"), "mah": ("mAh", "capacity")}
    sources = {"ohms": ("ideal", "funground's default: none, an ideal source")}
    unknowns = ("Its voltage is taken as steady: in the simulation it never sags or runs down as it empties.",)

    def params(self):
        if self.mah is None:
            return {"volts": self.volts, "ohms": self.ohms}
        return {"volts": self.volts, "ohms": self.ohms, "mah": self.mah}

    def typical(self):
        """(what it is, mAh) of a common battery of this voltage, or None (a supply has none)."""
        return TYPICAL_BATTERIES.get(round(self.volts, 2)) if self.kind == "battery" else None

    @property
    def capacity_mah(self):
        """Its capacity: ``mah`` when given, else the typical one for its voltage, else None (not known)."""
        if self.mah is not None:
            return self.mah
        typical = self.typical()
        return typical[1] if typical else None

    def record_params(self):
        found = self.params()
        if self.mah is None and self.capacity_mah is not None:
            found["mah"] = self.capacity_mah
        return found

    def source_of(self, key):
        typical = self.typical()
        if key == "mah" and typical:
            return "typical", "%s, at a low steady draw" % typical[0]
        return super().source_of(key)

    def record_unknowns(self):
        if self.kind == "battery" and self.capacity_mah is None:
            return ("Its capacity is not known, so how long it lasts cannot be worked out: give it mah=.",
                    ) + self.unknowns
        return self.unknowns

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
    model_name = "1N4148"
    kind = "diode"
    terminals = ("anode", "cathode")
    fidelity = "simplified"
    assumptions = ("Shockley's law, as Repath solves it, behind a few hundredths of an ohm (n x 26 mV per amp); no "
                   "breakdown, no heating and no capacitance. (The spike's native solver makes it straight beyond 1 A "
                   "instead.)")
    nonlinear = True
    rating: Rating = field(default_factory=lambda: Rating(max_current=0.2, absolute_current=0.3, max_volts=100.0,
                                                         source="1N4148-like small-signal diode, 100 V backwards"))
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
class Rectifier(Diode):
    """A 1N4007 rectifier diode: the one put across a relay's or a motor's coil, and in power supplies. It carries 1 A
    where a 1N4148 carries 0.2 A, and holds off 1000 V backwards. CIR-21 (FC-S-039)."""
    saturation: float = 7.02767e-9                     # Is, amps
    emission: float = 1.80803                          # n
    model_name = "1N4007"
    kind = "1n4007"
    rating: Rating = field(default_factory=lambda: Rating(max_current=1.0, absolute_current=30.0, max_volts=1000.0,
                                                         source="1N4007 datasheet: 1 A average, 30 A for one 8.3 ms "
                                                                "surge, 1000 V backwards", label="datasheet"))
    sources = {"saturation": ("typical", "the 1N4007's published SPICE model"),
               "emission": ("typical", "the 1N4007's published SPICE model")}
    unknowns = ("The voltage at which it breaks down backwards is not modelled (its rating gives it): nothing here "
                "warns about it.",
                "How slowly it stops conducting when the voltage turns round (its reverse recovery, microseconds) is "
                "not modelled: it switches off at once.")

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




# --- active parts (FC-S-034, CIR-21): solved by Repath only ------------------------------------------------------------

@dataclass
class _RepathOnly(Part):
    """A part only the Repath engine solves: the spike's native solver has no model for it, and says so."""
    repath_only = True
    nonlinear = True

    def stamp(self, s, x, t):
        raise ValueError(native_refusal(self))

    def _measured(self, sol, key=""):
        amps = sol.part_amps(self.name + key)
        if amps is None:                               # only a Repath answer measures it
            raise ValueError(native_refusal(self))
        return amps


def native_refusal(part):
    """What the native engine says about a part it has no model for."""
    return ("%s %r is solved by the repath engine only: the spike's native solver has no model for it (unset "
            "FUNGROUND_CIRCUITS_ENGINE, or set it to repath)" % (part.kind, part.name))

# In a circuit with a coil, a pin that changes level ramps over this long (FC-S-040): about a small transistor's
# switch-off time (a 2N2222's datasheet: 225 ns storage and 60 ns fall at most). See repath_engine.
COIL_EDGE = 250e-9            # seconds


@dataclass
class Inductor(_RepathOnly):
    """An inductor (a coil): it resists a change in the current through it. Steady, it is a plain wire; switched off,
    its current carries on for a moment and forces the voltage as high as that takes. A motor's or a relay's winding
    is one. FC-S-040 (CIR-12)."""
    henries: float = 10e-3
    start_amps: float = 0.0
    kind = "inductor"
    terminals = ("a", "b")
    fidelity = "simplified"
    units = {"henries": ("H", "inductance"), "start_amps": ("A", "current at the start (a to b)")}
    sources = {"henries": ("typical", "funground's default: a small relay's or motor's coil"),
               "start_amps": ("ideal", "funground's default: no current")}
    model_values = (("step_error", 0.1, "%", 0.001), ("pin_edge", 250, "ns", COIL_EDGE))
    assumptions = ("Simplified: pin edges ramp over 250 ns when a coil is present, about a small transistor's "
                   "switch-off time, so switching it off happens within a run. An ideal coil: no resistance in its wire (add a resistor for that), no saturation of its core, no "
                   "losses and no capacitance between its turns. Repath sizes the time steps so the error in each "
                   "stays under about 0.1 %. Switched off with nothing to take its current, the model's voltage "
                   "climbs as far as the coil's energy pushes it; a real circuit stops much lower, where something "
                   "breaks down.")
    unknowns = ("Its winding resistance and the capacitance between its turns are not known: the model has neither, "
                "so the spike when it is switched off is higher and faster than a real one.",)

    def __post_init__(self):
        self.amps = self.start_amps                    # the current through it (a to b) at the end of the last step

    def params(self):
        return {"henries": self.henries, "start_amps": self.start_amps}

    def dc_paths(self):
        return [tuple(self.nodes)]

    def report(self, sol):
        """``volts``: a to b; ``amps``: a to b."""
        a, b = self.nodes
        v = _voltage(sol, a, b)
        i = self._measured(sol)
        return {"volts": v, "amps": i, "watts": v * i}



MOTOR = {"ohms": 2.5,                 # ohms: its winding (typical of a small 130-size hobby motor; assumed)
         "henries": 1e-3,             # henries: its winding's inductance (assumed)
         "k": 0.005,                  # volt-seconds per radian, = newton-metres per amp: its motor constant (assumed)
         "inertia": 1e-6,             # kg m²: its rotor's, and whatever turns with it (assumed)
         "friction": 6.25e-7}         # newton-metre-seconds per radian: what slows it, as a drag that grows with speed


@dataclass
class Motor(_RepathOnly):
    """A small DC motor (a 130-size hobby motor, the kind in toy cars and fans). Electrically, its winding (a resistance
    and an inductance) and its back-EMF, a voltage it makes against its supply that grows with its speed. Mechanically,
    its speed rises with the torque its current makes and falls with friction and any load. Repath solves both, the
    mechanics as their electrical twin: speed as a voltage on a capacitor the size of its inertia. FC-S-041 (CIR-26)."""
    ohms: float = MOTOR["ohms"]
    henries: float = MOTOR["henries"]
    k: float = MOTOR["k"]
    inertia: float = MOTOR["inertia"]
    friction: float = MOTOR["friction"]
    load_torque: float = 0.0                           # newton-metres held against it (0: running free)
    stalled: bool = False                              # held so it cannot turn at all
    kind = "dc_motor"
    model_name = "130-size motor"
    terminals = ("plus", "minus")
    fidelity = "simplified"
    assumptions = ("Simplified: a DC motor as a resistance, an inductance and a back-EMF of k times its speed, with "
                   "its torque k times its current turning an inertia against friction that grows with speed. "
                   "Numbers typical of a small 130-size hobby motor (assumed, not one maker's): at 6 V about "
                   "10800 rpm and 0.14 A running free, 2.4 A held still (stalled). Its brushes, the ripple they make, "
                   "its magnets weakening when hot, and friction that does not grow with speed are not modelled.")
    rating: Rating = field(default_factory=Rating)
    units = {"ohms": ("Ω", "winding resistance"), "henries": ("H", "winding inductance"),
             "k": ("V·s/rad", "motor constant (back-EMF per speed, torque per amp)"),
             "inertia": ("kg·m²", "inertia of what turns"), "friction": ("N·m·s/rad", "friction per speed"),
             "load_torque": ("N·m", "load held against it"), "stalled": ("", "held still")}
    sources = {"ohms": ("typical", "a small 130-size hobby motor (assumed)"),
               "henries": ("typical", "a small 130-size hobby motor (assumed)"),
               "k": ("typical", "a small 130-size hobby motor (assumed)"),
               "inertia": ("typical", "a small 130-size hobby motor with nothing on its shaft (assumed)"),
               "friction": ("typical", "chosen to give its usual current running free (assumed)"),
               "load_torque": ("ideal", "funground's default: running free"),
               "stalled": ("ideal", "funground's default: free to turn")}
    model_values = (("free_rpm", 10800, "rpm", 6.0 / MOTOR["k"] * 60 / (2 * math.pi)),
                    ("free_amps", 0.14, "A", 0.14), ("stall_amps", 2.4, "A", 6.0 / MOTOR["ohms"]),
                    ("supply", 6, "V", 6.0), ("size", 130, "", 130.0))
    unknowns = ("This motor's own numbers are not known: small motors of one size differ a good deal. Measuring one "
                "is on the maintainer's hardware list.",
                "Its voltage rating is not known, so nothing here warns if it is run too high.")

    def __post_init__(self):
        self.amps = 0.0                                # the current through it (plus to minus) at the last step
        self.speed = 0.0                               # radians a second at the last step

    def params(self):
        return {"ohms": self.ohms, "henries": self.henries, "k": self.k, "inertia": self.inertia,
                "friction": self.friction, "load_torque": self.load_torque, "stalled": self.stalled}

    def dc_paths(self):
        return [tuple(self.nodes)]

    def speed_net(self):
        """The net inside it whose voltage is its speed in radians a second (the electrical twin of its mechanics)."""
        return "%s~w" % self.name

    def report(self, sol):
        """``volts``, ``amps`` (plus to minus), ``rpm``, ``back_emf`` (volts it makes against its supply)."""
        plus, minus = self.nodes
        v = _voltage(sol, plus, minus)
        i = self._measured(sol)
        speed = 0.0 if self.stalled else sol.v(self.speed_net())
        return {"volts": v, "amps": i, "watts": v * i, "rpm": speed * 60 / (2 * math.pi), "back_emf": self.k * speed}


@dataclass
class Relay(_RepathOnly):
    """A relay (SRD-05VDC-SL-C, the blue cube on a relay module): a coil and a switch it throws. Current in the coil
    pulls a lever over, joining COM to NO (normally open) and parting it from NC (normally closed). Its contacts are a
    separate circuit, so a 5 V coil can switch a lamp on its own supply. It needs about 71 mA, far more than a pin
    gives, so a transistor drives it, and like any coil it kicks when switched off. FC-S-042 (CIR-5)."""
    ohms: float = RELAY["ohms"]
    henries: float = RELAY["henries"]
    pull_in: float = RELAY["pull_in"]
    drop_out: float = RELAY["drop_out"]
    contact_ohms: float = RELAY["contact_ohms"]
    kind = "relay"
    model_name = "SRD-05VDC-SL-C"
    terminals = ("coil_a", "coil_b", "com", "no", "nc")
    fidelity = "simplified"
    assumptions = ("Simplified: its coil is 0.2 H and 70 ohms; its contacts are switches thrown by the coil's current. "
                   "They close once the coil's current times 70 ohms reaches 3.75 V and open again only when it falls "
                   "to 0.5 V (its pull-in and drop-out), so between the two they stay as they were. A contact is 0.1 "
                   "ohm closed. The lever's own travel (a few milliseconds) and the contacts bouncing are not "
                   "modelled: the contacts move the moment the current says so.")
    units = {"ohms": ("Ω", "coil resistance"), "henries": ("H", "coil inductance"),
             "pull_in": ("V", "coil voltage that throws it"), "drop_out": ("V", "coil voltage that lets it go"),
             "contact_ohms": ("Ω", "a closed contact")}
    sources = {"ohms": ("datasheet", "SRD-05VDC-SL-C datasheet: 70 Ω, 71.4 mA at 5 V"),
               "henries": ("typical", "a small relay's coil (assumed; the datasheet gives none)"),
               "pull_in": ("datasheet", "SRD-05VDC-SL-C datasheet: 75 % of 5 V at most"),
               "drop_out": ("datasheet", "SRD-05VDC-SL-C datasheet: 10 % of 5 V at least"),
               "contact_ohms": ("datasheet", "SRD-05VDC-SL-C datasheet: 100 mΩ at most")}
    model_values = (("ohms", 70, "Ω", RELAY["ohms"]), ("henries", 0.2, "H", RELAY["henries"]),
                    ("pull_in", 3.75, "V", RELAY["pull_in"]), ("drop_out", 0.5, "V", RELAY["drop_out"]),
                    ("contact_ohms", 0.1, "ohm", RELAY["contact_ohms"]), ("coil_amps", 71, "mA", 5.0 / RELAY["ohms"]),
                    ("coil_volts", 5, "V", 5.0), ("lever", 10, "ms", 0.01), ("pull_in_share", 75, "%", 0.75),
                    ("drop_out_share", 10, "%", 0.1), ("contact_most", 100, "mΩ", 0.1), ("datasheet_amps", 71.4, "mA", 0.0714))
    unknowns = ("Its coil's inductance is not known: the datasheet gives none, so the model's is assumed.",
                "The current through its contacts is not checked against their rating.")

    def __post_init__(self):
        self.amps = 0.0                                # the coil's current (coil_a to coil_b) at the last step
        self.energised = False                         # its contacts thrown: COM to NO

    def params(self):
        return {"ohms": self.ohms, "henries": self.henries, "pull_in": self.pull_in, "drop_out": self.drop_out,
                "contact_ohms": self.contact_ohms}

    def dc_paths(self):
        a, b, com, no, nc = self.nodes
        return [(a, b), (com, no), (com, nc)]

    def sense_net(self):
        """The net inside it between the coil's inductance and its resistance: from there to coil_b is current x ohms."""
        return "%s~x" % self.name

    def throws(self, coil_volts, was):
        """Whether its contacts are thrown, at this current x ohms, if they were (``was``) a moment ago."""
        return coil_volts >= self.pull_in or (was and coil_volts > self.drop_out)

    def report(self, sol):
        """``volts`` and ``amps`` of the coil (coil_a to coil_b), ``energised`` (COM joined to NO) and ``contact_amps``
        (into COM, through whichever contact is closed)."""
        a, b, com, no, nc = self.nodes
        v = _voltage(sol, a, b)
        i = self._measured(sol)
        thrown = self.throws(sol.v(self.sense_net()) - sol.v(b), self.energised)
        contact = _voltage(sol, com, no if thrown else nc) / self.contact_ohms
        return {"volts": v, "amps": i, "watts": v * i, "energised": thrown, "contact_amps": contact}


@dataclass
class NPN(_RepathOnly):
    """An NPN transistor (2N3904-like): a small current into the base lets a current up to ``beta`` times larger flow
    from collector to emitter. Gummel-Poon's simplest case (Ebers-Moll with the Early effect), as Repath solves it."""
    saturation: float = 6.734e-15                      # Is, amps
    beta: float = 416.4                                # forward current gain (BF)
    beta_reverse: float = 0.7371                       # reverse current gain (BR)
    early_volts: float = 74.03                         # Early voltage (VAF)
    model_name = "2N3904"
    kind = "npn"
    terminals = ("collector", "base", "emitter")
    fidelity = "typical"
    assumptions = ("The Ebers-Moll model with the Early effect, from the 2N3904's published SPICE numbers: the "
                   "collector current is set by the base-emitter voltage, about beta times the base current while "
                   "the transistor is not saturated. No junction capacitance, no series resistances, no heating.")
    rating: Rating = field(default_factory=lambda: Rating(max_current=0.2, max_power=0.625, max_volts=40.0,
                                                         source="2N3904 datasheet: 200 mA, 625 mW, 40 V",
                                                         label="datasheet"))
    units = {"saturation": ("A", "saturation current Is"), "beta": ("", "forward current gain BF"),
             "beta_reverse": ("", "reverse current gain BR"), "early_volts": ("V", "Early voltage VAF")}
    sources = {k: ("typical", "the 2N3904's published SPICE model") for k in ("saturation", "beta", "beta_reverse",
                                                                              "early_volts")}
    unknowns = ("This transistor's own gain is not known: the gains of one type differ several times over.",
                "It does not warm up: its gain and its voltages stay the same however much heat it makes.",
                "How fast it switches is not known: the model has no junction capacitance.")

    def params(self):
        return {"saturation": self.saturation, "beta": self.beta, "beta_reverse": self.beta_reverse,
                "early_volts": self.early_volts}

    def repath_model(self):
        return {"polarity": "npn", "is": self.saturation, "bf": self.beta, "br": self.beta_reverse,
                "vaf": self.early_volts}

    def dc_paths(self):
        c, b, e = self.nodes
        return [(c, e), (b, e)]

    def report(self, sol):
        """``volts``: collector to emitter; ``amps``: into the collector; ``base_amps``: into the base."""
        c, b, e = self.nodes
        vce, vbe = _voltage(sol, c, e), _voltage(sol, b, e)
        ic, ib = self._measured(sol), self._measured(sol, ":b")
        return {"volts": vce, "amps": ic, "base_amps": ib, "base_volts": vbe, "watts": vce * ic + vbe * ib}



@dataclass
class NPN2N2222(NPN):
    """A 2N2222 NPN transistor: the 2N3904's bigger brother, for loads up to 600 mA (a small motor, a relay, a strip of
    LEDs). The same model, with the 2N2222's own numbers. CIR-21 (FC-S-039)."""
    saturation: float = 14.34e-15
    beta: float = 255.9
    beta_reverse: float = 6.092
    early_volts: float = 74.03
    model_name = "2N2222"
    kind = "2n2222"
    assumptions = ("The Ebers-Moll model with the Early effect, from the 2N2222's published SPICE numbers: the "
                   "collector current is set by the base-emitter voltage, about beta times the base current while "
                   "the transistor is not saturated. No junction capacitance, no series resistances, no heating.")
    rating: Rating = field(default_factory=lambda: Rating(max_current=0.6, max_power=0.625, max_volts=40.0,
                                                         source="P2N2222A datasheet: 600 mA, 625 mW, 40 V",
                                                         label="datasheet"))
    sources = {k: ("typical", "the 2N2222's published SPICE model") for k in ("saturation", "beta", "beta_reverse",
                                                                              "early_volts")}
    unknowns = NPN.unknowns + ("Its gain does not fall at large currents as a real one's does (the model has no "
                               "knee current), so near its rating it switches on more easily than a real one.",)


DARLINGTON = {"r_base": 8000.0,       # ohms: TIP120's own resistor from base to the inner node (datasheet, typical)
              "r_inner": 120.0}       # ohms: and from the inner node to emitter


@dataclass
class Darlington(_RepathOnly):
    """A TIP120 Darlington: two NPN transistors in one package, the first driving the second's base, so a few
    milliamps from a pin switch amps. Its two resistors and its diode from emitter to collector are inside it, as on
    the datasheet. CIR-21 (FC-S-039)."""
    beta: float = 50.0                 # forward current gain of each of its two transistors (BF)
    saturation: float = 1e-12          # Is of the first transistor, amps; the second's is ten times larger
    model_name = "TIP120"
    kind = "tip120"
    terminals = ("collector", "base", "emitter")
    fidelity = "simplified"
    assumptions = ("Two Ebers-Moll transistors, the first's emitter on the second's base, each with a gain of 50 and "
                   "no Early effect: together about 2500, above the datasheet's least of 1000. Its own 8 kilohm and "
                   "120 ohm resistors and its diode from emitter to collector, as the datasheet draws them. Fully on, "
                   "about 0.7 V stays across it (the second's base-emitter drop plus the first's saturation), where "
                   "a single transistor leaves 0.1 V; the datasheet allows up to 2 V at 3 A. No capacitance, no "
                   "heating.")
    rating: Rating = field(default_factory=lambda: Rating(max_current=5.0, absolute_current=8.0, max_power=2.0,
                                                         max_volts=60.0,
                                                         source="TIP120 datasheet: 5 A, 8 A peak, 2 W in free air "
                                                                "(65 W only on a heatsink), 60 V",
                                                         label="datasheet"))
    units = {"beta": ("", "each transistor's forward current gain BF"),
             "saturation": ("A", "saturation current Is (first transistor)")}
    sources = {"beta": ("typical", "chosen to give the datasheet's gain of 1000 or more"),
               "saturation": ("typical", "a generic small power transistor (assumed)")}
    model_values = (("each_gain", 50, "", 50.0), ("r_base", 8, "kΩ", DARLINGTON["r_base"]), ("r_inner", 120, "Ω", DARLINGTON["r_inner"]),
                    ("together", 2500, "", 50.0 * 50.0), ("least_gain", 1000, "", 1000.0),
                    ("on_volts", 0.7, "V", 0.7), ("single_on_volts", 0.1, "V", 0.1),
                    ("datasheet_on_volts", 2, "V", 2.0), ("datasheet_on_amps", 3, "A", 3.0))
    unknowns = ("This transistor's own gain is not known: the datasheet gives only the least it may be.",
                "It does not warm up, and nothing here says how hot it gets: beyond its free-air rating it needs a "
                "heatsink.",
                "How fast it switches is not known: the model has no capacitance.")

    def params(self):
        return {"beta": self.beta, "saturation": self.saturation}

    def repath_models(self):
        """The two transistors' models: the first (driver) and the second (output, a larger die)."""
        first = {"polarity": "npn", "is": self.saturation, "bf": self.beta, "br": 1.0}
        return first, dict(first, **{"is": self.saturation * 10})

    def dc_paths(self):
        c, b, e = self.nodes
        return [(c, e), (b, e)]

    def report(self, sol):
        """``volts``: collector to emitter; ``amps``: into the collector; ``base_amps``: into the base."""
        c, b, e = self.nodes
        vce, vbe = _voltage(sol, c, e), _voltage(sol, b, e)
        ic, ib = self._measured(sol), self._measured(sol, ":b")
        return {"volts": vce, "amps": ic, "base_amps": ib, "base_volts": vbe, "watts": vce * ic + vbe * ib}

@dataclass
class NMOS(_RepathOnly):
    """An N-channel MOSFET (2N7000-like): a voltage on the gate, above its threshold, lets current flow from drain to
    source. The gate takes no current. The square-law (Shichman-Hodges) model, as Repath solves it."""
    threshold: float = 2.1                             # Vto, volts
    gain: float = 0.2                                  # Kp, amps per volt squared (W = L = 1)
    model_name = "2N7000"
    kind = "nmos"
    terminals = ("drain", "gate", "source")
    fidelity = "simplified"
    assumptions = ("The square-law model: no current below the threshold, then (Kp / 2)(Vgs - Vth)^2 when fully "
                   "on, and a resistance of about 1.7 ohms with 5 V on the gate. Its gate capacitance is Repath's "
                   "default; no body diode, no heating.")
    rating: Rating = field(default_factory=lambda: Rating(max_current=0.2, max_power=0.4, max_volts=60.0,
                                                         source="2N7000 datasheet: 200 mA, 400 mW, 60 V",
                                                         label="datasheet"))
    units = {"threshold": ("V", "gate threshold voltage Vth"), "gain": ("A/V²", "transconductance Kp")}
    sources = {"threshold": ("typical", "a 2N7000 (datasheet: 0.8 to 3 V)"),
               "gain": ("typical", "fitted to a 2N7000's on-resistance with 5 V on the gate")}
    model_values = (("on_ohms", 1.7, "ohms", 1.7), ("gate_volts", 5, "V", 5.0))
    unknowns = ("This MOSFET's own threshold is not known: it differs from one MOSFET of a type to the next by volts.",
                "It has no body diode: current pushed backwards from source to drain is not modelled.",
                "It does not warm up: its resistance stays the same however much heat it makes.")

    def params(self):
        return {"threshold": self.threshold, "gain": self.gain}

    def repath_model(self):
        return {"channel": "n", "vto": self.threshold, "kp": self.gain, "lambda": 0.0, "w": 1.0, "l": 1.0}

    def dc_paths(self):
        d, g, s = self.nodes
        return [(d, s)]                                # the gate is insulated: a gate joined to nothing floats

    def report(self, sol):
        """``volts``: drain to source; ``amps``: into the drain; ``gate_volts``: gate to source."""
        d, g, s = self.nodes
        vds = _voltage(sol, d, s)
        i = self._measured(sol)
        return {"volts": vds, "amps": i, "gate_volts": _voltage(sol, g, s), "watts": vds * i}


@dataclass
class Regulator(_RepathOnly):
    """A linear voltage regulator (7805-like): holds ``out`` at ``volts`` above ``gnd`` while ``in`` is at least
    ``dropout`` higher, by burning the difference as heat. Inside: a reference, an error amplifier and a pass NPN."""
    volts: float = 5.0
    dropout: float = 2.0                               # volts: how far above ``volts`` the input must be
    quiescent: float = 0.005                           # amps: what it draws for itself, from in to gnd
    kind = "regulator"
    terminals = ("in", "gnd", "out")
    fidelity = "simplified"
    assumptions = ("Made of Repath's parts: a fixed reference, an error amplifier (gain 100000) and a pass NPN (gain "
                   "100). Below the dropout the output follows the input down; no current limit, no thermal "
                   "shutdown and no reverse protection.")
    rating: Rating = field(default_factory=lambda: Rating(max_current=1.0, max_power=1.5,
                                                         source="a 7805 in TO-220 without a heatsink"))
    units = {"volts": ("V", "output voltage"), "dropout": ("V", "dropout voltage"),
             "quiescent": ("A", "quiescent current")}
    sources = {"volts": ("typical", "a 7805"), "dropout": ("datasheet", "7805 datasheet: 2 V typical at 1 A"),
               "quiescent": ("datasheet", "7805 datasheet: 5 mA typical")}
    model_values = (("amp_gain", 100000, "", 1e5), ("pass_gain", 100, "", 100.0))
    unknowns = ("It does not limit its current or shut down when hot, as a real one does: the warnings say when it "
                "would.",
                "How well it holds its output when the load jumps quickly is not known: the model has no "
                "capacitors inside.")

    def params(self):
        return {"volts": self.volts, "dropout": self.dropout, "quiescent": self.quiescent}

    def dc_paths(self):
        i, g, o = self.nodes
        return [(i, g), (i, o), (o, g)]

    def report(self, sol):
        """``volts``: out to gnd; ``amps``: out of ``out``; ``in_amps``: into ``in``; ``watts``: the heat it makes."""
        i, g, o = self.nodes
        vin, vout = _voltage(sol, i, g), _voltage(sol, o, g)
        iout, iin = self._measured(sol, ":out"), self._measured(sol, ":in")
        return {"volts": vout, "amps": iout, "in_volts": vin, "in_amps": iin, "watts": vin * iin - vout * iout}



# --- parts for projects (FC-S-035, CIR-5): the three the project catalogue says unlock the most --------------------------
@dataclass
class Piezo(Capacitor):
    """A passive piezo buzzer (a 27 mm disc): electrically a small capacitor. Driven by a tone (a square wave), it
    clicks at every edge, so it sounds at the tone's frequency. The sound itself is not modelled."""
    farads: float = 20e-9
    kind = "piezo"
    fidelity = "simplified"
    assumptions = ("A piezo disc taken as its capacitance alone, as Repath solves a capacitor: each edge of a tone "
                   "charges or empties it in a fraction of a microsecond. How loud it is, and its resonance, are not "
                   "modelled.")
    units = {"farads": ("F", "capacitance"), "start_volts": ("V", "voltage at the start")}
    sources = {"farads": ("datasheet", "a 27 mm piezo disc (Murata 7BB-27-4: 20 nF)"),
               "start_volts": ("ideal", "funground's default: empty")}
    model_values = ()
    rating: Rating = field(default_factory=Rating)
    unknowns = ("How loud it is not known: only the current that drives it.",
                "Its resonance is not modelled, so every frequency sounds the same to the model.")


SERVO_AMPS = {"idle": 0.010, "moving": 0.250, "stalled": 0.650}   # an SG90 micro servo at 5 V, as commonly measured
SERVO_SIGNAL_OHMS = 10000.0      # ohms: the signal input, from signal to gnd (assumed)
SERVO_PULSE = (544e-6, 2400e-6)  # seconds: the pulse for 0 and 180 degrees, as Arduino's Servo library sends them


@dataclass
class Servo(_RepathOnly):
    """A hobby servo (SG90-like) as a load: what it draws from its supply while ``load`` is "idle", "moving" or
    "stalled", and a signal input. The angle it is told comes from the pulses on its signal (``servo_write``)."""
    load: str = "moving"
    kind = "servo"
    terminals = ("plus", "gnd", "signal")
    fidelity = "typical"
    assumptions = ("Its supply current as one figure for each state, at 5 V: 10 mA idle, 250 mA moving, 650 mA "
                   "stalled (an SG90 as commonly measured, not a datasheet), falling away as its supply falls "
                   "towards nothing. Its signal input is taken as 10 kilohms to gnd. The motor, its speed and its torque are "
                   "not modelled.")
    rating: Rating = field(default_factory=Rating)
    units = {"load": ("", "what it is doing: idle, moving or stalled")}
    sources = {"load": ("typical", "funground's default: moving")}
    model_values = (("idle_amps", 10, "mA", SERVO_AMPS["idle"]), ("moving_amps", 250, "mA", SERVO_AMPS["moving"]),
                    ("stalled_amps", 650, "mA", SERVO_AMPS["stalled"]), ("supply_volts", 5, "V", 5.0),
                    ("signal_ohms", 10, "kΩ", SERVO_SIGNAL_OHMS))
    unknowns = ("This servo's own currents are not known: they differ between makers and with the load on its arm.",
                "The bursts of current a moving servo really draws are not modelled: only their level.")

    def __post_init__(self):
        if self.load not in SERVO_AMPS:
            raise ValueError("a servo's load is idle, moving or stalled, not %r" % (self.load,))

    @property
    def amps_drawn(self):
        return SERVO_AMPS[self.load]

    def params(self):
        return {"load": self.load}

    def dc_paths(self):
        plus, gnd, signal = self.nodes
        return [(plus, gnd), (signal, gnd)]

    def report(self, sol):
        """``volts``: plus to gnd; ``amps``: drawn into plus; ``signal_volts``: signal to gnd."""
        plus, gnd, signal = self.nodes
        v = _voltage(sol, plus, gnd)
        i = self._measured(sol)
        return {"volts": v, "amps": i, "signal_volts": _voltage(sol, signal, gnd), "watts": v * i}


def servo_angle(pin):
    """The angle a pin's pulses tell a servo, in degrees, or None when they are not servo pulses (50 Hz)."""
    if pin is None or pin.duty is None or abs(pin.hertz - 50.0) > 1.0:
        return None
    low, high = SERVO_PULSE
    width = pin.duty / pin.hertz
    return max(0.0, min(180.0, (width - low) / (high - low) * 180.0))


TMP36_RANGE = (2.7, 5.5)         # volts: the supply it works from (datasheet)


@dataclass
class TMP36(_RepathOnly):
    """A TMP36 temperature sensor: its output is 0.5 V plus 10 mV for every degree Celsius, from -40 to 125 °C, while
    its supply is between 2.7 and 5.5 V."""
    celsius: float = 25.0
    kind = "tmp36"
    terminals = ("vs", "out", "gnd")
    fidelity = "typical"
    assumptions = ("The datasheet's line, 0.5 V at 0 °C and 10 mV per degree, held at its output by an amplifier "
                   "powered from its supply (so what the output gives is drawn from vs, and the output cannot rise "
                   "above vs), drawing 50 microamps for itself. It answers at once, with no error and no "
                   "self-heating. Below its supply's 2.7 V it would not work: that is reported, not modelled.")
    rating: Rating = field(default_factory=lambda: Rating(source="TMP36 datasheet: 2.7 to 5.5 V supply",
                                                         label="datasheet"))
    units = {"celsius": ("°C", "temperature")}
    sources = {"celsius": ("typical", "funground's default: a room")}
    model_values = (("offset_volts", 0.5, "V", 0.5), ("zero_celsius", 0, "°C", 0.0), ("per_degree", 10, "mV", 0.010),
                    ("supply_amps", 50, "µA", 50e-6),
                    ("min_supply", 2.7, "V", TMP36_RANGE[0]))
    unknowns = ("Its accuracy is not modelled: a real one reads a degree or two off.",
                "How much current its output can give is not known: the model gives whatever the load takes.",
                "It warms itself a little and follows the air slowly; the model does neither.")

    @property
    def out_volts(self):
        return 0.5 + 0.010 * self.celsius

    def params(self):
        return {"celsius": self.celsius}

    def dc_paths(self):
        vs, out, gnd = self.nodes
        return [(vs, gnd), (out, gnd)]

    def report(self, sol):
        """``volts``: out to gnd; ``amps``: drawn into vs; ``supply_volts``: vs to gnd; ``out_amps``: out of out."""
        vs, out, gnd = self.nodes
        vsup = _voltage(sol, vs, gnd)
        i, iout = self._measured(sol), self._measured(sol, ":out")
        return {"volts": _voltage(sol, out, gnd), "amps": i, "supply_volts": vsup, "out_amps": iout,
                "watts": vsup * i}


SOUND_METRES_PER_SECOND = 343.0  # in air at 20 °C
ULTRASONIC = {"supply_amps": 0.015, "trigger_seconds": 10e-6, "no_echo_seconds": 0.038, "range_cm": (2.0, 400.0),
              "trig_ohms": 10000.0, "min_supply": 4.5}


@dataclass
class Ultrasonic(_RepathOnly):
    """An HC-SR04 ultrasonic distance sensor. A HIGH pulse of at least 10 µs on ``trig`` makes it send a burst of
    sound; ``echo`` then goes HIGH for as long as the sound takes to reach the nearest thing and come back.
    ``distance_cm`` is where that thing is; None means nothing in range (the echo then lasts 38 ms)."""
    distance_cm: float | None = 100.0
    kind = "hcsr04"
    terminals = ("vcc", "trig", "echo", "gnd")
    fidelity = "simplified"
    assumptions = ("Sound at 343 m/s (air at 20 °C), so the echo lasts 58 µs for every centimetre; 38 ms when "
                   "nothing is in its range of 2 to 400 cm. It draws 15 mA, its trig input is 10 kilohms to gnd "
                   "(assumed), and its echo is driven to its own supply when HIGH. It needs 4.5 V or more and a trig "
                   "pulse of 10 µs or more. The sound's spread, angle and what it bounces off are not modelled.")
    rating: Rating = field(default_factory=Rating)
    units = {"distance_cm": ("cm", "distance to the nearest thing")}
    sources = {"distance_cm": ("typical", "funground's default: a metre away")}
    model_values = (("sound_speed", 343, "m/s", SOUND_METRES_PER_SECOND), ("air_celsius", 20, "°C", 20.0),
                    ("per_cm", 58, "µs", 2 * 0.01 / SOUND_METRES_PER_SECOND),
                    ("no_echo", 38, "ms", ULTRASONIC["no_echo_seconds"]), ("min_cm", 2, "cm", 2.0),
                    ("max_cm", 400, "cm", 400.0), ("supply_amps", 15, "mA", ULTRASONIC["supply_amps"]),
                    ("trig_ohms", 10, "kΩ", ULTRASONIC["trig_ohms"]),
                    ("min_supply", 4.5, "V", ULTRASONIC["min_supply"]),
                    ("trigger", 10, "µs", ULTRASONIC["trigger_seconds"]))
    unknowns = ("Soft or angled things that send little sound back are not modelled: every echo comes back.",
                "The speed of sound changes with the air's temperature; the model keeps it fixed.")

    def __post_init__(self):
        self.echoing = False                           # True while its echo is HIGH (the board's pulse_in sets it)

    def params(self):
        return {"distance_cm": self.distance_cm}

    def state(self):
        return self.echoing

    def echo_seconds(self):
        """How long the echo stays HIGH: there and back at the speed of sound, or 38 ms with nothing in range."""
        low, high = ULTRASONIC["range_cm"]
        if self.distance_cm is None or not low <= self.distance_cm <= high:
            return ULTRASONIC["no_echo_seconds"]
        return 2 * self.distance_cm / 100.0 / SOUND_METRES_PER_SECOND

    def dc_paths(self):
        vcc, trig, echo, gnd = self.nodes
        return [(vcc, gnd), (trig, gnd), (echo, gnd)]

    def report(self, sol):
        """``volts``: vcc to gnd; ``amps``: drawn into vcc; ``echo_volts``: echo to gnd."""
        vcc, trig, echo, gnd = self.nodes
        v = _voltage(sol, vcc, gnd)
        i = self._measured(sol)
        return {"volts": v, "amps": i, "echo_volts": _voltage(sol, echo, gnd), "watts": v * i}


COILS = (Inductor, Motor, Relay)  # parts that carry a current from one moment to the next (FC-S-040 to 042)



NPN_MODELS = {"2N3904": NPN, "2N2222": NPN2N2222, "TIP120": Darlington}   # c.npn(..., model=...)
DIODE_MODELS = {"1N4148": Diode, "1N4007": Rectifier}                     # c.diode(..., model=...)


KINDS = {cls.kind: cls for cls in (Resistor, Switch, Potentiometer, LightSensor, VoltageSource, Diode, LED,
                                   Capacitor, NPN, NMOS, Regulator, Piezo, Servo, TMP36, Ultrasonic, SoilProbe,
                                   MotionSensor, SoundSensor, Rectifier, Inductor, Motor, Relay, NPN2N2222,
                                   Darlington)}
