"""A simulated Arduino Nano or Uno whose pins are parts of the circuit, and that talks line_link like a real one.

Both boards carry the same chip, the ATmega328P, so their pins behave alike. What differs is the board around it:
the Uno (``Uno``) has A0 to A5 only, R3 headers laid out as in ``UNO_HEADERS``, and an L light driven through a
buffer rather than straight from pin 13 (FC-S-021).

A pin is not a True/False variable here. It is an electrical boundary:

- **output**: a 5 V or 0 V source behind about 25 ohms (the ATmega328P's output sags under load);
- **input**: almost no current (a 100 megohm leak); read as 1 above 3.0 V, as 0 below 1.5 V, and in between it keeps
  what it last read (hysteresis);
- **input with pull-up**: as input, plus about 35 kilohms up to 5 V inside the chip;
- **analogue input** (A0 to A7): the voltage, turned into a number from 0 to 1023 (10 bits, 5 V reference).

The numbers come from the ATmega328P datasheet's typical values and are simplified (a straight line for the output
sag); ``PIN_MODEL`` says so to anyone who asks.

The board speaks **line_link** (funground's ``examples/lessons/board/line_link``), so a lesson sketch that uses
``board.py`` runs unchanged: ``plug_in(nano)`` puts a ``serial`` module in place whose ``Serial`` is this board.
"""
from __future__ import annotations

import sys
import time as _time
import types
from dataclasses import dataclass, field

from . import parts as P
from .circuit import Circuit

PIN_MODEL = {
    "supply_volts": 5.0,
    "output_ohms": 25.0,          # typical: about 4.5 V at 20 mA from 5 V (datasheet's typical-characteristics graphs)
    "input_ohms": 1e8,
    "pullup_ohms": 35000.0,       # datasheet: 20 to 50 kilohms
    "high_above": 3.0,            # V_IH min = 0.6 x Vcc
    "low_below": 1.5,             # V_IL max = 0.3 x Vcc
    "adc_bits": 10,
    "pin_max_amps": 0.020,        # recommended continuous current per pin
    "pin_absolute_amps": 0.040,   # absolute maximum per pin
    "source": "ATmega328P datasheet: typical values, simplified",
}

# Arduino's analogWrite pins on a Nano (ATmega328P) and their PWM frequencies: timer 0 runs pins 5 and 6 at
# 16 MHz / 64 / 256 = 976.5625 Hz; timers 1 and 2 run pins 9, 10, 3 and 11 at 16 MHz / 64 / 510 = 490.196 Hz.
PWM_HERTZ = {3: 16e6 / 64 / 510, 5: 16e6 / 64 / 256, 6: 16e6 / 64 / 256, 9: 16e6 / 64 / 510, 10: 16e6 / 64 / 510,
             11: 16e6 / 64 / 510}

DIGITAL = ["D%d" % n for n in range(2, 14)]
ANALOG = ["A%d" % n for n in range(8)]
UNO_ANALOG = ["A%d" % n for n in range(6)]


@dataclass
class Pin(P.Part):
    """One of the board's pins, as a part with one end. Its other side is the chip, tied to GND and 5 V."""
    mode: str = "input"           # "output", "input" or "input_pullup"
    level: int = 0                # for an output: 1 drives 5 V, 0 drives 0 V
    duty: float | None = None     # PWM: the share of each period the output is HIGH (0 to 1); None for a steady pin
    hertz: float = 16e6 / 64 / 510  # PWM: periods a second (490.196, as Arduino's on pins 3, 9, 10, 11)
    kind = "pin"
    terminals = ("pin",)
    fidelity = "simplified"
    assumptions = ("An ATmega328P pin (Nano or Uno): an output is 5 V or 0 V behind 25 ohms; an input leaks 1e8 ohms to GND; a pull-up is "
                   "35 kilohms to 5 V; an analogue input reads volts x 1024 / 5, rounded down, as a perfect converter "
                   "with no noise. Typical datasheet values, not this chip's.")
    board_part = True
    rating: P.Rating = field(default_factory=lambda: P.Rating(
        max_current=PIN_MODEL["pin_max_amps"], absolute_current=PIN_MODEL["pin_absolute_amps"],
        source="the ATmega328P datasheet", label="datasheet"))
    units = {"mode": ("", "mode"), "level": ("", "level, HIGH or LOW"), "duty": ("", "share of each period HIGH"),
             "hertz": ("Hz", "PWM frequency")}
    sources = {"hertz": ("datasheet", "Arduino's PWM on pins 3, 9, 10 and 11: 16 MHz / 64 / 510")}
    model_values = (("supply_volts", 5, "V", PIN_MODEL["supply_volts"]), ("low_volts", 0, "V", 0.0),
                    ("output_ohms", 25, "Ω", PIN_MODEL["output_ohms"]),
                    ("pullup_ohms", 35, "kΩ", PIN_MODEL["pullup_ohms"]),
                    ("adc_steps", 1024, "", 2 ** PIN_MODEL["adc_bits"]),
                    ("adc_reference", 5, "V", PIN_MODEL["supply_volts"]))
    unknowns = ("This chip's own values are not known: the model uses the datasheet's typical ones.",
                "Noise on an analogue reading is not modelled, so a reading never wobbles.")

    def __post_init__(self):
        self.forced = None        # while switching: whether it is HIGH for the solve at hand (set by the Circuit)

    def params(self):
        if self.duty is None:
            return {"mode": self.mode, "level": self.level}
        return {"mode": self.mode, "level": self.level, "duty": self.duty, "hertz": self.hertz}

    # --- PWM: a pin that switches by itself, HIGH at the start of each period for duty × period ---------------------
    @property
    def period(self):
        return 1.0 / self.hertz

    def high_at(self, t):
        return (t * self.hertz) % 1.0 < self.duty

    def next_edge(self, t):
        """The first time after ``t`` at which the pin switches."""
        k = int(t * self.hertz)
        for when in ((k + self.duty) / self.hertz, (k + 1) / self.hertz, (k + 1 + self.duty) / self.hertz):
            if when > t + 1e-12 * max(1.0, t):
                return when
        return (k + 2) / self.hertz

    def _thevenin(self, forced=None):
        """(volts, ohms) of what the chip puts behind this pin, or None for a bare input. ``forced``: for a switching
        pin, whether it was HIGH in the answer being reported (the Solution keeps that)."""
        m = PIN_MODEL
        if self.mode == "output":
            if forced is None:
                forced = self.forced
            high = forced if self.duty is not None and forced is not None else self.level
            return (m["supply_volts"] if high else 0.0), m["output_ohms"]
        if self.mode == "input_pullup":
            return m["supply_volts"], m["pullup_ohms"]
        return None

    def stamp(self, s, x, t):
        (n,) = self.nodes
        th = self._thevenin()
        if th is None:
            s.conductance(n, "GND", 1.0 / PIN_MODEL["input_ohms"])
            return
        volts, ohms = th
        s.conductance(n, "GND", 1.0 / ohms)
        s.current("GND", n, volts * s.source_scale / ohms)     # a Norton source: volts / ohms pushed into the pin

    def dc_paths(self):
        return [(self.nodes[0], "GND")] if self._thevenin() else []

    def report(self, sol):
        v = sol.v(self.nodes[0])
        measured = sol.part_amps(self.name)
        if measured is not None:
            return {"volts": v, "amps": measured, "watts": v * measured}
        th = self._thevenin(sol.switched.get(self.name))
        if th is None:
            i = -v / PIN_MODEL["input_ohms"]
        else:
            i = (th[0] - v) / th[1]                             # out of the pin, into the circuit
        return {"volts": v, "amps": i, "watts": v * i}


class Supply(P.VoltageSource):
    """The board's 5V or 3V3 pin: a regulator, taken as a voltage source behind a fraction of an ohm."""
    kind = "supply"
    board_part = True
    fidelity = "simplified"
    assumptions = ("The Nano's 5V pin (from USB, behind a 500 mA fuse) and 3V3 pin (about 50 mA) as steady sources "
                   "behind a fraction of an ohm; the fuse does not trip here, it is reported.")
    model_values = (("fuse_amps", 500, "mA", 0.5), ("regulator_amps", 50, "mA", 0.05))
    unknowns = ("How much current the computer's USB port itself can give is not known.",)


class Buffer(Pin):
    """The Uno's L-light driver: one half of an LMV358 op-amp that follows pin 13's voltage (a voltage follower).

    It is a source behind a few ohms, on its own net; it draws nothing from pin 13, so whatever pin 13 does, the L
    light does not load it. The board sets ``drive_volts`` from pin 13 before each solve, and copies pin 13's PWM."""
    kind = "buffer"
    drive_volts: float = 0.0
    assumptions = ("The Uno R3's L light is driven by an LMV358 op-amp wired as a voltage follower of pin 13, through "
                   "1 kilohm: it follows pin 13's voltage, behind 25 ohms (assumed), and draws nothing from the pin.")
    units = dict(Pin.units, drive_volts=("V", "voltage it follows"))
    model_values = (("follows_pin", 13, "", 13), ("series_ohms", 1, "kΩ", 1000.0),
                    ("output_ohms", 25, "Ω", PIN_MODEL["output_ohms"]))
    unknowns = ("The op-amp's own output resistance is assumed, not known.",)

    def _thevenin(self, forced=None):
        if self.duty is not None:
            return super()._thevenin(forced)
        return self.drive_volts, PIN_MODEL["output_ohms"]


class Nano:
    """A simulated Arduino Nano wired into ``circuit``. Nets named D2..D13, A0..A7, 5V, 3V3 and GND are its pins."""

    TYPE = "nano"
    TITLE = "Nano"
    ANALOG_PINS = ANALOG

    def __init__(self, circuit: Circuit | None = None, onboard_led=True, step=None):
        self.circuit = circuit or Circuit(self.TYPE)
        self.step = step
        self._last_read = {}
        self.onewire_problem = ""                     # why the last 1-Wire command found nothing
        c = self.circuit
        c.add(Supply("5V supply", volts=5.0, ohms=0.05,
                     rating=P.Rating(max_current=0.5, source="the USB supply's 500 mA fuse")), "5V", "GND")
        c.add(Supply("3V3 supply", volts=3.3, ohms=0.2,
                     rating=P.Rating(max_current=0.05, source="a Nano's 3.3 V output, about 50 mA")), "3V3", "GND")
        self._solved_revision = -1
        if onboard_led:
            self._add_onboard_led(c)
        self.onboard_led = onboard_led
        c.board = self
        self.sync()
        self._result = None
        self._solve()

    def _add_onboard_led(self, c):
        """The "L" light: on a Nano, straight from D13 through 1 kilohm (assumed)."""
        c.add(P.Resistor("L resistor", ohms=1000.0), "D13", "L")
        c.add(P.LED("L", color="orange"), "L", "GND")
        c["L resistor"].board_part = c["L"].board_part = True

    def _pins(self):
        return [p for p in self.circuit.parts if isinstance(p, Pin) and p.kind == "pin"]

    @property
    def result(self):
        """The last answer; solved again first if parts were added or removed since."""
        if self._result is None or self._solved_revision != self.circuit.revision:
            self._solve()
        return self._result

    @result.setter
    def result(self, value):
        self._result = value
        self._solved_revision = self.circuit.revision

    def to_dict(self):
        pins = {p.nodes[0]: p.params() for p in self._pins()}
        return {"type": self.TYPE, "onboard_led": self.onboard_led, "pins": pins}

    @classmethod
    def from_dict(cls, circuit, data):
        nano = cls(circuit, onboard_led=data.get("onboard_led", True))
        for net, state in data.get("pins", {}).items():
            pin = nano.pin(net)
            pin.mode, pin.level = state["mode"], state["level"]
            pin.duty, pin.hertz = state.get("duty"), state.get("hertz", pin.hertz)
        nano._solve()
        return nano

    def sync(self):
        """Give every pin net the circuit uses a pin part (call after wiring something to a new pin)."""
        have = {p.nodes[0] for p in self._pins()}
        for net in self.circuit.nets:
            if (net in DIGITAL or net in self.ANALOG_PINS) and net not in have:
                self.circuit.add(Pin("pin " + net, mode="input"), net)

    def pin(self, name) -> Pin:
        name = self._check(name)
        self.sync()
        try:
            return self.circuit["pin " + name]
        except KeyError:
            return self.circuit.add(Pin("pin " + name, mode="input"), name)

    # --- what code does to the board ----------------------------------------------------------------------------
    def mode(self, name, mode):
        p = self.pin(name)
        p.mode = mode
        if mode != "output":
            p.duty = None                              # an input drives nothing: no switching to follow
        self._solve()

    def write(self, name, level):
        """Drive a pin HIGH (1) or LOW (0). The pin becomes an output, and the circuit is solved again."""
        p = self.pin(name)
        p.mode, p.level, p.duty = "output", 1 if level else 0, None    # as on an Arduino, a write stops PWM
        self._solve()

    def analog_write(self, name, value):
        """PWM, as Arduino's ``analogWrite``: the pin switches between 5 V and 0 V hundreds of times a second, HIGH
        for value/255 of each period. Only pins 3, 5, 6, 9, 10 and 11 can. 0 is plain LOW and 255 plain HIGH."""
        net = _pin_name(name)
        number = int(net[1:]) if net[0] == "D" else None
        if number not in PWM_HERTZ:
            raise ValueError("%s cannot do PWM on a%s %s: use pin 3, 5, 6, 9, 10 or 11 (marked ~ on the board)"
                             % (net, "n" if self.TITLE[0] in "AEIOU" else "", self.TITLE))
        value = min(255, max(0, int(value)))
        if value in (0, 255):
            self.write(net, value == 255)
            return
        p = self.pin(net)
        p.mode, p.level, p.duty, p.hertz = "output", 0, value / 255.0, PWM_HERTZ[number]
        self._solve()

    def digital_read(self, name):
        """1 or 0 from the pin's voltage, with the chip's thresholds. In between, the last reading stays."""
        name = self.pin(name).nodes[0]                     # an unwired pin becomes an input, read as it floats to 0
        v = self.volts(name)
        last = self._last_read.get(name, 0)
        reading = 1 if v >= PIN_MODEL["high_above"] else 0 if v <= PIN_MODEL["low_below"] else last
        self._last_read[name] = reading
        return reading

    def analog_read(self, name):
        """The pin's voltage as a whole number from 0 to 1023, as the ATmega328P's converter gives it."""
        name = self._check(name)
        if name not in self.ANALOG_PINS:
            raise ValueError("%s is not an analogue input: on a%s %s they are %s to %s"
                             % (name, "n" if self.TITLE[0] in "AEIOU" else "", self.TITLE, self.ANALOG_PINS[0],
                                self.ANALOG_PINS[-1]))
        self.pin(name)                                     # an unwired pin becomes an input, read as it floats to 0
        v = self.volts(name)
        top = 2 ** PIN_MODEL["adc_bits"]
        return min(top - 1, max(0, int(v * top / PIN_MODEL["supply_volts"])))

    def volts(self, net):
        """The voltage at a net now: the circuit is solved again first, so a knob turned since is seen."""
        self._solve()
        return self.result.v(net) if self.result.ok else 0.0

    def advance(self, seconds):
        """Move the circuit's own time on (capacitors charge); the sketch's frame rate never sets the step."""
        if seconds > 0:
            self.result = self.circuit.run(seconds, self.step)

    # --- DS18B20 temperature sensors on a 1-Wire bus (FC-S-055, ONEW), as OneWire and DallasTemperature do ------------
    ONEWIRE_READ_SECONDS = 0.012       # a reset, a sensor's address and nine bytes back, at about 70 µs a bit

    def onewire_search(self, name):
        """The addresses of every DS18B20 that answers on pin ``name``, in the order a 1-Wire search finds them (as
        ``sensors.getAddress(addr, i)`` gives them). Empty if none answers; ``onewire_problem`` then says why."""
        return [p.address_text for p in self._onewire(name)]

    def ds18b20_request(self, name, wait=True):
        """Ask every DS18B20 on pin ``name`` to measure, as ``sensors.requestTemperatures()``: each one converts,
        taking up to 750 ms at 12 bits. With ``wait`` (the library's default) the board's time moves on until the
        slowest is done. Returns the seconds a conversion takes, or 0 if none answers (``onewire_problem`` says why)."""
        sensors = self._onewire(name)
        if not sensors:
            return 0.0
        now = self.circuit.time
        for p in sensors:
            p.pending, p.done_at = p.measure(), now + p.convert_seconds
        seconds = max(p.convert_seconds for p in sensors)
        if wait:
            self.advance(seconds)
            self._finish_conversions(sensors)
        return seconds

    def ds18b20_read(self, name, which=0):
        """The temperature in °C of one DS18B20 on pin ``name``, as ``sensors.getTempC(addr)``: ``which`` is its place
        in the search's order (0, 1, ...) or its address. What it last converted; 85 °C until its first conversion
        is done. A read takes 12 ms of circuit time. ``DEVICE_DISCONNECTED_C`` (-127) if it does not answer, with
        the reason in ``onewire_problem``."""
        sensors = self._onewire(name)
        p = self._which(name, sensors, which)
        if p is None:
            return P.DEVICE_DISCONNECTED_C
        self._finish_conversions(sensors)
        self.advance(self.ONEWIRE_READ_SECONDS)
        raw = int.from_bytes(p.scratchpad()[:2], "little", signed=True)
        return raw / 16.0

    def ds18b20_resolution(self, name, bits, which=None):
        """Set the resolution, 9 to 12 bits, of one DS18B20 on pin ``name`` (``which``), or of every one (None), as
        ``sensors.setResolution(bits)``: fewer bits, coarser steps, faster conversions."""
        if bits not in P.DS18B20["convert_seconds"]:
            raise ValueError("a DS18B20's resolution is 9, 10, 11 or 12 bits, not %r" % (bits,))
        sensors = self._onewire(name)
        chosen = sensors if which is None else [p for p in [self._which(name, sensors, which)] if p is not None]
        for p in chosen:
            p.bits = bits
        return len(chosen)

    def _onewire(self, name):
        """The DS18B20s that answer on a pin, in search order; ``onewire_problem`` says why any do not."""
        net = self._check(name)
        on_bus = [p for p in self.circuit.parts if isinstance(p, P.TemperatureProbe) and p.nodes[1] == net]
        self._finish_conversions(on_bus)               # any conversion whose time is up is done, read or not
        self.onewire_problem = ""
        if not on_bus:
            self.onewire_problem = "nothing answers on %s: no DS18B20's DQ is joined to it" % net
            return []
        self.mode(net, "input")                        # the OneWire library lets go of the line: no pull-up of its own
        if not self.result.ok:
            self.onewire_problem = "the circuit could not be solved, so nothing on %s could be read" % net
            return []
        if self.result.v(net) < PIN_MODEL["high_above"]:
            self.onewire_problem = ("%s stays LOW (%.2f V) when the board lets go of it, so no DS18B20 can answer: a "
                                    "1-Wire bus needs a pull-up, 4.7 kilohms from DQ to VDD"
                                    % (net, self.result.v(net)))
            return []
        answering, quiet = [], []
        for p in on_bus:
            vdd, _dq, gnd = p.nodes
            volts = self.result.v(vdd) - self.result.v(gnd)
            if vdd == gnd or abs(volts) < 0.1:
                quiet.append("%s has VDD on GND: that is parasite power, which is not simulated; give VDD 5 V"
                             % p.name)
            elif volts < p.min_volts:
                quiet.append("%s has %.2f V on VDD and needs %g V" % (p.name, volts, p.min_volts))
            else:
                answering.append(p)
        if quiet:
            self.onewire_problem = "; ".join(quiet)
        return sorted(answering, key=lambda p: [(b >> k) & 1 for b in p.address for k in range(8)])

    def _which(self, name, sensors, which):
        if isinstance(which, int):
            if 0 <= which < len(sensors):
                return sensors[which]
            if sensors or not self.onewire_problem:
                self.onewire_problem = ("there is no sensor %d on %s: %d answer%s" % (which, self._check(name),
                                        len(sensors), "s" if len(sensors) == 1 else ""))
            return None
        wanted = which.hex(" ").upper() if isinstance(which, (bytes, bytearray)) else str(which).upper()
        for p in sensors:
            if p.address_text == wanted:
                return p
        self.onewire_problem = "no sensor with address %s answers on %s%s" % (
            wanted, self._check(name), ("; " + self.onewire_problem) if self.onewire_problem else "")
        return None

    def _finish_conversions(self, sensors):
        for p in sensors:
            if p.done_at is not None and self.circuit.time >= p.done_at - 1e-9:
                p.converted, p.done_at, p.pending = p.pending, None, None

    def now(self):
        """Solve for this moment, without moving time, and return the Result (also kept as ``nano.result``)."""
        self._solve()
        return self.result

    def _check(self, name):
        """A pin's net name (9 -> D9), refused if this board has no such pin."""
        name = _pin_name(name)
        if name[0] == "A" and name not in self.ANALOG_PINS:
            raise ValueError("a%s %s has no %s: its analogue pins are %s to %s"
                             % ("n" if self.TITLE[0] in "AEIOU" else "", self.TITLE, name, self.ANALOG_PINS[0],
                                self.ANALOG_PINS[-1]))
        return name

    def _solve(self):
        """Solve for this moment. Capacitors keep their charge: a 1 ns step holds each one at its voltage."""
        self.sync()
        self.result = self.circuit.now()


class Uno(Nano):
    """A simulated Arduino Uno (R3) wired into ``circuit``. Nets named D2..D13, A0..A5, 5V, 3V3 and GND are its
    pins. The same chip as the Nano, so the same pins; the board differs:

    - A0 to A5 only (a Nano has A6 and A7 as well);
    - the L light is driven by a buffer that follows pin 13 (an LMV358 op-amp), so it draws nothing from the pin, and
      it lights with pin 13 as an input with its pull-up, as a real Uno's does;
    - its headers are laid out as ``UNO_HEADERS`` says, and ``uno_picture.wiring_svg`` draws them.
    """

    TYPE = "uno"
    TITLE = "Uno"
    ANALOG_PINS = UNO_ANALOG

    def _add_onboard_led(self, c):
        c.add(Buffer("L buffer", mode="output"), "L drive")
        c.add(P.Resistor("L resistor", ohms=1000.0), "L drive", "L")
        c.add(P.LED("L", color="orange"), "L", "GND")
        for name in ("L buffer", "L resistor", "L"):
            c[name].board_part = True

    def _follow_13(self):
        """Set the buffer from pin 13: its PWM if it switches, else its voltage (solved once with the buffer as is;
        the buffer draws nothing from pin 13, so that voltage is already the final one)."""
        try:
            buffer = self.circuit["L buffer"]
        except KeyError:
            return False
        try:
            pin = self.circuit["pin D13"]
        except KeyError:                                   # pin 13 not wired or used: an input, nothing on it
            buffer.duty, buffer.drive_volts = None, 0.0
            return False
        if pin.mode == "output" and pin.duty is not None:
            buffer.duty, buffer.hertz, buffer.level = pin.duty, pin.hertz, 0
            return False
        buffer.duty = None
        if pin.mode == "output":
            buffer.drive_volts = PIN_MODEL["supply_volts"] if pin.level else 0.0
            return False
        return True                                        # an input: its voltage needs a solve

    def _solve(self):
        self.sync()
        if self._follow_13():
            first = self.circuit.now()
            self.circuit["L buffer"].drive_volts = first.v("D13") if first.ok else 0.0
        self.result = self.circuit.now()

    def advance(self, seconds):
        self._follow_13()
        super().advance(seconds)


BOARDS = {"nano": Nano, "uno": Uno}


# The Uno R3's headers, each in order along the board's edge, as printed on it ("~" marks PWM). Top edge, left to
# right with the USB socket on the left: the 10-pin and 8-pin digital headers; bottom edge, left to right: the
# 8-pin power header and the 6-pin analogue header. From Arduino's Uno R3 board and its documented pin-out.
UNO_HEADERS = {
    "digital high": ["SCL", "SDA", "AREF", "GND", "13", "12", "~11", "~10", "~9", "8"],
    "digital low": ["7", "~6", "~5", "4", "~3", "2", "TX→1", "RX←0"],
    "power": ["NC", "IOREF", "RESET", "3.3V", "5V", "GND", "GND", "VIN"],
    "analog": ["A0", "A1", "A2", "A3", "A4", "A5"],
}


def header_net(label):
    """The circuit's net for a header label: "~9" -> "D9", "3.3V" -> "3V3", "A0" -> "A0"; None where the
    simulation has no net (SCL, AREF, RESET, ...): those pins are on the board but not simulated."""
    plain = label.lstrip("~")
    if plain.startswith(("TX", "RX")):
        return None                                        # D0 and D1 carry the USB serial line: not free pins
    if plain.isdigit():
        return "D" + plain if 2 <= int(plain) <= 13 else None
    return {"5V": "5V", "3.3V": "3V3", "GND": "GND", "A0": "A0", "A1": "A1", "A2": "A2", "A3": "A3", "A4": "A4",
            "A5": "A5"}.get(plain)


def _pin_name(name):
    name = str(name).upper()
    return "D" + name if name.isdigit() else name


class LineLink:
    """A Nano running line_link, seen through a serial cable: ``in_waiting``, ``read(n)`` and ``write(bytes)``.

    Commands as the real firmware: HELLO, LED 1/0 (pin 13), READ 2..12 (with pull-up), READ A0..A5, and WIRE 1/0 sent
    by itself when pin 2 is joined to GND or let go. Time: each call moves the circuit on to the clock's time.
    """

    def __init__(self, nano: Nano, clock=None, max_step=0.25):
        self.nano = nano
        self.clock = clock or _time.monotonic
        self.max_step = max_step
        self._then = self.clock()
        self._incoming = b""
        self._out = b"READY uno line_link 1\r\n"
        nano.mode(2, "input_pullup")
        nano.write(13, 0)
        self._wire = nano.digital_read(2)
        self._out += self._wire_line()

    def _wire_line(self):
        return b"WIRE 1\r\n" if self._wire == 0 else b"WIRE 0\r\n"

    def _catch_up(self):
        now = self.clock()
        self.nano.advance(min(now - self._then, self.max_step))
        self._then = now
        state = self.nano.digital_read(2)
        if state != self._wire:
            self._wire = state
            self._out += self._wire_line()

    @property
    def in_waiting(self):
        self._catch_up()
        return len(self._out)

    def read(self, count=1):
        data, self._out = self._out[:count], self._out[count:]
        return data

    def write(self, data):
        self._catch_up()
        self._incoming += data
        *lines, self._incoming = self._incoming.split(b"\n")
        for line in lines:
            cmd = line.decode(errors="replace").strip().upper()
            if cmd:
                self._out += (self._answer(cmd) + "\r\n").encode()
        return len(data)

    def _answer(self, cmd):
        n = self.nano
        if cmd == "HELLO":
            return "UNO line_link 1"
        if cmd in ("LED 1", "LED 0"):
            n.write(13, int(cmd[4]))
            return "OK " + cmd
        words = cmd.split()
        if len(words) == 2 and words[0] == "READ":
            pin = words[1]
            if len(pin) == 2 and pin[0] == "A" and pin[1] in "012345":
                return "%s %d" % (pin, n.analog_read(pin))
            if pin.isdigit() and 2 <= int(pin) <= 12:
                if int(pin) != 2:
                    n.mode(pin, "input_pullup")
                return "PIN %s %d" % (pin, n.digital_read(pin))
        return "ERR " + cmd

    def close(self):
        pass


def serial_module(nano: Nano, clock=None):
    """A stand-in for pyserial's ``serial`` module whose every port is this simulated board."""
    module = types.ModuleType("serial")
    module.Serial = lambda *args, **kwargs: LineLink(nano, clock)
    module.SerialException = OSError
    return module


def plug_in(nano: Nano, clock=None):
    """Make ``import serial`` (and so funground's lesson helper ``board.py``) talk to this simulated board."""
    sys.modules["serial"] = serial_module(nano, clock)
    sys.modules.pop("board", None)                             # a helper imported before would keep the old serial
    return nano
