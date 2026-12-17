"""Arduino's LiquidCrystal library, for a simulated board: the same calls, moving the same pins in the same order and
waiting the same times, so a 16x2 LCD wired to the board (``c.lcd``) shows what a real one would. FC-S-052.

    lcd = LiquidCrystal(uno, 12, 11, 5, 4, 3, 2)   # RS, E, D4, D5, D6, D7: the Arduino examples' wiring
    lcd.begin(16, 2)
    lcd.print("hello, world!")

Each wait lets the board's own time pass (``board.advance``), as ``delayMicroseconds`` does on a real one: the LCD's
controller needs it, and loses what comes sooner. Written from the library's documented behaviour and the HD44780
datasheet's 4-bit start-up sequence; R/W is not used (tie it to GND), as in most sketches.
"""
from __future__ import annotations

ROW_OFFSETS = (0x00, 0x40, 0x14, 0x54)   # where each line starts in the controller's memory (a 20x4's too)


class LiquidCrystal:
    def __init__(self, board, rs, enable, *data):
        """``data``: D4 to D7 (4-bit mode) or D0 to D7 (8-bit), the board's pin numbers or names."""
        if len(data) not in (4, 8):
            raise ValueError("give the pins for D4 to D7 (4) or D0 to D7 (8), not %d" % len(data))
        self.board, self.rs, self.enable, self.data = board, rs, enable, list(data)
        self.eight_bit = len(data) == 8
        self.columns, self.rows = 16, 2
        self._control = 0x04                   # display on, cursor off, blink off
        self._mode = 0x02                      # left to right, no autoscroll
        for pin in [rs, enable] + self.data:
            board.write(pin, 0)

    # --- the pins ----------------------------------------------------------------------------------------------------
    def _wait(self, seconds):
        self.board.advance(seconds)

    def _pulse_enable(self):
        """E LOW, HIGH for a microsecond, LOW: the controller takes the data as E falls; then 100 us for it to act."""
        self.board.write(self.enable, 0)
        self._wait(1e-6)
        self.board.write(self.enable, 1)
        self._wait(1e-6)
        self.board.write(self.enable, 0)
        self._wait(100e-6)

    def _write_bits(self, value, count):
        for k in range(count):
            self.board.write(self.data[k], value >> k & 1)
        self._pulse_enable()

    def _send(self, value, rs):
        self.board.write(self.rs, rs)
        if self.eight_bit:
            self._write_bits(value, 8)
        else:
            self._write_bits(value >> 4, 4)
            self._write_bits(value & 0x0F, 4)

    def command(self, value):
        """An instruction byte, as the library's ``command``."""
        self._send(value, 0)

    def write(self, value):
        """A character code (0 to 7: a custom one), as the library's ``write``."""
        self._send(int(value) & 0xFF, 1)
        return 1

    # --- the calls -----------------------------------------------------------------------------------------------------
    def begin(self, columns=16, rows=2):
        """Start it as the datasheet says, from whatever it is: 50 ms for its power to settle, three 8-bit "function
        set"s, then 4-bit mode; then two lines, display on, cleared, left to right."""
        self.columns, self.rows = columns, rows
        self._wait(50e-3)
        self.board.write(self.rs, 0)
        self.board.write(self.enable, 0)
        if self.eight_bit:
            for wait in (4.5e-3, 150e-6, 0):
                self.command(0x30)
                self._wait(wait)
        else:
            for wait in (4.5e-3, 4.5e-3, 150e-6):
                self._write_bits(0x03, 4)
                self._wait(wait)
            self._write_bits(0x02, 4)          # now 4-bit
        self.command(0x20 | (0x10 if self.eight_bit else 0) | (0x08 if rows > 1 else 0))
        self.display()
        self.clear()
        self.command(0x04 | self._mode)

    def clear(self):
        self.command(0x01)
        self._wait(2e-3)                       # clearing takes 1.52 ms

    def home(self):
        self.command(0x02)
        self._wait(2e-3)

    def set_cursor(self, column, row):
        row = min(max(0, row), self.rows - 1, 3)
        self.command(0x80 | (column + ROW_OFFSETS[row]))

    def print(self, value):
        """Text or a number, as the library's ``print``. Returns how many characters were sent."""
        text = str(value)
        for ch in text:
            self.write(ord(ch) if ord(ch) < 0x80 else 0xFF if ch == "█" else 0xDF if ch == "°" else ord("?"))
        return len(text)

    def _set_control(self, bit, on):
        self._control = self._control | bit if on else self._control & ~bit
        self.command(0x08 | self._control)

    def display(self):
        self._set_control(0x04, True)

    def no_display(self):
        self._set_control(0x04, False)

    def cursor(self):
        self._set_control(0x02, True)

    def no_cursor(self):
        self._set_control(0x02, False)

    def blink(self):
        self._set_control(0x01, True)

    def no_blink(self):
        self._set_control(0x01, False)

    def scroll_display_left(self):
        self.command(0x18)

    def scroll_display_right(self):
        self.command(0x1C)

    def left_to_right(self):
        self._mode |= 0x02
        self.command(0x04 | self._mode)

    def right_to_left(self):
        self._mode &= ~0x02
        self.command(0x04 | self._mode)

    def autoscroll(self):
        self._mode |= 0x01
        self.command(0x04 | self._mode)

    def no_autoscroll(self):
        self._mode &= ~0x01
        self.command(0x04 | self._mode)

    def create_char(self, location, rows):
        """Custom character ``location`` (0 to 7) from eight rows of five dots (bit 4 the leftmost); ``write(location)``
        shows it. Leaves the address in the character memory: call ``set_cursor`` (or ``clear``) after."""
        location &= 7
        self.command(0x40 | location << 3)
        for row in list(rows)[:8]:
            self.write(row & 0x1F)
