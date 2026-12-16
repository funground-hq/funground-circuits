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


KINDS = {cls.kind: cls for cls in (Resistor, Switch, Potentiometer, LightSensor, VoltageSource, Diode, LED,
                                   Capacitor, NPN, NMOS, Regulator, Piezo, Servo, TMP36, Ultrasonic, I2cLcd)}
