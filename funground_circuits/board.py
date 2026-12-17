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
I2C_PINS = ("A4", "A5")      # SDA and SCL on a Nano and an Uno (the Uno's SDA and SCL header pins are the same nets)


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


_TIME_EPS = 1e-9                  # seconds: two moments closer than this are the same moment


class Nano:
    """A simulated Arduino Nano wired into ``circuit``. Nets named D2..D13, A0..A7, 5V, 3V3 and GND are its pins."""

    TYPE = "nano"
    TITLE = "Nano"
    ANALOG_PINS = ANALOG

    def __init__(self, circuit: Circuit | None = None, onboard_led=True, step=None):
        self.circuit = circuit or Circuit(self.TYPE)
        self.step = step
        self._last_read = {}
        self._rose, self._pulses = {}, {}              # HIGH pulses written on each net: when it rose, how long it was

        self.i2c_problem = ""                          # why the last I2C transfer got no answer, in words
        self.dht_problem = ""                          # why the last DHT11 read got no answer, in words

        self._counters = {}                            # net -> what counts its edges (count_pulses)
        self._encoders = {}                          # CLK's net -> what track_encoder counts
        self.onewire_problem = ""                     # why the last 1-Wire command found nothing
        self.touch_problem = ""                       # why the last capacitive_sense gave -2
        self.touch_last = None                         # its last cycle: (seconds to HIGH, seconds to LOW)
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
        was_high = p.mode == "output" and p.duty is None and p.level
        if level and not was_high:                     # remember each HIGH pulse, in the circuit's time (pulse_in)
            self._rose[p.nodes[0]] = self.circuit.time
        elif not level and was_high and p.nodes[0] in self._rose:
            self._pulses[p.nodes[0]] = self.circuit.time - self._rose.pop(p.nodes[0])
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

    def tone(self, name, hertz):
        """A square wave of ``hertz`` on a pin, HIGH for half of each period, as Arduino's ``tone``: any digital pin,
        31 Hz and up. For a piezo buzzer or a small speaker. ``no_tone`` stops it."""
        if hertz < 31:
            raise ValueError("tone needs 31 Hz or more (the chip's timer cannot go slower), not %g" % hertz)
        p = self.pin(name)
        p.mode, p.level, p.duty, p.hertz = "output", 0, 0.5, float(hertz)
        self._solve()

    def no_tone(self, name):
        """Stop a tone: the pin stays an output, LOW, as Arduino's ``noTone`` leaves it."""
        self.write(name, 0)

    def servo_write(self, name, degrees):
        """Tell a servo on a pin to turn to ``degrees`` (0 to 180), as Arduino's ``Servo.write``: a pulse every 20 ms
        (50 Hz), 544 µs long for 0 degrees and 2400 µs for 180."""
        low, high = P.SERVO_PULSE
        degrees = min(180.0, max(0.0, float(degrees)))
        p = self.pin(name)
        p.mode, p.level, p.duty, p.hertz = "output", 0, (low + (high - low) * degrees / 180.0) * 50.0, 50.0
        self._solve()

    def pulse_in(self, name, level=1, timeout=1.0):
        """How long, in microseconds, the pin stays HIGH, as Arduino's ``pulseIn(pin, HIGH)``: for an HC-SR04's echo.

        The sensor whose echo is on this pin answers a trig pulse of 10 µs or more written since the last pulse_in
        (``write(trig, 1)``, ``advance(10e-6)``, ``write(trig, 0)``), if its supply is 4.5 V or more. Its echo is
        then solved HIGH, and must read HIGH here. The circuit's time moves on by the echo, or by ``timeout`` when
        nothing answers, and 0 is returned then, as on an Arduino.
        """
        if level != 1:
            raise ValueError("pulse_in times HIGH pulses here (an HC-SR04's echo): use level=1")
        net = self.pin(name).nodes[0]
        for s in (p for p in self.circuit.parts if isinstance(p, P.Ultrasonic) and p.nodes[2] == net):
            width = self._pulses.pop(s.nodes[1], 0.0)
            powered = P._voltage(self.result.solution, s.nodes[0], s.nodes[3]) >= P.ULTRASONIC["min_supply"] \
                if self.result.ok else False
            if width < P.ULTRASONIC["trigger_seconds"] - 1e-12 or not powered:
                continue
            s.echoing = True
            try:
                self._solve()
                high = self.digital_read(net) == 1
            finally:
                s.echoing = False
            seconds = s.echo_seconds()
            if high and seconds <= timeout:
                self.advance(seconds)
                self._solve()
                return round(seconds * 1e6)
        self.advance(timeout)
        self._solve()
        return 0

    def neopixel(self, name, count):
        """A strip of ``count`` WS2812B pixels on pin ``name``, as ``Adafruit_NeoPixel strip(count, pin)``: its
        ``set_pixel_color``, ``fill``, ``set_brightness`` and ``show``. The pin becomes an output, LOW."""
        strip = NeoPixel(self, name, count)
        self.write(strip.pin, 0)
        return strip

    # --- SPI and servos (FC-S-060) ---------------------------------------------------------------------------------
    SPI_PINS = {"sck": "D13", "mosi": "D11", "miso": "D12"}        # the ATmega328P's SPI pins, on a Nano and an Uno

    def _near(self, net):
        """``net`` and every net one resistor away from it (a series resistor, or the top of a divider)."""
        near = {net}
        for p in self.circuit.parts:
            if isinstance(p, P.Resistor) and net in p.nodes:
                near |= set(p.nodes)
        return near

    def _spi_reader(self, ss):
        """The card reader chosen by pin ``ss``, and what stops it answering (None if nothing)."""
        readers = [p for p in self.circuit.parts if isinstance(p, P.CardReader) and p.nodes[2] in self._near(ss)]
        if not readers:
            return None, "no card reader has its SDA (chip select) on %s" % ss
        reader = readers[0]
        vcc, gnd, sda, sck, mosi, miso, rst = reader.nodes
        for what, net in (("SCK", sck), ("MOSI", mosi), ("MISO", miso)):
            pin = self.SPI_PINS[what.lower()]
            if net not in self._near(pin):
                return reader, "%s's %s is not on %s, the board's %s pin" % (reader.name, what, pin, what)
        sol = self.result.solution if self.result.ok else None
        if sol is None:
            return reader, "the circuit could not be solved"
        v = sol.v(vcc) - sol.v(gnd)
        if v < P.READER["min_volts"]:
            return reader, "%s's VCC is %.2f V, under the 2.5 V an MFRC522 needs" % (reader.name, v)
        if sol.v(rst) - sol.v(gnd) < 0.3 * v:
            reader.chip.powered = False                   # RST LOW: the chip is powered down
            return reader, "%s's RST is LOW: the chip is powered down" % reader.name
        if not reader.chip.powered:
            reader.chip.reset()                           # RST back HIGH: a hard reset
        return reader, self._spi_levels(reader)

    def _spi_levels(self, reader):
        """Whether a HIGH from the board reaches the reader's inputs as HIGH, and its MISO the board's: solved once
        with the lines HIGH, then kept until a part is added or taken away."""
        cache = getattr(self, "_spi_checked", {})
        key = (reader.name, self.circuit.revision)
        if key in cache:
            return cache[key]
        vcc, gnd, sda, sck, mosi, miso, rst = reader.nodes
        lines = [self.pin(n) for n in (self._spi_ss_pin(reader), "D13", "D11")]
        saved = [(p.mode, p.level, p.duty) for p in lines]
        for p in lines:
            p.mode, p.level, p.duty = "output", 1, None
        reader.chip.miso_level = 1
        self._solve()
        sol = self.result.solution
        v = sol.v(vcc) - sol.v(gnd)
        problem = None
        reader.high_seen = {what: sol.v(net) - sol.v(gnd) for what, net in (("SDA", sda), ("SCK", sck), ("MOSI", mosi))}
        for what, net in (("SDA", sda), ("SCK", sck), ("MOSI", mosi)):
            if sol.v(net) - sol.v(gnd) < P.READER["high_share"] * v:
                problem = ("a HIGH reaches %s's %s at %.2f V, under 0.7 of its VCC (%.2f V): it cannot read it"
                           % (reader.name, what, sol.v(net) - sol.v(gnd), P.READER["high_share"] * v))
                break
        if problem is None and sol.v("D12") < PIN_MODEL["high_above"]:
            problem = ("%s's MISO reaches D12 at %.2f V, under the %.1f V the board reads as HIGH"
                       % (reader.name, sol.v("D12"), PIN_MODEL["high_above"]))
        for p, (mode, level, duty) in zip(lines, saved):
            p.mode, p.level, p.duty = mode, level, duty
        reader.chip.miso_level = None
        self._solve()
        cache[key] = problem
        self._spi_checked = cache
        return problem

    def _spi_ss_pin(self, reader):
        sda = reader.nodes[2]
        for p in self._pins():
            if p.nodes[0] in self._near(sda) and p.mode == "output":
                return p.nodes[0]
        return next(n for n in self._near(sda) if n in DIGITAL)

    def spi_transfer(self, ss, data):
        """One SPI exchange with the device whose chip select is on pin ``ss``, as SPI.transfer with SS held LOW: the
        bytes back, one for each byte sent. The board's time moves on 2 µs a byte (a 4 MHz clock). Nothing answers
        (all 0) if no reader is chosen or it cannot be read; ``spi_problem`` says why."""
        ss, data = self._check(ss), bytes(data)
        from .rfid import TIMING
        reader, problem = self._spi_reader(ss)
        self.spi_problem = problem
        out = bytes(len(data)) if problem else reader.chip.spi(data, self.circuit.time)
        self.advance(len(data) * TIMING["spi_byte_seconds"])
        return out

    def servo(self, name):
        """A servo on pin ``name``, as ``Servo s; s.attach(pin)``: it sends a pulse every 20 ms, 1500 µs to start."""
        return ServoOut(self, name)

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

    # --- I2C, register by register (FC-S-043) -----------------------------------------------------------------------
    def i2c_write(self, address, data=()):
        """Write ``data`` (bytes, as numbers 0 to 255) to the I2C device at ``address``, as Arduino's ``Wire``
        ``beginTransmission``, ``write`` and ``endTransmission`` do, and as fg_link's ``I2C W`` does. For a device with
        registers the first byte is the register to start at. True if a device acknowledged; if not, False, and
        ``i2c_problem`` says why in words."""
        devices = self._i2c_devices(address)
        for device in devices:
            device.i2c_write([int(b) & 0xFF for b in data], self.circuit.time)
        return bool(devices)

    def i2c_read(self, address, count, register=None):
        """Read ``count`` bytes from the I2C device at ``address``, as ``Wire.requestFrom`` does and as fg_link's
        ``I2C R`` does: from ``register`` if given (written first), else from where the last transfer left off. A list
        of numbers, or None if nothing answered (``i2c_problem`` says why)."""
        if register is not None and not self.i2c_write(address, [register]):
            return None
        devices = self._i2c_devices(address)
        if not devices:
            return None
        out = [0xFF] * int(count)                      # open drain: where two devices answer, a 0 from either wins
        for device in devices:
            out = [a & b for a, b in zip(out, device.i2c_read(int(count), self.circuit.time))]
        return out

    def _i2c_devices(self, address):
        """The devices that acknowledge ``address`` now (more than one if two share it), or [] with the reason in
        ``i2c_problem``. As
        ``Wire.begin()`` does, SDA (A4) and SCL (A5) become inputs with the chip's own pull-ups."""
        sda, scl = I2C_PINS
        for net in I2C_PINS:
            p = self.pin(net)
            if p.mode == "input":
                p.mode = "input_pullup"
        self._solve()
        self.i2c_problem = ""
        if not self.result.ok:
            self.i2c_problem = "the circuit could not be solved, so the bus could not be used"
            return []
        for net, role in ((sda, "SDA"), (scl, "SCL")):
            v = self.result.v(net)
            if v < PIN_MODEL["high_above"]:
                self.i2c_problem = ("%s (%s) sits at %.2f V when the bus is idle: an I2C line must rest HIGH through a "
                                    "pull-up, and something is holding it down" % (role, net, v))
                dead = [p for p in self.circuit.parts if hasattr(p, "i2c_read") and net in p.nodes[2:4]
                        and self.result.v(p.nodes[0]) - self.result.v(p.nodes[1]) < p.min_volts]
                if dead:
                    p = dead[0]
                    self.i2c_problem += (". %s is not powered (%.2f V across its VCC and GND, below the %.1f V it "
                                         "needs), and its pull-ups, tied to its VCC, drag the line down"
                                         % (p.name, self.result.v(p.nodes[0]) - self.result.v(p.nodes[1]), p.min_volts))
                return []
        found = [p for p in self.circuit.parts if getattr(p, "address", None) == address and hasattr(p, "i2c_read")]
        on_bus = [p for p in found if tuple(p.nodes[2:4]) == I2C_PINS]
        if not on_bus:
            if found:
                p = found[0]
                self.i2c_problem = ("%s is at address 0x%02X, but its SDA is on %s and its SCL on %s: they must go to "
                                    "%s and %s" % (p.name, address, p.nodes[2], p.nodes[3], sda, scl))
            else:
                self.i2c_problem = "nothing answers at address 0x%02X (a NACK)" % address
            return []
        powered = []
        for device in on_bus:
            supply = self.result.v(device.nodes[0]) - self.result.v(device.nodes[1])
            if supply < device.min_volts:
                self.i2c_problem = ("%s has %.2f V across its VCC and GND, below the %.1f V it needs, so it cannot "
                                    "answer" % (device.name, supply, device.min_volts))
            else:
                powered.append(device)
        if len(powered) > 1:
            names = ", ".join(p.name for p in powered[:-1]) + " and " + powered[-1].name
            self.i2c_problem = ("%s %s answer at address 0x%02X, so every transfer goes to %s at once and a read is "
                                "their answers mixed (where one sends a 0, the line reads 0). Give one another address "
                                "(an MPU-6050's AD0 pin HIGH makes it 0x69)"
                                % (names, "both" if len(powered) == 2 else "all", address,
                                   "both" if len(powered) == 2 else "all of them"))
        return powered

    def dht_read(self, name):
        """Read a DHT11 on pin ``name``, as Arduino's DHT libraries do: the pin is pulled LOW for 18 ms to ask, then
        becomes an input with its pull-up, and the sensor answers with five bytes: humidity, 0, temperature, 0 and a
        checksum. This takes 23 ms of circuit time. A list of five numbers, or None if nothing answered, with the reason
        in words in ``dht_problem``."""
        net = self._check(name)
        if net not in DIGITAL and net not in self.ANALOG_PINS:
            raise ValueError("%s is not one of the %s's pins" % (net, self.TITLE))
        asked = self.circuit.time
        self.write(net, 0)                             # the start signal
        self.advance(0.018)
        self.mode(net, "input_pullup")                 # let go: the pull-ups bring DATA back HIGH
        sensors = [p for p in self.circuit.parts if isinstance(p, P.HumiditySensor) and p.nodes[1] == net]
        self.dht_problem = self._dht_problem(net, sensors, asked)
        self.advance(0.005)                            # its answer: 40 bits, about 5 ms
        if self.dht_problem:
            return None
        sensors[0].last_read = asked
        return sensors[0].reading()

    def _dht_problem(self, net, sensors, asked):
        if not sensors:
            return "nothing answers on %s: no DHT11's DATA is joined to it" % net
        if len(sensors) > 1:
            return ("%s all have DATA on %s and answer at once, so their bits collide: give each its own pin"
                    % (" and ".join(p.name for p in sensors), net))
        s = sensors[0]
        if not self.result.ok:
            return "the circuit could not be solved, so %s could not be read" % s.name
        vcc, data, gnd = s.nodes
        volts = self.result.v(vcc) - self.result.v(gnd)
        if volts < s.min_volts:
            return "%s does not answer: it has %.2f V between VCC and GND and needs %g V" % (s.name, volts, s.min_volts)
        if self.result.v(net) < PIN_MODEL["high_above"]:
            return ("%s stays LOW (%.2f V) after the start signal, so %s cannot answer: something holds DATA down"
                    % (net, self.result.v(net), s.name))
        if asked - s.powered_at < s.settle_seconds:
            return ("%s was powered only %.2f s ago and does not answer yet: it needs %g s to settle first"
                    % (s.name, asked - s.powered_at, s.settle_seconds))
        if s.last_read is not None and asked - s.last_read < s.settle_seconds:
            return ("%s was read only %.2f s ago and does not answer: it needs %g s between readings"
                    % (s.name, asked - s.last_read, s.settle_seconds))
        return ""

    COUNT_PINS = ("D2", "D3")                         # attachInterrupt's pins on an ATmega328P

    def count_pulses(self, name, edge="FALLING"):
        """Count edges on pin ``name`` from now, as ``attachInterrupt(digitalPinToInterrupt(pin), isr, edge)`` with an
        ISR that adds one does: every edge, however fast, even between two of the program's reads. ``edge``:
        "FALLING", "RISING" or "CHANGE". Only pins 2 and 3 can. ``pulses(name)`` reads the count."""
        net = self._check(name)
        if net not in self.COUNT_PINS:
            raise ValueError("%s cannot count pulses: on a%s %s only pins 2 and 3 have an interrupt"
                             % (net, "n" if self.TITLE[0] in "AEIOU" else "", self.TITLE))
        if edge not in ("FALLING", "RISING", "CHANGE"):
            raise ValueError("edge is FALLING, RISING or CHANGE, not %r" % (edge,))
        self.pin(net)
        self._solve()
        self._counters[net] = {"edge": edge, "count": 0, "level": self._level(net)}

    def pulses(self, name):
        """How many edges ``count_pulses`` has counted on pin ``name`` so far."""
        net = self._check(name)
        if net not in self._counters:
            raise ValueError("%s is not counting: call count_pulses(%r) first" % (net, name))
        return self._counters[net]["count"]

    def stop_counting(self, name):
        """As ``detachInterrupt``: stop counting on pin ``name``; returns its count (0 if it was not counting)."""
        return self._counters.pop(self._check(name), {}).get("count", 0)

    def _level(self, net):
        v = self.result.v(net) if self.result.ok else 0.0
        return 1 if v >= PIN_MODEL["high_above"] else 0

    def _count_changes(self):
        """After a solve: a counted pin whose level changed since the counter last looked (a button, a wheel moved by
        hand) adds one if that is its edge."""
        for net, counter in self._counters.items():
            level = self._level(net)
            if level != counter["level"]:
                wanted = {"FALLING": level == 0, "RISING": level == 1, "CHANGE": True}[counter["edge"]]
                counter["count"] += wanted
                counter["level"] = level

    def _turn_wheels(self, seconds):
        """Turn every slotted sensor's wheel on by ``seconds``, counting the edges each makes on a counted pin."""
        for p in self.circuit.parts:
            if not isinstance(p, P.SlotSensor):
                continue
            counter = self._counters.get(p.nodes[2])
            if counter is not None:
                falling, rising = p.edges(seconds)
                counter["count"] += {"FALLING": falling, "RISING": rising, "CHANGE": falling + rising}[counter["edge"]]
            p.move(seconds)

    def shift_out(self, data, clock, value, bit_order="MSBFIRST"):
        """Send the eight bits of ``value`` out of pin ``data``, one at each rise of pin ``clock``, as Arduino's
        ``shiftOut`` does: for each bit, ``data`` is written, then ``clock`` HIGH, then ``clock`` LOW. ``bit_order``:
        "MSBFIRST" (bit 7 first) or "LSBFIRST" (bit 0 first)."""
        if bit_order not in ("MSBFIRST", "LSBFIRST"):
            raise ValueError("bit_order is MSBFIRST or LSBFIRST, not %r" % (bit_order,))
        bits = range(7, -1, -1) if bit_order == "MSBFIRST" else range(8)
        for k in bits:
            self.write(data, int(value) >> k & 1)
            self.write(clock, 1)
            self.write(clock, 0)

    def volts(self, net):
        """The voltage at a net now: the circuit is solved again first, so a knob turned since is seen."""
        self._solve()
        return self.result.v(net) if self.result.ok else 0.0

    def advance(self, seconds):
        """Move the circuit's own time on (capacitors charge, slotted sensors' wheels turn, a turning encoder
        clicks round); the sketch's frame rate never sets the step. A turning encoder's every change is made at its
        moment, the circuit solved there, and each tracked encoder (``track_encoder``) counts it, as interrupts on its
        pins would. So is every break and make of a bouncing switch's contact (FC-S-063): a chip clocked by it sees
        each one."""
        if not seconds > 0:
            return
        bouncy = [p for p in self.circuit.parts if isinstance(p, P.Switch) and p.bounce_ms > 0]
        left = seconds
        while left > _TIME_EPS:
            now = self.circuit.time
            for p in bouncy:
                p.follow(now)                          # pressed or let go since: its bounce starts now
            moving = [p for p in self.circuit.parts if isinstance(p, P.RotaryEncoder) and p.next_step()]
            for p in moving:
                if getattr(p, "_wait", None) is None:
                    p._wait = p.step_seconds
            flips = [t - now for t in (p.next_flip(now) for p in bouncy) if t is not None]
            dt = min([p._wait for p in moving] + flips, default=None)
            if dt is None or dt > left + _TIME_EPS:    # no change before this advance ends
                self._run_for(left)
                for p in moving:
                    p._wait -= left
                return
            dt = min(dt, left)
            if dt > _TIME_EPS:
                self._run_for(dt)
            for p in moving:
                p._wait -= dt
                if p._wait <= _TIME_EPS:               # its change is due now
                    p.step()
                    p._wait = p.step_seconds if p.next_step() else None
            for p in bouncy:
                p.flip_due(now + dt)                   # a break or a make due now
            self._solve()
            self._follow_encoders()
            left -= dt

    def _run_for(self, seconds):
        """Run the circuit on by ``seconds`` with nothing changed by hand (slotted sensors' wheels turn)."""
        wheels = any(isinstance(p, P.SlotSensor) for p in self.circuit.parts)
        if wheels and self._counters:
            self._solve()                          # a flag moved by hand since the last solve is counted first
        for watcher in getattr(self.circuit, "watchers", ()):   # a display sees how long this state lasts
            watcher.watch(self.result, seconds)
        self.result = self.circuit.run(seconds, self.step)
        if wheels:
            self._turn_wheels(seconds)
            counters, self._counters = self._counters, {}
            try:
                self._solve()                      # the wheels where they are now: their edges are counted
            finally:
                self._counters = counters
            for net, counter in counters.items():
                counter["level"] = self._level(net)

    # --- a rotary encoder, as the Encoder library counts it (FC-S-054, QUAD) ---------------------------------------
    INTERRUPT_PINS = ("D2", "D3")
    _QUADRATURE = ((1, 1), (0, 1), (0, 0), (1, 0))    # CLK and DT turning clockwise: CLK (A) goes LOW first

    def track_encoder(self, clk, dt):
        """Count a rotary encoder's every change from now, as the Encoder library does with both its pins on
        interrupts (``Encoder knob(2, 3)``): +1 a change clockwise, -1 anticlockwise, 4 a click. Only pins 2 and 3 have
        an interrupt. ``encoder_read(clk)`` reads the count. Swap the pins and it counts the other way."""
        a, b = self._check(clk), self._check(dt)
        for net in (a, b):
            if net not in self.INTERRUPT_PINS:
                raise ValueError("%s cannot track an encoder: on a%s %s only pins 2 and 3 have an interrupt, and "
                                 "the encoder needs both" % (net, "n" if self.TITLE[0] in "AEIOU" else "", self.TITLE))
        if a == b:
            raise ValueError("CLK and DT must be two different pins, not both %s" % a)
        self.pin(a), self.pin(b)
        self._solve()
        self._encoders[a] = {"dt": b, "count": 0, "missed": 0,
                             "levels": (self._encoder_level(a), self._encoder_level(b))}

    def encoder_read(self, clk):
        """How many changes ``track_encoder`` has counted on the encoder whose CLK is on ``clk`` (4 a click)."""
        return self._tracked(clk)["count"]

    def encoder_write(self, clk, count=0):
        """Set the count, as ``knob.write(0)`` does."""
        self._tracked(clk)["count"] = int(count)

    def encoder_missed(self, clk):
        """Changes that came too fast to tell which way (both pins changed between two looks): 0 when tracked on
        interrupts, as here; a program that reads the pins itself, too slowly, misses some."""
        return self._tracked(clk)["missed"]

    def _tracked(self, clk):
        net = self._check(clk)
        if net not in self._encoders:
            raise ValueError("no encoder is tracked on %s: call track_encoder(%r, dt) first" % (net, clk))
        return self._encoders[net]

    def _encoder_level(self, net):
        v = self.result.v(net) if self.result.ok else 0.0
        if v >= PIN_MODEL["high_above"]:
            return 1
        if v <= PIN_MODEL["low_below"]:
            return 0
        return self._last_read.get(net, 0)

    def _follow_encoders(self):
        for a, e in self._encoders.items():
            now = (self._encoder_level(a), self._encoder_level(e["dt"]))
            if now == e["levels"]:
                continue
            was = self._QUADRATURE.index(e["levels"])
            moved = (self._QUADRATURE.index(now) - was) % 4
            if moved == 1:
                e["count"] += 1
            elif moved == 3:
                e["count"] -= 1
            else:
                e["missed"] += 1
            e["levels"] = now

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

    # --- a touch sensor, as the CapacitiveSensor library times it (FC-S-056, CAP) -----------------------------------
    def capacitive_sense(self, send, receive, samples=30):
        """How long, in microseconds, a resistor from pin ``send`` takes to charge and then discharge pin ``receive``
        and what is on it (a foil plate), added up over ``samples`` cycles, as ``cs.capacitiveSensorRaw(samples)``.
        Bigger means more capacitance: a finger on the foil.

        Each cycle, as the library does it: ``receive`` is held LOW for 10 µs and let go, ``send`` goes HIGH, and the
        time until ``receive`` reads HIGH is measured; ``receive`` is charged right up, ``send`` goes LOW, and the time
        until it reads LOW is measured. The circuit is solved through each edge in its own time. One cycle is
        measured; the plate gives the same every time here, so the rest are counted as the same and the board's time
        moves on by all of them. -2 (the library's timeout) if an edge takes over 2 s, with the reason in
        ``touch_problem``.

        The library counts turns of a loop, not microseconds: how many a microsecond depends on the chip, its clock
        and the library's version, so compare readings with each other, not with a real board's numbers."""
        tx, rx = self._check(send), self._check(receive)
        if tx == rx:
            raise ValueError("send and receive must be two different pins, not both %s" % tx)
        samples = int(samples)
        if samples < 1:
            raise ValueError("samples must be 1 or more, not %r" % (samples,))
        self.touch_problem = ""
        limit = P.TOUCH["timeout_seconds"]
        self.write(tx, 0)
        self.write(rx, 0)                              # the plate emptied
        self.advance(10e-6)
        self.mode(rx, "input")
        self.write(tx, 1)
        rise = self._edge(rx, True, limit)
        if rise is None:
            self.touch_problem = ("%s never read HIGH within %g s of %s going HIGH: is there a resistor from %s to %s?"
                                  % (rx, limit, tx, tx, rx))
            self.write(tx, 0)
            return -2
        self.write(rx, 1)                              # charged right up, for a moment
        self.advance(1e-6)
        self.mode(rx, "input")
        self.write(tx, 0)
        fall = self._edge(rx, False, limit)
        if fall is None:
            self.touch_problem = ("%s never read LOW within %g s of %s going LOW: something holds it up"
                                  % (rx, limit, tx))
            return -2
        self.touch_last = (rise, fall)
        if samples > 1:
            self.advance((samples - 1) * (rise + fall + 11e-6))
        return int(round(samples * (rise + fall) * 1e6))

    def _edge(self, net, rising, limit):
        """Seconds until ``net`` crosses the pin's HIGH (or LOW) threshold, stepping the circuit through its own time;
        None if it has not by ``limit``. The crossing is found between two steps, each at most a twentieth of the time
        so far."""
        target = PIN_MODEL["high_above"] if rising else PIN_MODEL["low_below"]
        before = self.result.v(net) if self.result.ok else 0.0
        t = 0.0
        while t < limit:
            dt = min(max(0.25e-6, 0.05 * t), limit - t)
            self.result = self.circuit.run(dt)
            if not self.result.ok:
                return None
            v = self.result.v(net)
            t += dt
            if (v >= target) if rising else (v <= target):
                share = (target - before) / (v - before) if v != before else 1.0
                return t - dt + share * dt
            before = v
        return None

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
        self._after_solve()

    def _after_solve(self):
        if not self.result.ok:
            return
        for p in self.circuit.parts:
            if isinstance(p, P.SlotSensor):
                vcc, gnd = p.nodes[:2]
                p.powered = self.result.v(vcc) - self.result.v(gnd) >= p.min_volts
        if self._counters:
            self._count_changes()

    # --- infrared (FC-S-061) ---------------------------------------------------------------------------------------
    def ir_receiver(self, pin):
        """Read the infrared receiver whose OUT is on ``pin``, as IRremote's ``IrReceiver.begin(pin)``: an
        ``infrared.IRIn`` with ``decode()``, ``decoded`` and ``resume()``."""
        from .infrared import IRIn
        return IRIn(self, pin)

    def _ir_levels(self, rx, pin):
        """Whether the receiver's LOW and HIGH reach ``pin`` as LOW and HIGH, and it has the supply it needs: solved
        once with OUT pulled LOW and once with it let go, then kept until a part is added or taken away."""
        cache = getattr(self, "_ir_checked", {})
        key = (rx.name, pin, self.circuit.revision)
        if key in cache:
            return cache[key]
        out, gnd, vcc = rx.nodes
        saved = rx.active
        seen = {}
        for active in (True, False):
            rx.active = active
            self._solve()
            if not self.result.ok:
                seen = None
                break
            sol = self.result.solution
            seen[active] = (sol.v(pin), sol.v(vcc) - sol.v(gnd))
        rx.active = saved
        self._solve()
        if seen is None:
            problem = "the circuit could not be solved"
        elif seen[False][1] < P.IR["min_volts"]:
            problem = ("%s's VCC is %.2f V, under the %.1f V a VS1838B needs: it hears nothing"
                       % (rx.name, seen[False][1], P.IR["min_volts"]))
        elif seen[False][0] < PIN_MODEL["high_above"]:
            problem = ("%s's OUT, let go, reaches %s at %.2f V, under the %.1f V the board reads as HIGH: something "
                       "pulls it down harder than its own pull-up" % (rx.name, pin, seen[False][0],
                                                                    PIN_MODEL["high_above"]))
        elif seen[True][0] > PIN_MODEL["low_below"]:
            problem = ("%s's OUT, pulling LOW, reaches %s at %.2f V, over the %.1f V the board reads as LOW"
                       % (rx.name, pin, seen[True][0], PIN_MODEL["low_below"]))
        else:
            problem = None
        cache[key] = problem
        self._ir_checked = cache
        return problem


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
        self._after_solve()

    def advance(self, seconds):
        self._follow_13()
        super().advance(seconds)



def _hsv(hue, sat=255, val=255):
    """(r, g, b) for a hue of 0 to 65535 round the colour wheel (red, yellow, green, cyan, blue, magenta), a saturation
    and a value of 0 to 255: plain HSV, near Adafruit's ColorHSV but not its exact numbers."""
    h = (hue % 65536) / 65536.0 * 6.0
    k, frac = int(h), h - int(h)
    v, s = val / 255.0, sat / 255.0
    p, q, t = v * (1 - s), v * (1 - s * frac), v * (1 - s * (1 - frac))
    rgb = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][k]
    return tuple(int(round(255 * c)) for c in rgb)


class NeoPixel:
    """A strip of WS2812B pixels on one pin, as the Adafruit_NeoPixel library has it: set colours in a buffer, then
    ``show()`` sends the whole frame. Make one with ``board.neopixel(pin, count)``.

    ``show()`` checks the wiring and the voltages, sends ``count`` pixels of 24 bits (green, red, blue: ``frame``),
    and holds the line LOW to latch them; the board's time moves on by all of it (``last_show_seconds``). The ring on
    the pin then shows the colours. If it cannot, nothing is latched and ``problem`` says why."""

    def __init__(self, board, pin, count):
        self.board, self.pin, self.count = board, board._check(pin), int(count)
        self.buffer = [(0, 0, 0)] * self.count
        self.brightness = 255
        self.problem = None
        self.frame = b""
        self.last_show_seconds = 0.0

    @staticmethod
    def color(r, g, b):
        """The colour packed as one number, 0xRRGGBB, as ``strip.Color(r, g, b)``."""
        return (int(r) & 255) << 16 | (int(g) & 255) << 8 | (int(b) & 255)

    @staticmethod
    def color_hsv(hue, sat=255, val=255):
        """A colour round the wheel, packed (hue 0 to 65535), as ``strip.ColorHSV``."""
        return NeoPixel.color(*_hsv(hue, sat, val))

    def _scaled(self, rgb):
        """The library scales each colour as it is set, by brightness + 1 out of 256 (255 leaves it as it is)."""
        if self.brightness >= 255:
            return tuple(rgb)
        return tuple((c * (self.brightness + 1)) >> 8 for c in rgb)

    def set_pixel_color(self, n, r, g=None, b=None):
        """Pixel ``n``'s colour: ``(n, r, g, b)`` or ``(n, packed)``. Out of range does nothing, as the library."""
        if g is None:
            r, g, b = (r >> 16) & 255, (r >> 8) & 255, r & 255
        if 0 <= n < self.count:
            self.buffer[n] = self._scaled((min(255, max(0, int(r))), min(255, max(0, int(g))), min(255, max(0, int(b)))))

    def fill(self, color=0, first=0, count=None):
        last = self.count if count is None else min(self.count, first + count)
        for n in range(first, last):
            self.set_pixel_color(n, color)

    def clear(self):
        self.buffer = [(0, 0, 0)] * self.count

    def set_brightness(self, value):
        """0 to 255: colours set from now on are scaled by it (as the library, colours already set are not)."""
        self.brightness = min(255, max(0, int(value)))

    def get_pixel_color(self, n):
        return self.color(*self.buffer[n]) if 0 <= n < self.count else 0

    def num_pixels(self):
        return self.count

    def _ring(self):
        """The ring whose DIN is on this pin, straight or through one resistor (the usual few hundred ohms)."""
        c = self.board.circuit
        near = {self.pin}
        for p in c.parts:
            if isinstance(p, P.Resistor) and self.pin in p.nodes:
                near |= set(p.nodes)
        rings = [p for p in c.parts if isinstance(p, P.PixelRing) and p.nodes[1] in near]
        return rings[0] if rings else None

    def show(self):
        """Send the frame and latch it. Returns True if the ring took it."""
        board, pin = self.board, self.pin
        self.problem = None
        ring = self._ring()
        frame_seconds = self.count * P.PIXELS["bits_per_pixel"] * P.PIXELS["bit_seconds"]
        self.frame = bytes(c for r, g, b in self.buffer for c in (g, r, b))
        if ring is None:
            self.problem = ("no pixel ring has its DIN on %s (straight, or through one resistor): the frame goes "
                            "nowhere" % pin)
        else:
            board.write(pin, 1)                               # a HIGH on the data line, to check it reaches DIN
            vdd = board.volts(ring.nodes[0]) - board.volts(ring.nodes[2])
            din = board.volts(ring.nodes[1]) - board.volts(ring.nodes[2])
            if vdd < P.PIXELS["min_supply_volts"]:
                self.problem = ("%s's VDD is %.2f V, under the %.1f V its pixels need: it takes no colours"
                                % (ring.name, vdd, P.PIXELS["min_supply_volts"]))
            elif din < P.PIXELS["high_share"] * vdd:
                self.problem = ("a HIGH on %s reaches %s's DIN at %.2f V, under %.1f of its VDD (%.2f V): the pixels "
                                "cannot read the data" % (pin, ring.name, din, P.PIXELS["high_share"],
                                                          P.PIXELS["high_share"] * vdd))
        board.write(pin, 0)                                   # the line rests LOW, which latches the frame
        board.advance(frame_seconds + P.PIXELS["reset_seconds"])
        self.last_show_seconds = frame_seconds + P.PIXELS["reset_seconds"]
        if self.problem:
            return False
        ring.latch(self.buffer)                               # pixels past a short frame keep their colours
        board.now()
        return True

    def current(self):
        """The ring's supply current now, in amps (None if no ring is on the pin)."""
        ring = self._ring()
        return None if ring is None else P.report(ring, self.board.result.solution)["amps"]


class ServoOut:
    """The Arduino Servo library on one pin: a pulse every 20 ms whose width asks for an angle (``write``), 544 µs
    for 0 degrees to 2400 µs for 180. Made by ``board.servo(pin)``. On an Uno the library takes Timer1, so pins 9 and
    10 can no longer do analogWrite."""

    def __init__(self, board, pin):
        self.board, self.pin = board, board._check(pin)
        self.write_microseconds(1500)

    def write(self, value):
        """An angle, 0 to 180; a value of 544 or more is taken as microseconds, as the library does."""
        if value >= P.SERVO_PULSE[0] * 1e6:
            return self.write_microseconds(value)
        angle = min(180.0, max(0.0, float(value)))
        lo, hi = P.SERVO_PULSE[0] * 1e6, P.SERVO_PULSE[1] * 1e6
        self.board.servo_write(self.pin, angle)       # the board's own Servo.write (FC-S-035)
        self.microseconds = lo + (hi - lo) * angle / 180.0

    def write_microseconds(self, us):
        us = min(P.SERVO_PULSE[1] * 1e6, max(P.SERVO_PULSE[0] * 1e6, float(us)))
        p = self.board.pin(self.pin)
        p.mode, p.level, p.duty, p.hertz = "output", 0, us * 1e-6 / 0.020, 50.0
        self.microseconds = us
        self.board._solve()

    def read(self):
        """The angle last written, as the library gives it back (a whole number)."""
        lo, hi = P.SERVO_PULSE[0] * 1e6, P.SERVO_PULSE[1] * 1e6
        return int(round(180.0 * (self.microseconds - lo) / (hi - lo)))

    def detach(self):
        """No more pulses: the servo stays where it is."""
        self.board.write(self.pin, 0)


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


def _link(board, clock, firmware):
    if firmware == "line_link":
        return LineLink(board, clock)
    if firmware == "fg_link":
        from .fg_link import FgLink                    # here: fg_link imports this module
        return FgLink(board, clock)
    raise ValueError("firmware is 'line_link' or 'fg_link', not %r" % (firmware,))


def serial_module(nano: Nano, clock=None, firmware="line_link"):
    """A stand-in for pyserial's ``serial`` module whose every port is this simulated board, running ``firmware``:
    "line_link" (the board lessons' first program) or "fg_link" (funground's one firmware for the Uno; an Uno only).
    ``module.links`` keeps every connection made, so its transcript can be read afterwards."""
    if firmware not in ("line_link", "fg_link"):
        raise ValueError("firmware is 'line_link' or 'fg_link', not %r" % (firmware,))
    module = types.ModuleType("serial")
    module.links = []

    def connect(*args, **kwargs):
        link = _link(nano, clock, firmware)
        module.links.append(link)
        return link
    module.Serial = connect
    module.SerialException = OSError
    return module


def plug_in(nano: Nano, clock=None, firmware="line_link"):
    """Make ``import serial`` (and so funground's lesson helper ``board.py``) talk to this simulated board, running
    ``firmware`` ("line_link" or "fg_link")."""
    sys.modules["serial"] = serial_module(nano, clock, firmware)
    sys.modules.pop("board", None)                             # a helper imported before would keep the old serial
    return nano
