"""The Repath engine: a circuit's parts as Repath's netlist, solved by Repath, answered as this package's Solutions.

Story FC-S-011 (the Repath gate); design note docs/developer/Repath_Engine.md; decision FC-D-017. Repath (MIT) is vendored
in third_party/repath and reached two ways, with the same calls:

- desktop Python: the wheel ``funground-circuits-repath`` (import ``funground_circuits_repath``);
- Play (Pyodide): Repath's WebAssembly, which the page registers as the JS module ``repath_wasm``.

Every part keeps its own model numbers; nothing here decides what a part is. The checks before solving, the problems
and explanations after, stay in circuit.py whichever engine runs.
"""
from __future__ import annotations

import json
import math

from . import parts as P
from .solver import GROUND_NAMES, AveragedSolution, SolveError, Solution

TEMPERATURE = 300.15          # kelvin: the temperature parts.THERMAL_VOLTAGE is taken at
LIVE_MAX_STEP = 1.0 / 60      # seconds: Repath's longest step in a run with no step given (one frame)
LIVE_START = 1e-7             # seconds: the ceiling a live run begins with (its first step: 2 ns), raised at once
INSTANT = 1e-9                # seconds: now() is a step this short, as in the native engine
SAMPLES_PER_PERIOD = 50      # a switching pin's period over Repath's longest step: the run's average is taken from
                              # the samples, by trapezoids, so they must follow the curve within each on and off part
EDGE = 1e-9                   # seconds: a PWM pin's rise and fall in Repath (the native pin's are instant)
# The native diode is Shockley's law up to about 1 A and a straight line beyond, of slope 1 / (n Vt) (parts.Diode).
# Repath's is exponential all the way, so a diode straight across an ideal battery has no answer there. A series
# resistance of n Vt (45 mOhm for a 1N4148, 52 mOhm for an LED) gives Repath's the same slope far past the knee and
# adds half a millivolt at an LED's 12 mA. See Repath_Engine.md, "Limits".
GROUND = "gnd"
# In a circuit with a coil, a pin that changes level does so over P.COIL_EDGE (250 ns) at the start of the next run, not
# at once (FC-S-040). With no capacitance in the model, an instant change would leave a coil's current nowhere to go
# for even a moment, and the run could not start. The inductor's record says so.
COIL_EDGE = P.COIL_EDGE
# And for the first 2 µs of such a run, Repath's steps are at most 10 ns, so a switch-off's spike is followed, not
# stepped over: its peak is then the same however the run is cut into frames (FC-S-041).
COIL_WINDOW = 2e-6            # seconds
COIL_STEP = COIL_EDGE / 25    # seconds
# A regulator (parts.Regulator) inside: the pass transistor's base-emitter drop and its base resistor take about this
# much of the dropout; the error amplifier's output stops the rest short of the input.
REGULATOR_VBE = 0.8           # volts
REGULATOR_BASE_OHMS = 100.0   # ohms, between the error amplifier and the pass transistor's base


# --- reaching Repath ------------------------------------------------------------------------------------------------
class _Desktop:
    """Repath through the wheel."""

    def __init__(self, module):
        self.module = module

    def simulation(self, netlist):
        return _Sim(self.module.Simulation(netlist), js=False)


class _Play:
    """Repath's WebAssembly through Pyodide's JS bridge."""

    def __init__(self, module):
        self.module = module

    def simulation(self, netlist):
        return _Sim(self.module.Simulation.new(netlist), js=True)


class _Sim:
    """One Repath simulation, with the desktop's names whichever way it is reached."""

    def __init__(self, sim, js):
        self.sim, self.js = sim, js

    def _list(self, values):
        return list(values.to_py()) if self.js else values

    def operating_point(self):
        return json.loads(self.sim.operatingPoint() if self.js else self.sim.operating_point())

    def begin_live(self, max_step):
        return json.loads(self.sim.beginLive(max_step) if self.js else self.sim.begin_live(max_step))

    def set_live_max_step(self, step):
        return self.sim.setLiveMaxStep(step) if self.js else self.sim.set_live_max_step(step)

    def advance(self, until):
        return json.loads(self.sim.advance(until))

    def time(self):
        return self._list(self.sim.time())

    def signal(self, index):
        return self._list(self.sim.signal(index))

    def current(self, index):
        return self._list(self.sim.current(index))

    def mcu_state(self, name, since=0):
        """A chip's serial output since ``since``, its notices and its fault (FC-S-025)."""
        return json.loads(self.sim.mcuState(name, since) if self.js else self.sim.mcu_state(name, since))

    def lcd_state(self, name):
        """An I2C display's screen: its cells' dots, cursor, backlight (FC-S-038). None for no such display."""
        return json.loads(self.sim.lcdState(name) if self.js else self.sim.lcd_state(name))


_reached = None


def binding():
    """How Repath is reached here. Raises ValueError, saying what to install, when it cannot be."""
    global _reached
    if _reached is None:
        try:
            import funground_circuits_repath
            _reached = _Desktop(funground_circuits_repath)
        except ImportError as missing:
            if missing.name != "funground_circuits_repath":
                # The wheel is there but cannot load (a wrong platform, a missing library): say so, not "not installed".
                raise ValueError(f"the funground-circuits-repath wheel is installed but could not be loaded: {missing}"
                                 ) from missing
            try:
                import repath_wasm                  # Play: the page registers Repath's WebAssembly under this name
                _reached = _Play(repath_wasm)
            except ImportError:
                raise ValueError("circuits are solved by Repath, which is not installed here: on a computer it is the "
                                 "funground-circuits-repath wheel (not on PyPI yet: build it from "
                                 "rust/funground_circuits_repath, as the README's Install says); in Play, Repath's "
                                 "WebAssembly registered as repath_wasm") from None
    return _reached


# --- parts to a netlist ---------------------------------------------------------------------------------------------
def _net(name):
    return GROUND if name in GROUND_NAMES else name


def _inner(part, what):
    """A net of the part's own, inside it (the node between a source and its series resistance)."""
    return "%s~%s" % (part.name, what)


def _resistor(name, a, b, ohms):
    return {"type": "resistor", "name": name, "a": _net(a), "b": _net(b), "resistance": ohms}


def _source(name, plus, minus, waveform):
    return {"type": "voltage_source", "name": name, "plus": _net(plus), "minus": _net(minus), "waveform": waveform}


def _dc(volts):
    return {"type": "dc", "value": volts}


def _behind(part, plus, minus, waveform, ohms, out):
    """A source behind a resistance: the source is named as the part (its current is the part's), the resistance
    ``<part>~r``. ``out`` is the net the part's own end is on."""
    if ohms:
        inner = _inner(part, "src")
        return [_source(part.name, inner, minus, waveform), _resistor(_inner(part, "r"), inner, out, ohms)]
    return [_source(part.name, plus, minus, waveform)]


def _regulator(p):
    """A regulator as Repath's parts: a reference ``<part>~ref`` held at ``volts`` above gnd; an error amplifier
    ``~amp`` comparing it with ``out`` and powered from ``in``, whose output stops ``dropout`` less the pass
    transistor's drop short of ``in``; the base resistor ``~rb``; the pass NPN ``~q`` (collector at in, emitter at
    out); and the part's own draw ``~iq`` from in to gnd."""
    i, g, o = (_net(n) for n in p.nodes)
    ref, drive, base = _inner(p, "ref"), _inner(p, "drive"), _inner(p, "base")
    return [_source(ref, ref, g, _dc(p.volts)),
            {"type": "op_amp", "name": _inner(p, "amp"), "output": drive, "input_plus": ref, "input_minus": o,
             "gain": 1e5, "v_os": 0.0, "i_bias": 0.0, "r_out": 1.0, "supply_plus": i, "supply_minus": g,
             "headroom_high": max(0.0, p.dropout - REGULATOR_VBE), "headroom_low": 0.0},
            _resistor(_inner(p, "rb"), drive, base, REGULATOR_BASE_OHMS),
            {"type": "bjt", "name": _inner(p, "q"), "collector": i, "base": base, "emitter": o,
             "model": {"polarity": "npn", "is": 1e-12, "bf": 100.0, "br": 1.0, "temp": TEMPERATURE}},
            {"type": "supply_current", "name": _inner(p, "iq"), "plus": i, "minus": g, "current": p.quiescent}]


def _motor(p, held):
    """A DC motor as Repath's parts: its winding (``~l``, ``~r``), a 0 V source ``~sense`` to read its current, and its
    back-EMF ``~emf``, k times the speed. Its mechanics as their electrical twin, on the net ``~w`` whose voltage is its
    speed: a capacitor of its inertia (``~j``), a resistor of one over its friction (``~b``), its torque, k times its
    current, pushed in by ``~t``, and a load torque drawn out by ``~load``. Stalled: ``~w`` held at 0 V."""
    plus, minus = (_net(n) for n in p.nodes)
    x1, x2, x3, w = _inner(p, "x1"), _inner(p, "x2"), _inner(p, "x3"), p.speed_net()
    coil = {"type": "inductor", "name": _inner(p, "l"), "a": plus, "b": x1, "inductance": p.henries}
    if held:
        coil["initial_current"] = p.amps
    out = [coil, _resistor(_inner(p, "r"), x1, x2, p.ohms), _source(_inner(p, "sense"), x2, x3, _dc(0.0)),
           {"type": "vcvs", "name": _inner(p, "emf"), "plus": x3, "minus": minus, "control_plus": w,
            "control_minus": GROUND, "gain": p.k},
           {"type": "cccs", "name": _inner(p, "t"), "plus": GROUND, "minus": w, "control": _inner(p, "sense"),
            "gain": p.k},
           _resistor(_inner(p, "b"), w, GROUND, 1.0 / p.friction)]
    if p.stalled:
        out.append(_source(_inner(p, "hold"), w, GROUND, _dc(0.0)))
    elif held:
        out.append({"type": "capacitor", "name": _inner(p, "j"), "a": w, "b": GROUND, "capacitance": p.inertia,
                    "initial_voltage": p.speed})
    if p.load_torque:
        out.append({"type": "current_source", "name": _inner(p, "load"), "plus": w, "minus": GROUND,
                    "waveform": _dc(p.load_torque)})
    return out


def _relay(p, held):
    """A relay as Repath's parts: its coil, an inductor ``~l`` from coil_a to ``~x`` and a resistor ``~r`` from there to
    coil_b, so ``~x`` to coil_b is the coil's current times its resistance; and two latched switches reading that, ``~no``
    (COM to NO, closing at pull-in) and ``~nc`` (COM to NC, the same curve mirrored), each starting as it was left."""
    a, b, com, no, nc = (_net(n) for n in p.nodes)
    x = p.sense_net()
    coil = {"type": "inductor", "name": _inner(p, "l"), "a": a, "b": x, "inductance": p.henries}
    if held:
        coil["initial_current"] = p.amps

    def contact(name, to, on, off, closed):
        return {"type": "switch", "name": _inner(p, name), "a": com, "b": to, "control_plus": x, "control_minus": b,
                "model": {"v_on": on, "v_off": off, "r_on": p.contact_ohms, "r_off": 1.0 / P.GMIN, "latch": True,
                          "closed": closed}}
    return [coil, _resistor(_inner(p, "r"), x, b, p.ohms),
            contact("no", no, p.pull_in, p.drop_out, p.energised),
            contact("nc", nc, p.drop_out, p.pull_in, not p.energised)]


def netlist(circuit, capacitors_held, pins_switch):
    """The circuit as Repath's netlist (a dict), and the names of the Repath parts that carry each part's current.

    ``capacitors_held``: capacitors start at their present voltage (a live run, or now()); otherwise each is an open gap
    with a 1e12 ohm leak, as the native engine stamps it (a steady state). ``pins_switch``: every PWM pin is a pulse
    source in step with the circuit's own time (a live run); otherwise every pin is steady at its ``forced`` or written
    level (a steady state, or one instant).
    """
    from .board import PIN_MODEL, Pin                  # here: board imports circuit, which imports this lazily
    out, carriers = [], {}
    coils = any(isinstance(p, P.COILS) for p in circuit.parts)
    for p in circuit.parts:
        if isinstance(p, Pin):
            (n,) = p.nodes
            th = p._thevenin()
            if th is None:
                out.append(_resistor(p.name, n, GROUND, PIN_MODEL["input_ohms"]))
                carriers[p.name] = ("resistor_from_pin", p.name)
                continue
            volts, ohms = th
            wave = _dc(volts)
            if capacitors_held and coils:              # a pin written while a coil carries current: see COIL_EDGE
                before = getattr(p, "_held_volts", volts)
                if before != volts:
                    wave = {"type": "pwl", "points": [[0.0, before], [COIL_EDGE, volts]]}
                p._held_volts = volts
            if pins_switch and p.mode == "output" and p.duty is not None:   # whatever ``forced`` was left at
                period = p.period
                # 1 ns edges: with zero-length edges Repath steps over them (FC-S-011, run 4: 3.03 V for 0.79 V). The
                # width is 1 ns short, so the pulse's area, and so every average, is exactly duty x period.
                wave = {"type": "pulse", "v1": 0.0, "v2": PIN_MODEL["supply_volts"], "rise": EDGE, "fall": EDGE,
                        "width": p.duty * period - EDGE, "period": period, "delay": -math.fmod(circuit.time, period)}
            out += _behind(p, None, GROUND, wave, ohms, n)
            carriers[p.name] = ("source", p.name)
        elif isinstance(p, P.Capacitor):
            a, b = p.nodes
            if capacitors_held:
                out.append({"type": "capacitor", "name": p.name, "a": _net(a), "b": _net(b), "capacitance": p.farads,
                            "initial_voltage": p.volts})
                carriers[p.name] = ("capacitor", p.name)    # its plan is made once every part is in (_kcl_plans)
            else:                                      # a steady state: an open gap with the native engine's leak,
                out.append(_resistor(p.name, a, b, 1.0 / P.GMIN))   # carrying nothing, as the native engine reports
                carriers[p.name] = ("zero", None)
        elif isinstance(p, P.Inductor):                # held: carrying on with its current; steady: a plain wire
            a, b = p.nodes
            coil = {"type": "inductor", "name": p.name, "a": _net(a), "b": _net(b), "inductance": p.henries}
            if capacitors_held:
                coil["initial_current"] = p.amps
            out.append(coil)
            carriers[p.name] = ("element", p.name)
        elif isinstance(p, P.Motor):
            out += _motor(p, capacitors_held)
            carriers[p.name] = ("element", _inner(p, "l"))
        elif isinstance(p, P.VoltageSource):           # a battery, or the board's 5V and 3V3 supplies
            plus, minus = p.nodes
            out += _behind(p, plus, minus, _dc(p.volts), p.ohms, plus)
        elif isinstance(p, P.Diode):                   # and LEDs: their own fitted numbers
            if isinstance(p, P.LED) and p.forward_volts != p._fitted:
                p._fit()
            a, k = p.nodes
            out.append({"type": "diode", "name": p.name, "anode": _net(a), "cathode": _net(k),
                        "model": {"is": p.saturation, "n": p.emission, "rs": p.emission * P.THERMAL_VOLTAGE,
                                  "cj0": 0.0, "tt": 0.0, "temp": TEMPERATURE}})
            carriers[p.name] = ("element", p.name)
        elif isinstance(p, P.Potentiometer):
            a, w, b = p.nodes
            upper, lower = p._halves()
            out += [_resistor(_inner(p, "upper"), a, w, upper), _resistor(_inner(p, "lower"), w, b, lower)]
        elif isinstance(p, (P.RotaryEncoder, P.TemperatureProbe, P.PixelRing,
                            P.CardReader, P.IRReceiver)):   # each part's resistors()
            out += [_resistor(_inner(p, what), a, b, ohms) for what, a, b, ohms in p.resistors()]
        elif isinstance(p, P.Switch):
            out.append(_resistor(p.name, *p.nodes, p.on_ohms if p.conducting else 1.0 / P.GMIN))
        elif isinstance(p, P._Module):                 # a sensor module: its own draw, its output, any pull-up
            vcc, o, g = (_net(n) for n in p.nodes)
            volts, ohms, pullup = p._stage()
            out.append(_resistor(_inner(p, "supply"), vcc, g, p.supply_ohms))
            if volts:
                out += [_source(_inner(p, "src"), _inner(p, "level"), g, _dc(volts)),
                        _resistor(_inner(p, "out"), _inner(p, "level"), o, ohms)]
            else:
                out.append(_resistor(_inner(p, "out"), o, g, ohms))
            if pullup:
                out.append(_resistor(_inner(p, "pullup"), vcc, o, pullup))
        elif isinstance(p, P.Relay):
            out += _relay(p, capacitors_held)
            carriers[p.name] = ("element", _inner(p, "l"))
        elif isinstance(p, P.LcdBackpack):            # its draw, its backlight while on, and its two pull-ups
            out += [_resistor(_inner(p, what), a, b, ohms) for what, a, b, ohms in p.resistors()]
        elif isinstance(p, (P._I2cModule, P.RealTimeClock)):             # an I2C module, electrically: its draw and its two pull-ups
            vcc, g, sda, scl = (_net(n) for n in p.nodes)
            out += [_resistor(_inner(p, "supply"), vcc, g, p.supply_ohms),
                    _resistor(_inner(p, "sda"), vcc, sda, p.pullup_ohms),
                    _resistor(_inner(p, "scl"), vcc, scl, p.pullup_ohms)]
        elif isinstance(p, (P.Resistor, P.LightSensor, P.SoilProbe)):
            out.append(_resistor(p.name, *p.nodes, p.ohms))
        elif isinstance(p, P.Darlington):              # two transistors, two resistors and a diode, as its datasheet
            c, b, e = (_net(n) for n in p.nodes)
            inner = _inner(p, "inner")
            first, second = p.repath_models()
            q1, q2, r1, r2, d = (_inner(p, k) for k in ("q1", "q2", "r1", "r2", "d"))
            out += [{"type": "bjt", "name": q1, "collector": c, "base": b, "emitter": inner,
                     "model": dict(first, temp=TEMPERATURE)},
                    {"type": "bjt", "name": q2, "collector": c, "base": inner, "emitter": e,
                     "model": dict(second, temp=TEMPERATURE)},
                    _resistor(r1, b, inner, P.DARLINGTON["r_base"]),
                    _resistor(r2, inner, e, P.DARLINGTON["r_inner"]),
                    {"type": "diode", "name": d, "anode": e, "cathode": c,
                     "model": {"is": 1e-12, "n": 1.0, "rs": P.THERMAL_VOLTAGE, "cj0": 0.0, "tt": 0.0,
                               "temp": TEMPERATURE}}]
            # Into the collector: both collectors, less what the diode returns to it; into the base: the first
            # transistor's base and the resistor from the base (a resistor's current is from its a to its b).
            carriers[p.name] = ("sum", ((1.0, q1), (1.0, q2), (-1.0, d)))
            carriers[p.name + ":b"] = ("sum", ((1.0, q1 + ":b"), (1.0, r1)))
        elif isinstance(p, P.NPN):                     # Repath names its terminal currents Q1 (collector), Q1:b, Q1:e
            c, b, e = p.nodes
            out.append({"type": "bjt", "name": p.name, "collector": _net(c), "base": _net(b), "emitter": _net(e),
                        "model": dict(p.repath_model(), temp=TEMPERATURE)})
            carriers[p.name] = ("element", p.name)
            carriers[p.name + ":b"] = ("element", p.name + ":b")
        elif isinstance(p, P.NMOS):                    # M1 (drain), M1:g, M1:s
            d, g, s = p.nodes
            out.append({"type": "mosfet", "name": p.name, "drain": _net(d), "gate": _net(g), "source": _net(s),
                        "model": p.repath_model()})
            carriers[p.name] = ("element", p.name)
        elif isinstance(p, P.Servo):                   # what it draws, and its signal input
            plus, gnd, signal = (_net(n) for n in p.nodes)
            out += [{"type": "supply_current", "name": _inner(p, "draw"), "plus": plus, "minus": gnd,
                     "current": p.amps_drawn},
                    _resistor(_inner(p, "signal"), signal, gnd, P.SERVO_SIGNAL_OHMS)]
            carriers[p.name] = ("sum", ((1.0, _inner(p, "draw")),))
        elif isinstance(p, P.TMP36):                   # its line, followed by an amplifier powered from vs
            vs, o, gnd = (_net(n) for n in p.nodes)
            line, amp = _inner(p, "line"), _inner(p, "amp")
            out += [_source(line, line, gnd, _dc(p.out_volts)),
                    {"type": "op_amp", "name": amp, "output": o, "input_plus": line, "input_minus": o, "gain": 1e5,
                     "v_os": 0.0, "i_bias": 0.0, "r_out": 10.0, "supply_plus": vs, "supply_minus": gnd,
                     "headroom_high": 0.0, "headroom_low": 0.0},
                    {"type": "supply_current", "name": _inner(p, "iq"), "plus": vs, "minus": gnd, "current": 50e-6}]
            # The amplifier's output current is drawn from its supply (Repath's ``:vp``), as the regulator's is.
            carriers[p.name] = ("sum", ((1.0, _inner(p, "iq")), (1.0, amp + ":vp")))
            carriers[p.name + ":out"] = ("sum", ((-1.0, amp),))     # an element's current is into it: out is minus
        elif isinstance(p, P.Ultrasonic):              # its draw, its trig input, and its echo driven from vcc
            vcc, trig, echo, gnd = (_net(n) for n in p.nodes)
            level, amp = _inner(p, "level"), _inner(p, "amp")
            out += [{"type": "supply_current", "name": _inner(p, "iq"), "plus": vcc, "minus": gnd,
                     "current": P.ULTRASONIC["supply_amps"]},
                    _resistor(_inner(p, "trig"), trig, gnd, P.ULTRASONIC["trig_ohms"]),
                    _source(level, level, gnd, _dc(5.0 if p.echoing else 0.0)),
                    {"type": "op_amp", "name": amp, "output": echo, "input_plus": level, "input_minus": echo,
                     "gain": 1e5, "v_os": 0.0, "i_bias": 0.0, "r_out": 10.0, "supply_plus": vcc, "supply_minus": gnd,
                     "headroom_high": 0.0, "headroom_low": 0.0}]
            carriers[p.name] = ("sum", ((1.0, _inner(p, "iq")), (1.0, amp + ":vp")))
        elif isinstance(p, P.I2cLcd):                  # its draw and its pull-ups; the display itself is a device
            vcc, gnd, sda, scl = (_net(n) for n in p.nodes)
            out.append({"type": "supply_current", "name": _inner(p, "iq"), "plus": vcc, "minus": gnd,
                        "current": p.amps_drawn})
            if p.pullups:
                out += [_resistor(_inner(p, "sda"), sda, vcc, P.I2C_LCD["pullup_ohms"]),
                        _resistor(_inner(p, "scl"), scl, vcc, P.I2C_LCD["pullup_ohms"])]
            carriers[p.name] = ("sum", ((1.0, _inner(p, "iq")),))
        elif isinstance(p, P.Regulator):
            out += _regulator(p)
            q, rb, iq = _inner(p, "q"), _inner(p, "rb"), _inner(p, "iq")
            carriers[p.name + ":in"] = ("sum", ((1.0, q), (1.0, rb), (1.0, iq)))   # into in: collector, the amplifier
            carriers[p.name + ":out"] = ("sum", ((-1.0, q + ":e"),))                # (its drive), its own draw
        elif isinstance(p, (P.HumiditySensor, P.SlotSensor, P.LineSensor, P.ShiftRegister, P.MotorDriver,
                            P.DarlingtonArray, P.Stepper, P.CharacterLcd, P._LogicChip)):
            # what each is on the circuit, as resistors it lists: draws, pull-ups, outputs switched to VCC or GND
            out += [_resistor(_inner(p, what), a, b, ohms) for what, a, b, ohms in p.resistors()]
        else:
            raise ValueError("the repath engine cannot represent %s %r yet" % (p.kind, p.name))
    for part, (how, name) in list(carriers.items()):
        if how == "capacitor":
            carriers[part] = _kcl_plan(name, out)
    return {"components": out, "temperature": TEMPERATURE}, carriers


def _keep_peaks(parts, samples):
    """Each part's highest voltage across it over ``samples`` (its report's ``volts``, either way round), kept with the
    highest so far in the run."""
    for p in parts:
        peak = max(abs(P.report(p, s)["volts"]) for s in samples)
        if p.peak_volts is None or peak > p.peak_volts:
            p.peak_volts = peak


# Repath's terminal currents for parts with more than two ends: the netlist's field, and the suffix on the part's name.
_TERMINALS = {"bjt": (("collector", ""), ("base", ":b"), ("emitter", ":e")),
              "mosfet": (("drain", ""), ("gate", ":g"), ("source", ":s"))}


def _kcl_plan(cap, components):
    """How to read a held capacitor's current at a sample: by Kirchhoff's current law at one of its ends, from the
    other parts there. Repath's own number for a capacitor is the mean over the step just taken (``i_mean``), which is
    not the current at the sample: 9 % off a resistor in series with it, a frame into an RC (FC-S-011 review). Falls back
    to it when both ends have another capacitor (or ground) on them."""
    me = next(c for c in components if c["name"] == cap)
    for end, sign in ((me["a"], -1.0), (me["b"], 1.0)):   # a to b is minus what leaves a, plus what leaves b
        if end == GROUND:
            continue
        terms = []
        for c in components:
            if c is me:
                continue
            kind = c["type"]
            if kind == "resistor" and end in (c["a"], c["b"]) and c["a"] != c["b"]:
                other = c["b"] if c["a"] == end else c["a"]
                terms.append(("r", end, other, 1.0 / c["resistance"]))
            elif kind == "voltage_source" and end in (c["plus"], c["minus"]):
                terms.append(("src", c["name"], 1.0 if c["plus"] == end else -1.0))
            elif kind == "diode" and end in (c["anode"], c["cathode"]):
                terms.append(("el", c["name"], 1.0 if c["anode"] == end else -1.0))
            elif kind in _TERMINALS:                   # each terminal's current is into the part: what leaves the end
                for field, suffix in _TERMINALS[kind]:
                    if c[field] == end:
                        terms.append(("el", c["name"] + suffix, 1.0))
            elif kind == "supply_current" and end in (c["plus"], c["minus"]):
                terms.append(("el", c["name"], 1.0 if c["plus"] == end else -1.0))
            elif kind == "op_amp" and end in (c["output"], c["supply_plus"], c["supply_minus"]):
                break                                  # its output's current is not measured: the mean instead
            elif kind == "capacitor" and end in (c["a"], c["b"]):
                break
        else:
            return ("kcl", (cap, sign, terms))
    return ("element", cap)


def _error(doing, e):
    """Repath's refusal as the native engine's: a SolveError of the same kind, with Repath's own words."""
    words = str(e)
    kind = "singular" if "singular" in words else "no_convergence"
    return SolveError("Repath could not %s: %s" % (doing, words), kind)


# --- Repath's answers as Solutions ----------------------------------------------------------------------------------
def _rows(names, kind):
    """{name: row} for the unknowns of one kind: ``v`` (a net's volts) or ``i`` (a source's current)."""
    head = kind + "("
    return {n[2:-1]: i for i, n in enumerate(names) if n.startswith(head)}


class RepathSolution(Solution):
    """One moment of a Repath answer: volts at every net, sources' currents, and the currents Repath measured."""

    def __init__(self, index, branch, values, time, measured):
        super().__init__(index, branch, values, time, None, 0)
        self.measured = measured

    def part_amps(self, name):
        return self.measured.get(name)


def _measured(carriers, values, index, branch_row, element_amps):
    """Each carrying part's current, the way its own report means it."""
    def v(net):
        return 0.0 if net == GROUND else values[index[net]]
    out = {}
    for part, (how, name) in carriers.items():
        if how == "source":                            # a pin: the current out of the pin into the circuit
            out[part] = -values[branch_row[name]]
        elif how == "element":                         # a diode (or a capacitor): from its first end to its second
            out[part] = element_amps[name]
        elif how == "kcl":                             # a capacitor: from its first end to its second, at the sample
            _, sign, terms = name
            leaving = 0.0
            for t in terms:
                if t[0] == "r":
                    leaving += (v(t[1]) - v(t[2])) * t[3]
                elif t[0] == "src":                    # SPICE's sign: a source's current enters it at plus
                    leaving += t[2] * values[branch_row[t[1]]]
                else:
                    leaving += t[2] * element_amps[t[1]]
            out[part] = sign * leaving
        elif how == "sum":                             # a part made of Repath's parts: their currents added up
            out[part] = sum(sign * element_amps[n] for sign, n in name)
        elif how == "zero":                            # a capacitor in a steady state
            out[part] = 0.0
        elif how == "resistor_from_pin":               # an input pin: the current into the chip's leak, as out of it
            out[part] = -element_amps[name]
    return out


class RepathEngine:
    """Repath's engine: operating points for steady states, a live run for time (docs/developer/Repath_Engine.md)."""
    name = "repath"

    def __init__(self):
        self._live = None                              # the live run, and what it was built from

    def __deepcopy__(self, memo):                      # a copied circuit starts its own live run
        return RepathEngine()

    # --- steady states ----------------------------------------------------------------------------------------------
    def _operating_point(self, circuit):
        """The steady state: Repath's operating point, carried on by one 1 ns step. Capacitors are open, PWM pins steady
        at their ``forced``. The step is there for the currents: an operating point alone gives no element currents,
        and the first sample of a live run gives a diode's from before Newton's last iteration (3 % off with a series
        resistance; found in FC-S-011, run 3). One step later every current balances (KCL to about 1e-11 A)."""
        live = self._begin(circuit, INSTANT, pins_switch=False, held=False)
        return self._advance(live, INSTANT)[-1]

    def steady(self, circuit):
        if circuit._switching():
            return circuit._averaged(lambda remembered: self._operating_point(circuit))
        return self._operating_point(circuit)

    def instant(self, circuit):
        """This moment with the capacitors holding their charge: a 1 ns step from them, as the native engine takes.

        Without a switching pin the run that took it is kept, so the next ``run`` carries it on instead of starting
        another (a pin written and then a frame: one netlist, not two). It is 1 ns ahead of the circuit's clock."""
        switching = circuit._switching()
        if not switching and self._continues(circuit, self._live):
            return self._live["last"]                  # the live run is at this moment already (a board reads every
                                                       # frame: rebuilding here restarted the run each frame)
        for p in switching:
            p.forced = p.high_at(circuit.time)
        try:
            live = self._begin(circuit, INSTANT if switching else LIVE_MAX_STEP, pins_switch=False)
            last = self._advance(live, INSTANT)[-1]
        finally:
            for p in switching:
                p.forced = None
        live["last"] = last
        if not switching:                              # a PWM run stays as it was: this one was off its clock
            self._live = live
        return last

    @staticmethod
    def _continues(circuit, live):
        """True when the live run is this circuit as it is now: nothing changed, its clock where the circuit's is (to
        2 ns ahead: now() steps 1 ns), and every capacitor still at the volts the run left it at (a sketch may set
        them)."""
        if live is None or live["signature"] != circuit._signature():
            return False
        last = live["last"]
        slack = 1e-12 + 4e-16 * abs(circuit.time)     # float rounding on a clock far from zero
        if not -slack <= last.time - circuit.time <= 2 * INSTANT + slack:
            return False
        return (all(abs(c.volts - P._voltage(last, *c.nodes)) <= 1e-9 * (1 + abs(c.volts)) for c in live["caps"])
                and all(abs(c.amps - last.part_amps(c.name)) <= 1e-9 * (1 + abs(c.amps)) for c in live["coils"])
                and all(abs(m.speed - last.v(m.speed_net())) <= 1e-9 * (1 + abs(m.speed)) for m in live["coils"]
                        if isinstance(m, P.Motor) and not m.stalled))

    # --- time -------------------------------------------------------------------------------------------------------
    def _begin(self, circuit, max_step, pins_switch=True, held=True):
        nl, carriers = netlist(circuit, capacitors_held=held, pins_switch=pins_switch)
        reach = binding()                              # its own ValueError says what to install
        try:
            sim = reach.simulation(json.dumps(nl, allow_nan=False))
        except Exception as e:                         # a number Repath cannot take (negative, infinite): a Problem
            raise _error("take the circuit", e) from None
        try:
            # Repath starts a run with a tenth of a fifth of the ceiling, by backward Euler for 8 steps: from a 1/60 s
            # ceiling that is a 0.33 ms step, 3 to 5 % off for a 1 ms RC (FC-S-011 review). Starting from a short
            # ceiling and raising it gives the native engine's start: tiny damped steps, then the error control.
            meta = sim.begin_live(min(max_step, LIVE_START))
            if max_step > LIVE_START:
                sim.set_live_max_step(max_step)
        except Exception as e:
            raise _error("start the circuit", e) from None
        names = meta["unknown_names"]
        elements = meta["element_names"]
        wanted = {name for how, name in carriers.values() if how in ("element", "resistor_from_pin")}
        wanted |= {t[1] for how, plan in carriers.values() if how == "kcl" for t in plan[2] if t[0] == "el"}
        wanted |= {n for how, plan in carriers.values() if how == "sum" for _, n in plan}
        live = {"sim": sim, "count": len(names), "carriers": carriers,
                "index": _rows(names, "v"), "branch": _rows(names, "i"),
                "element_rows": [(i, n) for i, n in enumerate(elements) if n in wanted],
                "switched": {} if pins_switch else {p.name: p.forced for p in circuit.parts
                                                    if getattr(p, "duty", None) is not None},
                "start": circuit.time, "max_step": max_step, "signature": circuit._signature(),
                "caps": [p for p in circuit.parts if isinstance(p, P.Capacitor)],
                "coils": [p for p in circuit.parts if isinstance(p, P.COILS)],
                # With a coil, a switch can see a spike between samples a frame apart: each part with a voltage rating
                # keeps the highest it saw in this run (FC-S-040), for the over_voltage check.
                "rated": [p for p in circuit.parts if p.rating.max_volts and not getattr(p, "board_part", False)]}
        for p in live["rated"]:
            p.peak_volts = None
        live["last"] = self._samples(live)[-1]
        return live

    def _samples(self, live, last_only=False):
        """The samples Repath kept from its last call (or only the last of them), as Solutions on the circuit's own
        clock."""
        sim = live["sim"]
        times = sim.time()
        if not times:
            return []
        columns = [sim.signal(i) for i in range(live["count"])]
        amps = [(name, sim.current(i)) for i, name in live["element_rows"]]
        out = []
        for k in ([len(times) - 1] if last_only else range(len(times))):
            values = [col[k] for col in columns]
            measured = _measured(live["carriers"], values, live["index"], live["branch"], {n: a[k] for n, a in amps})
            sol = RepathSolution(live["index"], live["branch"], values, live["start"] + times[k], measured)
            sol.switched = live.get("switched", {})    # each PWM pin's state in a steady piece, as the native solver
            out.append(sol)
        return out

    def _advance(self, live, until, last_only=False):
        try:
            live["sim"].advance(until)
        except Exception as e:
            raise _error("carry the circuit on", e) from None
        before = live["last"]
        return [before] + [s for s in self._samples(live, last_only) if s.time > before.time]

    def run(self, circuit, seconds, step):
        max_step = step if step is not None else LIVE_MAX_STEP
        switching = circuit._switching()
        if switching:                                  # enough samples in each on and off part for a true average
            max_step = min(max_step, min(p.period for p in switching) / SAMPLES_PER_PERIOD)
        live = self._live
        if not self._continues(circuit, live):
            live = self._live = self._begin(circuit, max_step)
        elif live["max_step"] != max_step:             # a new ceiling from here on: no new run needed
            live["sim"].set_live_max_step(max_step)
            live["max_step"] = max_step
        end = circuit.time + seconds
        edge = []
        if live["coils"] and live["last"].time - live["start"] < COIL_WINDOW:
            live["sim"].set_live_max_step(COIL_STEP)  # the run's first 2 µs, finely: see COIL_WINDOW
            edge = self._advance(live, min(COIL_WINDOW, end - live["start"]))
            _keep_peaks(live["rated"], edge)
            live["last"] = edge[-1]
            live["sim"].set_live_max_step(live["max_step"])
        samples = self._advance(live, end - live["start"], last_only=not (switching or live["coils"]))
        if live["coils"]:
            _keep_peaks(live["rated"], samples)
        last = samples[-1]
        live["last"] = last
        circuit.time = end
        passed = edge[1:] + samples[1:]                # every step this run took, for parts that remember their path
        for c in live["caps"]:                         # the parts carry their state, for the document and the bench
            c.volts = P._voltage(last, *c.nodes)
            c.amps = last.part_amps(c.name)
        for c in live["coils"]:
            c.amps = last.part_amps(c.name)
            if isinstance(c, P.Motor):
                c.speed = 0.0 if c.stalled else last.v(c.speed_net())
            elif isinstance(c, P.Relay):               # its contacts, as Repath's latch moved them step by step
                b = c.nodes[1]
                for sample in passed:
                    c.energised = c.throws(sample.v(c.sense_net()) - sample.v(b), c.energised)
        if not switching or len(samples) < 2:
            return last
        # The average over the run: trapezoids between samples, so each sample weighs half of the steps either side.
        span = samples[-1].time - samples[0].time
        pieces = []
        for k, s in enumerate(samples):
            before = s.time - samples[k - 1].time if k else 0.0
            after = samples[k + 1].time - s.time if k + 1 < len(samples) else 0.0
            if before + after > 0:
                pieces.append(((before + after) / (2 * span), s))
        return AveragedSolution(pieces)
