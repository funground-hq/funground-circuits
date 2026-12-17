"""Infrared remotes (FC-S-061, IR): the NEC code a kit remote sends, and an IRremote-style decoder on the board.

A remote sends each button as bursts of 38 kHz infrared light. A receiver module (``parts.IRReceiver``, a VS1838B)
hears the bursts and pulls its OUT pin LOW for each one, so the board sees LOW marks and HIGH spaces. The NEC code
says what the marks and spaces mean::

    9 ms mark, 4.5 ms space                   the leader: "a code follows"
    32 bits, least significant bit first      address, ~address, command, ~command (~ is every bit flipped)
      a bit is a 562.5 µs mark, then a space: 562.5 µs for 0, 1687.5 µs for 1
    562.5 µs mark                             the stop: it ends the last bit's space

A button held down sends, every 108 ms after the code began, a repeat code: a 9 ms mark, a 2.25 ms space and a
562.5 µs mark. It carries no button: it means "the same again".

What is modelled, and what is not (``parts.IRReceiver.unknowns`` says it for the record): the receiver gives each
burst exactly, with no delay and no stretching; an aimed remote is always heard; nothing else sends infrared.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import parts as P

# The NEC code's timings (typical: as NEC's µPD6121 sends them, and as decoders such as IRremote expect).
NEC = {
    "unit": 562.5e-6,             # the code's time unit; every mark and space is a whole number of them
    "leader_mark": 9e-3,          # 16 units
    "leader_space": 4.5e-3,       # 8 units
    "repeat_space": 2.25e-3,      # 4 units
    "zero_space": 562.5e-6,       # 1 unit
    "one_space": 1687.5e-6,       # 3 units
    "repeat_every": 0.108,        # a held button sends a repeat code every 108 ms
}

# How the board decodes them (assumed: as the IRremote library does it).
DECODER = {
    "tick": 50e-6,                # it samples OUT every 50 µs
    "tolerance": 0.25,            # a mark or space within 25 % of its length counts
    "gap": 5e-3,                  # 5 ms of HIGH ends a code
}

# The buttons of the small 21-key remote sold in Arduino kits, and the commands they are commonly listed as sending
# (typical: kit remotes differ; check yours by printing what it sends). Its address is 0x00.
KIT_REMOTE = {
    "POWER": 0x45, "VOL+": 0x46, "FUNC": 0x47,
    "BACK": 0x44, "PLAY": 0x40, "NEXT": 0x43,
    "DOWN": 0x07, "VOL-": 0x15, "UP": 0x09,
    "0": 0x16, "EQ": 0x19, "ST": 0x0D,
    "1": 0x0C, "2": 0x18, "3": 0x5E,
    "4": 0x08, "5": 0x1C, "6": 0x5A,
    "7": 0x42, "8": 0x52, "9": 0x4A,
}


def nec_code(address, command):
    """The marks and spaces of one NEC code, as (seconds, is_mark) pairs, leader to stop mark. An address over 0xFF
    is an extended one: its 16 bits are sent in place of address and ~address."""
    if not 0 <= command <= 0xFF:
        raise ValueError("an NEC command is one byte, 0x00 to 0xFF: not %r" % command)
    if not 0 <= address <= 0xFFFF:
        raise ValueError("an NEC address is 0x00 to 0xFFFF: not %r" % address)
    low = address if address > 0xFF else address | ((~address & 0xFF) << 8)
    word = low | (command << 16) | ((~command & 0xFF) << 24)
    out = [(NEC["leader_mark"], True), (NEC["leader_space"], False)]
    for i in range(32):                                    # least significant bit first
        out += [(NEC["unit"], True), (NEC["one_space"] if word >> i & 1 else NEC["zero_space"], False)]
    return out + [(NEC["unit"], True)]


def repeat_code():
    """The marks and spaces of the NEC repeat code."""
    return [(NEC["leader_mark"], True), (NEC["repeat_space"], False), (NEC["unit"], True)]


def bursts(code, start):
    """The (start, end) of each mark of ``code`` when it begins at ``start``."""
    out, t = [], start
    for seconds, mark in code:
        if mark:
            out.append((t, t + seconds))
        t += seconds
    return out


class Remote:
    """A hand-held infrared remote that sends NEC codes. ``buttons`` maps each button's name to its command (the
    kit remote's by default). Aim it at a receiver, then press its buttons; the board's time going on plays them."""

    def __init__(self, address=0x00, buttons=None):
        self.address = address
        self.buttons = dict(KIT_REMOTE if buttons is None else buttons)
        self.receiver = None
        self.pressed = []                                  # (button, at) of every press, oldest first

    def aim(self, receiver):
        """Point the remote at ``receiver`` (a ``parts.IRReceiver``): it hears every press from now on."""
        if not isinstance(receiver, P.IRReceiver):
            raise TypeError("aim the remote at an infrared receiver (c.ir_receiver(...)), not %r" % (receiver,))
        self.receiver = receiver
        receiver.remote = self
        return self

    def press(self, button, hold=0.0):
        """Press ``button`` (its name, or a command number) and let go after ``hold`` seconds: its code, then a repeat
        code every 108 ms while it is held. It starts as soon as the remote is free (codes do not overlap). Returns
        the time, in the circuit's time, at which the code starts."""
        if self.receiver is None:
            raise RuntimeError("the remote is not aimed at anything: call remote.aim(receiver) first")
        if isinstance(button, str):
            if button not in self.buttons:
                raise ValueError("this remote has no %r button: it has %s" % (button, ", ".join(self.buttons)))
            command = self.buttons[button]
        else:
            command = int(button)
        rx = self.receiver
        start = max([rx.time] + [end + DECODER["gap"] * 2 for _, end in rx.bursts[-1:]])
        rx.bursts += bursts(nec_code(self.address, command), start)
        k = 1
        while k * NEC["repeat_every"] <= hold + 1e-12:
            rx.bursts += bursts(repeat_code(), start + k * NEC["repeat_every"])
            k += 1
        self.pressed.append((button, start))
        return start

    def press_next(self):
        """Press the button after the last one pressed (the first, to begin), as clicking the bench's card does."""
        names = list(self.buttons)
        last = self.pressed[-1][0] if self.pressed else None
        button = names[(names.index(last) + 1) % len(names)] if last in names else names[0]
        self.press(button)
        return button

    def busy_until(self):
        """When the last code sent ends (the circuit's time)."""
        return self.receiver.bursts[-1][1] if self.receiver and self.receiver.bursts else 0.0


@dataclass
class Decoded:
    """What the board decoded, as IRremote's ``decodedIRData``: the protocol (``"NEC"``, or ``"UNKNOWN"``), address,
    command, whether it was a repeat code, and the raw marks and spaces in 50 µs ticks (``raw``)."""
    protocol: str
    address: int = 0
    command: int = 0
    repeat: bool = False
    raw: list = field(default_factory=list)

    def __str__(self):
        if self.protocol != "NEC":
            return "%s, %d marks and spaces" % (self.protocol, len(self.raw))
        return "NEC address 0x%02X command 0x%02X%s" % (self.address, self.command, " (repeat)" if self.repeat else "")


class IRIn:
    """The board reading an infrared receiver on one pin, as IRremote's ``IrReceiver.begin(pin)``: ``decode()`` is
    True once a whole code has arrived, and ``decoded`` then says what it was; ``resume()`` listens again (codes
    arriving before it are missed, as with IRremote's single buffer)."""

    def __init__(self, board, pin):
        self.board, self.pin = board, board._check(pin)
        board.pin(self.pin)                                # an input, as IrReceiver.begin makes it
        self.decoded = None
        self.problem = None
        self.listening = True
        self._from = board.circuit.time                    # codes starting before this are not heard
        self._last = None                                  # the last NEC code, which a repeat code repeats

    def receiver(self):
        """The receiver whose OUT reaches this pin (directly or through one resistor), and what stops it being read
        (None if nothing)."""
        b = self.board
        found = [p for p in b.circuit.parts if isinstance(p, P.IRReceiver) and p.nodes[0] in b._near(self.pin)]
        if not found:
            return None, "no infrared receiver has its OUT on %s" % self.pin
        return found[0], b._ir_levels(found[0], self.pin)

    def decode(self):
        """True if a whole code has arrived since ``resume()``: it is then in ``decoded``, and nothing more is heard
        until ``resume()``. A code is whole once 5 ms of HIGH follow it."""
        if not self.listening:
            return False
        rx, self.problem = self.receiver()
        if rx is None or self.problem:
            return False
        now = self.board.circuit.time
        marks = [(a, b) for a, b in rx.bursts if a >= self._from - 1e-12 and b <= now + 1e-12]
        if not marks:
            return False
        frame = [marks[0]]
        for a, b in marks[1:]:
            if a - frame[-1][1] >= DECODER["gap"]:
                break
            frame.append((a, b))
        if now - frame[-1][1] < DECODER["gap"]:
            return False                                   # it may not have ended yet
        self.decoded = self._read(frame)
        self.listening = False
        return True

    def resume(self):
        """Listen for the next code (IRremote's ``IrReceiver.resume()``)."""
        self.listening = True
        self._from = self.board.circuit.time

    def _read(self, frame):
        tick = DECODER["tick"]
        raw = []
        for i, (a, b) in enumerate(frame):
            raw.append(round((b - a) / tick))
            if i + 1 < len(frame):
                raw.append(round((frame[i + 1][0] - b) / tick))

        def near(ticks, seconds):
            return abs(ticks * tick - seconds) <= DECODER["tolerance"] * seconds

        if len(raw) >= 3 and near(raw[0], NEC["leader_mark"]) and near(raw[1], NEC["repeat_space"]) and len(raw) == 3:
            if self._last is None:
                return Decoded("UNKNOWN", raw=raw)
            return Decoded("NEC", self._last.address, self._last.command, True, raw)
        if len(raw) != 67 or not near(raw[0], NEC["leader_mark"]) or not near(raw[1], NEC["leader_space"]):
            return Decoded("UNKNOWN", raw=raw)
        word = 0
        for i in range(32):
            mark, space = raw[2 + 2 * i], raw[3 + 2 * i]
            if not near(mark, NEC["unit"]):
                return Decoded("UNKNOWN", raw=raw)
            if near(space, NEC["one_space"]):
                word |= 1 << i
            elif not near(space, NEC["zero_space"]):
                return Decoded("UNKNOWN", raw=raw)
        address, command, check = word & 0xFFFF, word >> 16 & 0xFF, word >> 24
        if check != ~command & 0xFF:
            return Decoded("UNKNOWN", raw=raw)
        if address >> 8 == ~address & 0xFF:
            address &= 0xFF                                # a plain address and its inverse
        found = Decoded("NEC", address, command, False, raw)
        self._last = found
        return found
