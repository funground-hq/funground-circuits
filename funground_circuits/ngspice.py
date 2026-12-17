"""The ngspice backend: the same Circuit, written as a SPICE netlist and solved by ngspice, for checking the native solver.

Desktop only (it runs the ``ngspice`` program in batch mode). Nothing here is imported by the rest of the package, so
Play never needs it. Each part becomes the SPICE element with the *same* model numbers, so differences between the two
backends are differences in the solving, not in the parts.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile

from . import parts as P
from .board import PIN_MODEL, Pin
from .solver import GROUND_NAMES


def available():
    return shutil.which("ngspice") is not None


def _net_names(circuit):
    names = {}
    for n in circuit.nets:
        names[n] = "0" if n in GROUND_NAMES else "n%d" % (len(names) + 1)
    return names


def netlist(circuit, analysis):
    """The SPICE text for ``circuit``. ``analysis`` is a list of control lines, such as ["op"]."""
    net = _net_names(circuit)
    lines, models, k = ["* " + circuit.name], {}, 0

    def nm(n):
        return net[n] if n in net else "0"

    for p in circuit.parts:
        k += 1
        if isinstance(p, Pin):
            if p.mode == "output" and p.duty is not None:     # PWM: HIGH for duty x period from each period's start
                period = 1.0 / p.hertz
                edge = period * 1e-6                           # switching takes 1 ns-ish; the native model is instant
                lines += ["V%d x%d 0 PULSE(0 %.12g 0 %.12g %.12g %.12g %.12g)"
                          % (k, k, PIN_MODEL["supply_volts"], edge, edge, p.duty * period - edge, period),
                          "R%d x%d %s %.12g" % (k, k, nm(p.nodes[0]), PIN_MODEL["output_ohms"])]
                continue
            if p.mode == "output":
                v, r = (PIN_MODEL["supply_volts"] if p.level else 0.0), PIN_MODEL["output_ohms"]
            elif p.mode == "input_pullup":
                v, r = PIN_MODEL["supply_volts"], PIN_MODEL["pullup_ohms"]
            else:
                v, r = 0.0, PIN_MODEL["input_ohms"]
            lines += ["V%d x%d 0 DC %.12g" % (k, k, v), "R%d x%d %s %.12g" % (k, k, nm(p.nodes[0]), r)]
        elif isinstance(p, P.VoltageSource):
            if p.ohms:
                lines += ["V%d x%d %s DC %.12g" % (k, k, nm(p.nodes[1]), p.volts),
                          "R%d %s x%d %.12g" % (k, nm(p.nodes[0]), k, p.ohms)]
            else:
                lines.append("V%d %s %s DC %.12g" % (k, nm(p.nodes[0]), nm(p.nodes[1]), p.volts))
        elif isinstance(p, (P.LcdBackpack, P.DarlingtonArray, P.Stepper, P.CharacterLcd)):
            lines += ["R%d%s %s %s %.12g" % (k, what, nm(a), nm(b), ohms) for what, a, b, ohms in p.resistors()]
        elif isinstance(p, (P._I2cModule, P.RealTimeClock)):
            vcc, g, sda, scl = (nm(n) for n in p.nodes)
            lines += ["R%ds %s %s %.12g" % (k, vcc, g, p.supply_ohms), "R%dd %s %s %.12g" % (k, vcc, sda, p.pullup_ohms),
                      "R%dc %s %s %.12g" % (k, vcc, scl, p.pullup_ohms)]
        elif isinstance(p, P.HumiditySensor):
            lines += ["R%d%s %s %s %.12g" % (k, what, nm(a), nm(b), ohms) for what, a, b, ohms in p.resistors()]
        elif isinstance(p, P.SlotSensor):
            lines += ["R%d%s %s %s %.12g" % (k, what, nm(a), nm(b), ohms) for what, a, b, ohms in p.resistors()]
        elif isinstance(p, P.LineSensor):
            lines += ["R%d%s %s %s %.12g" % (k, what, nm(a), nm(b), ohms) for what, a, b, ohms in p.resistors()]
        elif isinstance(p, (P.ShiftRegister, P.MotorDriver, P._LogicChip)):
            lines += ["R%d%s %s %s %.12g" % (k, what, nm(a), nm(b), ohms) for what, a, b, ohms in p.resistors()]
        elif isinstance(p, (P.LightSensor, P.SoilProbe)):
            lines.append("R%d %s %s %.12g" % (k, nm(p.nodes[0]), nm(p.nodes[1]), p.ohms))
        elif isinstance(p, P._Module):                 # its own draw, its output stage, any pull-up
            vcc, o, g = (nm(n) for n in p.nodes)
            volts, ohms, pullup = p._stage()
            lines += ["R%ds %s %s %.12g" % (k, vcc, g, p.supply_ohms),
                      "V%d x%d %s DC %.12g" % (k, k, g, volts), "R%do x%d %s %.12g" % (k, k, o, ohms)]
            if pullup:
                lines.append("R%dp %s %s %.12g" % (k, vcc, o, pullup))
        elif isinstance(p, P.Relay):                   # its coil, and two hysteresis switches reading current x ohms
            a, b, com, no, nc = (nm(n) for n in p.nodes)
            x = "k%d_x" % k
            mid, half = (p.pull_in + p.drop_out) / 2, (p.pull_in - p.drop_out) / 2
            models["swk%d" % k] = ".model swk%d SW(VT=%.12g VH=%.12g RON=%.12g ROFF=%.12g)" % (
                k, mid, half, p.contact_ohms, 1 / P.GMIN)
            models["swn%d" % k] = ".model swn%d SW(VT=%.12g VH=%.12g RON=%.12g ROFF=%.12g)" % (
                k, -mid, half, p.contact_ohms, 1 / P.GMIN)
            lines += ["L%d %s %s %.12g IC=%.12g" % (k, a, x, p.henries, p.amps), "R%dc %s %s %.12g" % (k, x, b, p.ohms),
                      "S%dn %s %s %s %s swk%d %s" % (k, com, no, x, b, k, "ON" if p.energised else "OFF"),
                      "S%dc %s %s %s %s swn%d %s" % (k, com, nc, b, x, k, "OFF" if p.energised else "ON")]
        elif isinstance(p, P.Resistor):
            lines.append("R%d %s %s %.12g" % (k, nm(p.nodes[0]), nm(p.nodes[1]), p.ohms))
        elif isinstance(p, P.Switch):
            lines.append("R%d %s %s %.12g" % (k, nm(p.nodes[0]), nm(p.nodes[1]),
                                               p.on_ohms if p.conducting else 1 / P.GMIN))
        elif isinstance(p, (P.RotaryEncoder, P.TemperatureProbe, P.PixelRing,
                            P.CardReader, P.IRReceiver)):   # each part's resistors()
            lines += ["R%d%s %s %s %.12g" % (k, chr(97 + j), nm(a), nm(b), ohms)
                      for j, (_what, a, b, ohms) in enumerate(p.resistors())]
        elif isinstance(p, P.Potentiometer):
            upper, lower = p._halves()
            a, w, b = (nm(n) for n in p.nodes)
            lines += ["R%da %s %s %.12g" % (k, a, w, upper), "R%db %s %s %.12g" % (k, w, b, lower)]
        elif isinstance(p, P.Diode):
            model = "dm%d" % k
            models[model] = ".model %s D(IS=%.12g N=%.12g RS=0)" % (model, p.saturation, p.emission)
            lines.append("D%d %s %s %s" % (k, nm(p.nodes[0]), nm(p.nodes[1]), model))
        elif isinstance(p, P.Motor):                   # as the Repath engine builds it (repath_engine._motor)
            a, b = (nm(n) for n in p.nodes)
            x1, x2, x3, w = ("m%d_%s" % (k, t) for t in ("x1", "x2", "x3", "w"))
            lines += ["L%d %s %s %.12g IC=%.12g" % (k, a, x1, p.henries, p.amps),
                      "R%dw %s %s %.12g" % (k, x1, x2, p.ohms), "V%ds %s %s 0" % (k, x2, x3),
                      "E%d %s %s %s 0 %.12g" % (k, x3, b, w, p.k), "F%d 0 %s V%ds %.12g" % (k, w, k, p.k),
                      "R%db %s 0 %.12g" % (k, w, 1.0 / p.friction),
                      "C%d %s 0 %.12g IC=%.12g" % (k, w, p.inertia, p.speed)]
            if p.stalled:
                lines.append("V%dh %s 0 0" % (k, w))
            if p.load_torque:
                lines.append("I%dl %s 0 %.12g" % (k, w, p.load_torque))
        elif isinstance(p, P.Inductor):
            lines.append("L%d %s %s %.12g IC=%.12g" % (k, nm(p.nodes[0]), nm(p.nodes[1]), p.henries, p.amps))
        elif isinstance(p, P.Capacitor):
            lines.append("C%d %s %s %.12g IC=%.12g" % (k, nm(p.nodes[0]), nm(p.nodes[1]), p.farads, p.start_volts))
        elif isinstance(p, P.NPN):
            model = "qm%d" % k
            models[model] = (".model %s NPN(IS=%.12g BF=%.12g BR=%.12g VAF=%.12g)"
                             % (model, p.saturation, p.beta, p.beta_reverse, p.early_volts))
            lines.append("Q%d %s %s %s %s" % (k, *(nm(n) for n in p.nodes), model))
        elif isinstance(p, P.Darlington):              # its two transistors, two resistors and diode
            first, second = p.repath_models()
            c, b, e = (nm(n) for n in p.nodes)
            for tag, m in (("a", first), ("b", second)):
                models["qm%d%s" % (k, tag)] = ".model qm%d%s NPN(IS=%.12g BF=%.12g BR=%.12g)" % (k, tag, m["is"],
                                                                                              m["bf"], m["br"])
            models["dm%dd" % k] = ".model dm%dd D(IS=1e-12 N=1 RS=0)" % k
            inner = "x%d_inner" % k
            lines += ["Q%da %s %s %s qm%da" % (k, c, b, inner, k), "Q%db %s %s %s qm%db" % (k, c, inner, e, k),
                      "R%da %s %s %.12g" % (k, b, inner, P.DARLINGTON["r_base"]),
                      "R%db %s %s %.12g" % (k, inner, e, P.DARLINGTON["r_inner"]),
                      "D%dd %s %s dm%dd" % (k, e, c, k)]
        elif isinstance(p, P.NMOS):
            model = "mm%d" % k
            models[model] = ".model %s NMOS(LEVEL=1 VTO=%.12g KP=%.12g LAMBDA=0)" % (model, p.threshold, p.gain)
            d, g, s = (nm(n) for n in p.nodes)
            lines.append("M%d %s %s %s %s %s W=1 L=1" % (k, d, g, s, s, model))
        else:                                          # a regulator is made of Repath's parts, with no SPICE twin
            raise ValueError("no SPICE form for %s" % p.kind)
    lines += list(models.values())
    lines += [".options gmin=1e-12", ".control", *analysis, ".endc", ".end"]
    return "\n".join(lines) + "\n", net


def operating_point(circuit):
    """Every net's voltage at the steady state, from ngspice. Returns {net name: volts}."""
    text, net = netlist(circuit, ["op", "print all"])
    out = _run(text)
    values = {}
    for m in re.finditer(r"^\s*(?:v\()?(\w+)\)?\s*=\s*([-+0-9.eE]+)", out, re.M):
        values[m.group(1).lower()] = float(m.group(2))
    return {n: (0.0 if spice == "0" else values[spice]) for n, spice in net.items()}


def transient(circuit, stop, step, nets):
    """Voltages over time from ngspice (``tran step stop uic``). Returns (times, {net: [volts, ...]})."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "out.txt")
        net = _net_names(circuit)
        text, _ = netlist(circuit, ["set wr_singlescale", "set wr_vecnames",
                                      "tran %.12g %.12g uic" % (step, stop),
                                      "wrdata %s %s" % (path, " ".join("v(%s)" % net[n] for n in nets))])
        _run(text)
        with open(path) as f:
            rows = [line.split() for line in f.read().splitlines()]
    rows = [[float(v) for v in r] for r in rows[1:]]                 # the first row names the columns
    return [r[0] for r in rows], {n: [r[i + 1] for r in rows] for i, n in enumerate(nets)}


def _run(text):
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "circuit.cir")
        with open(path, "w") as f:
            f.write(text)
        done = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True, timeout=60)
    if done.returncode != 0:
        raise RuntimeError("ngspice failed:\n" + done.stdout[-2000:] + done.stderr[-2000:])
    return done.stdout
