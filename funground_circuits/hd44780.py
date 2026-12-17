"""The HD44780 dot-matrix LCD controller: the chip on the back of every 16x2 character display. FC-S-052.

A Python port of vendored Repath's model (third_party/repath/crates/repath-core/src/i2c/hd44780.rs, MIT licence,
third_party/repath/LICENSE), so a board whose pins this package simulates in Python can drive one: Repath's own sits
inside its simulated chip, behind its I2C backpack. The port keeps its behaviour, names and numbers.

It is driven through its pins, RS, R/W, E and the data bus, and does what the instruction table of the Hitachi
datasheet says, taking the execution times printed there for an oscillator at 270 kHz: 37 us an instruction or a
data write, 1.52 ms to clear or return home. While it is busy it ignores what it is sent (``ignored`` counts them),
which is what the datasheet warns of.

Its display is a 16x2 module: what is drawn is the 16 columns either line's window shows, with the display shift.
In the 1-line mode the controller powers up in, a module whose contrast is set for two lines shows the first line's
dots all dark and the second blank (``Screen.overdriven``): how somebody knows a module was never initialised.

Not modelled (as in Repath): the 5x10 font; the 4 us after the busy flag clears before the address counter moves;
CGRAM's contents at power-on, taken as zero; and E pulses shorter than the datasheet's 450 ns.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import a00

OSCILLATOR = 270e3                     # the controller's clock, the datasheet's typical: what its timings are for
EXECUTION = 37e-6                      # every instruction but two, and a data read or write: 10 clocks
LONG_EXECUTION = 1.52e-3               # clear display and return home
POWER_ON_BUSY = 10e-3                  # how long after power-on the internal reset holds the busy flag
BLINK_INTERVAL = 102_400.0 / OSCILLATOR   # the cursor's blink: 409.6 ms at 250 kHz, so 379 ms at 270 kHz

COLUMNS, LINES = 16, 2                 # the module's glass
LINE_LENGTH, ONE_LINE_LENGTH = 40, 80  # characters of DDRAM each line has in 2-line mode, and in 1-line mode


@dataclass
class Screen:
    """What the glass shows. ``cells``: each character position's dots, line by line, left to right: eight rows of
    five, the top row first and the leftmost dot as bit 4. ``cursor``: the cell with the underline cursor; ``blink``:
    the cell blinking; ``overdriven``: the first line's unlit dots show dark (the controller is in 1-line mode)."""
    cells: list
    cursor: int | None
    blink: int | None
    overdriven: bool


class Hd44780:
    def __init__(self, powered_at=0.0):
        """As the internal reset leaves it, powered at ``powered_at``: 8-bit interface, one line, display off, the
        display cleared, incrementing with no shift, and busy for its first 10 ms."""
        self.eight_bit, self.second_half, self.upper = True, False, 0
        self.e = self.rs = self.rw = False
        self.driving = None                    # what it puts on D7-D0 while a read holds E high
        self.address, self.in_cgram = 0, False
        self.increment, self.shift_on_entry = True, False
        self.display_on = self.cursor_on = self.blink_on = False
        self.two_lines = False
        self.shift = 0                         # how far the display has been shifted left
        self.ddram = bytearray(b" " * 128)
        self.cgram = bytearray(64)
        self.busy_until = powered_at + POWER_ON_BUSY
        self.ignored = 0                       # instructions and data that arrived while it was busy, and were lost

    def busy(self, time):
        return time < self.busy_until

    def output(self):
        """What it is putting on D7 to D0: only while a read holds E high (in 4-bit mode one half at a time, on
        D7-D4)."""
        return self.driving

    def set_pins(self, rs, rw, e, data, time):
        """The pins as they are from ``time`` on. ``data`` is D7-D0; in 4-bit mode only D7-D4 are read."""
        if e and not self.e:
            self.rs, self.rw = rs, rw          # RS and R/W as they were when E rose, as the datasheet has them set up
            if rw:
                byte = self._read_value(time)
                self.driving = byte if self.eight_bit or not self.second_half else (byte << 4) & 0xFF
        elif not e and self.e:                 # written data is taken on the falling edge
            self.driving = None
            self._falling_edge(data, time)
        self.e = e

    def _falling_edge(self, data, time):
        if self.eight_bit:
            byte = data
        elif not self.second_half:
            self.second_half, self.upper = True, data & 0xF0
            return
        else:
            self.second_half = False
            byte = self.upper | data >> 4
        if self.rw:                            # a data read is over: the counter moves on, as after a write
            if self.rs:
                self._step_address(self.increment)
        else:
            self._execute(self.rs, byte, time)

    def _read_value(self, time):
        if self.rs:
            return self.cgram[self.address & 0x3F] if self.in_cgram else self.ddram[self.address & 0x7F]
        return (0x80 if self.busy(time) else 0) | self.address

    def _execute(self, rs, byte, time):
        """An instruction (``rs`` low) or a byte of data (``rs`` high), complete at ``time``."""
        if self.busy(time):
            self.ignored += 1
            return
        takes = EXECUTION
        if rs:
            if self.in_cgram:
                self.cgram[self.address & 0x3F] = byte
            else:
                self.ddram[self.address & 0x7F] = byte
            self._step_address(self.increment)
            if self.shift_on_entry and not self.in_cgram:
                self._shift_display(not self.increment)   # the cursor stays still on the glass
        elif byte & 0x80:
            self.address, self.in_cgram = byte & 0x7F, False
        elif byte & 0x40:
            self.address, self.in_cgram = byte & 0x3F, True
        elif byte & 0x20:
            eight_bit = bool(byte & 0x10)
            if eight_bit != self.eight_bit:
                self.second_half = False
            self.eight_bit, self.two_lines = eight_bit, bool(byte & 0x08)
        elif byte & 0x10:
            right = bool(byte & 0x04)
            if byte & 0x08:
                self._shift_display(right)
            else:
                self._step_address(right)
        elif byte & 0x08:
            self.display_on, self.cursor_on, self.blink_on = bool(byte & 4), bool(byte & 2), bool(byte & 1)
        elif byte & 0x04:
            self.increment, self.shift_on_entry = bool(byte & 2), bool(byte & 1)
        elif byte & 0x02:
            self.address, self.in_cgram, self.shift = 0, False, 0
            takes = LONG_EXECUTION
        elif byte & 0x01:                      # spaces everywhere, home, incrementing again; the entry shift is kept
            self.ddram = bytearray(b" " * 128)
            self.address, self.in_cgram, self.shift, self.increment = 0, False, 0, True
            takes = LONG_EXECUTION
        else:
            return                             # 0x00 is not an instruction
        self.busy_until = time + takes

    def _step_address(self, forward):
        """The address counter one character on or back. DDRAM is two runs of 40 in 2-line mode, 0x00-0x27 and
        0x40-0x67, the end of each leading into the start of the other; one run of 80 in 1-line mode. CGRAM is 64
        bytes round."""
        a = self.address
        if self.in_cgram:
            self.address = (a + (1 if forward else -1)) & 0x3F
        elif self.two_lines:
            ends = {(True, 0x27): 0x40, (True, 0x67): 0x00, (False, 0x00): 0x67, (False, 0x40): 0x27}
            self.address = ends.get((forward, a), a + (1 if forward else -1))
        else:
            self.address = (a + (1 if forward else -1)) % ONE_LINE_LENGTH

    def _shift_display(self, right):
        n = self._line_length()
        self.shift = (self.shift + n - 1) % n if right else (self.shift + 1) % n

    def _line_length(self):
        return LINE_LENGTH if self.two_lines else ONE_LINE_LENGTH

    def glyph(self, code):
        """The dots of character ``code``: CGRAM for 0x00-0x0F (its eight patterns appearing twice), the A00 ROM
        above that."""
        if code < 0x10:
            base = (code & 7) * 8
            return tuple(b & 0x1F for b in self.cgram[base:base + 8])
        return a00.glyph(code)

    def screen(self):
        """What the 16x2 glass shows."""
        cells = [(0,) * 8] * (COLUMNS * LINES)
        cursor = blink = None
        if self.display_on:
            n = self._line_length()
            for line in range(LINES if self.two_lines else 1):   # in 1-line mode the second line is not driven
                for column in range(COLUMNS):
                    offset = (self.shift + column) % n
                    address = offset if line == 0 else 0x40 + offset
                    cell = line * COLUMNS + column
                    cells[cell] = self.glyph(self.ddram[address & 0x7F])
                    if not self.in_cgram and self.address == address:
                        cursor = cell if self.cursor_on else cursor
                        blink = cell if self.blink_on else blink
        return Screen(cells, cursor, blink, not self.two_lines)

    def text(self):
        """The text on the glass, a line at a time. Codes 0x20-0x7D are their ASCII selves but 0x5C, which the ROM has
        as a yen sign; anything else, custom characters included, is a ``?``. Blank while the display is off."""
        def line(base):
            if not self.display_on or (base and not self.two_lines):
                return " " * COLUMNS
            n = self._line_length()
            codes = (self.ddram[(base + (self.shift + c) % n) & 0x7F] for c in range(COLUMNS))
            return "".join(chr(c) if 0x20 <= c <= 0x7D and c != 0x5C else "?" for c in codes)
        return [line(0), line(0x40)]
