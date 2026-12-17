"""The LiquidCrystal_I2C library, for a simulated board: a 16x2 LCD on an I2C backpack (``c.lcd_backpack``), driven
with the same calls as ``LiquidCrystal``, each half byte sent as the library sends it. FC-S-053.

    from funground_circuits.liquid_crystal_i2c import LiquidCrystal_I2C
    lcd = LiquidCrystal_I2C(uno, 0x27, 16, 2)
    lcd.init()                  # or lcd.begin(16, 2)
    lcd.backlight()
    lcd.print("hello, world!")

Each half byte is three writes to the PCF8574 (the data, then with E HIGH, then E LOW again), each its own I2C
transfer, with the library's short waits between: the board's time passes for them (``board.advance``). Written from
the library's documented behaviour; the pins are wired as on nearly every backpack (P0 RS, P1 R/W, P2 E, P3 the
backlight, P4 to P7 D4 to D7).
"""
from __future__ import annotations

from .liquid_crystal import LiquidCrystal

RS, ENABLE, BACKLIGHT = 0x01, 0x04, 0x08


class LiquidCrystal_I2C(LiquidCrystal):           # the Arduino library's own name
    def __init__(self, board, address=0x27, columns=16, rows=2):
        self.board, self.address = board, address
        self.eight_bit = False
        self.columns, self.rows = columns, rows
        self._control, self._mode = 0x04, 0x02
        self._light = BACKLIGHT
        self.acknowledged = True                       # False once a transfer has had no answer (see board.i2c_problem)

    def _expander(self, value):
        """One byte to the PCF8574, as one I2C transfer: its pins, with the backlight's bit as set."""
        if not self.board.i2c_write(self.address, [value | self._light]):
            self.acknowledged = False

    def _write_bits(self, value, count=4):
        """A half byte (in the top four bits of ``value``, with RS in bit 0): set it, then pulse E."""
        self._expander(value)
        self._expander(value | ENABLE)
        self._wait(1e-6)
        self._expander(value & ~ENABLE)
        self._wait(50e-6)

    def _send(self, value, rs):
        mode = RS if rs else 0
        self._write_bits((value & 0xF0) | mode)
        self._write_bits(((value << 4) & 0xF0) | mode)

    def begin(self, columns=16, rows=2):
        """Start it as the datasheet says: 50 ms for its power to settle, the pins low (backlight as set) for a
        second, three "8-bit" function sets, then 4-bit mode; then two lines, display on, cleared, home."""
        self.columns, self.rows = columns, rows
        self._wait(50e-3)
        self._expander(0)
        self._wait(1.0)
        for wait in (4.5e-3, 4.5e-3, 150e-6):
            self._write_bits(0x03 << 4)
            self._wait(wait)
        self._write_bits(0x02 << 4)
        self.command(0x20 | (0x08 if rows > 1 else 0))
        self.display()
        self.clear()
        self.command(0x04 | self._mode)
        self.home()

    def init(self):
        """The library's own name for starting it: ``begin`` with the size it was made with."""
        self.begin(self.columns, self.rows)

    def backlight(self):
        self._light = BACKLIGHT
        self._expander(0)

    def no_backlight(self):
        self._light = 0
        self._expander(0)
