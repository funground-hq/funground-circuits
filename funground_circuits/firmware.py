"""Run a compiled Arduino sketch on an Uno's simulated chip, with the circuit attached (FC-S-038, provisional).

FC-S-026 ran compiled sketches through the binding by hand, in its tests. This is the smallest public way to do the same
for a learner's circuit: the circuit's parts as Repath's netlist, the board's pins replaced by Repath's ATmega328P
running the sketch, and an I2C display on its bus. It is provisional: its name and shape may change when a fuller
runner is designed (docs/developer/I2C.md, "Route A").

What it supports, and what not yet:

- D2 to D13: each a digital pin of the chip, both ways (``pinMode``, ``digitalWrite``, ``digitalRead``). The chip's own
  pull-ups (``INPUT_PULLUP``) are not attached yet: a pin read with nothing driving it reads its own output, or 0.
- A0 to A3: the chip's converter (``analogRead``).
- A4 and A5: the I2C bus (``Wire``), for ``i2c_lcd`` displays on it. Their analogue side (pull-ups) is checked by
  ``i2c.bus_problems``, not simulated edge by edge.
- The board's 5V, 3V3 and GND, and the Uno's L light following pin 13.

Repath only: the spike's native engine has no chip.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from . import i2c
from . import parts as P
from . import repath_engine as R

STEP = 1e-3            # seconds: the longest step Repath takes between the chip's own events
CHUNK = 0.05           # seconds: how far each call to the chip advances; between calls the voltages are sampled

# An Uno's pins as the ATmega328P's port pins.
PORT = {**{"D%d" % n: "PD%d" % n for n in range(2, 8)}, **{"D%d" % n: "PB%d" % (n - 8) for n in range(8, 14)},
        **{"A%d" % n: "PC%d" % n for n in range(6)}}


def _uno(circuit):
    board = getattr(circuit, "board", None)
    if board is None or board.TYPE != "uno":
        raise ValueError("a compiled sketch runs on an Uno: make the circuit with board.Uno(circuit) first")
    return board


def netlist(circuit, firmware, watch=()):
    """The circuit as Repath's netlist with the Uno's chip running ``firmware`` (Intel HEX text): the board's pin
    parts are left out, and each pin the circuit uses is joined to the chip instead. Returns (netlist, names of the
    nets to sample)."""
    from .board import Buffer, Pin
    _uno(circuit)
    pins = [p for p in circuit.parts if isinstance(p, Pin)]
    kept = [p for p in circuit.parts if not isinstance(p, Pin)]
    shell = type("Shell", (), {})()                    # the circuit without its pin parts, for the netlist builder
    shell.parts, shell.time = kept, circuit.time
    net, _ = R.netlist(shell, capacitors_held=True, pins_switch=False)
    lcds = [p for p in circuit.parts if isinstance(p, P.I2cLcd)]
    chip, bridges = {}, []
    for pin in pins:
        if isinstance(pin, Buffer):
            continue
        (name,) = pin.nodes
        port = PORT[name]
        if name in (i2c.BUS_PINS["sda"], i2c.BUS_PINS["scl"]):
            chip[port] = {"output": "~" + name}        # the bus, as Repath's digital nets
            continue
        if name in ("A0", "A1", "A2", "A3"):
            chip[port] = {"analog": R._net(name)}
            continue
        digital = "~" + name
        chip[port] = {"output": digital, "input": digital + "~in"}
        bridges += [{"direction": "to_analog", "name": "out " + name, "net": digital, "node": R._net(name)},
                    {"direction": "to_digital", "name": "in " + name, "node": R._net(name), "net": digital + "~in"}]
    if any(isinstance(p, Buffer) for p in pins):        # the Uno's L light follows pin 13 through its buffer
        chip.setdefault("PB5", {"output": "~D13"})
        bridges.append({"direction": "to_analog", "name": "L buffer", "net": "~D13", "node": "L drive"})
    for lcd in lcds:                                   # on the bus only if its wires are the chip's PC4 and PC5
        sda, scl = lcd.nodes[2], lcd.nodes[3]
        chip.setdefault("PC4", {"output": "~A4"})
        chip.setdefault("PC5", {"output": "~A5"})
        net.setdefault("devices", []).append({"type": "i2c_lcd", "name": lcd.name, "address": lcd.address,
                                              "sda": "~" + sda, "scl": "~" + scl})
    net.setdefault("devices", []).insert(0, {"type": "mcu", "name": "U1", "firmware": firmware, "wake": "~wake",
                                             "avcc": R._net("5V"), "aref": R._net("5V"), "pins": chip})
    net["bridges"] = bridges
    return net, [R._net(n) for n in watch]


@dataclass
class Run:
    """What a sketch did: the circuit's voltages on the nets watched (``times``, ``volts``), each display's screen
    (``lcd``), and the chip's notices and fault. ``problems``: the circuit's own checks (the I2C ones among them)."""
    times: list
    volts: dict
    screens: dict
    notices: list
    fault: object
    serial: str
    problems: list = field(default_factory=list)

    def lcd(self, name=None):
        """A display's screen at the end of the run (i2c.LcdScreen); the only one when ``name`` is not given."""
        if name is None:
            if len(self.screens) != 1:
                raise ValueError("name the display: the circuit has %d" % len(self.screens))
            (name,) = self.screens
        return self.screens[name]

    def v(self, net):
        """A watched net's voltage at the end of the run."""
        return self.volts[R._net(net)][-1]


def run(circuit, firmware, seconds, watch=("L",)):
    """Run ``firmware`` (a compiled sketch, as Intel HEX text) for ``seconds`` of simulated time on the circuit's Uno.
    ``watch``: the nets whose voltages to keep (by default the Uno's L light, which follows pin 13). Returns a Run."""
    sim_net, nodes = netlist(circuit, firmware, watch)
    sim = R.binding().simulation(json.dumps(sim_net))
    names = sim.begin_live(STEP)["unknown_names"]
    missing = [n for n in nodes if n != R.GROUND and "v(%s)" % n not in names]
    if missing:
        raise ValueError("nothing in the circuit is on %s, so there is no voltage to watch there" % ", ".join(missing))
    index = {n: names.index("v(%s)" % n) for n in nodes if n != R.GROUND}
    times, volts = [], {n: [] for n in nodes}
    t = 0.0
    while t < seconds - 1e-12:
        t = min(seconds, t + CHUNK)
        sim.advance(t)
        times += sim.time()
        for n in nodes:
            volts[n] += sim.signal(index[n]) if n in index else [0.0] * len(sim.time())
    state = sim.mcu_state("U1")
    screens = {}
    for p in circuit.parts:
        if isinstance(p, P.I2cLcd):
            p.shown = sim.lcd_state(p.name)            # the bench draws it from its dots
            screens[p.name] = i2c.screen(p.shown)
    problems = list(circuit.board.result.problems)
    addresses = ", ".join("%s at 0x%02X" % (p.name, p.address) for p in circuit.parts if isinstance(p, P.I2cLcd))
    for notice in state["notices"]:
        if notice.get("peripheral") == "i2c":
            from .circuit import Problem
            problems.append(Problem("i2c_no_answer", "U1", "At %.3f s the sketch sent to an I2C address that "
                                    "nothing on the bus answered (%s). Check the address in the sketch, and that "
                                    "SDA is on A4 and SCL on A5." % (notice["time"], addresses or "no display")))
            break                                      # one is enough: a sketch usually repeats the same mistake
    return Run(times=times, volts=volts, screens=screens, notices=state["notices"], fault=state["fault"],
               serial=bytes(b["byte"] for b in state["serial"]).decode("latin-1"), problems=problems)
