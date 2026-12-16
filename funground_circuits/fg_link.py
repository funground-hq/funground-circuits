"""The simulated Uno running fg_link 2, funground's one firmware for the Uno (FC-S-023, CIR-24; funground S-458).

Plug it in and a sketch that talks to a real Uno over USB talks to the simulated one instead, line for line:

    uno = circuits.Uno(c)
    circuits.plug_in(uno, firmware="fg_link")      # import serial now reaches this board
    ...
    print(link.transcript_text())                  # every line both ways, with the circuit's time

It answers as the firmware in funground's ``examples/lessons/board/fg_link/fg_link.ino`` does: the same start-up
lines, the same replies, and every refusal in the firmware's own words (``ERR <the line> <why>``), so a sketch that
handles a real board's errors handles these. What the simulation cannot do (an ultrasonic echo, a shift register, a
stepper, a DHT11, an I2C device) is refused in the same form, saying it is not simulated, and ``CAPS`` lists only what
this board does.

**Time:** the board's loop runs every ``tick`` (5 ms) of the circuit's time, catching up with the clock at each call,
at most ``max_step`` (0.25 s) at a time. A watched pin or the wire report therefore sees a change to within a tick,
and COUNT counts falling edges no closer together than a tick. Every reading is simulated.
"""
from __future__ import annotations

import time as _time

from .board import Uno

BANNER = "READY uno fg_link 2"
HELLO = "UNO fg_link 2"
LINE_MAX = 64
MAX_TOKENS = 12
WIRE_PIN = 2
LED_BUILTIN = 13
SERVO_SLOTS = 6
SERVO_MIN_US, SERVO_MAX_US, SERVO_PERIOD = 544, 2400, 0.020     # Arduino's Servo library
WIRE_SETTLE = 0.020                                            # watchWire's delay(20)
ANALOG_EVERY = 0.020                                           # watched analogue pins at most 50 times a second

# The firmware's reasons, word for word (tests check each against fg_link.ino when a funground checkout is there).
WHY = {
    "no_pin": "no such pin (0..13 or A0..A5)",
    "serial": "pins 0 and 1 carry the USB serial line",
    "more": "needs more numbers",
    "mode": "mode is OUT, IN or PULLUP",
    "value": "value is 0 or 1",
    "servo_pin": "pin is a servo; SERVO pin OFF first",
    "dims": "dims only on pins 3 5 6 9 10 11",
    "timer1": "pins 9 and 10 cannot dim while a servo runs (Timer1)",
    "timer2": "pins 3 and 11 cannot dim while a tone plays (Timer2)",
    "pwm_value": "value is 0..255",
    "freq": "frequency is 31..20000 Hz",
    "angle": "angle is 0..180 or OFF",
    "six": "six servos at most",
    "count_pins": "counts only on pins 2 and 3",
    "count_word": "COUNT pin ON, OFF or ?",
    "unknown": "unknown command (try CAPS)",
    "too_long": "line too long (63 characters at most)",
}
CAPS = "CAPS DOUT DIN AIN PWM TONE SERVO WATCH COUNT"
NOT_SIMULATED = {                                             # what each needs that the simulation has none of
    "PULSE": "an ultrasonic sensor",
    "SHIFT": "a 74HC595 shift register",
    "STEP": "a stepper motor and its driver",
    "DHT": "a DHT11 sensor",
    "I2C": "an I2C device",
}


def _is_number(s):
    t = s[1:] if s.startswith("-") else s
    return t.isdigit()


def _pin_of(s):
    """As the firmware's pinOf: "7" -> 7, "A0" -> 14; -1 for anything else."""
    if len(s) == 2 and s[0] == "A" and s[1] in "012345":
        return 14 + int(s[1])
    if not _is_number(s):
        return -1
    p = int(s)
    return p if 0 <= p <= 19 else -1


def _net(pin):
    return "A%d" % (pin - 14) if pin >= 14 else "D%d" % pin


class _Refused(Exception):
    pass


class FgLink:
    """A simulated Uno running fg_link 2, seen through a serial cable: ``in_waiting``, ``read(n)``, ``write(bytes)``."""

    def __init__(self, uno, clock=None, tick=0.005, max_step=0.25):
        if not isinstance(uno, Uno):
            raise TypeError("fg_link is the Uno's firmware: give it a circuits.Uno, not a %s" % type(uno).__name__)
        self.uno, self.clock, self.tick, self.max_step = uno, clock or _time.monotonic, tick, max_step
        self.t = 0.0                                   # the board's own time since it started, in seconds
        self._then = self.clock()
        self._incoming = b""
        self._out = b""
        self.transcript = []                           # (seconds, "<" from the board or ">" to it, line)
        self.wire_report = True
        self.watched = {}                              # pin -> {"arg", "last", "candidate", "since"}
        self._last_analog = 0.0
        self.tone_pin, self._tone_ends = -1, None
        self.servos = {}                               # pin -> angle
        self.counts, self.counting, self._count_last = {2: 0, 3: 0}, {2: False, 3: False}, {}
        self._wire_pending = None
        uno.mode(LED_BUILTIN, "output")                # setup(): pinMode(LED_BUILTIN, OUTPUT)
        uno.write(LED_BUILTIN, 0)
        uno.mode(WIRE_PIN, "input_pullup")
        self._send(BANNER)
        self._last_wire = uno.digital_read(WIRE_PIN)
        self._send("WIRE 1" if self._last_wire == 0 else "WIRE 0")

    # --- the serial port ----------------------------------------------------------------------------------------
    @property
    def in_waiting(self):
        self._catch_up()
        return len(self._out)

    def read(self, count=1):
        self._catch_up()
        data, self._out = self._out[:count], self._out[count:]
        return data

    def readline(self):
        self._catch_up()
        if b"\n" not in self._out:
            return b""
        line, self._out = self._out.split(b"\n", 1)
        return line + b"\n"

    def write(self, data):
        self._catch_up()
        self._incoming += data
        *lines, self._incoming = self._incoming.split(b"\n")
        for raw in lines:
            text = raw.decode(errors="replace").replace("\r", "")
            self.transcript.append((self.t, ">", text))
            self._line(text.upper())
        return len(data)

    def close(self):
        pass

    def transcript_text(self):
        """Both directions, one line each: the board's time, then > (to the board) or < (from it), then the line."""
        return "\n".join(f"{t:8.3f} s {d} {line}" for t, d, line in self.transcript)

    # --- the board's loop ---------------------------------------------------------------------------------------
    def _send(self, line):
        self.transcript.append((self.t, "<", line))
        self._out += (line + "\r\n").encode()

    def _catch_up(self):
        now = self.clock()
        due, self._then = min(now - self._then, self.max_step), now
        while due > 1e-12:
            step = min(self.tick, due)
            self.uno.advance(step)
            self.t += step
            due -= step
            self._loop()

    def _loop(self):
        if self.wire_report:
            self._watch_wire()
        self._watch_pins()
        self._count()
        if self.tone_pin >= 0 and self._tone_ends is not None and self.t >= self._tone_ends - 1e-12:
            self.uno.write(self.tone_pin, 0)           # tone(pin, f, ms) ends LOW
            self.tone_pin, self._tone_ends = -1, None

    def _read_pin(self, pin):
        net = _net(pin)
        return self.uno.analog_read(net) if pin >= 14 else self.uno.digital_read(net)

    def _watch_wire(self):
        state = self.uno.digital_read(WIRE_PIN)
        if self._wire_pending is None:
            if state != self._last_wire:
                self._wire_pending = (state, self.t + WIRE_SETTLE)   # delay(20) before believing it
            return
        seen, when = self._wire_pending
        if self.t + 1e-12 < when:
            return
        self._wire_pending = None
        if state == seen:
            self._last_wire = state
            self._send("WIRE 1" if state == 0 else "WIRE 0")

    def _watch_pins(self):
        analog_due = self.t - self._last_analog >= ANALOG_EVERY - 1e-12
        if analog_due:
            self._last_analog = self.t
        for pin, w in sorted(self.watched.items()):
            if pin >= 14:
                if not analog_due:
                    continue
                v = self._read_pin(pin)
                if abs(v - w["last"]) >= w["arg"]:
                    w["last"] = v
                    self._report(pin, v)
            else:
                v = self._read_pin(pin)
                if v != w["candidate"]:
                    w["candidate"], w["since"] = v, self.t
                elif v != w["last"] and self.t - w["since"] >= w["arg"] / 1000 - 1e-12:
                    w["last"] = v
                    self._report(pin, v)

    def _count(self):
        for pin in (2, 3):
            if not self.counting[pin]:
                continue
            v = self.uno.digital_read(pin)
            if self._count_last.get(pin) == 1 and v == 0:
                self.counts[pin] += 1                  # FALLING, as attachInterrupt(..., FALLING)
            self._count_last[pin] = v

    def _report(self, pin, value):
        self._send(("A%d %d" % (pin - 14, value)) if pin >= 14 else ("PIN %d %d" % (pin, value)))

    # --- one line -----------------------------------------------------------------------------------------------
    def _line(self, text):
        self.tok = []
        if len(text) > LINE_MAX - 1:
            self._send("ERR  " + WHY["too_long"])      # the firmware prints no tokens, so two spaces
            return
        self.tok = text.split()[:MAX_TOKENS]
        if not self.tok:
            return
        try:
            self._run()
        except _Refused:
            pass

    def _err(self, why):
        self._send("ERR " + " ".join(self.tok) + " " + why)
        raise _Refused

    def _ok(self):
        self._send("OK " + " ".join(self.tok))

    def _need(self, n):
        if len(self.tok) - 1 < n:
            self._err(WHY["more"])

    def _usable(self, s):
        p = _pin_of(s)
        if p < 0:
            self._err(WHY["no_pin"])
        if p <= 1:
            self._err(WHY["serial"])
        if p == WIRE_PIN and self.tok[0] != "READ":
            self.wire_report = False                   # pin 2 has a new job
        return p

    def _run(self):
        c, tok = self.tok[0], self.tok
        if c == "HELLO":
            self._send(HELLO)
        elif c == "CAPS":
            self._send(CAPS)
        elif c == "LED" and len(tok) == 2 and tok[1] in ("1", "0"):
            self.uno.write(LED_BUILTIN, int(tok[1]))
            self._ok()
        elif c in NOT_SIMULATED:
            self._err("not simulated: it needs %s, and the simulation has none (CAPS lists what it does)"
                      % NOT_SIMULATED[c])
        else:
            handler = getattr(self, "_cmd_" + c.lower(), None) if c.isalpha() else None
            if handler is None or c == "LED":
                self._err(WHY["unknown"])
            handler()

    def _cmd_mode(self):
        self._need(2)
        p = self._usable(self.tok[1])
        mode = {"OUT": "output", "IN": "input", "PULLUP": "input_pullup"}.get(self.tok[2])
        if mode is None:
            self._err(WHY["mode"])
        self.uno.mode(_net(p), mode)
        self._ok()

    def _cmd_write(self):
        self._need(2)
        p = self._usable(self.tok[1])
        if self.tok[2] not in ("0", "1"):
            self._err(WHY["value"])
        if p in self.servos:
            self._err(WHY["servo_pin"])
        self.uno.write(_net(p), int(self.tok[2]))
        self._ok()

    def _cmd_read(self):
        self._need(1)
        p = self._usable(self.tok[1])
        if p < 14 and p not in (LED_BUILTIN, WIRE_PIN) and p not in self.watched:
            self.uno.mode(_net(p), "input_pullup")     # line_link 1 did the same
        self._report(p, self._read_pin(p))

    def _cmd_pwm(self):
        self._need(2)
        p = self._usable(self.tok[1])
        if p not in (3, 5, 6, 9, 10, 11):
            self._err(WHY["dims"])
        if p in (9, 10) and self.servos:
            self._err(WHY["timer1"])
        if p in (3, 11) and self.tone_pin >= 0:
            self._err(WHY["timer2"])
        if not _is_number(self.tok[2]):
            self._err(WHY["pwm_value"])
        self.uno.analog_write(_net(p), max(0, min(255, int(self.tok[2]))))
        self._ok()

    def _square(self, pin, hertz, duty):
        """A pin switching by itself: a tone's square wave, or a servo's pulses."""
        p = self.uno.pin(_net(pin))
        p.mode, p.level, p.duty, p.hertz = "output", 0, duty, hertz
        self.uno.now()

    def _cmd_tone(self):
        self._need(2)
        p = self._usable(self.tok[1])
        if not _is_number(self.tok[2]) or not 31 <= int(self.tok[2]) <= 20000:
            self._err(WHY["freq"])
        if self.tone_pin >= 0 and self.tone_pin != p:
            self.uno.write(_net(self.tone_pin), 0)
        self.tone_pin = p
        self._square(p, int(self.tok[2]), 0.5)
        ms = self.tok[3] if len(self.tok) > 3 and _is_number(self.tok[3]) else None
        self._tone_ends = self.t + int(ms) / 1000 if ms is not None else None
        self._ok()

    def _cmd_notone(self):
        self._need(1)
        p = self._usable(self.tok[1])
        self.uno.write(_net(p), 0)
        if p == self.tone_pin:
            self.tone_pin, self._tone_ends = -1, None
        self._ok()

    def _cmd_servo(self):
        self._need(2)
        p = self._usable(self.tok[1])
        if self.tok[2] == "OFF":
            if p in self.servos:
                del self.servos[p]
                self.uno.write(_net(p), 0)             # detach(): the pulses stop
            self._ok()
            return
        if not _is_number(self.tok[2]):
            self._err(WHY["angle"])
        if p not in self.servos and len(self.servos) >= SERVO_SLOTS:
            self._err(WHY["six"])
        angle = max(0, min(180, int(self.tok[2])))
        self.servos[p] = angle
        width = (SERVO_MIN_US + (SERVO_MAX_US - SERVO_MIN_US) * angle / 180) / 1e6
        self._square(p, 1 / SERVO_PERIOD, width / SERVO_PERIOD)
        self._ok()

    def _cmd_watch(self, on=True):
        self._need(1)
        p = self._usable(self.tok[1])
        if not on:
            self.watched.pop(p, None)
            self._ok()
            return
        default = 8 if p >= 14 else 20
        arg = max(1, int(self.tok[2])) if len(self.tok) > 2 and _is_number(self.tok[2]) else default
        if p < 14 and p != LED_BUILTIN:
            self.uno.mode(_net(p), "input_pullup")
        v = self._read_pin(p)
        self.watched[p] = {"arg": arg, "last": v, "candidate": v, "since": self.t}
        self._ok()
        self._report(p, v)                             # the starting value, so the sketch is never guessing

    def _cmd_unwatch(self):
        self._cmd_watch(on=False)

    def _cmd_count(self):
        self._need(2)
        p = _pin_of(self.tok[1])
        if p == WIRE_PIN:
            self.wire_report = False
        if p not in (2, 3):
            self._err(WHY["count_pins"])
        word = self.tok[2]
        if word == "ON":
            self.uno.mode(_net(p), "input_pullup")
            self.counts[p], self.counting[p] = 0, True
            self._count_last[p] = self.uno.digital_read(p)
            self._ok()
        elif word == "OFF":
            self.counting[p] = False
            self._ok()
        elif word == "?":
            self._send("COUNT %d %d" % (p, self.counts[p]))
        else:
            self._err(WHY["count_word"])

    def _cmd_stop(self):
        self.wire_report = False
        for p in list(self.servos):
            self.uno.write(_net(p), 0)
        self.servos.clear()
        if self.tone_pin >= 0:
            self.uno.write(_net(self.tone_pin), 0)
            self.tone_pin, self._tone_ends = -1, None
        self.watched.clear()
        self.counting = {2: False, 3: False}
        for part in list(self.uno._pins()):            # every pin 2..13 the circuit has: LOW, then an input
            net = part.nodes[0]
            if net.startswith("D"):
                self.uno.write(net, 0)
                self.uno.mode(net, "input")
        self._send("OK STOP")
