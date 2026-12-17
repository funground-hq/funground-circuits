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

    def state(self):
        """What the part is doing now that is not in its document (a servo's current): a change starts a new run."""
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


@dataclass
class NPN(_RepathOnly):
    """An NPN transistor (2N3904-like): a small current into the base lets a current up to ``beta`` times larger flow
    from collector to emitter. Gummel-Poon's simplest case (Ebers-Moll with the Early effect), as Repath solves it."""
    saturation: float = 6.734e-15                      # Is, amps
    beta: float = 416.4                                # forward current gain (BF)
    beta_reverse: float = 0.7371                       # reverse current gain (BR)
    early_volts: float = 74.03                         # Early voltage (VAF)
    kind = "npn"
    terminals = ("collector", "base", "emitter")
    fidelity = "typical"
    assumptions = ("The Ebers-Moll model with the Early effect, from the 2N3904's published SPICE numbers: the "
                   "collector current is set by the base-emitter voltage, about beta times the base current while "
                   "the transistor is not saturated. No junction capacitance, no series resistances, no heating.")
    rating: Rating = field(default_factory=lambda: Rating(max_current=0.2, max_power=0.625,
                                                         source="2N3904 datasheet: 200 mA, 625 mW", label="datasheet"))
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
class NMOS(_RepathOnly):
    """An N-channel MOSFET (2N7000-like): a voltage on the gate, above its threshold, lets current flow from drain to
    source. The gate takes no current. The square-law (Shichman-Hodges) model, as Repath solves it."""
    threshold: float = 2.1                             # Vto, volts
    gain: float = 0.2                                  # Kp, amps per volt squared (W = L = 1)
    kind = "nmos"
    terminals = ("drain", "gate", "source")
    fidelity = "simplified"
    assumptions = ("The square-law model: no current below the threshold, then (Kp / 2)(Vgs - Vth)^2 when fully "
                   "on, and a resistance of about 1.7 ohms with 5 V on the gate. Its gate capacitance is Repath's "
                   "default; no body diode, no heating.")
    rating: Rating = field(default_factory=lambda: Rating(max_current=0.2, max_power=0.4,
                                                         source="2N7000 datasheet: 200 mA, 400 mW", label="datasheet"))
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
# How its arm moves (CIR-29), as FC-S-060's motion does with no load: it turns towards the angle its pulses ask for.
SERVO = {
    "degrees_per_second": 600.0,  # SG90 datasheet: 0.1 s for 60 degrees at 4.8 V, with nothing on its arm
    "stall_newton_metres": 1.8 * 9.80665 / 100,   # SG90 datasheet: 1.8 kgf·cm at 4.8 V, 0.1765 N·m
    "min_volts": 4.0,             # assumed: below this an SG90 (rated 4.8 V) does not turn
    "band_degrees": 2.0,          # assumed: within this of its angle, it pushes less the closer it is
    "there_degrees": 0.5,         # assumed: within this, and slower than 1 degree a second, it is there (idle)
    "step_seconds": 0.001,        # the arm is moved on in steps of at most 1 ms
}
GRAVITY = 9.80665                # m/s², standard gravity


@dataclass
class Servo(_RepathOnly):
    """A hobby servo (SG90-like): a load on its supply, a signal input, and an arm that turns towards the angle its
    pulses ask for (``servo_write``) as the board's time goes on (``watch``, which the board calls).

    With nothing on its arm it turns at 600 degrees a second. ``mass_g`` grams at ``arm_mm`` from its shaft make it
    work: gravity pulls the mass down, and the mass must be got moving (its inertia). The mass is straight above the
    shaft at the angle ``upright`` (a body standing on it: an upside-down pendulum). A body, not a point, has inertia
    of its own about its centre too, ``inertia_g_cm2`` (``funground_circuits.body`` works it out from blocks). The
    world can move ``upright`` (the foot under the servo rocking) at ``upright_turn`` degrees a second. Too much, and
    it slows, stalls (draws 650 mA) or is pushed back. ``load`` says what it is doing: "idle", "moving" or "stalled".
    Made with ``load="stalled"``, its arm is held (``held``): it does not turn and draws its stall current. An
    MPU-6050 made ``on`` it rides on its load and feels it move (CIR-30)."""
    load: str = "moving"
    angle: float = 90.0
    mass_g: float = 0.0
    arm_mm: float = 0.0
    upright: float = 90.0
    held: bool | None = None
    inertia_g_cm2: float = 0.0
    upright_turn: float = 0.0
    kind = "servo"
    terminals = ("plus", "gnd", "signal")
    fidelity = "typical"
    assumptions = ("Its arm is driven as a small DC motor through gears: the torque it can give falls in a straight "
                   "line from 1.8 kgf·cm (0.18 N·m) standing still to nothing at 600 degrees a second (an SG90's "
                   "datasheet, at 4.8 V, used at any supply from 4 V up; under 4 V, or without pulses, it does not "
                   "turn and holds where it is). It pushes fully until within 2 degrees of the angle asked, then less "
                   "the closer it is (assumed). A load is a point mass on a light arm: gravity's pull is mass times g "
                   "times the arm times the sine of how far from upright it is, and its inertia is mass times the arm "
                   "squared, plus the load's own about its centre (a body's, ``inertia_g_cm2``). The angle at which "
                   "it is upright can be moved by the world (``upright_turn``: a foot rocking under it), but the foot "
                   "is not pushed back, and its own turning and moving are not felt by the load. The motor's and "
                   "gears' own inertia and play are not modelled. Its current follows its work: 10 mA holding still, "
                   "250 mA turning freely, rising in a straight line to 650 mA at its stall torque (an SG90 as "
                   "commonly measured, not a datasheet), falling away as its supply falls towards nothing. It stops "
                   "at 0 and 180 degrees. Its signal input is taken as 10 kilohms to gnd.")
    rating: Rating = field(default_factory=Rating)
    units = {"load": ("", "what it is doing: idle, moving or stalled"), "angle": ("°", "where its arm is"),
             "mass_g": ("g", "a mass on its arm"), "arm_mm": ("mm", "how far the mass is from its shaft"),
             "upright": ("°", "the angle at which the mass is straight above the shaft"),
             "held": ("", "its arm held so it cannot turn"),
             "inertia_g_cm2": ("g·cm²", "its load's own inertia about its centre (a body's, not a point's)"),
             "upright_turn": ("°/s", "how fast the angle at which it is upright moves (the foot under it)")}
    sources = {"load": ("typical", "funground's default: moving"),
               "angle": ("ideal", "funground's default: half way"),
               "mass_g": ("ideal", "funground's default: nothing on its arm"),
               "arm_mm": ("ideal", "funground's default: nothing on its arm"),
               "upright": ("ideal", "funground's default: straight up at 90 degrees"),
               "held": ("ideal", "funground's default: free, unless made stalled"),
               "inertia_g_cm2": ("ideal", "funground's default: a point mass, none of its own"),
               "upright_turn": ("ideal", "funground's default: the foot under it still")}
    model_values = (("idle_amps", 10, "mA", SERVO_AMPS["idle"]), ("moving_amps", 250, "mA", SERVO_AMPS["moving"]),
                    ("stalled_amps", 650, "mA", SERVO_AMPS["stalled"]), ("supply_volts", 5, "V", 5.0),
                    ("signal_ohms", 10, "kΩ", SERVO_SIGNAL_OHMS),
                    ("degrees_per_second", 600, "°/s", SERVO["degrees_per_second"]),
                    ("stall_torque", 1.8, "kgf·cm", SERVO["stall_newton_metres"]),
                    ("stall_newton_metres", 0.18, "N·m", SERVO["stall_newton_metres"]),
                    ("datasheet_volts", 4.8, "V", 4.8), ("min_volts", 4, "V", SERVO["min_volts"]),
                    ("band", 2, "°", SERVO["band_degrees"]), ("there", 0.5, "°", SERVO["there_degrees"]),
                    ("step", 1, "ms", SERVO["step_seconds"]), ("gravity", 9.80665, "m/s²", GRAVITY),
                    ("stops", 180, "°", 180.0), ("g_cm2", 1, "g·cm²", 1e-7))
    unknowns = ("This servo's own currents are not known: they differ between makers and with the load on its arm.",
                "The bursts of current a moving servo really draws are not modelled: only their level.",
                "How its torque and speed change with its supply is not known: the datasheet's figures, for one "
                "supply, are used for every supply it turns at.",
                "Its own control loop is not known: how hard it pushes near the angle asked, and whether it "
                "overshoots, differ between servos.",
                "Its gears' play and friction, and the motor's own inertia, are not modelled: a real arm wobbles a "
                "little and can be pushed back a degree or two.")

    def __post_init__(self):
        if self.load not in SERVO_AMPS:
            raise ValueError("a servo's load is idle, moving or stalled, not %r" % (self.load,))
        if self.mass_g < 0 or self.arm_mm < 0 or self.inertia_g_cm2 < 0:
            raise ValueError("a servo's mass_g, arm_mm and inertia_g_cm2 cannot be negative")
        self.angle = float(self.angle)
        if self.held is None:
            self.held = self.load == "stalled"
        self.moving = False
        self.target = None
        self.speed = 0.0                               # degrees a second, + towards 180
        self.amps = None                               # its current over the last watch; None: its load's figure

    @property
    def amps_drawn(self):
        if self.held:
            return SERVO_AMPS["stalled"]
        return SERVO_AMPS[self.load] if self.amps is None else self.amps

    @property
    def inertia(self):
        """Its load's moment of inertia about the shaft, kg·m²: the mass at its arm, and the load's own (1 g·cm² is
        1e-7 kg·m²)."""
        return self.mass_g / 1000 * (self.arm_mm / 1000) ** 2 + self.inertia_g_cm2 * 1e-7

    def gravity_torque(self, angle=None):
        """Gravity's torque on its arm at ``angle`` (its own by default), N·m, + towards 180 degrees."""
        lean = math.radians((self.angle if angle is None else angle) - self.upright)
        return self.mass_g / 1000 * GRAVITY * self.arm_mm / 1000 * math.sin(lean)

    def params(self):
        return {"load": self.load, "angle": self.angle, "mass_g": self.mass_g, "arm_mm": self.arm_mm,
                "upright": self.upright, "held": self.held, "inertia_g_cm2": self.inertia_g_cm2,
                "upright_turn": self.upright_turn}

    def state(self):
        return self.amps_drawn                         # what it draws is set by its work, not by its document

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

    def riders(self, circuit):
        """The sensors riding on its load (an MPU-6050 made ``on`` it)."""
        return [p for p in circuit.parts if getattr(p, "on", None) == self.name]

    @property
    def lean(self):
        """How far its load leans from straight up, degrees: its angle less ``upright``."""
        return self.angle - self.upright

    def watch(self, result, seconds):
        """The circuit stays as ``result`` for ``seconds``: turn towards the asked angle (the board calls this)."""
        self.target = self.asked(result.circuit)
        riders = self.riders(result.circuit)
        powered = result.ok and _voltage(result.solution, self.nodes[0], self.nodes[1]) >= SERVO["min_volts"]
        if self.held or self.target is None or not powered:
            self.moving, self.speed = False, 0.0       # held, or not driven: it stays where it is
            if not self.held:
                self.load, self.amps = "idle", None
            self._still(seconds, riders)
            return
        self.amps = self.move(self.target, seconds, riders)

    def _still(self, seconds, riders):
        """Its arm still for ``seconds``: only the foot under it moves its load (and what rides on it)."""
        if seconds <= 0:
            return
        steps = max(1, math.ceil(seconds / SERVO["step_seconds"] - 1e-9))
        h = seconds / steps
        for _ in range(steps):
            self.upright += self.upright_turn * h
            for r in riders:
                r.carry(self.lean, -self.upright_turn, 0.0, h, r.at_mm)

    def move(self, target, seconds, riders=()):
        """Turn its arm towards ``target`` for ``seconds``, powered, and return the current it drew on average. The
        foot under it turns ``upright`` on at ``upright_turn``; ``riders`` feel its load move, each 1 ms step."""
        if seconds <= 0:
            return self.amps
        w_free = math.radians(SERVO["degrees_per_second"])            # rad/s
        t_stall = SERVO["stall_newton_metres"]
        j = self.inertia
        steps = max(1, math.ceil(seconds / SERVO["step_seconds"] - 1e-9))
        h = seconds / steps
        w = math.radians(self.speed)
        charge, stalled = 0.0, 0.0
        for _ in range(steps):
            self.upright += self.upright_turn * h
            w_before = w
            gap = target - self.angle
            push = max(-1.0, min(1.0, gap / SERVO["band_degrees"]))
            pull = self.gravity_torque()
            # J dw/dt = t_stall (push - w / w_free) + pull, the motor's damping taken at the new speed (stable for
            # any J, and for no load at all the arm turns at once at the speed its push gives)
            w = (j * w + h * (t_stall * push + pull)) / (j + h * t_stall / w_free)
            turn = math.degrees(w * h)
            if abs(gap) <= SERVO["band_degrees"] and abs(turn) > abs(gap) and gap * turn > 0 and j == 0:
                turn = gap                                             # no load: it stops on the angle asked
            angle = self.angle + turn
            if angle <= 0.0 or angle >= 180.0:                          # its stops
                angle, w = min(180.0, max(0.0, angle)), 0.0
            self.angle = angle
            for r in riders:                           # the load's lean, its turning, and how fast that changes
                r.carry(self.lean, math.degrees(w) - self.upright_turn, math.degrees(w - w_before) / h, h,
                        r.at_mm)
            torque = t_stall * (push - w / w_free)                     # what the motor gives
            amps = (SERVO_AMPS["idle"] + (SERVO_AMPS["moving"] - SERVO_AMPS["idle"]) * abs(w) / w_free
                    + (SERVO_AMPS["stalled"] - SERVO_AMPS["idle"]) * abs(torque) / t_stall)
            charge += h * min(SERVO_AMPS["stalled"], amps)                # at most its stall current
            if abs(push) >= 1.0 and w * push < 0.02 * w_free:            # pushing fully, and getting nowhere
                stalled += h
        self.speed = math.degrees(w)
        there = abs(target - self.angle) <= SERVO["there_degrees"] and abs(self.speed) < 1.0
        self.moving = not there
        self.load = "idle" if there else "stalled" if stalled >= seconds / 2 else "moving"
        return charge / seconds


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
# Its noise (CIR-29), from the MPU-6050 datasheet: a noise density, so the noise grows with the bandwidth its low-pass
# filter (register 0x1A, DLPF_CFG 0 to 6) lets through. At power-up (DLPF_CFG 0): 6.4 mg and 0.08 °/s, root mean square.
MPU6050_NOISE = {"accel_g_per_root_hz": 400e-6, "gyro_dps_per_root_hz": 0.005}
ACCEL_BANDWIDTH = (260, 184, 94, 44, 21, 10, 5, 260)    # Hz, by DLPF_CFG (7 is reserved: taken as 0)
GYRO_BANDWIDTH = (256, 188, 98, 42, 20, 10, 5, 256)


@dataclass
class MotionSensor6050(_I2cModule):
    """An MPU-6050 motion sensor module (the GY-521 kind): an accelerometer, which feels gravity and so how the board
    is tilted, and a gyroscope, which feels how fast it is turning. It answers over I2C at address 0x68 (0x69 with
    its AD0 pin HIGH: ``ad0``). It wakes up asleep: a program writes 0 to its register 0x6B first. FC-S-044 (CIR-5).

    ``pitch`` and ``roll`` (degrees) tilt it; ``turn`` (degrees a second about x, y and z) turns it. Lying flat and
    still, it feels 1 g straight up its z axis and no turning.

    Made ``on`` a servo (CIR-30), it rides on the servo's load ``at_mm`` from the shaft, its z axis along the load
    and its y axis along the shaft: its pitch is the load's lean, its turning about y the load's, and it feels the
    load's swing as well as gravity. What it reads then passes through its low-pass filter (register 0x1A), so it
    lags what it rides on."""
    pitch: float = 0.0                                 # nose up, about its y axis
    roll: float = 0.0                                  # right side down, about its x axis
    turn_x: float = 0.0                                # degrees a second about its x axis (also ``turn``, all three)
    turn_y: float = 0.0
    turn_z: float = 0.0
    celsius: float = MPU6050["celsius"]
    ad0: bool = False
    noise: bool = False                                # its datasheet noise on every reading (CIR-29)
    gyro_bias: float = 0.0                             # degrees a second it reads when still, on each axis
    seed: int = 0                                      # where its noise starts, so a run can be repeated
    on: str = ""                                       # the servo whose load it rides on (CIR-30), if any
    at_mm: float = 0.0                                 # how far from that servo's shaft, along its load
    pullup_ohms: float = MPU6050["pullup_ohms"]
    supply_ohms: float = MPU6050["supply_ohms"]
    min_volts = 3.0                                    # the module's regulator needs about this much on VCC
    kind = "mpu6050"
    model_name = "MPU-6050"
    fidelity = "simplified"
    assumptions = ("Simplified: a register-level I2C device. Its accelerometer reads gravity alone, from ``pitch`` and "
                   "``roll``, and its gyroscope reads ``turn_x``, ``turn_y`` and ``turn_z``: exactly, unless "
                   "``noise`` adds its datasheet noise (400 µg and 0.005 °/s per root hertz, over the bandwidth its "
                   "low-pass filter, register 0x1A, lets through: 6.4 mg and 0.08 °/s at power-up), as white noise, "
                   "fresh each time the circuit's time has moved on, the same for every read at one moment; and "
                   "``gyro_bias`` adds a fixed offset to each turning. No drift. Moved about without tilting, it "
                   "feels nothing, unless it rides on a servo's load (``on``): then it feels the load's swing "
                   "too (the load's turning's rate times ``at_mm`` across it, its turning squared times ``at_mm`` "
                   "along it, the shaft taken as still), and all it reads passes through its low-pass filter, taken "
                   "as one first-order lag at the bandwidth register 0x1A sets (10 Hz: a lag of 16 ms; its datasheet "
                   "gives each setting's bandwidth and delay, 13.8 ms at 10 Hz, not the filter's shape). Its full "
                   "scales follow registers 0x1B and 0x1C (16384 counts per g at 2 g, 131 per degree a second at "
                   "250). It wakes up asleep (0x40 in register 0x6B), reading zeros until a program clears that. Its "
                   "sample rate, interrupts, FIFO and motion processor are not modelled: their registers keep what "
                   "is written; its filter is modelled only while it rides on a load. The module's 2.2 kilohm "
                   "pull-ups and its draw (1.25 kilohms, about 4 mA at 5 V) are on the circuit.")
    units = {"pitch": ("°", "tilt nose up"), "roll": ("°", "tilt right side down"),
             "turn_x": ("°/s", "turning about x"), "turn_y": ("°/s", "turning about y"),
             "turn_z": ("°/s", "turning about z"), "celsius": ("°C", "temperature it reports"),
             "ad0": ("", "AD0 pin HIGH (address 0x69)"), "noise": ("", "its datasheet noise on every reading"),
             "gyro_bias": ("°/s", "what its gyroscope reads when still"), "seed": ("", "where its noise starts"),
             "on": ("", "the servo whose load it rides on"), "at_mm": ("mm", "how far from that servo's shaft"),
             "pullup_ohms": ("Ω", "pull-ups on SDA and SCL"),
             "supply_ohms": ("Ω", "its own draw, as a resistance")}
    sources = {"pitch": ("ideal", "funground's default: lying flat"), "roll": ("ideal", "funground's default: flat"),
               "turn_x": ("ideal", "funground's default: still"), "turn_y": ("ideal", "funground's default: still"),
               "turn_z": ("ideal", "funground's default: still"), "celsius": ("typical", "funground's default: a room"),
               "ad0": ("typical", "a GY-521's AD0 pulled LOW on the board"),
               "noise": ("ideal", "funground's default: no noise"),
               "gyro_bias": ("ideal", "funground's default: none (a real one's is up to ±20 °/s, its datasheet)"),
               "seed": ("ideal", "funground's default: 0"),
               "on": ("ideal", "funground's default: on nothing, tilted and turned by hand"),
               "at_mm": ("ideal", "funground's default: at the shaft"),
               "pullup_ohms": ("typical", "a GY-521 module's pull-ups (assumed)"),
               "supply_ohms": ("datasheet", "MPU-6050 datasheet: 3.9 mA with both sensors on, at 5 V")}
    model_values = (("address", 0x68, "", 0x68), ("address_ad0", 0x69, "", 0x69), ("wake_register", 0x6B, "", 0x6B),
                    ("sleep", 0x40, "", 0x40), ("accel_config", 0x1C, "", 0x1C), ("gyro_config", 0x1B, "", 0x1B),
                    ("accel_lsb", 16384, "", 16384.0), ("gyro_lsb", 131, "", 131.0), ("accel_range", 2, "g", 2.0),
                    ("gyro_range", 250, "°/s", 250.0), ("min_volts", 3, "V", 3.0), ("one_g", 1, "g", 1.0),
                    ("pullup_ohms", 2.2, "kΩ", MPU6050["pullup_ohms"]), ("supply_ohms", 1.25, "kΩ", 1250.0),
                    ("draw", 4, "mA", 4e-3), ("datasheet_draw", 3.9, "mA", 3.9e-3), ("supply", 5, "V", 5.0),
                    ("who_am_i", 0x75, "", 0x75), ("config", 0x1A, "", 0x1A),
                    ("accel_noise", 400, "µg/√Hz", MPU6050_NOISE["accel_g_per_root_hz"]),
                    ("gyro_noise", 0.005, "°/s/√Hz", MPU6050_NOISE["gyro_dps_per_root_hz"]),
                    ("accel_bandwidth", 260, "Hz", 260.0), ("gyro_bandwidth", 256, "Hz", 256.0),
                    ("accel_rms", 6.4, "mg", 400e-6 * math.sqrt(260)),
                    ("gyro_rms", 0.08, "°/s", 0.005 * math.sqrt(256)),
                    ("filter_lag", 16, "ms", 1 / (2 * math.pi * 10)), ("lag_bandwidth", 10, "Hz", 10.0),
                    ("datasheet_delay", 13.8, "ms", 13.8e-3))
    unknowns = ("This chip's own offsets are not known: a real one reads a little off, its gyroscope by up to tens "
                "of degrees a second, differently for every chip, so programs calibrate it. ``gyro_bias`` sets one "
                "for the gyroscope; the accelerometer's is not modelled.",
                "How its offsets drift as it warms is not modelled.",
                "Moving it without tilting it (shaking, a car braking) is not modelled: it feels gravity only, and "
                "riding on a servo's load, the load's swing about a still shaft.",
                "Its low-pass filter's real shape is not known: its datasheet gives each setting's bandwidth and "
                "delay only, so it is taken as a single lag.")

    def __post_init__(self):
        self.pointer = 0
        self._noise_at = None                          # the circuit time its noise was last drawn, and the draw
        self._drawn = (0.0,) * 6
        self._rng = random.Random(self.seed)
        self._felt = None                              # riding on a load: what it feels, through its filter
        self._reset()

    def noise_rms(self):
        """Its noise now, root mean square: (accelerometer in g, gyroscope in degrees a second), from register 0x1A."""
        cfg = self.registers[0x1A] & 7
        return (MPU6050_NOISE["accel_g_per_root_hz"] * math.sqrt(ACCEL_BANDWIDTH[cfg]),
                MPU6050_NOISE["gyro_dps_per_root_hz"] * math.sqrt(GYRO_BANDWIDTH[cfg]))

    def _noise(self, circuit_time):
        """Its six noises (acceleration x, y, z in g, turning x, y, z in °/s): new when time has moved on."""
        if not self.noise:
            return (0.0,) * 6
        if circuit_time is None or circuit_time != self._noise_at:
            a, w = self.noise_rms()
            self._drawn = tuple(self._rng.gauss(0.0, a) for _ in range(3)) + tuple(self._rng.gauss(0.0, w)
                                                                                   for _ in range(3))
            self._noise_at = circuit_time
        return self._drawn

    def _reset(self):
        self.registers = [0] * 0x76
        self.registers[0x6B] = 0x40                    # PWR_MGMT_1 at power-up: asleep
        self.registers[0x75] = 0x68                    # WHO_AM_I: always 0x68, whatever AD0 says

    @property
    def address(self):
        return 0x69 if self.ad0 else 0x68

    def params(self):
        return {"pitch": self.pitch, "roll": self.roll, "turn_x": self.turn_x, "turn_y": self.turn_y,
                "turn_z": self.turn_z, "celsius": self.celsius, "ad0": self.ad0, "noise": self.noise,
                "gyro_bias": self.gyro_bias, "seed": self.seed, "on": self.on, "at_mm": self.at_mm}

    def felt(self, swing=(0.0, 0.0)):
        """What it feels now, before its filter: acceleration x, y, z in g (gravity, and ``swing``: the load's
        sideways and inward acceleration at it, in m/s²) and turning x, y, z in degrees a second."""
        th, ph = math.radians(self.pitch), math.radians(self.roll)
        across, inward = swing
        return [-math.sin(th) + across / GRAVITY, math.sin(ph) * math.cos(th),
                math.cos(ph) * math.cos(th) - inward / GRAVITY, self.turn_x, self.turn_y, self.turn_z]

    def lag(self):
        """Its low-pass filter's time constant now, seconds, from register 0x1A (one lag at its bandwidth)."""
        cfg = self.registers[0x1A] & 7
        return 1 / (2 * math.pi * ACCEL_BANDWIDTH[cfg]), 1 / (2 * math.pi * GYRO_BANDWIDTH[cfg])

    def carry(self, lean, turning, turning_rate, seconds, at_mm):
        """Ride on a servo's load for ``seconds`` (the servo calls this): the load leans ``lean`` degrees, turns at
        ``turning`` degrees a second, faster by ``turning_rate`` each second, and the sensor is ``at_mm`` from the
        shaft. It feels gravity and the swing, through its filter."""
        self.pitch, self.turn_y = lean, turning
        r = at_mm / 1000
        w, a = math.radians(turning), math.radians(turning_rate)
        now = self.felt((r * a, r * w * w))
        if self._felt is None:                         # first carried: settled on what it feels
            self._felt = now
            return
        ta, tw = self.lag()
        ka, kw = 1 - math.exp(-seconds / ta), 1 - math.exp(-seconds / tw)
        self._felt = [f + (k * (x - f)) for f, x, k in zip(self._felt, now, (ka, ka, ka, kw, kw, kw))]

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

    def raw(self, circuit_time=None):
        """The fourteen measurement registers 0x3B to 0x48 as seven signed numbers: acceleration x, y, z, temperature,
        turning x, y, z, each as the chip would count it now (all zero while it sleeps). With ``noise``, the noise
        drawn for ``circuit_time`` (a fresh draw for each new time; None: a fresh draw every call)."""
        if self.asleep:
            return [0] * 7
        felt = self._felt if self._felt is not None else self.felt()    # riding on a load: through its filter
        g = felt[:3]                                   # gravity (and any swing), in g, along x, y, z
        a_lsb = ACCEL_LSB_PER_G[(self.registers[0x1C] >> 3) & 3]
        w_lsb = GYRO_LSB_PER_DPS[(self.registers[0x1B] >> 3) & 3]
        temp = (self.celsius - 36.53) * 340                # its datasheet: °C = counts / 340 + 36.53

        def count(x):
            return max(-32768, min(32767, int(round(x))))
        n = self._noise(circuit_time)
        turn = [w + self.gyro_bias + e for w, e in zip(felt[3:], n[3:])]
        return [count((v + e) * a_lsb) for v, e in zip(g, n[:3])] + [count(temp)] + [count(w * w_lsb) for w in turn]

    def read_register(self, register, circuit_time):
        if 0x3B <= register <= 0x48:
            value = self.raw(circuit_time)[(register - 0x3B) // 2] & 0xFFFF
            return value >> 8 if (register - 0x3B) % 2 == 0 else value & 0xFF
        return self.registers[register]

    def write_register(self, register, byte, circuit_time):
        if register == 0x75 or 0x3B <= register <= 0x48:
            return                                     # read-only
        if register == 0x6B and byte & 0x80:           # DEVICE_RESET: every register back to its power-up value
            self._reset()
            return
        self.registers[register] = byte


KINDS = {cls.kind: cls for cls in (Resistor, Switch, Potentiometer, LightSensor, VoltageSource, Diode, LED,
                                   Capacitor, NPN, NMOS, Regulator, Piezo, Servo, TMP36, RealTimeClock,
                                   MotionSensor6050)}
