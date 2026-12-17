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
    button: on the bench it is closed only while it is held down.

    ``bounce_ms`` above 0 makes its contact bounce (FC-S-063): each time ``closed`` changes, the contact touches at
    once, then breaks and makes again a few times over the next ``bounce_ms`` of the circuit's time before it settles,
    as a real switch's metal springs back. The pattern is fixed by its name, its ``seed`` and how many times it has
    changed, so a run repeats. ``contact`` is what the contact does now; ``closed`` stays what the hand did. The board
    moves time on to each break and make (``Nano.advance``), so a counter on it sees every one."""
    closed: bool = False
    momentary: bool = False
    on_ohms: float = 0.01
    bounce_ms: float = 0.0
    seed: int = 0
    kind = "switch"
    terminals = ("a", "b")
    fidelity = "simplified"
    units = {"closed": ("", "closed"), "momentary": ("", "a push button"),
             "bounce_ms": ("ms", "how long its contact bounces after each change"),
             "seed": ("", "which bounce pattern it makes")}
    sources = {"bounce_ms": ("typical", "measurements of many switches (Ganssle, A Guide to Debouncing): most stop "
                                        "bouncing within a few milliseconds, some take far longer"),
               "seed": ("typical", "funground's default: any seed is as likely as any other")}
    model_values = (("on_ohms", 0.01, "Ω", 0.01),)
    unknowns = ("How much current its contacts can take is not known.",)

    def __post_init__(self):
        self.contact = self.closed                     # what the contact does now (it differs while bouncing)
        self._lever = self.closed                      # what the hand had done when the bounce was last planned
        self._flips = []                               # the circuit times its contact will break or make, in order
        self._changes = 0

    @property
    def assumptions(self):
        if self.bounce_ms > 0:
            return ("Closed is 0.01 ohms, open is a 1e12 ohm leak. When it is pressed or let go, its contact touches "
                    "at once, then breaks and makes again a few times before it settles, in a pattern fixed by its "
                    "name and seed; how long that lasts is bounce_ms.")
        return "Closed is 0.01 ohms, open is a 1e12 ohm leak; it never bounces."

    def params(self):
        out = {"closed": self.closed, "momentary": self.momentary}
        if self.bounce_ms > 0:
            out.update(bounce_ms=self.bounce_ms, seed=self.seed)
        return out

    def state(self):
        return self.conducting if self.bounce_ms > 0 else None

    # --- its contact -------------------------------------------------------------------------------------------------
    @property
    def conducting(self):
        """Whether current can flow through it now: its contact while it bounces, else what the hand did."""
        if self.bounce_ms <= 0 or self.closed != self._lever:
            return self.closed                         # a change not yet followed: the contact has just touched
        return self.contact

    def follow(self, now):
        """The hand changed it since the last call: plan the bounce that starts at circuit time ``now``."""
        if self.bounce_ms <= 0 or self.closed == self._lever:
            return
        self._lever = self.contact = self.closed
        noise = random.Random("%s %d %d" % (self.name, self.seed, self._changes))
        self._changes += 1
        breaks = noise.randint(2, 6)                   # each a break and a make: it ends as the hand left it
        span = self.bounce_ms / 1000.0
        times = sorted(noise.uniform(0.02, 1.0) * span for _ in range(2 * breaks))
        self._flips = [now + t for t in times]

    def next_flip(self, now):
        """The circuit time of its next break or make after ``now``, or None when it has settled."""
        later = [t for t in self._flips if t > now + 1e-12]
        return later[0] if later else None

    def flip_due(self, now):
        """Make every break or make due by ``now``. True if its contact changed."""
        before = self.contact
        while self._flips and self._flips[0] <= now + 1e-12:
            self._flips.pop(0)
            self.contact = not self.contact
        return self.contact != before

    def record_unknowns(self):
        if self.bounce_ms > 0:
            return self.unknowns + ("Each real switch bounces its own way, and more as it wears: the number of "
                                    "bounces and when each comes are made up here, within bounce_ms.",)
        return self.unknowns

    @property
    def bouncing(self):
        return bool(self._flips)

    # --- the circuit -------------------------------------------------------------------------------------------------
    def stamp(self, s, x, t):
        s.conductance(self.nodes[0], self.nodes[1], 1.0 / self.on_ohms if self.conducting else GMIN)

    def dc_paths(self):
        return [self.nodes] if self.conducting else []

    def report(self, sol):
        v = _voltage(sol, *self.nodes)
        i = v / self.on_ohms if self.conducting else v * GMIN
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
class Segment(LED):
    """One segment of a seven-segment display: an LED shaped as a bar (or the dot). ``display.FourDigitDisplay`` adds
    32 of them, one for each of the eight segments (a to g and the dot, dp) of each of four digits. Every segment of a
    digit shares one end (the digit's common pin); each segment letter is joined across the four digits (its segment
    pin). So twelve pins reach 32 lights, and only one digit can show its own pattern at a time: multiplexing."""
    display: str = "display"
    digit: int = 1
    segment: str = "a"
    common: str = "cathode"
    kind = "segment"
    assumptions = ("Each segment is an LED like any other: Shockley's law with n = 2, fitted to drop its colour's "
                   "forward voltage at 10 mA. Held backwards (its digit off, its segment pin on), as a multiplexed "
                   "display does most of the time, it is not warned about. The display's glow is each segment's current "
                   "averaged over the last 200 ms, the share of time it is lit included; a digit lit fewer than 60 "
                   "times a second is said to flicker.")
    rating: Rating = field(default_factory=lambda: Rating(max_current=0.020, absolute_current=0.030,
                                                         source="a typical 0.56-inch display's segment, held on"))
    units = {**LED.units, "display": ("", "the display it is part of"), "digit": ("", "its digit, from the left"),
             "segment": ("", "its segment: a to g, or dp for the dot"),
             "common": ("", "which end its digit's segments share: cathode or anode")}
    sources = {"color": ("typical", "funground's default"),
               "forward_volts": ("typical", "a typical LED of its colour")}
    model_values = (("emission", 2, "", 2.0), ("fit_amps", 10, "mA", 0.010), ("glow_seconds", 200, "ms", 0.2),
                    ("flicker_hertz", 60, "", 60.0))
    unknowns = ("How much current it takes in short pulses is not known: only its steady rating is checked, though "
                "multiplexed displays are often driven harder for a short time.",
                "The most voltage it takes backwards is not known.",
                "How bright it looks is not known in light units: only its average share of the rated current.",
                "Writing a pin takes no time here, so the faint ghost of the next digit that a real display shows "
                "when its segments change before its digits does not appear.")

    def params(self):
        return {**super().params(), "display": self.display, "digit": self.digit, "segment": self.segment,
                "common": self.common}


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
# How its arm moves (FC-S-060's motion, folded into this servo): it turns towards the angle its pulses ask for.
SERVO = {
    "degrees_per_second": 600.0,  # typical: an SG90, 0.1 s for 60 degrees at 4.8 V
    "min_volts": 4.0,             # assumed: below this an SG90 (rated 4.8 V) does not turn
}


@dataclass
class Servo(_RepathOnly):
    """A hobby servo (SG90-like) as a load: what it draws from its supply while ``load`` is "idle", "moving" or
    "stalled", and a signal input. The angle it is told comes from the pulses on its signal (``servo_write``).

    Its arm (``angle``) turns towards that angle as the board's time goes on (``watch``, which the board calls), and
    its load follows: "moving" while it turns, "idle" when it is there. A "stalled" servo stays stalled."""
    load: str = "moving"
    angle: float = 90.0
    kind = "servo"
    terminals = ("plus", "gnd", "signal")
    fidelity = "typical"
    assumptions = ("Its supply current as one figure for each state, at 5 V: 10 mA idle, 250 mA moving, 650 mA "
                   "stalled (an SG90 as commonly measured, not a datasheet), falling away as its supply falls "
                   "towards nothing. Its signal input is taken as 10 kilohms to gnd. Its arm turns at 600 degrees a "
                   "second towards the angle its pulses ask for, and not at all with its supply under 4 V or without "
                   "pulses. Its torque is not modelled.")
    rating: Rating = field(default_factory=Rating)
    units = {"load": ("", "what it is doing: idle, moving or stalled"), "angle": ("°", "where its arm is")}
    sources = {"load": ("typical", "funground's default: moving"),
               "angle": ("ideal", "funground's default: half way")}
    model_values = (("idle_amps", 10, "mA", SERVO_AMPS["idle"]), ("moving_amps", 250, "mA", SERVO_AMPS["moving"]),
                    ("stalled_amps", 650, "mA", SERVO_AMPS["stalled"]), ("supply_volts", 5, "V", 5.0),
                    ("signal_ohms", 10, "kΩ", SERVO_SIGNAL_OHMS),
                    ("degrees_per_second", 600, "", SERVO["degrees_per_second"]),
                    ("min_volts", 4, "V", SERVO["min_volts"]))
    unknowns = ("This servo's own currents are not known: they differ between makers and with the load on its arm.",
                "The bursts of current a moving servo really draws are not modelled: only their level.",
                "How much its arm is loaded is not known: a door bolt slows it and makes it draw more.")

    def __post_init__(self):
        if self.load not in SERVO_AMPS:
            raise ValueError("a servo's load is idle, moving or stalled, not %r" % (self.load,))
        self.angle = float(self.angle)
        self.moving = False
        self.target = None

    @property
    def amps_drawn(self):
        return SERVO_AMPS[self.load]

    def params(self):
        return {"load": self.load, "angle": self.angle}

    def dc_paths(self):
        plus, gnd, signal = self.nodes
        return [(plus, gnd), (signal, gnd)]

    def report(self, sol):
        """``volts``: plus to gnd; ``amps``: drawn into plus; ``signal_volts``: signal to gnd."""
        plus, gnd, signal = self.nodes
        v = _voltage(sol, plus, gnd)
        i = self._measured(sol)
        return {"volts": v, "amps": i, "signal_volts": _voltage(sol, signal, gnd), "watts": v * i}

    def asked(self, circuit):
        """The angle its signal's pulses ask for, or None when no servo pulses come."""
        pins = [p for p in circuit.parts if getattr(p, "kind", "") == "pin" and p.nodes[0] == self.nodes[2]]
        return servo_angle(pins[0]) if pins and pins[0].mode == "output" else None

    def watch(self, result, seconds):
        """The circuit stayed as ``result`` for ``seconds``: turn towards the asked angle (the board calls this)."""
        self.target = self.asked(result.circuit)
        powered = result.ok and _voltage(result.solution, self.nodes[0], self.nodes[1]) >= SERVO["min_volts"]
        if self.target is None or not powered or abs(self.target - self.angle) < 1e-9:
            self.moving = False
        else:
            self.moving = True
            step = SERVO["degrees_per_second"] * seconds
            gap = self.target - self.angle
            self.angle = self.target if abs(gap) <= step else self.angle + math.copysign(step, gap)
        if self.load != "stalled":
            self.load = "moving" if self.moving else "idle"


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


class _I2cModule(Part):
    """A module with an I2C chip on it (FC-S-043): four pins, VCC, GND, SDA and SCL. On the circuit, its own draw
    (``supply_ohms``) and its pull-ups (``pullup_ohms``) from SDA and SCL to VCC. On the bus, ``registers`` and a
    pointer: a write's first byte sets the pointer, the rest are written from there, and reads and writes move it on,
    wrapping after the last. Subclasses give ``read_register`` and ``write_register``, and ``address``."""
    terminals = ("vcc", "gnd", "sda", "scl")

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

    def read_register(self, register, circuit_time):
        return self.registers[register]

    def write_register(self, register, byte, circuit_time):
        self.registers[register] = byte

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


DS3231 = {"pullup_ohms": 4700.0, "supply_ohms": 45000.0, "celsius": 25.0}  # FC-S-043: a ZS-042 module, at 5 V


def _bcd(n):
    return ((n // 10) << 4) | (n % 10)


def _from_bcd(b):
    return (b >> 4) * 10 + (b & 0x0F)


@dataclass
class RealTimeClock(_I2cModule):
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


MPU6050 = {"pullup_ohms": 2200.0, "supply_ohms": 1250.0, "celsius": 25.0}  # FC-S-044: a GY-521 module, at 5 V
ACCEL_LSB_PER_G = (16384, 8192, 4096, 2048)            # register 0x1C's AFS_SEL: ±2, 4, 8 and 16 g
GYRO_LSB_PER_DPS = (131.0, 65.5, 32.8, 16.4)           # register 0x1B's FS_SEL: ±250, 500, 1000 and 2000 °/s


@dataclass
class MotionSensor6050(_I2cModule):
    """An MPU-6050 motion sensor module (the GY-521 kind): an accelerometer, which feels gravity and so how the board
    is tilted, and a gyroscope, which feels how fast it is turning. It answers over I2C at address 0x68 (0x69 with
    its AD0 pin HIGH: ``ad0``). It wakes up asleep: a program writes 0 to its register 0x6B first. FC-S-044 (CIR-5).

    ``pitch`` and ``roll`` (degrees) tilt it; ``turn`` (degrees a second about x, y and z) turns it. Lying flat and
    still, it feels 1 g straight up its z axis and no turning."""
    pitch: float = 0.0                                 # nose up, about its y axis
    roll: float = 0.0                                  # right side down, about its x axis
    turn_x: float = 0.0                                # degrees a second about its x axis (also ``turn``, all three)
    turn_y: float = 0.0
    turn_z: float = 0.0
    celsius: float = MPU6050["celsius"]
    ad0: bool = False
    pullup_ohms: float = MPU6050["pullup_ohms"]
    supply_ohms: float = MPU6050["supply_ohms"]
    min_volts = 3.0                                    # the module's regulator needs about this much on VCC
    kind = "mpu6050"
    model_name = "MPU-6050"
    fidelity = "simplified"
    assumptions = ("Simplified: a register-level I2C device. Its accelerometer reads gravity alone, from ``pitch`` and "
                   "``roll``, and its gyroscope reads ``turn_x``, ``turn_y`` and ``turn_z`` exactly: no noise, no offset (bias), no drift, and "
                   "nothing from moving it about, only from tilting and turning it. Its full scales follow registers "
                   "0x1B and 0x1C (16384 counts per g at 2 g, 131 per degree a second at 250). It wakes up asleep "
                   "(0x40 in register 0x6B), reading zeros until a program clears that. Its filters, sample rate, "
                   "interrupts, FIFO and motion processor are not modelled: their registers keep what is written. The "
                   "module's 2.2 kilohm pull-ups and its draw (1.25 kilohms, about 4 mA at 5 V) are on the circuit.")
    units = {"pitch": ("°", "tilt nose up"), "roll": ("°", "tilt right side down"),
             "turn_x": ("°/s", "turning about x"), "turn_y": ("°/s", "turning about y"),
             "turn_z": ("°/s", "turning about z"), "celsius": ("°C", "temperature it reports"),
             "ad0": ("", "AD0 pin HIGH (address 0x69)"), "pullup_ohms": ("Ω", "pull-ups on SDA and SCL"),
             "supply_ohms": ("Ω", "its own draw, as a resistance")}
    sources = {"pitch": ("ideal", "funground's default: lying flat"), "roll": ("ideal", "funground's default: flat"),
               "turn_x": ("ideal", "funground's default: still"), "turn_y": ("ideal", "funground's default: still"),
               "turn_z": ("ideal", "funground's default: still"), "celsius": ("typical", "funground's default: a room"),
               "ad0": ("typical", "a GY-521's AD0 pulled LOW on the board"),
               "pullup_ohms": ("typical", "a GY-521 module's pull-ups (assumed)"),
               "supply_ohms": ("datasheet", "MPU-6050 datasheet: 3.9 mA with both sensors on, at 5 V")}
    model_values = (("address", 0x68, "", 0x68), ("address_ad0", 0x69, "", 0x69), ("wake_register", 0x6B, "", 0x6B),
                    ("sleep", 0x40, "", 0x40), ("accel_config", 0x1C, "", 0x1C), ("gyro_config", 0x1B, "", 0x1B),
                    ("accel_lsb", 16384, "", 16384.0), ("gyro_lsb", 131, "", 131.0), ("accel_range", 2, "g", 2.0),
                    ("gyro_range", 250, "°/s", 250.0), ("min_volts", 3, "V", 3.0), ("one_g", 1, "g", 1.0),
                    ("pullup_ohms", 2.2, "kΩ", MPU6050["pullup_ohms"]), ("supply_ohms", 1.25, "kΩ", 1250.0),
                    ("draw", 4, "mA", 4e-3), ("datasheet_draw", 3.9, "mA", 3.9e-3), ("supply", 5, "V", 5.0),
                    ("who_am_i", 0x75, "", 0x75))
    unknowns = ("Its noise and its offsets (bias) are not modelled: a real one reads a little off, and differently "
                "every time, so programs calibrate it.",
                "Moving it without tilting it (shaking, a car braking) is not modelled: it feels gravity only.")

    def __post_init__(self):
        self.pointer = 0
        self._reset()

    def _reset(self):
        self.registers = [0] * 0x76
        self.registers[0x6B] = 0x40                    # PWR_MGMT_1 at power-up: asleep
        self.registers[0x75] = 0x68                    # WHO_AM_I: always 0x68, whatever AD0 says

    @property
    def address(self):
        return 0x69 if self.ad0 else 0x68

    def params(self):
        return {"pitch": self.pitch, "roll": self.roll, "turn_x": self.turn_x, "turn_y": self.turn_y,
                "turn_z": self.turn_z, "celsius": self.celsius, "ad0": self.ad0}

    @property
    def turn(self):
        """Its turning about x, y and z, degrees a second, as one tuple (set all three at once)."""
        return (self.turn_x, self.turn_y, self.turn_z)

    @turn.setter
    def turn(self, value):
        self.turn_x, self.turn_y, self.turn_z = (float(v) for v in value)

    @property
    def asleep(self):
        return bool(self.registers[0x6B] & 0x40)

    def raw(self):
        """The fourteen measurement registers 0x3B to 0x48 as seven signed numbers: acceleration x, y, z, temperature,
        turning x, y, z, each as the chip would count it now (all zero while it sleeps)."""
        if self.asleep:
            return [0] * 7
        th, ph = math.radians(self.pitch), math.radians(self.roll)
        g = (-math.sin(th), math.sin(ph) * math.cos(th), math.cos(ph) * math.cos(th))   # gravity, in g, along x, y, z
        a_lsb = ACCEL_LSB_PER_G[(self.registers[0x1C] >> 3) & 3]
        w_lsb = GYRO_LSB_PER_DPS[(self.registers[0x1B] >> 3) & 3]
        temp = (self.celsius - 36.53) * 340                # its datasheet: °C = counts / 340 + 36.53

        def count(x):
            return max(-32768, min(32767, int(round(x))))
        return [count(v * a_lsb) for v in g] + [count(temp)] + [count(w * w_lsb) for w in self.turn]

    def read_register(self, register, circuit_time):
        if 0x3B <= register <= 0x48:
            value = self.raw()[(register - 0x3B) // 2] & 0xFFFF
            return value >> 8 if (register - 0x3B) % 2 == 0 else value & 0xFF
        return self.registers[register]

    def write_register(self, register, byte, circuit_time):
        if register == 0x75 or 0x3B <= register <= 0x48:
            return                                     # read-only
        if register == 0x6B and byte & 0x80:           # DEVICE_RESET: every register back to its power-up value
            self._reset()
            return
        self.registers[register] = byte


SSD1306 = {"pullup_ohms": 4700.0, "supply_ohms": 500.0}  # FC-S-045: a 0.96 inch 128x64 I2C module, at 5 V
OLED_WIDTH, OLED_HEIGHT = 128, 64
OLED_ARGS = {0x81: 1, 0x20: 1, 0x21: 2, 0x22: 2, 0x8D: 1, 0xA8: 1, 0xD3: 1, 0xD5: 1, 0xD9: 1, 0xDA: 1, 0xDB: 1,
             0xA3: 2, 0x26: 6, 0x27: 6, 0x29: 5, 0x2A: 5}       # commands that take bytes after them, and how many


@dataclass
class OledDisplay(_I2cModule):
    """An SSD1306 OLED display module, 128 by 64 pixels (the 0.96 inch kind with four pins): a chip with a picture
    memory of 8 pages, each 128 columns of one byte, every byte eight pixels one above the other (bit 0 at the top).
    It answers over I2C at 0x3C (0x3D with its address jumper moved: ``sa0``). FC-S-045 (CIR-5).

    Every write starts with a control byte: 0x00 means commands follow, 0x40 means picture bytes follow (0x80 and 0xC0:
    just one of them, then another control byte). It starts dark: its display off and its charge pump (the circuit
    that makes the panel's high voltage) off, so a program sends 0x8D, 0x14 and then 0xAF."""
    sa0: bool = False
    pullup_ohms: float = SSD1306["pullup_ohms"]
    supply_ohms: float = SSD1306["supply_ohms"]
    min_volts = 3.0                                    # the module's regulator needs about this much on VCC
    kind = "ssd1306"
    model_name = "SSD1306"
    fidelity = "simplified"
    assumptions = ("Simplified: a command-level I2C device, at address 0x3C, with a 128 by 64 picture memory. Its "
                   "display on and off, charge pump, addressing modes (page, horizontal and vertical), column and "
                   "page ranges, invert, all-on, and its two mirrorings are modelled; the screen shows column 0 at "
                   "the left and page 0 at the top once a program mirrors both (0xA1 and 0xC8), as most libraries "
                   "do, and upside down without. Contrast, start line, offset, multiplex, timing, scrolling and "
                   "the other settings are kept but change nothing on the screen. Its memory at power-up is a "
                   "fixed pattern of noise, as a real one's is never clean. The module's 4.7 kilohm pull-ups and "
                   "its draw (500 ohms, 10 mA at 5 V, whatever is lit) are on the circuit.")
    units = {"sa0": ("", "address jumper moved (address 0x3D)"), "pullup_ohms": ("Ω", "pull-ups on SDA and SCL"),
             "supply_ohms": ("Ω", "its own draw, as a resistance")}
    sources = {"sa0": ("typical", "a module's address jumper as it comes"),
               "pullup_ohms": ("typical", "a 0.96 inch module's pull-ups (assumed)"),
               "supply_ohms": ("typical", "about 10 mA at 5 V with part of its screen lit (assumed)")}
    model_values = (("address", 0x3C, "", 0x3C), ("width", 128, "pixels", 128.0), ("height", 64, "pixels", 64.0),
                    ("address_sa0", 0x3D, "", 0x3D), ("mirror_x", 0xA1, "", 0xA1), ("mirror_y", 0xC8, "", 0xC8), ("column", 0, "", 0.0),
                    ("pullup_ohms", 4.7, "kΩ", SSD1306["pullup_ohms"]), ("supply_ohms", 500, "Ω", 500.0),
                    ("draw", 10, "mA", 10e-3), ("supply", 5, "V", 5.0))
    unknowns = ("How bright it is, and how its draw rises with every pixel lit, are not modelled.",
                "A real panel fades where it has been lit for a long time (burn-in); this one never does.")

    def __post_init__(self):
        self.pointer = 0
        self._reset()

    def _reset(self):
        noise = random.Random(1306)
        self.ram = [[noise.getrandbits(8) for _ in range(OLED_WIDTH)] for _ in range(OLED_HEIGHT // 8)]
        self.on, self.pump, self.invert, self.all_on = False, False, False, False
        self.mirror_x, self.mirror_y = False, False   # 0xA1 and 0xC8
        self.contrast, self.mode = 0x7F, 2             # page addressing, as it starts
        self.columns, self.pages = (0, OLED_WIDTH - 1), (0, OLED_HEIGHT // 8 - 1)
        self.column, self.page = 0, 0
        self.settings = {}                             # every other command it was sent, with its bytes: kept only
        self._pending = []                             # a command still waiting for its bytes (they can come later)

    @property
    def address(self):
        return 0x3D if self.sa0 else 0x3C

    def params(self):
        return {"sa0": self.sa0}

    @property
    def dark(self):
        """Why nothing shows, in words, or "" if it is showing its memory."""
        if not self.on:
            return "its display is off, as it starts (0xAF turns it on)"
        if not self.pump:
            return "its charge pump is off, so the panel has no high voltage (0x8D, 0x14 turns it on)"
        return ""

    # --- the bus ---------------------------------------------------------------------------------------------------
    def i2c_write(self, data, circuit_time):
        """A write transfer: a control byte, then commands (0x00) or picture bytes (0x40); with its top bit set (0x80,
        0xC0), just one byte follows and then another control byte."""
        i = 0
        while i < len(data):
            control = data[i]
            i += 1
            handle = self._data if control & 0x40 else self._command
            if control & 0x80:
                if i < len(data):
                    handle(data[i])
                    i += 1
            else:
                for byte in data[i:]:
                    handle(byte)
                return

    def i2c_read(self, count, circuit_time):
        """Its status byte, again and again: bit 6 set while its display is off."""
        return [0x40 if not self.on else 0x00] * count

    def _command(self, byte):
        if self._pending:
            self._pending.append(byte)
            if len(self._pending) > OLED_ARGS[self._pending[0]]:
                self._apply(*self._pending)
                self._pending = []
        elif byte in OLED_ARGS:
            self._pending = [byte]
        else:
            self._apply(byte)

    def _apply(self, cmd, *args):
        if cmd in (0xAE, 0xAF):
            self.on = cmd == 0xAF
        elif cmd == 0x8D:
            self.pump = bool(args[0] & 0x04)
        elif cmd == 0x81:
            self.contrast = args[0]
        elif cmd in (0xA6, 0xA7):
            self.invert = cmd == 0xA7
        elif cmd in (0xA4, 0xA5):
            self.all_on = cmd == 0xA5
        elif cmd in (0xA0, 0xA1):
            self.mirror_x = cmd == 0xA1
        elif cmd in (0xC0, 0xC8):
            self.mirror_y = cmd == 0xC8
        elif cmd == 0x20:
            if args[0] & 3 != 3:                       # 3 is not a mode: its datasheet calls it invalid
                self.mode = args[0] & 3
        elif cmd == 0x21:
            self.columns = (args[0] & 0x7F, args[1] & 0x7F)
            self.column = self.columns[0]
        elif cmd == 0x22:
            self.pages = (args[0] & 7, args[1] & 7)
            self.page = self.pages[0]
        elif 0xB0 <= cmd <= 0xB7:                      # page addressing: which page
            self.page = cmd & 7
        elif cmd <= 0x0F:                              # page addressing: the column's low four bits
            self.column = (self.column & 0x70) | cmd
        elif 0x10 <= cmd <= 0x17:                      # ... and its high three
            self.column = (self.column & 0x0F) | ((cmd & 7) << 4)
        else:
            self.settings[cmd if not 0x40 <= cmd <= 0x7F else 0x40] = args or cmd

    def _data(self, byte):
        self.ram[self.page][self.column] = byte
        (c0, c1), (p0, p1) = self.columns, self.pages
        if self.mode == 2:                             # page: along the page, back to its start after the last column
            self.column = self.column + 1 if self.column < OLED_WIDTH - 1 else 0
        elif self.mode == 0:                           # horizontal: along, then down a page
            self.column += 1
            if self.column > c1:
                self.column = c0
                self.page = self.page + 1 if self.page < p1 else p0
        else:                                          # vertical: down, then along a column
            self.page += 1
            if self.page > p1:
                self.page = p0
                self.column = self.column + 1 if self.column < c1 else c0

    # --- the screen ------------------------------------------------------------------------------------------------
    def lit(self, x, y):
        """Whether the pixel ``x`` across (0 to 127, from the left) and ``y`` down (0 to 63) is lit now."""
        if self.dark:
            return False
        if self.all_on:
            return True
        column = x if self.mirror_x else OLED_WIDTH - 1 - x
        row = y if self.mirror_y else OLED_HEIGHT - 1 - y
        return bool((self.ram[row // 8][column] >> (row % 8)) & 1) != self.invert

    def pixels(self):
        """The screen as it looks now: 64 rows of 128 booleans, True where lit, top row first."""
        return [[self.lit(x, y) for x in range(OLED_WIDTH)] for y in range(OLED_HEIGHT)]

    def picture(self, lit="#", dark="."):
        """The screen as 64 lines of text, one character a pixel."""
        return ["".join(lit if v else dark for v in row) for row in self.pixels()]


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


DHT11 = {"pullup_ohms": 10000.0, "supply_ohms": 50000.0, "celsius": 22.0, "humidity": 45.0}  # FC-S-046, at 5 V


@dataclass
class HumiditySensor(Part):
    """A DHT11 temperature and humidity sensor, on a three-pin module (VCC, DATA, GND) with its own 10 kilohm pull-up
    on DATA (``module=False``: the bare four-pin sensor, with none). It talks on one wire, DATA, in its own way: the
    board pulls DATA LOW for 18 ms to ask, and it answers with 40 bits, five bytes: humidity (whole %, then tenths),
    temperature (whole °C, then tenths), and a checksum, the low byte of the other four added up. FC-S-046 (CIR-5).

    ``celsius`` and ``humidity`` are what it feels. It answers once it has been powered a second (``powered_at`` is
    when that began, in the circuit's time), and at most once a second."""
    celsius: float = DHT11["celsius"]
    humidity: float = DHT11["humidity"]
    module: bool = True
    powered_at: float = 0.0
    pullup_ohms: float = DHT11["pullup_ohms"]
    supply_ohms: float = DHT11["supply_ohms"]
    min_volts = 3.0                                    # its datasheet's lowest VCC
    settle_seconds = 1.0                               # after power, and between two readings
    kind = "dht11"
    terminals = ("vcc", "data", "gnd")
    fidelity = "simplified"
    assumptions = ("Simplified: a protocol-level one-wire device. It answers a read with five bytes: humidity and "
                   "temperature in whole numbers, rounded and kept in its range (20 to 90 % humidity, 0 to 50 °C), "
                   "their tenths as 0, and the checksum. It reads exactly, with none of its error (up to 5 % "
                   "humidity and 2 °C), and at once: a real one takes a while to follow a change. It does not answer "
                   "in its first second of power, nor a second read within a second of the last. A read takes the "
                   "board 23 ms of circuit time (an 18 ms start signal, then its answer). On the circuit: its standby "
                   "draw (50 kilohms, 100 µA at 5 V) and, on a module, its 10 kilohm pull-up on DATA.")
    units = {"celsius": ("°C", "temperature it feels"), "humidity": ("%", "relative humidity it feels"),
             "module": ("", "on a module, with a pull-up on DATA"), "powered_at": ("s", "circuit time it was powered")}
    sources = {"celsius": ("typical", "funground's default: a room"),
               "humidity": ("typical", "funground's default: a room"),
               "module": ("typical", "the three-pin module most kits have"),
               "powered_at": ("ideal", "funground's default: from the start")}
    model_values = (("humidity_min", 20, "%", 20.0), ("humidity_max", 90, "%", 90.0), ("celsius_min", 0, "°C", 0.0),
                    ("celsius_max", 50, "°C", 50.0), ("tenths", 0, "", 0.0), ("humidity_error", 5, "%", 5.0),
                    ("celsius_error", 2, "°C", 2.0), ("read_ms", 23, "ms", 0.023), ("start_ms", 18, "ms", 0.018),
                    ("supply_ohms", 50, "kΩ", DHT11["supply_ohms"]), ("standby", 100, "µA", 100e-6),
                    ("supply", 5, "V", 5.0), ("pullup_ohms", 10, "kΩ", DHT11["pullup_ohms"]))
    unknowns = ("Its own error, and how long it takes to follow a change, are not modelled: a real one reads a little "
                "off and lags.",
                "Some DHT11s send the temperature's tenths too; this one sends nothing there, as its datasheet says.")

    def __post_init__(self):
        self.last_read = None                          # the circuit time of its last answer

    def params(self):
        return {"celsius": self.celsius, "humidity": self.humidity, "module": self.module,
                "powered_at": self.powered_at}

    def resistors(self):
        """Its parts on the circuit, as (suffix, a, b, ohms): its draw, and the module's pull-up."""
        vcc, data, gnd = self.nodes
        out = [("supply", vcc, gnd, self.supply_ohms)]
        if self.module:
            out.append(("pullup", vcc, data, self.pullup_ohms))
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        """``volts``: VCC to GND; ``amps``: what it draws, its pull-up included, from VCC."""
        vcc, data, gnd = self.nodes
        v = _voltage(sol, vcc, gnd)
        i = v / self.supply_ohms + (_voltage(sol, vcc, data) / self.pullup_ohms if self.module else 0.0)
        return {"volts": v, "amps": i, "watts": v * i}

    def reading(self):
        """The five bytes it sends now: humidity, 0, temperature, 0, checksum."""
        h = int(round(min(90.0, max(20.0, self.humidity))))
        c = int(round(min(50.0, max(0.0, self.celsius))))
        return [h, 0, c, 0, (h + c) & 0xFF]


SLOT = {"pullup_ohms": 10000.0, "on_ohms": 60.0, "supply_ohms": 330.0, "open_share": 0.5, "min_volts": 3.0}  # FC-S-050


@dataclass
class SlotSensor(Part):
    """A slotted optical sensor module (an FC-03 or HC-020K kind): an infrared light shining across a slot onto a
    sensor, and a comparator that says whether the beam gets through. Blocked, its OUT is HIGH (its pull-up); open, LOW.
    FC-S-050 (CIR-5).

    A wheel with ``slots`` slots turns in the slot at ``turns_per_second``: each slot lets the beam through for half
    of its share of the turn, so OUT goes LOW and HIGH ``slots`` times a turn. ``phase`` is where the wheel is within a
    slot (0 to 1; under ``open_share`` the beam gets through). With the wheel still, ``blocked`` sets it."""
    slots: int = 20
    turns_per_second: float = 0.0
    phase: float = 0.75                                # a spoke in the beam: blocked
    pullup_ohms: float = SLOT["pullup_ohms"]
    on_ohms: float = SLOT["on_ohms"]
    supply_ohms: float = SLOT["supply_ohms"]
    min_volts = SLOT["min_volts"]
    kind = "slot_sensor"
    terminals = ("vcc", "gnd", "out")
    fidelity = "simplified"
    assumptions = ("Simplified: a wheel that turns at a steady speed in the circuit's own time, its beam through for "
                   "half of each slot's share of a turn. OUT is the comparator's: open, it joins GND through 60 ohms; "
                   "blocked, it lets go and the module's 10 kilohm pull-up holds it HIGH. A change of speed counts from "
                   "the last time the board looked (each solve or advance). On the circuit, OUT is as the wheel is at "
                   "that instant: it does not switch during a solve. Its infrared light and comparator draw 330 ohms "
                   "from VCC (15 mA at 5 V). It does nothing below 3 V.")
    units = {"slots": ("", "slots in its wheel"), "turns_per_second": ("turns/s", "how fast its wheel turns"),
             "phase": ("", "where the wheel is within a slot (under 0.5: the beam gets through)"),
             "pullup_ohms": ("Ω", "OUT's pull-up"), "on_ohms": ("Ω", "OUT to GND when the beam gets through"),
             "supply_ohms": ("Ω", "its light and comparator's draw, as a resistance")}
    sources = {"slots": ("typical", "the 20-slot encoder wheel most kits have"),
               "turns_per_second": ("ideal", "funground's default: still"),
               "phase": ("ideal", "funground's default: a spoke in the beam"),
               "pullup_ohms": ("typical", "an FC-03 module's pull-up (assumed)"),
               "on_ohms": ("typical", "an LM393's output when low (assumed)"),
               "supply_ohms": ("typical", "about 15 mA at 5 V for its light and comparator (assumed)")}
    model_values = (("open_share", 0.5, "", 0.5), ("on_ohms", 60, "Ω", 60.0), ("pullup_ohms", 10, "kΩ", 10000.0),
                    ("supply_ohms", 330, "Ω", 330.0), ("draw", 15, "mA", 0.015), ("supply", 5, "V", 5.0),
                    ("min_volts", 3, "V", 3.0))
    unknowns = ("How fast its comparator can follow is not modelled: a real module may miss very short slots.",
                "A wobbly wheel, dust, and the edge of the beam (where a slot is half in it) are not modelled.")

    def __post_init__(self):
        self.powered = True                            # set from each solve by the board

    def params(self):
        return {"slots": self.slots, "turns_per_second": self.turns_per_second, "phase": self.phase}

    @property
    def rate(self):
        """Slots a second past the beam (negative: the other way)."""
        return self.slots * self.turns_per_second

    @property
    def blocked(self):
        return (self.phase % 1.0) >= SLOT["open_share"]

    @blocked.setter
    def blocked(self, value):
        self.phase = 0.75 if value else 0.25

    def move(self, seconds):
        """Turn the wheel on by ``seconds`` at its speed."""
        self.phase = (self.phase + self.rate * seconds) % 1.0

    def edges(self, seconds):
        """(falling, rising) edges of OUT while the wheel turns on by ``seconds`` from where it is now (not moving it).
        Falling: the beam gets through (blocked to open); rising: it is blocked again."""
        if not self.powered or seconds <= 0 or self.rate == 0:
            return 0, 0
        a = self.phase
        b = a + self.rate * seconds
        lo, hi = min(a, b), max(a, b)

        def crossings(at):                             # how many of at, at + 1, at + 2 ... lie between a and b
            if b > a:
                return math.floor(hi - at) - math.floor(lo - at)
            return math.ceil(hi - at) - math.ceil(lo - at)
        at_zero, at_half = crossings(0.0), crossings(SLOT["open_share"])
        # forward, passing 0 is blocked -> open (falling) and passing a half is open -> blocked; backward, the other way
        return (at_zero, at_half) if b > a else (at_half, at_zero)

    # --- what it is on the circuit ---------------------------------------------------------------------------------
    def resistors(self):
        vcc, gnd, out = self.nodes
        parts = [("supply", vcc, gnd, self.supply_ohms), ("pullup", vcc, out, self.pullup_ohms)]
        if not self.blocked:
            parts.append(("low", out, gnd, self.on_ohms))
        return parts

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        vcc, gnd, out = self.nodes
        v = _voltage(sol, vcc, gnd)
        i = v / self.supply_ohms + _voltage(sol, vcc, out) / self.pullup_ohms
        return {"volts": v, "amps": i, "watts": v * i}


LINE = {"sense_ohms": 1000.0, "dark_ohms": 1e6, "ao_pullup_ohms": 10000.0, "do_pullup_ohms": 10000.0, "on_ohms": 60.0,
        "supply_ohms": 250.0, "white": 0.8, "black": 0.05, "trip": 0.5, "min_volts": 3.0}            # FC-S-051


@dataclass
class LineSensor(Part):
    """A line sensor module (a TCRT5000 board with an LM393 comparator): an infrared light and a light sensor side by
    side, looking down a few millimetres at the floor. White reflects the light back, black does not. FC-S-051.

    AO is the sensor's own voltage: a 10 kilohm pull-up against the sensor, whose resistance is ``sense_ohms`` /
    ``reflectance`` (less the more light comes back), so AO is low over white and high over black. DO is the
    comparator's: LOW while AO is under ``trip`` of VCC (its knob), else HIGH through its pull-up. ``reflectance``
    is how much of the light the floor sends back: about 0.8 for white paper, 0.05 for black tape; ``over`` sets
    either by name."""
    reflectance: float = LINE["white"]
    trip: float = LINE["trip"]
    sense_ohms: float = LINE["sense_ohms"]
    ao_pullup_ohms: float = LINE["ao_pullup_ohms"]
    do_pullup_ohms: float = LINE["do_pullup_ohms"]
    on_ohms: float = LINE["on_ohms"]
    supply_ohms: float = LINE["supply_ohms"]
    min_volts = LINE["min_volts"]
    kind = "line_sensor"
    terminals = ("vcc", "gnd", "do", "ao")
    outputs_may_be_unused = ("do", "ao")               # many sketches use only one of the two
    fidelity = "simplified"
    assumptions = ("Simplified: the sensor is a resistance of 1 kilohm divided by how much light the floor reflects "
                   "(at most 1 megohm), under a 10 kilohm pull-up, so AO is a share of VCC. DO is LOW, through 60 "
                   "ohms, while that share is under the knob's (a half, at the middle), and HIGH through a 10 kilohm "
                   "pull-up otherwise; it decides from the share alone, so whatever else is wired to AO does not move "
                   "it. Its infrared light and indicator draw 250 ohms from VCC (20 mA at 5 V). It answers at once. "
                   "It does nothing useful below 3 V.")
    units = {"reflectance": ("", "how much of its light the floor sends back"),
             "trip": ("", "its knob: DO is LOW while AO is under this share of VCC"),
             "sense_ohms": ("Ω", "the sensor's resistance with all the light back"),
             "ao_pullup_ohms": ("Ω", "AO's pull-up"), "do_pullup_ohms": ("Ω", "DO's pull-up"),
             "on_ohms": ("Ω", "DO to GND while it sees the floor"),
             "supply_ohms": ("Ω", "its light and indicator's draw, as a resistance")}
    sources = {"reflectance": ("typical", "white paper; black electrical tape reflects far less"),
               "trip": ("ideal", "funground's default: the knob in the middle"),
               "sense_ohms": ("typical", "chosen so white paper reads low and black tape high on AO (assumed)"),
               "ao_pullup_ohms": ("typical", "a TCRT5000 module's pull-up (assumed)"),
               "do_pullup_ohms": ("typical", "a TCRT5000 module's pull-up (assumed)"),
               "on_ohms": ("typical", "an LM393's output when low (assumed)"),
               "supply_ohms": ("typical", "about 20 mA at 5 V for its light and indicator (assumed)")}
    model_values = (("sense_ohms", 1, "kΩ", 1000.0), ("dark_ohms", 1, "MΩ", 1e6), ("pullup_ohms", 10, "kΩ", 10000.0),
                    ("on_ohms", 60, "Ω", 60.0), ("trip", 0.5, "", 0.5), ("supply_ohms", 250, "Ω", 250.0),
                    ("draw", 20, "mA", 0.02), ("supply", 5, "V", 5.0), ("min_volts", 3, "V", 3.0),
                    ("white", 0.8, "", 0.8), ("black", 0.05, "", 0.05))
    unknowns = ("How high above the floor it is, and the floor's colour and shine, change how much light comes back: "
                "a real module needs its knob set on the real floor.",
                "Sunlight and room light also reach its sensor; they are not modelled.")

    def params(self):
        return {"reflectance": self.reflectance, "trip": self.trip}

    @property
    def over(self):
        """"white" or "black": which the comparator decides it sees."""
        return "white" if self.sees_white else "black"

    @over.setter
    def over(self, surface):
        if surface not in ("white", "black"):
            raise ValueError("over is 'white' or 'black', not %r (or set reflectance, 0 to 1)" % (surface,))
        self.reflectance = LINE[surface]

    @property
    def sensor_ohms(self):
        if self.reflectance <= 0:
            return LINE["dark_ohms"]
        return min(LINE["dark_ohms"], self.sense_ohms / self.reflectance)

    @property
    def share(self):
        """AO as a share of VCC (with nothing else on AO)."""
        return self.sensor_ohms / (self.sensor_ohms + self.ao_pullup_ohms)

    @property
    def sees_white(self):
        return self.share < self.trip

    # --- what it is on the circuit ---------------------------------------------------------------------------------
    def resistors(self):
        vcc, gnd, do, ao = self.nodes
        parts = [("supply", vcc, gnd, self.supply_ohms), ("ao_pullup", vcc, ao, self.ao_pullup_ohms),
                 ("sensor", ao, gnd, self.sensor_ohms), ("do_pullup", vcc, do, self.do_pullup_ohms)]
        if self.sees_white:
            parts.append(("low", do, gnd, self.on_ohms))
        return parts

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        vcc, gnd, do, ao = self.nodes
        v = _voltage(sol, vcc, gnd)
        i = (v / self.supply_ohms + _voltage(sol, vcc, ao) / self.ao_pullup_ohms
             + _voltage(sol, vcc, do) / self.do_pullup_ohms)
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


HC = {"output_ohms": HC595["output_ohms"], "min_volts": HC595["min_volts"], "high_share": HC595["high_share"],
      "low_share": HC595["low_share"], "chip_amps": 0.050}       # CIR-14: the 74HC gates, flip-flops and counters


@dataclass
class _LogicChip(Part):
    """What every 74HC logic chip here shares (CIR-14): its inputs read HIGH or LOW at each solve, it works out what
    it does next (``step``), and its outputs are switches to VCC or GND behind ``output_ohms``.

    A subclass gives ``inputs`` and ``outputs`` (terminal names), ``power_up(noise)`` (``memory``: what it holds when first
    powered, anything on a real one, here fixed by its name), ``step(levels, last, state)`` (its next state, from its
    inputs now and at the last solve) and ``drive(state, levels)`` (each output: True HIGH, False LOW, None let go).
    ``Circuit._logic`` calls ``begin`` once before it settles the chips, then ``sense`` and ``commit`` each round."""
    output_ohms: float = HC["output_ohms"]
    fidelity = "simplified"
    inputs = ()
    outputs = ()
    thresholds = (HC["high_share"], HC["low_share"])   # an input reads HIGH above the first share of VCC, LOW below
                                                       # the second, and keeps its level in between
    rating: Rating = field(default_factory=lambda: Rating(
        absolute_current=HC["chip_amps"],
        source="74HC datasheets: 50 mA through its VCC or its GND, absolute maximum", label="datasheet"))
    units = {"output_ohms": ("Ω", "each output's resistance, HIGH or LOW")}
    sources = {"output_ohms": ("typical", "a 74HC datasheet's typical output at 4 to 6 mA, about 30 Ω (rounded)")}
    unknowns = ("Its timing is not modelled: how long an output takes to change after an input, and how fast it can "
                "be clocked.",
                "The limit of a single output is not checked, only all of them together through its VCC or GND.")

    def __post_init__(self):
        self.memory = self.power_up(random.Random(self.name))   # anything at power-up, but the same each run
        self._levels = None                            # its inputs at the last solve, HIGH or LOW (and powered)
        self._next = None
        self._seen = []                                # its states in this settling (Circuit._logic), oldest first

    def params(self):
        return {"output_ohms": self.output_ohms}

    # --- what a subclass gives ---------------------------------------------------------------------------------------
    def power_up(self, noise):
        raise NotImplementedError

    def step(self, levels, last, state):
        raise NotImplementedError

    def drive(self, state, levels):
        raise NotImplementedError

    # --- what it is on the circuit -------------------------------------------------------------------------------------
    def net(self, terminal):
        return self.nodes[self.terminals.index(terminal)]

    def driving(self):
        """{output: True (HIGH), False (LOW) or None (let go)} now. Nothing drives below its least VCC."""
        if self._levels is not None and not self._levels["powered"]:
            return {o: None for o in self.outputs}
        return self.drive(self.memory, self._levels)

    def resistors(self):
        """Its parts on the circuit, as (suffix, a, b, ohms): a switch from each output to VCC and one to GND (one of
        them on while it drives), and a tiny leak from each input."""
        vcc, gnd = self.net("vcc"), self.net("gnd")
        out = []
        driving = self.driving()
        for what in self.outputs:
            q, high = self.net(what), driving.get(what)
            out.append((what + "h", q, vcc, self.output_ohms if high is True else 1.0 / GMIN))
            out.append((what + "l", q, gnd, self.output_ohms if high is False else 1.0 / GMIN))
        for what in self.inputs:                       # "in_": an input's name may be an output's and a side ("bl")
            out.append(("in_" + what, self.net(what), gnd, 1.0 / GMIN))
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, ohms in self.resistors() if ohms < 1.0 / GMIN]

    def report(self, sol):
        """``volts``: VCC to GND; ``amps``: the larger of what flows in at VCC and out at GND, which its rating is
        for; ``source_amps`` and ``sink_amps``: each."""
        vcc, gnd = self.net("vcc"), self.net("gnd")
        source = sink = 0.0
        for what, high in self.driving().items():
            if high is True:
                source += _voltage(sol, vcc, self.net(what)) / self.output_ohms
            elif high is False:
                sink += _voltage(sol, self.net(what), gnd) / self.output_ohms
        v = _voltage(sol, vcc, gnd)
        amps = max(source, sink)
        return {"volts": v, "amps": amps, "watts": v * amps, "source_amps": source, "sink_amps": sink}

    # --- its logic -----------------------------------------------------------------------------------------------------
    def begin(self):
        """A new settling starts (Circuit._logic): forget the states of the last one."""
        self._seen = [self.memory]

    def sense(self, sol):
        """Read its inputs from ``sol`` and work out what it does next (``commit`` does it), so that chips clocked
        together each use what the others held before. True if its outputs will change."""
        vcc, gnd = self.net("vcc"), self.net("gnd")
        supply = _voltage(sol, vcc, gnd)
        last = self._levels or {}
        levels = {"powered": supply >= HC["min_volts"]}
        high, low = self.thresholds
        for what in self.inputs:
            v = _voltage(sol, self.net(what), gnd)
            levels[what] = (True if v >= high * supply else
                            False if v <= low * supply else last.get(what, False))
        state = self.memory
        if levels["powered"]:
            state = self.step(levels, last if self._levels is not None else levels, self.memory)
        self._next = (levels, state)
        before = self.driving()
        after = ({o: None for o in self.outputs} if not levels["powered"] else self.drive(state, levels))
        return before != after or levels["powered"] != last.get("powered", levels["powered"])

    def commit(self):
        self._levels, self.memory = self._next
        self._seen = (self._seen + [self.memory])[-3:]

    @property
    def lines(self):
        """Its outputs as characters in ``outputs`` order: 1 HIGH, 0 LOW, - let go."""
        return "".join({True: "1", False: "0", None: "-"}[v] for v in (self.driving()[o] for o in self.outputs))

    def bit(self, output):
        """One output now: 1 HIGH, 0 LOW, None let go."""
        v = self.driving()[output]
        return None if v is None else int(v)


GATES = {                        # chip -> (what each of its four gates is, the gate's rule)
    "74hc00": ("NAND", lambda a, b: not (a and b)),
    "74hc08": ("AND", lambda a, b: a and b),
    "74hc32": ("OR", lambda a, b: a or b),
    "74hc86": ("XOR", lambda a, b: a != b),
}


@dataclass
class GateChip(_LogicChip):
    """A 74HC00, 74HC08, 74HC32 or 74HC86: four gates of two inputs each, all of one sort (NAND, AND, OR or XOR). CIR-14.

    Gate 1 takes 1A and 1B and drives 1Y, and so on to gate 4. All four chips share one pinout:

    ::

        1A 1 ─┐ ┌─ 14 VCC
        1B 2  │ │  13 4B
        1Y 3  │ │  12 4A
        2A 4  │ │  11 4Y
        2B 5  │ │  10 3B
        2Y 6  │ │   9 3A
       GND 7 ─┘ └─  8 3Y

    Each gate's output follows its inputs at the next solve. Gates wired into each other (a latch from two NANDs)
    settle over several solves, as ``Circuit._logic`` runs them. Two gates of one chip racing each other (both
    changing back and forth) are settled as a real pair is, by which one is faster: here the faster is fixed by the
    chip's name, as a real chip's is fixed by how it was made."""
    chip: str = "74hc00"
    kind = "gates"
    inputs = ("1a", "1b", "2a", "2b", "3a", "3b", "4a", "4b")
    outputs = ("1y", "2y", "3y", "4y")
    outputs_may_be_unused = outputs
    terminals = ("vcc", "gnd") + inputs + outputs
    assumptions = ("Simplified: its logic, at each solve, so nothing about timing is modelled. An input is HIGH above "
                   "0.7 of its VCC and LOW below 0.3 of it, and between the two keeps what it was. Each output is a "
                   "switch to VCC or to GND behind 30 ohms. Its outputs at power-up are a fixed pattern from its name. "
                   "Two of its gates that would change back and forth together are settled by letting the faster one "
                   "change first. It does nothing below 2 V. Its inputs draw nothing.")
    units = {**_LogicChip.units, "chip": ("", "which chip: 74HC00 (NAND), 74HC08 (AND), 74HC32 (OR) or 74HC86 (XOR)")}
    model_values = (("high_share", 0.7, "", 0.7), ("low_share", 0.3, "", 0.3), ("output_ohms", 30, "Ω", 30.0),
                    ("min_volts", 2, "V", 2.0))

    def __post_init__(self):
        self.chip = self.chip.lower()
        if self.chip not in GATES:
            raise ValueError("a gate chip is one of %s, not %r" % (", ".join(c.upper() for c in GATES), self.chip))
        super().__post_init__()
        self._order = random.Random(self.name + " speed").sample(range(4), 4)   # its gates, fastest first

    def params(self):
        return {"chip": self.chip, **super().params()}

    @property
    def gate(self):
        """The sort of gate it has four of: "NAND", "AND", "OR" or "XOR"."""
        return GATES[self.chip][0]

    def power_up(self, noise):
        return tuple(bool(noise.getrandbits(1)) for _ in range(4))

    def step(self, levels, last, state):
        rule = GATES[self.chip][1]
        target = tuple(bool(rule(levels["%da" % k], levels["%db" % k])) for k in range(1, 5))
        changing = [k for k in range(4) if target[k] != state[k]]
        if len(changing) > 1 and len(self._seen) >= 2 and target == self._seen[-2]:
            fastest = min(changing, key=self._order.index)          # a race: the faster gate changes first
            return tuple(target[k] if k == fastest else state[k] for k in range(4))
        return target

    def drive(self, state, levels):
        return {"%dy" % (k + 1): state[k] for k in range(4)}


@dataclass
class FlipFlop(_LogicChip):
    """A 74HC74: two D flip-flops, each one bit of memory. CIR-14.

    At the rise of its clock CP (LOW to HIGH), a flip-flop takes what D is and holds it: Q shows it, Q̄ (``qn``) the
    opposite, until the next rise. Between rises, D can do anything. S̄D (``sd``, set) LOW makes Q HIGH at once, R̄D
    (``rd``, reset) LOW makes it LOW, whatever the clock does; both LOW make Q and Q̄ both HIGH, which is not a bit at
    all. Pinout: 1R̄D 1, 1D 2, 1CP 3, 1S̄D 4, 1Q 5, 1Q̄ 6, GND 7, 2Q̄ 8, 2Q 9, 2S̄D 10, 2CP 11, 2D 12, 2R̄D 13, VCC 14."""
    kind = "74hc74"
    inputs = ("1d", "1cp", "1sd", "1rd", "2d", "2cp", "2sd", "2rd")
    outputs = ("1q", "1qn", "2q", "2qn")
    outputs_may_be_unused = outputs
    terminals = ("vcc", "gnd") + inputs + outputs
    assumptions = ("Simplified: its logic, at each solve. A clock's rise is seen when a solve finds it HIGH after one "
                   "that found it LOW, as when a program writes a pin: so nothing about timing is modelled, and D is "
                   "taken as it is at that solve. An input is HIGH above 0.7 of its VCC and LOW below 0.3 of it, and "
                   "between the two keeps what it was. Each output is a switch to VCC or to GND behind 30 ohms. Its "
                   "bits at power-up are a fixed pattern from its name. When set and reset go HIGH together, Q stays "
                   "HIGH. It does nothing below 2 V. Its inputs draw nothing.")
    model_values = GateChip.model_values
    unknowns = _LogicChip.unknowns + (
        "Where a real one lands when set and reset are let go at the same moment is not known: it may be either.",)

    def power_up(self, noise):
        return tuple(bool(noise.getrandbits(1)) for _ in range(2))

    def step(self, levels, last, state):
        out = []
        for k, q in zip("12", state):
            sd, rd = levels[k + "sd"], levels[k + "rd"]
            if not sd:
                q = True
            elif not rd:
                q = False
            elif levels[k + "cp"] and not last[k + "cp"]:
                q = levels[k + "d"]
            out.append(q)
        return tuple(out)

    def drive(self, state, levels):
        out = {}
        for k, q in zip("12", state):
            both = levels is not None and not levels[k + "sd"] and not levels[k + "rd"]
            out[k + "q"], out[k + "qn"] = (True, True) if both else (q, not q)
        return out

    def held(self, which=1):
        """What flip-flop ``which`` (1 or 2) holds: 1 or 0."""
        return int(self.memory[which - 1])


@dataclass
class Counter(_LogicChip):
    """A 74HC393: two 4-bit binary counters. CIR-14.

    Each counts the falls of its clock CP̄ (``cp``, HIGH to LOW): Q0 to Q3 show the count in binary, 0 to 15, then it
    starts again at 0. MR (``mr``, master reset) HIGH holds it at 0. Q3 of the first joined to CP̄ of the second makes
    one 8-bit counter, 0 to 255: the second counts each time the first starts again. Pinout: 1CP̄ 1, 1MR 2, 1Q0 3,
    1Q1 4, 1Q2 5, 1Q3 6, GND 7, 2Q3 8, 2Q2 9, 2Q1 10, 2Q0 11, 2MR 12, 2CP̄ 13, VCC 14."""
    kind = "74hc393"
    inputs = ("1cp", "1mr", "2cp", "2mr")
    outputs = ("1q0", "1q1", "1q2", "1q3", "2q0", "2q1", "2q2", "2q3")
    outputs_may_be_unused = outputs
    terminals = ("vcc", "gnd") + inputs + outputs
    assumptions = ("Simplified: its logic, at each solve. A clock's fall is seen when a solve finds it LOW after one "
                   "that found it HIGH, as when a program writes a pin: so nothing about timing is modelled, and the "
                   "short wrong counts a real ripple counter shows while its bits change one after another do not "
                   "appear. An input is HIGH above 0.7 of its VCC and LOW below 0.3 of it, and between the two keeps "
                   "what it was. Each output is a switch to VCC or to GND behind 30 ohms. Its counts at power-up are a "
                   "fixed pattern from its name. It does nothing below 2 V. Its inputs draw nothing.")
    model_values = (("high_share", 0.7, "", 0.7), ("low_share", 0.3, "", 0.3), ("output_ohms", 30, "Ω", 30.0),
                    ("min_volts", 2, "V", 2.0))

    def power_up(self, noise):
        return (noise.getrandbits(4), noise.getrandbits(4))

    def step(self, levels, last, state):
        out = []
        for k, n in zip("12", state):
            if levels[k + "mr"]:
                n = 0
            elif last[k + "cp"] and not levels[k + "cp"]:
                n = (n + 1) & 15
            out.append(n)
        return tuple(out)

    def drive(self, state, levels):
        return {"%sq%d" % (k, b): bool(n >> b & 1) for k, n in zip("12", state) for b in range(4)}

    def count(self, which=1):
        """The count of counter ``which`` (1 or 2), 0 to 15."""
        return self.memory[which - 1]


SCHMITT = {"rise_share": 0.53, "fall_share": 0.31}   # FC-S-063: a 74HC14's typical thresholds at 4.5 V (2.38 V
                                                     # and 1.40 V), taken as shares of VCC


@dataclass
class SchmittInverter(_LogicChip):
    """A 74HC14: six inverters (NOT gates) with Schmitt-trigger inputs. FC-S-063.

    Each output is the opposite of its input. What makes it a Schmitt trigger: its input goes HIGH only above about
    0.53 of VCC and LOW only below about 0.31 of it, and between the two it keeps what it was. That gap (its
    hysteresis) means a slow, wobbly voltage, such as a capacitor charging behind a bouncing button, crosses each way
    once, not many times. Pinout: 1A 1, 1Y 2, 2A 3, 2Y 4, 3A 5, 3Y 6, GND 7, 4Y 8, 4A 9, 5Y 10, 5A 11, 6Y 12, 6A 13,
    VCC 14."""
    kind = "74hc14"
    inputs = ("1a", "2a", "3a", "4a", "5a", "6a")
    outputs = ("1y", "2y", "3y", "4y", "5y", "6y")
    outputs_may_be_unused = outputs
    terminals = ("vcc", "gnd") + inputs + outputs
    thresholds = (SCHMITT["rise_share"], SCHMITT["fall_share"])
    assumptions = ("Simplified: its logic, at each solve, so nothing about timing is modelled. An input goes HIGH above "
                   "0.53 of its VCC and LOW below 0.31 of it, its datasheet's typical thresholds at 4.5 V taken as "
                   "shares of VCC, and between the two keeps what it was. Each output is a switch to VCC or to GND "
                   "behind 30 ohms. Its outputs at power-up are a fixed pattern from its name. It does nothing below "
                   "2 V. Its inputs draw nothing.")
    model_values = (("rise_share", 0.53, "", 0.53), ("fall_share", 0.31, "", 0.31), ("datasheet_volts", 4.5, "V", 4.5),
                    ("output_ohms", 30, "Ω", 30.0), ("min_volts", 2, "V", 2.0))
    unknowns = _LogicChip.unknowns + (
        "Its thresholds differ from chip to chip, between its datasheet's least and most; only the typical is used.",)

    def power_up(self, noise):
        return tuple(bool(noise.getrandbits(1)) for _ in range(6))

    def step(self, levels, last, state):
        return tuple(not levels[a] for a in self.inputs)

    def drive(self, state, levels):
        return dict(zip(self.outputs, state))


DECODER = {          # what a 74HC4511 lights for each digit: its 6 has no top bar and its 9 no bottom one
    0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg", 5: "acdfg", 6: "cdefg", 7: "abc", 8: "abcdefg",
    9: "abcfg"}


@dataclass
class Decoder(_LogicChip):
    """A 74HC4511: a number in binary in, the segments of a seven-segment digit out. CIR-14.

    D0 to D3 (``d0`` to ``d3``) are the number, 0 to 9, D0 the 1s bit; its outputs ``a`` to ``g`` go HIGH for the
    segments that draw it, so a common-cathode digit lights them (each through its own resistor). A number from 10 to
    15 shows nothing. LE (latch enable) LOW lets the number through; HIGH holds the last one, whatever D0 to D3 do. B̄L
    (``bl``, blank) LOW turns every segment off; L̄T (``lt``, lamp test) LOW turns every one on. Its 6 has no top bar
    and its 9 no bottom one. Pinout: D1 1, D2 2, L̄T 3, B̄L 4, LE 5, D3 6, D0 7, GND 8, e 9, d 10, c 11, b 12, a 13,
    g 14, f 15, VCC 16."""
    kind = "74hc4511"
    inputs = ("d0", "d1", "d2", "d3", "le", "bl", "lt")
    outputs = ("a", "b", "c", "d", "e", "f", "g")
    outputs_may_be_unused = outputs
    terminals = ("vcc", "gnd") + inputs + outputs
    assumptions = ("Simplified: its logic, at each solve, so nothing about timing is modelled. An input is HIGH above "
                   "0.7 of its VCC and LOW below 0.3 of it, and between the two keeps what it was. Each output is a "
                   "switch to VCC or to GND behind 30 ohms. Its latch at power-up holds a fixed number from its name. "
                   "It does nothing below 2 V. Its inputs draw nothing.")
    model_values = GateChip.model_values
    unknowns = _LogicChip.unknowns + (
        "A real 74HC4511 can drive its segments harder than other 74HC chips; how much harder is not modelled.",)

    def power_up(self, noise):
        return noise.getrandbits(4)

    def step(self, levels, last, state):
        if levels["le"]:
            return state
        return sum(1 << b for b in range(4) if levels["d%d" % b])

    def drive(self, state, levels):
        if levels is not None and not levels["lt"]:
            lit = "abcdefg"
        elif levels is not None and not levels["bl"]:
            lit = ""
        else:
            lit = DECODER.get(state, "")
        return {s: s in lit for s in self.outputs}

    @property
    def number(self):
        """The number it holds, 0 to 15 (its latch)."""
        return self.memory

    @property
    def lit(self):
        """The segments it lights now, as a string of letters a to g."""
        return "".join(s for s, on in self.driving().items() if on)


L293D = {"high_ohms": 1.4 / 0.6, "low_ohms": 1.2 / 0.6, "logic_ohms": 5.0 / 0.016, "min_volts": 4.5,
         "high_above": 2.3, "low_below": 1.5}         # FC-S-048


L293D_INPUTS = ("en12", "en34", "a1", "a2", "a3", "a4")


@dataclass
class MotorDriver(Part):
    """An L293D: four half-bridges, so two motors each driven both ways, from a few of the board's pins. FC-S-048.

    Each output Y1 to Y4 follows its input A1 to A4 while its pair's enable (EN12 for 1 and 2, EN34 for 3 and 4) is
    HIGH: HIGH joins it to VCC2, the motor's own supply; LOW joins it to GND. With the enable LOW, both outputs of the
    pair let go (nothing drives them), and a motor between them coasts. A motor between Y1 and Y2 turns one way with A1
    HIGH and A2 LOW, the other way with A1 LOW and A2 HIGH, and stops (brakes) with both the same. ``analogWrite`` on
    an enable sets the speed. VCC1 (pin 16) is its logic's own 5 V."""
    high_ohms: float = L293D["high_ohms"]
    low_ohms: float = L293D["low_ohms"]
    logic_ohms: float = L293D["logic_ohms"]
    kind = "l293d"
    terminals = ("vcc1", "vcc2", "gnd", "en12", "en34", "a1", "a2", "a3", "a4", "y1", "y2", "y3", "y4")
    outputs_may_be_unused = ("y1", "y2", "y3", "y4")
    fidelity = "simplified"
    assumptions = ("Simplified: its logic, at each solve, and each output a switch. An input is HIGH above 2.3 V and "
                   "LOW below 1.5 V, and between the two keeps what it was; an input on a PWM pin follows that pin as "
                   "it switches, so analogWrite on an enable gives the motor the share of the time it is on. An "
                   "output's HIGH side is a resistance from VCC2 chosen to drop 1.4 V at 0.6 A, its LOW side one to "
                   "GND that drops 1.2 V at 0.6 A, the datasheet's typical drops: a real one drops nearly that much at "
                   "small currents too, so with a light load this one loses too little. It does nothing with less "
                   "than 4.5 V on VCC1 or on VCC2. Its logic draws 16 mA from VCC1 at 5 V.")
    rating: Rating = field(default_factory=lambda: Rating(
        max_current=0.6, absolute_current=1.2,
        source="L293D datasheet: 600 mA from each output, 1.2 A peak", label="datasheet"))
    units = {"high_ohms": ("Ω", "an output's resistance to VCC2 when HIGH"),
             "low_ohms": ("Ω", "an output's resistance to GND when LOW"),
             "logic_ohms": ("Ω", "its logic's draw from VCC1, as a resistance")}
    sources = {"high_ohms": ("typical", "its datasheet: VCC2 less 1.4 V at 0.6 A, typical"),
               "low_ohms": ("typical", "its datasheet: 1.2 V at 0.6 A, typical"),
               "logic_ohms": ("typical", "its datasheet: 16 mA from VCC1, typical (taken as 5 V over 16 mA)")}
    model_values = (("high_above", 2.3, "V", 2.3), ("low_below", 1.5, "V", 1.5), ("high_drop", 1.4, "V", 1.4),
                    ("low_drop", 1.2, "V", 1.2), ("at_amps", 0.6, "A", 0.6), ("min_volts", 4.5, "V", 4.5),
                    ("logic_amps", 16, "mA", 0.016), ("logic_volts", 5, "V", 5.0))
    unknowns = ("Its clamp diodes, which take a motor's kick when it is switched off, are not modelled.",
                "How its drop changes with current and temperature, and how hot it gets, are not modelled.")

    def __post_init__(self):
        self._levels = None                            # its inputs at the last solve, HIGH or LOW (and powered)
        self._next = None
        self.pwm = {}                                  # input -> the PWM pin driving it (Circuit._logic finds them)
        self._piece = {}                               # while reporting: each switching pin's state in that answer

    def params(self):
        return {"high_ohms": self.high_ohms, "low_ohms": self.low_ohms, "logic_ohms": self.logic_ohms}

    def see(self, circuit):
        """Find the PWM pins on its inputs, so that while one switches the input follows it (Circuit._logic)."""
        nets = dict(zip(self.terminals, self.nodes))
        found = {}
        for p in circuit.parts:
            if getattr(p, "duty", None) is not None and getattr(p, "mode", "") == "output" and len(p.nodes) == 1:
                for what in L293D_INPUTS:
                    if nets[what] == p.nodes[0]:
                        found[what] = p
        changed = set(found) != set(self.pwm)
        self.pwm = found
        return changed

    def level(self, what):
        """An input's level now: a switching pin's state in the piece being solved, else what it last read as."""
        pin = self.pwm.get(what)
        if pin is not None and pin.duty is not None and pin.mode == "output":
            if pin.name in self._piece:                # reporting one piece of a switching answer: its state
                return bool(self._piece[pin.name])
            return bool(pin.forced) if pin.forced is not None else pin.duty > 0   # outside a piece: what it does when on
        return bool(self._levels and self._levels[what])

    def outputs(self):
        """Each output Y1 to Y4 now: "H" (to VCC2), "L" (to GND) or "-" (let go)."""
        if self._levels is None or not self._levels["powered"]:
            return ["-"] * 4
        return [("H" if self.level("a%d" % (k + 1)) else "L") if self.level("en12" if k < 2 else "en34") else "-"
                for k in range(4)]

    def resistors(self):
        """Its parts on the circuit, as (suffix, a, b, ohms): each output's switch to VCC2 and to GND, its logic's
        draw, and a tiny leak from each input."""
        vcc1, vcc2, gnd = self.nodes[:3]
        out = [("logic", vcc1, gnd, self.logic_ohms)]
        for k, state in enumerate(self.outputs()):
            y = self.nodes[9 + k]
            out.append(("y%dh" % (k + 1), vcc2, y, self.high_ohms if state == "H" else 1.0 / GMIN))
            out.append(("y%dl" % (k + 1), y, gnd, self.low_ohms if state == "L" else 1.0 / GMIN))
        for k, what in enumerate(L293D_INPUTS):
            out.append((what, self.nodes[3 + k], gnd, 1.0 / GMIN))
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        """Its logic's draw, and every output to VCC2 and GND whether it drives or not: an output let go is the
        chip's choice, not a loose wire, so it is not reported as floating."""
        vcc1, vcc2, gnd = self.nodes[:3]
        return [(vcc1, gnd)] + [pair for y in self.nodes[9:13] for pair in ((vcc2, y), (y, gnd))]

    def report(self, sol):
        """``volts``: VCC2 to GND; ``amps``: the most any one output carries, which its rating is for;
        ``output_amps``: each output's, out of it (negative into it)."""
        vcc1, vcc2, gnd = self.nodes[:3]
        each = []
        self._piece = getattr(sol, "switched", None) or {}
        try:
            states = self.outputs()
        finally:
            self._piece = {}
        for k, state in enumerate(states):
            y = self.nodes[9 + k]
            each.append(_voltage(sol, vcc2, y) / self.high_ohms if state == "H" else
                        -_voltage(sol, y, gnd) / self.low_ohms if state == "L" else 0.0)
        v = _voltage(sol, vcc2, gnd)
        amps = max(abs(a) for a in each)
        out = {"volts": v, "amps": amps, "watts": sum(_voltage(sol, vcc2, self.nodes[9 + k]) * a if a > 0 else
                                                       _voltage(sol, self.nodes[9 + k], gnd) * -a
                                                       for k, a in enumerate(each))}
        out.update({"y%d_amps" % (k + 1): a for k, a in enumerate(each)})
        return out

    # --- its logic -------------------------------------------------------------------------------------------------
    def sense(self, sol):
        vcc1, vcc2, gnd = self.nodes[:3]
        last = self._levels or {}
        levels = {"powered": _voltage(sol, vcc1, gnd) >= L293D["min_volts"] and
                  _voltage(sol, vcc2, gnd) >= L293D["min_volts"]}
        for k, what in enumerate(L293D_INPUTS):
            v = _voltage(sol, self.nodes[3 + k], gnd)
            levels[what] = (True if v >= L293D["high_above"] else False if v <= L293D["low_below"]
                            else last.get(what, False))
        before = self.outputs()
        self._next = levels
        saved, self._levels = self._levels, levels
        after = self.outputs()
        self._levels = saved
        return before != after

    def commit(self):
        self._levels = self._next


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


LCD = {"supply_ohms": 3300.0, "ladder_ohms": 10000.0, "pullup_ohms": 40000.0, "output_ohms": 1000.0,
       "high_volts": 2.2, "low_volts": 0.6, "min_volts": 2.7, "faint_drive": 3.5, "clear_drive": 4.0,
       "boxes_drive": 4.8}                                                                   # FC-S-052, at 5 V


LCD_DATA = ("d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7")


@dataclass
class CharacterLcd(Part):
    """A 16x2 character LCD module (a 1602): an HD44780 controller and its glass, driven from its pins, RS, R/W, E
    and D0 to D7, in 8-bit or 4-bit mode (``hd44780.Hd44780``, ported from Repath). FC-S-052 (CIR-5).

    Its controller takes a half or a whole byte each time E falls, from HIGH to LOW: an instruction while RS is LOW,
    a character while RS is HIGH. It needs time to do each (37 us; 1.52 ms to clear) and its first 10 ms after
    power-up, and loses what comes sooner. VO sets the contrast: the glass shows its dots when VDD is about 4 V or
    more above VO (VO near GND, through a knob), faintly at 3.5 V, not at all below. Its backlight (A and K) is a
    separate LED: ``c.lcd`` adds it."""
    kind = "lcd1602"
    terminals = ("vss", "vdd", "vo", "rs", "rw", "e") + LCD_DATA
    outputs_may_be_unused = ("d0", "d1", "d2", "d3")   # in 4-bit mode they are left unwired: their pull-ups hold them
    fidelity = "simplified"
    assumptions = ("Simplified: its controller is Repath's HD44780 model, run at each solve: E's fall is seen when a "
                   "solve finds it LOW after one that found it HIGH, at the circuit's time then, so a program has to "
                   "let time pass as a real one waits. An input is HIGH above 2.2 V and LOW below 0.6 V, and between "
                   "the two keeps what it was. RS, R/W and D0 to D7 have pull-ups of 40 kilohms (125 µA at 5 V); E "
                   "has none. Its logic and glass draw 3.3 kilohms from VDD (1.5 mA at 5 V). VO sees a ladder of 10 "
                   "kilohms from VDD. The glass's dots show when VDD - VO is 4 V or more, faintly from 3.5 V, and "
                   "its unlit dots start to show too from 4.8 V. While a read holds E HIGH it drives D7 to D0 "
                   "through 1 kilohm. It does nothing below 2.7 V.")
    units = {}
    sources = {}
    model_values = (("supply_ohms", 3.3, "kΩ", 3300.0), ("draw", 1.5, "mA", 0.0015), ("supply", 5, "V", 5.0),
                    ("ladder_ohms", 10, "kΩ", 10000.0), ("pullup_ohms", 40, "kΩ", 40000.0),
                    ("pullup_amps", 125, "µA", 125e-6), ("output_ohms", 1, "kΩ", 1000.0),
                    ("high_volts", 2.2, "V", 2.2), ("low_volts", 0.6, "V", 0.6), ("min_volts", 2.7, "V", 2.7),
                    ("clear_drive", 4, "V", 4.0), ("faint_drive", 3.5, "V", 3.5), ("boxes_drive", 4.8, "V", 4.8))
    unknowns = ("How dark the dots are against VO differs from module to module and with temperature: set the "
                "contrast knob on the real one.",
                "Its timing on the pins (how short E may be) is not checked: a program in Python cannot be too fast.")

    def __post_init__(self):
        from .hd44780 import Hd44780
        self.controller = Hd44780()
        self._levels = None                            # its inputs at the last solve, HIGH or LOW
        self._next = None
        self._time = 0.0                               # the circuit's time at the last solve
        self.drive = 0.0                               # VDD - VO at the last solve
        self.supply = 0.0                              # VDD - VSS at the last solve

    def params(self):
        return {}

    @property
    def powered(self):
        return self._levels is not None and self._levels["powered"]

    # --- what it is on the circuit ---------------------------------------------------------------------------------
    def resistors(self):
        """Its parts on the circuit, as (suffix, a, b, ohms): its draw, VO's ladder, the pull-ups, E's leak, and D7 to
        D0 driven while a read holds E HIGH."""
        vss, vdd, vo, rs, rw, e = self.nodes[:6]
        out = [("supply", vdd, vss, LCD["supply_ohms"]), ("ladder", vdd, vo, LCD["ladder_ohms"]),
               ("rs", vdd, rs, LCD["pullup_ohms"]), ("rw", vdd, rw, LCD["pullup_ohms"]), ("e", e, vss, 1.0 / GMIN)]
        byte = self.controller.output() if self.powered else None
        for k, what in enumerate(LCD_DATA):
            d = self.nodes[6 + k]
            out.append((what, vdd, d, LCD["pullup_ohms"]))
            if byte is not None:
                high = bool(byte >> k & 1)
                out.append((what + ("h" if high else "l"), d, vdd if high else vss, LCD["output_ohms"]))
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, ohms in self.resistors() if ohms < 1.0 / GMIN]

    def report(self, sol):
        vss, vdd = self.nodes[:2]
        v = _voltage(sol, vdd, vss)
        amps = v / LCD["supply_ohms"] + sum(max(0.0, _voltage(sol, a, b)) / ohms
                                            for what, a, b, ohms in self.resistors()
                                            if what not in ("supply", "e") and a == vdd)
        return {"volts": v, "amps": amps, "watts": v * amps}

    # --- its logic -------------------------------------------------------------------------------------------------
    def see(self, circuit):
        """Before a solve's logic: the circuit's time, which its controller's timings are counted in."""
        self._time = circuit.time
        return False

    def sense(self, sol):
        vss, vdd, vo = self.nodes[:3]
        supply = _voltage(sol, vdd, vss)
        last = self._levels or {}
        levels = {"powered": supply >= LCD["min_volts"]}
        for k, what in enumerate(("rs", "rw", "e") + LCD_DATA):
            v = _voltage(sol, self.nodes[3 + k], vss)
            levels[what] = (True if v >= LCD["high_volts"] else False if v <= LCD["low_volts"]
                            else last.get(what, False))
        self.supply, self.drive = supply, _voltage(sol, vdd, vo)
        reading = levels["powered"] and levels["e"] and levels["rw"] and not last.get("e", False)
        stops = self.controller.output() is not None and not (levels["e"] and levels["powered"])
        self._next = levels
        return bool(reading or stops)                  # its outputs change: D7 to D0 start or stop being driven

    def commit(self):
        from .hd44780 import Hd44780
        levels, last = self._next, self._levels
        self._levels = levels
        if not levels["powered"]:
            if last is None or last["powered"]:
                self.controller = Hd44780()            # power lost: it starts again from its reset
            self.controller.driving = None
            return
        if last is None or not last["powered"]:
            self.controller = Hd44780(powered_at=self._time)
        data = sum(1 << k for k, what in enumerate(LCD_DATA) if levels[what])
        self.controller.set_pins(levels["rs"], levels["rw"], levels["e"], data, self._time)

    # --- what it shows ---------------------------------------------------------------------------------------------
    def contrast(self):
        """(lit, unlit): how dark its lit dots and its unlit dots show, 0 (not at all) to 1, from VDD - VO."""
        if not self.powered:
            return 0.0, 0.0
        lit = min(1.0, max(0.0, (self.drive - LCD["faint_drive"]) / (LCD["clear_drive"] - LCD["faint_drive"])))
        unlit = 0.4 * min(1.0, max(0.0, (self.drive - LCD["boxes_drive"]) / 0.4))
        return lit, unlit

    def text(self):
        """Its two lines as text (what a person could read): blank while unpowered or the contrast shows nothing."""
        if not self.powered or self.contrast()[0] < 0.5:
            return [" " * 16, " " * 16]
        return self.controller.text()

    def screen(self):
        return self.controller.screen()


# An I2C character display: a 16x2 HD44780 LCD on a PCF8574 backpack (FC-S-038; design note docs/developer/I2C.md).
I2C_LCD = {"pullup_ohms": 4700.0,      # ohms: the backpack's pull-ups on SDA and SCL, each to vcc, as most fit
           "backlight_amps": 0.020,    # amps: the LED backlight through the backpack's resistor (typical, not measured)
           "logic_amps": 0.001,        # amps: the HD44780 and the PCF8574 (typical)
           "bus_farads": 100e-12,      # farads: the bus's capacitance with short leads (assumed)
           "min_supply": 4.5,          # volts: below this the display does not start (a 5 V module)
           "addresses": (0x20, 0x27, 0x38, 0x3F)}   # the backpack's address range: PCF8574 0x20-0x27, PCF8574A 0x38-0x3F


@dataclass
class I2cLcd(_RepathOnly):
    """A 16x2 character display with an I2C backpack (a PCF8574 driving an HD44780 LCD), the kind sold for Arduino
    projects. A compiled sketch talks to it at ``address`` over SDA and SCL (an Uno's A4 and A5); the screen it shows
    is read from the run (``firmware.run``). ``pullups``: whether the backpack has its own pull-up resistors."""
    address: int = 0x27
    pullups: bool = True
    kind = "i2c_lcd"
    terminals = ("vcc", "gnd", "sda", "scl")
    fidelity = "simplified"
    assumptions = ("Three layers, each with its own fidelity. The bus: whole transactions, each one ideal (an "
                   "address, its acknowledgement, the bytes), not the voltages on SDA and SCL. The display: the "
                   "HD44780's commands and its font as the datasheet gives them, with no contrast knob. The analogue "
                   "side: 4.7 kilohm pull-ups from SDA and from SCL to vcc when it has them, 100 pF on the bus "
                   "(assumed), and 21 mA from vcc (20 mA backlight, 1 mA logic, typical for such a module, not "
                   "measured). It needs 4.5 V or more.")
    rating: Rating = field(default_factory=Rating)
    units = {"address": ("", "I2C address"), "pullups": ("", "has its own pull-up resistors")}
    sources = {"address": ("typical", "the usual PCF8574 backpack's address, 0x27"),
               "pullups": ("typical", "most backpacks have them")}
    model_values = (("pullup_ohms", 4.7, "kΩ", I2C_LCD["pullup_ohms"]),
                    ("backlight_amps", 20, "mA", I2C_LCD["backlight_amps"]),
                    ("logic_amps", 1, "mA", I2C_LCD["logic_amps"]),
                    ("draw_amps", 21, "mA", I2C_LCD["backlight_amps"] + I2C_LCD["logic_amps"]),
                    ("bus_farads", 100, "pF", I2C_LCD["bus_farads"]),
                    ("min_supply", 4.5, "V", I2C_LCD["min_supply"]),
                    ("columns", 16, "", 16), ("rows", 2, "", 2))
    unknowns = ("This module's own backlight current is not known: it differs between makers and with the resistor "
                "on the backpack. Measuring a real one is on the maintainer's hardware list.",
                "The draw does not follow the backlight being switched off: it is always the backlight-on figure.",
                "Timing on the bus is not checked: a sketch that talks too fast for a real display still works here.")

    def __post_init__(self):
        if not isinstance(self.address, int) or not 0x08 <= self.address <= 0x77:
            raise ValueError("an I2C address is a number from 0x08 to 0x77, not %r" % (self.address,))
        self.shown = None          # what the last sketch run left on its screen: lcd_state as a dict (firmware.run)

    def params(self):
        return {"address": self.address, "pullups": self.pullups}

    @property
    def amps_drawn(self):
        return I2C_LCD["backlight_amps"] + I2C_LCD["logic_amps"]

    def dc_paths(self):
        vcc, gnd, sda, scl = self.nodes
        paths = [(vcc, gnd)]
        if self.pullups:
            paths += [(sda, vcc), (scl, vcc)]
        return paths

    def report(self, sol):
        """``volts``: vcc to gnd; ``amps``: drawn into vcc (its own draw, not what the pull-ups carry);
        ``sda_volts``, ``scl_volts``: the bus lines to gnd (5 V while the bus is idle)."""
        vcc, gnd, sda, scl = self.nodes
        v = _voltage(sol, vcc, gnd)
        i = self._measured(sol)
        return {"volts": v, "amps": i, "sda_volts": _voltage(sol, sda, gnd), "scl_volts": _voltage(sol, scl, gnd),
                "watts": v * i}


# A rotary encoder module (FC-S-054, QUAD): a KY-040 board with an EC11-type mechanical encoder on it.
ENCODER = {
    "pullup_ohms": 10000.0,       # typical: the KY-040's 10 kilohm pull-ups on CLK and DT
    "on_ohms": 1.0,               # typical: a closed contact, about an ohm (assumed)
    "steps_per_click": 4,         # typical: an EC11 with as many pulses as clicks makes a whole cycle a click
    "clicks_per_turn": 20,        # typical: 20 clicks a turn
    "seconds_per_click": 0.05,    # funground's default: a brisk turn by hand, a click in 50 ms
}
_GRAY = ((False, False), (True, False), (True, True), (False, True))   # (A closed, B closed) at each step of a cycle


@dataclass
class RotaryEncoder(Part):
    """A rotary encoder module (a KY-040 kind): a knob that clicks round with no end, and two contacts, A and B, that
    close to GND in turn as it goes. The module's pull-ups hold CLK (A) and DT (B) HIGH while their contacts are open.
    Pressing the knob closes SW to GND. FC-S-054 (QUAD).

    Turning it clockwise, A closes before B; anticlockwise, B before A. That order is how a program tells the way it
    turns. Each click is a whole cycle of four changes, and the knob rests between clicks with both contacts open.

    ``steps`` is where the knob is, in changes from where it started (4 a click; negative: anticlockwise).
    ``turn(clicks)`` turns it, taking the circuit's own time: the board steps through every change as its time
    moves on (``board.advance``)."""
    steps: int = 0
    pressed: bool = False
    target: int | None = None                           # where a turn in progress is going, in steps
    seconds_per_click: float = ENCODER["seconds_per_click"]
    pullup_ohms: float = ENCODER["pullup_ohms"]
    on_ohms: float = ENCODER["on_ohms"]
    kind = "rotary_encoder"
    terminals = ("vcc", "gnd", "clk", "dt", "sw")
    fidelity = "simplified"
    assumptions = ("Simplified: the encoder on a common encoder module, its contacts closing to GND through 1 ohm in a Gray-code "
                   "cycle of 4 changes a click, 20 clicks a turn; at rest between clicks both are open. CLK and DT have "
                   "the module's 10 kilohm pull-ups to VCC; SW has none, as on most such modules (its place is left "
                   "empty): give its pin INPUT_PULLUP. A turn takes the circuit's own time, 50 ms a click unless told; "
                   "between two of the board's solves it does not change. Its contacts never bounce.")
    units = {"steps": ("", "where the knob is: changes from the start, 4 a click"),
             "pressed": ("", "the knob pushed in"),
             "target": ("", "where a turn in progress is going, in changes"),
             "seconds_per_click": ("s", "how long a click takes while turning"),
             "pullup_ohms": ("Ω", "CLK's and DT's pull-ups"), "on_ohms": ("Ω", "a closed contact")}
    sources = {"steps": ("ideal", "funground's default: where it starts"),
               "pressed": ("ideal", "funground's default: not pressed"),
               "seconds_per_click": ("ideal", "funground's default: a brisk turn by hand"),
               "pullup_ohms": ("typical", "the KY-040 module's 10 kilohm resistors (assumed)"),
               "on_ohms": ("typical", "an EC11-type encoder's closed contact (assumed)")}
    model_values = (("on_ohms", 1, "Ω", 1.0), ("steps_per_click", 4, "", 4), ("clicks_per_turn", 20, "", 20),
                    ("pullup_ohms", 10, "kΩ", 10000.0), ("seconds_per_click", 50, "ms", 0.05))
    unknowns = ("Its contacts bounce for a moment at each change on a real encoder; here they never do, so a program "
                "that counts every edge sees no false counts it would see on the bench.",
                "Encoders differ in how many clicks a turn and changes a click they have: check the one you have.",
                "How much current its contacts can take is not known.")

    def params(self):
        out = {"steps": self.steps, "pressed": self.pressed}
        if self.target is not None:
            out["target"] = self.target
        return out

    @property
    def clicks(self):
        """Whole clicks from the start (negative: anticlockwise), as a knob's position is usually read."""
        return int(self.steps / ENCODER["steps_per_click"])

    @property
    def contacts(self):
        """(A closed, B closed) as the knob is now."""
        return _GRAY[self.steps % 4]

    def turn(self, clicks, seconds=None):
        """Turn the knob ``clicks`` clicks (negative: anticlockwise) over ``seconds`` of the circuit's own time
        (``seconds_per_click`` a click unless given). Added to any turn still in progress."""
        clicks = int(clicks)
        if seconds is not None and not seconds > 0:
            raise ValueError("a turn takes some time: seconds must be more than 0, not %r" % (seconds,))
        if seconds is not None and clicks:
            self._pace = seconds / abs(clicks)          # this turn's pace; the knob's own is left as it is
        start = self.steps if self.target is None else self.target
        self.target = start + clicks * ENCODER["steps_per_click"]
        if self.target == self.steps:
            self.target, self._pace = None, None

    @property
    def step_seconds(self):
        """How long each change of the turn in progress takes."""
        return (getattr(self, "_pace", None) or self.seconds_per_click) / ENCODER["steps_per_click"]

    def next_step(self):
        """+1 or -1: the next change of a turn in progress, or 0 when the knob is still."""
        if self.target is None or self.target == self.steps:
            return 0
        return 1 if self.target > self.steps else -1

    def step(self):
        """Make the next change of a turn in progress (the board calls this as its time reaches it)."""
        d = self.next_step()
        self.steps += d
        if self.target == self.steps:
            self.target, self._pace = None, None
        return d

    # --- what it is on the circuit ---------------------------------------------------------------------------------
    def resistors(self):
        vcc, gnd, clk, dt, sw = self.nodes
        a, b = self.contacts
        out = [("clk pullup", vcc, clk, self.pullup_ohms), ("dt pullup", vcc, dt, self.pullup_ohms)]
        if a:
            out.append(("a", clk, gnd, self.on_ohms))
        if b:
            out.append(("b", dt, gnd, self.on_ohms))
        if self.pressed:
            out.append(("sw", sw, gnd, self.on_ohms))
        return out

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        vcc, gnd = self.nodes[:2]
        v = _voltage(sol, vcc, gnd)
        i = sum(_voltage(sol, a, b) / ohms for what, a, b, ohms in self.resistors() if what.endswith("pullup"))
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


# A foil touch sensor (FC-S-056, CAP): a piece of foil on a pin, read by how long it takes to charge.
TOUCH = {
    "plate_farads": 10e-12,       # typical: a few square centimetres of foil, its wire and the pin, to their
                                  # surroundings (assumed; measure yours)
    "body_farads": 100e-12,       # typical: a person to their surroundings, the 100 pF of the human-body model
    "send_ohms": 1e6,             # the CapacitiveSensor library's suggested resistor, 1 megohm and up
    "timeout_seconds": 2.0,       # the library's CS_Timeout_Millis: 2000 ms
}


@dataclass
class TouchPlate(Capacitor):
    """A touch sensor made of foil (FC-S-056, CAP): a plate of foil on a pin, which is a small capacitor to the
    things round it. Touch it and your body joins it, and the capacitor is ten times bigger. A board times how long a
    resistor takes to charge it (``board.capacitive_sense``): longer means touched.

    ``plate_farads``: the foil, its wire and the pin, to their surroundings; ``body_farads``: what a touch adds;
    ``touched``: a finger on it. Its capacitance (``farads``) follows these."""
    touched: bool = False
    plate_farads: float = TOUCH["plate_farads"]
    body_farads: float = TOUCH["body_farads"]
    kind = "touch_plate"
    terminals = ("plate", "gnd")
    fidelity = "simplified"
    units = {"touched": ("", "a finger on it"), "plate_farads": ("F", "the foil, its wire and the pin, to their "
             "surroundings"), "body_farads": ("F", "what a touch adds"), "start_volts": ("V", "voltage at the start")}
    sources = {"touched": ("ideal", "funground's default: nobody touching"),
               "plate_farads": ("typical", "a few square centimetres of foil and its wire (assumed: measure yours)"),
               "body_farads": ("typical", "the human-body model's 100 pF, a person to their surroundings"),
               "start_volts": ("ideal", "funground's default: empty")}
    model_values = (("plate_farads", 10, "pF", 10e-12), ("body_farads", 100, "pF", 100e-12),
                    ("step_error", 0.1, "%", 0.001))
    assumptions = ("Simplified: the foil is a capacitor from its pin to GND, 10 pF untouched; a touch adds the body's "
                   "100 pF at once, all of it, as if the finger were on bare foil. A real body's capacitance is to "
                   "the room and the earth, not to the board's GND, and only part of it couples through a cover. "
                   "Repath sizes the time steps so the error in each stays under about 0.1 %.")
    unknowns = ("How much a real body adds depends on the person, their shoes, the room and the cover on the foil: "
                "measure untouched and touched readings on the bench and set the threshold between them.",
                "Mains hum picked up by a body, and the board's own noise, are not modelled: real readings jump "
                "about.")

    def __post_init__(self):
        self.farads = self._total()
        super().__post_init__()

    def _total(self):
        plate = getattr(self, "plate_farads", TOUCH["plate_farads"])
        body = getattr(self, "body_farads", TOUCH["body_farads"])
        return plate + (body if getattr(self, "touched", False) else 0.0)

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name in ("touched", "plate_farads", "body_farads"):
            super().__setattr__("farads", self._total())

    def params(self):
        return {"touched": self.touched, "plate_farads": self.plate_farads, "body_farads": self.body_farads,
                "start_volts": self.start_volts}



# A ring of WS2812B colour pixels ("NeoPixels", FC-S-059, NEO): each pixel is three LEDs (green, red, blue) and a chip
# that takes its colour from the data line and passes the rest on. Whole frames only: no bit's own waveform.
PIXELS = {
    "bit_seconds": 1.25e-6,       # datasheet: WS2812B, one bit every 1.25 µs (800 kHz)
    "bits_per_pixel": 24,         # datasheet: 8 bits each of green, red and blue, in that order
    "reset_seconds": 50e-6,       # datasheet: WS2812B, the line held LOW 50 µs latches the frame (newer parts: 280 µs)
    "min_supply_volts": 3.5,      # datasheet: WS2812B, VDD 3.5 V to 5.3 V
    "high_share": 0.7,            # datasheet: WS2812B, a HIGH on DIN is at least 0.7 x VDD
    "channel_amps": 0.020,        # typical: about 20 mA a colour at full, 60 mA a pixel at full white
    "rated_volts": 5.0,           # the supply the current above is for
    "input_ohms": 1e8,            # assumed: DIN, a chip's input, as the board's own pins are taken
}


def _hex(rgb):
    return "%02X%02X%02X" % tuple(rgb)


@dataclass
class PixelRing(Part):
    """A ring of WS2812B colour pixels (a "NeoPixel" ring): VDD and GND power it, DIN takes the colours from a pin.

    Each pixel lights in the colour last latched (``colors``, one "RRGGBB" a pixel, as a string). The ring draws
    from VDD what its lit pixels need: about 20 mA for each colour at full, in proportion to how bright it is set,
    so a whole ring at full white is close to a USB port's 500 mA. The board sends it colours a whole frame at a time
    (``board.neopixel(pin, count)``, then ``.show()``), taking the time the frame takes on the wire."""
    count: int = 16
    colors: str = ""
    kind = "pixel_ring"
    terminals = ("vdd", "din", "gnd")
    fidelity = "simplified"
    assumptions = ("Whole frames only: each pixel takes 24 bits (green, red, blue) at 1.25 µs a bit, and a frame "
                   "is latched once DIN has been held LOW for 50 µs; no bit's own waveform is solved. Each colour of "
                   "each pixel draws its share of 20 mA at full, at 5 V, as a resistance from VDD to GND (so less if "
                   "VDD sags; real pixels hold their current). DIN is a 100 megohm input; a HIGH on it must reach "
                   "0.7 of VDD, and VDD at least 3.5 V, or no colour is taken.")
    units = {"count": ("", "pixels on the ring"), "colors": ("", "each pixel's colour as RRGGBB, as last latched")}
    sources = {"count": ("typical", "a common ring of sixteen"), "colors": ("ideal", "funground's default: all dark")}
    model_values = (("bits_per_pixel", 24, "", 24), ("bit_seconds", 1.25, "µs", 1.25e-6),
                    ("reset_seconds", 50, "µs", 50e-6), ("channel_amps", 20, "mA", 0.020),
                    ("rated_volts", 5, "V", 5.0), ("input_ohms", 100, "megohm", 1e8), ("high_share", 0.7, "", 0.7),
                    ("min_supply_volts", 3.5, "V", 3.5))
    unknowns = ("How bright a colour looks is not known: the eye does not see the steps from dark to full as even, "
                "and the three colours differ in brightness.",
                "The current a dark pixel's chip draws is not known: here a dark ring draws nothing.",
                "Rings differ in which colour order they take and in how long a LOW latches a frame: check yours.",
                "Its DOUT is not modelled: one ring a pin, with nothing chained after it.")

    def __post_init__(self):
        self.count = int(self.count)
        if self.count < 1:
            raise ValueError("a ring has at least one pixel, not %r" % self.count)

    def params(self):
        return {"count": self.count, "colors": self.colors}

    @property
    def pixels(self):
        """Each pixel's (red, green, blue), 0 to 255, as last latched; dark where nothing was latched."""
        words = self.colors.split()
        out = [tuple(int(w[k:k + 2], 16) for k in (0, 2, 4)) for w in words[:self.count]]
        return out + [(0, 0, 0)] * (self.count - len(out))

    def latch(self, pixels):
        """Take a frame's colours: the first ``count`` of ``pixels``; pixels the frame did not reach keep theirs."""
        now = self.pixels
        for k, rgb in enumerate(list(pixels)[:self.count]):
            now[k] = tuple(min(255, max(0, int(c))) for c in rgb)
        self.colors = " ".join(_hex(rgb) for rgb in now)

    @property
    def load_amps(self):
        """What the lit pixels draw at 5 V: each colour's share of 20 mA."""
        return PIXELS["channel_amps"] * sum(sum(rgb) for rgb in self.pixels) / 255.0

    def resistors(self):
        vdd, din, gnd = self.nodes
        amps = self.load_amps
        load = PIXELS["rated_volts"] / amps if amps > 0 else 1.0 / GMIN
        return [("load", vdd, gnd, load), ("din", din, gnd, PIXELS["input_ohms"])]

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        vdd, din, gnd = self.nodes
        v = _voltage(sol, vdd, gnd)
        i = v / self.resistors()[0][3]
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



# An infrared receiver (a VS1838B, FC-S-061, IR): it hears 38 kHz bursts of infrared light and pulls its output LOW for
# each one. The bursts themselves come from a remote (infrared.Remote): the receiver keeps when each one is.
IR = {
    "min_volts": 2.7,             # typical: a VS1838B works from 2.7 V to 5.5 V
    "amps": 0.0015,               # typical: about 1.5 mA from its supply
    "pullup_ohms": 30000.0,       # assumed: its output's own pull-up, about 30 kilohms (as similar receivers have)
    "on_ohms": 100.0,             # assumed: its output transistor, pulling LOW, about 100 ohms
    "carrier_hertz": 38000.0,     # typical: the carrier it is tuned to
}


@dataclass
class IRReceiver(Part):
    """An infrared receiver module (a VS1838B): OUT, GND and VCC. It hears the 38 kHz bursts a remote sends and gives
    its output LOW for each burst, HIGH (its own pull-up) between them: the bursts, inverted, without the carrier.

    A remote aimed at it (``infrared.Remote.aim``) puts its bursts on the receiver's timeline (``bursts``, in the
    circuit's time); the board's time going on (``board.advance``) plays them, so OUT follows."""
    kind = "vs1838b"
    terminals = ("out", "gnd", "vcc")
    fidelity = "simplified"
    assumptions = ("Its output is LOW exactly while a burst of 38 kHz light arrives, through about 100 ohms, and "
                   "HIGH through its own pull-up of about 30 kilohms between bursts: no delay, no stretching of the "
                   "bursts, no noise. It draws 1.5 mA as a resistor would (less from a lower supply), and hears "
                   "nothing with VCC under 2.7 V.")
    units = {}
    sources = {}
    model_values = (("carrier_hertz", 38, "kHz", 38000.0), ("on_ohms", 100, "Ω", 100.0),
                    ("pullup_ohms", 30, "kilohms", 30000.0), ("amps", 1.5, "mA", 0.0015), ("min_volts", 2.7, "V", 2.7))
    unknowns = ("A real receiver lengthens each burst a little and shortens each gap; how much is not known here.",
                "How far away and how far off to the side a remote still works is not known: aimed means heard.",
                "Sunlight, lamps and other remotes that a real receiver also hears are not modelled.")

    def __post_init__(self):
        self.bursts = []                                  # (start, end) in the circuit's time, oldest first
        self.active = False                               # a burst is arriving now: OUT is pulled LOW
        self.remote = None                                # the remote aimed at it, if any
        self.time = 0.0                                   # how far its timeline has been played

    def resistors(self):
        out, gnd, vcc = self.nodes
        found = [("load", vcc, gnd, 5.0 / IR["amps"]), ("pullup", vcc, out, IR["pullup_ohms"])]
        if self.active:
            found.append(("pull_down", out, gnd, IR["on_ohms"]))
        return found

    def stamp(self, s, x, t):
        for _, a, b, ohms in self.resistors():
            s.conductance(a, b, 1.0 / ohms)

    def dc_paths(self):
        return [(a, b) for _, a, b, _ in self.resistors()]

    def report(self, sol):
        out, gnd, vcc = self.nodes
        v = _voltage(sol, vcc, gnd)
        i = sum(_voltage(sol, a, b) / ohms for _, a, b, ohms in self.resistors() if a == vcc)
        return {"volts": v, "amps": i, "watts": v * i, "out_volts": _voltage(sol, out, gnd)}

    def hearing(self, within=0.05):
        """True if a burst arrived in the last ``within`` seconds (50 ms: long enough to see)."""
        return any(start <= self.time and end > self.time - within for start, end in self.bursts)

    def burst_at(self, t):
        return any(start <= t < end for start, end in self.bursts)

    def edges(self, start, end):
        """The times in [start, end) at which OUT changes, each with True for a burst starting, False for one ending."""
        found = []
        for a, b in self.bursts:
            if start <= a < end:
                found.append((a, True))
            if start <= b < end:
                found.append((b, False))
        return sorted(found)

    def watch(self, result, seconds):
        """The board moves its time on by ``seconds``: play the bursts in that stretch; OUT is as at its end."""
        start = result.circuit.time
        self.time = start + seconds
        self.active = self.burst_at(self.time)
        self.bursts = [(a, b) for a, b in self.bursts if b > start - 1.0]     # keep the last second

KINDS = {cls.kind: cls for cls in (Resistor, Switch, Potentiometer, LightSensor, VoltageSource, Diode, LED,
                                   Capacitor, NPN, NMOS, Regulator, Piezo, Servo, TMP36, Ultrasonic, SoilProbe,
                                   MotionSensor, SoundSensor, Rectifier, Inductor, Motor, Relay, NPN2N2222,
                                   Darlington, RealTimeClock, MotionSensor6050, OledDisplay, LcdBackpack,
                                   HumiditySensor, SlotSensor, LineSensor, ShiftRegister, MotorDriver,
                                   DarlingtonArray, Stepper, CharacterLcd, I2cLcd, RotaryEncoder, TemperatureProbe,
                                   TouchPlate, Segment, PixelRing, CardReader, IRReceiver, GateChip, FlipFlop,
                                   Counter, Decoder, SchmittInverter)}
