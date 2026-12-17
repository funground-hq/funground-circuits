"""FC-S-052: a 16x2 LCD in 4-bit mode. The controller's tests are Repath's (hd44780.rs), ported with it; then the
part on a circuit, driven from a board's pins by LiquidCrystal."""
from __future__ import annotations

import funground_circuits as circuits
from funground_circuits import a00, hd44780
from funground_circuits.hd44780 import BLINK_INTERVAL, Hd44780


class Bus:
    """A controller on a 4-bit bus: each half on D7-D4, clocked in by a pulse on E, a microsecond each way. Starts
    past the power-on busy time, in 8-bit mode."""

    def __init__(self):
        self.lcd, self.t = Hd44780(), 20e-3

    def pulse(self, rs, rw, data):
        self.lcd.set_pins(rs, rw, True, data, self.t)
        self.t += 1e-6
        self.lcd.set_pins(rs, rw, False, data, self.t)
        self.t += 1e-6

    def send(self, rs, byte, wait):
        self.pulse(rs, False, byte & 0xF0)
        self.pulse(rs, False, (byte << 4) & 0xF0)
        self.t += wait

    def init(self):
        for _ in range(3):
            self.pulse(False, False, 0x3F)
            self.t += 5e-3
        self.pulse(False, False, 0x2F)
        self.t += 100e-6
        self.send(False, 0x28, 100e-6)
        self.send(False, 0x0C, 100e-6)
        self.send(False, 0x01, 2e-3)
        self.send(False, 0x06, 100e-6)

    def print(self, text):
        for ch in text:
            self.send(True, ord(ch), 100e-6)


def test_it_powers_up_in_eight_bit_one_line_mode_with_the_display_off():
    lcd = Hd44780()
    assert lcd.eight_bit and not lcd.two_lines
    screen = lcd.screen()
    assert screen.overdriven and all(c == (0,) * 8 for c in screen.cells)
    assert lcd.busy(9.9e-3) and not lcd.busy(10e-3)


def test_instructions_during_the_power_on_reset_are_lost():
    lcd = Hd44780()
    lcd.set_pins(False, False, True, 0x28, 1e-3)
    lcd.set_pins(False, False, False, 0x28, 2e-3)
    assert lcd.ignored == 1 and not lcd.two_lines


def test_the_four_bit_initialisation_ends_in_two_line_mode_taking_the_high_half_first():
    bus = Bus()
    bus.init()
    assert not bus.lcd.eight_bit and bus.lcd.two_lines and bus.lcd.ignored == 0
    bus.print("Hi")
    assert bus.lcd.ddram[0] == ord("H") and bus.lcd.ddram[1] == ord("i") and bus.lcd.address == 2
    assert bus.lcd.text()[0] == "Hi" + " " * 14 and not bus.lcd.screen().overdriven


def test_line_two_starts_at_0x40_and_the_counter_runs_from_one_line_into_the_other():
    bus = Bus()
    bus.init()
    bus.send(False, 0xC0, 100e-6)
    bus.print("ab")
    assert bus.lcd.text()[1] == "ab" + " " * 14
    bus.send(False, 0x80 | 0x27, 100e-6)
    bus.print("xy")
    assert (bus.lcd.ddram[0x27], bus.lcd.ddram[0x40]) == (ord("x"), ord("y")) and bus.lcd.address == 0x41
    bus.send(False, 0x80 | 0x67, 100e-6)
    bus.print("z")
    assert bus.lcd.address == 0x00


def test_clear_takes_1_52_ms_and_what_comes_sooner_is_lost():
    bus = Bus()
    bus.init()
    bus.print("abc")
    bus.send(False, 0x01, 1e-3)
    bus.print("X")
    assert bus.lcd.ignored == 1 and bus.lcd.text()[0] == " " * 16
    bus.t += 1e-3
    bus.lcd.ignored = 0
    bus.print("X")
    assert bus.lcd.ignored == 0 and bus.lcd.ddram[0] == ord("X")


def test_the_busy_flag_and_the_address_read_back_a_half_at_a_time():
    bus = Bus()
    bus.init()
    bus.send(False, 0x80 | 0x45, 0.0)                  # and read at once: still busy
    bus.lcd.set_pins(False, True, True, 0, bus.t)
    assert bus.lcd.output() == 0x80 | 0x45
    bus.lcd.set_pins(False, True, False, 0, bus.t + 1e-6)
    bus.lcd.set_pins(False, True, True, 0, bus.t + 2e-6)
    assert bus.lcd.output() & 0xF0 == 0x50
    bus.lcd.set_pins(False, True, False, 0, bus.t + 3e-6)
    assert bus.lcd.output() is None


def test_eight_custom_characters_live_in_cgram_and_show_twice():
    heart = (0x00, 0x0A, 0x1F, 0x1F, 0x0E, 0x04, 0x00, 0x00)
    bus = Bus()
    bus.init()
    bus.send(False, 0x40 | 2 << 3, 100e-6)
    for row in heart:
        bus.send(True, row, 100e-6)
    bus.send(False, 0x80, 100e-6)
    bus.send(True, 2, 100e-6)
    bus.send(True, 10, 100e-6)                         # 10 is 2 again: the eight appear twice
    cells = bus.lcd.screen().cells
    assert cells[0] == heart and cells[1] == heart and bus.lcd.text()[0][:2] == "??"


def test_printable_ascii_comes_from_the_rom_and_the_python_table_is_repaths():
    bus = Bus()
    bus.init()
    bus.print("AH ")
    cells = bus.lcd.screen().cells
    assert cells[0] == (0x0E, 0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0)
    assert cells[1] == (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11, 0) and cells[2] == (0,) * 8
    assert a00.glyph(0xFF) == (0x1F,) * 8 and a00.glyph(0x90) == (0,) * 8 and a00.glyph(0xB1) == a00.UNDRAWN


def test_the_cursor_and_the_blink_sit_where_the_counter_is():
    bus = Bus()
    bus.init()
    assert bus.lcd.screen().cursor is None
    bus.print("ab")
    bus.send(False, 0x0F, 100e-6)
    screen = bus.lcd.screen()
    assert (screen.cursor, screen.blink) == (2, 2)
    bus.send(False, 0xC3, 100e-6)
    assert bus.lcd.screen().cursor == 16 + 3
    assert abs(BLINK_INTERVAL - 0.3793) < 1e-4


def test_shifting_the_display_moves_both_lines_and_home_puts_it_back():
    bus = Bus()
    bus.init()
    bus.print("0123456789ABCDEFG")
    bus.send(False, 0xC0, 100e-6)
    bus.print("line two")
    bus.send(False, 0x18, 100e-6)                      # shift left
    assert bus.lcd.text() == ["123456789ABCDEFG", "ine two" + " " * 9]
    bus.send(False, 0x02, 2e-3)
    bus.send(False, 0x1C, 100e-6)                      # home, then shift right
    assert bus.lcd.text()[0] == " 0123456789ABCDE"


# --- the part, on a circuit ----------------------------------------------------------------------------------------
def _wired(contrast=0.08):
    c = circuits.Circuit("LCD")
    uno = circuits.Uno(c, onboard_led=False)
    c.potentiometer("5V", "vo", "GND", turn=contrast, name="CONTRAST")
    part = c.lcd("D12", "D11", ["D5", "D4", "D3", "D2"], vo="vo", name="LCD1")
    return c, uno, part, circuits.LiquidCrystal(uno, 12, 11, 5, 4, 3, 2)


def test_liquid_crystal_on_a_board_shows_what_it_printed():
    c, uno, part, lcd = _wired()
    lcd.begin(16, 2)
    lcd.print("hello, world!")
    lcd.set_cursor(0, 1)
    lcd.print(1234)
    assert part.text() == ["hello, world!   ", "1234            "] and part.controller.ignored == 0
    assert 0.06 < c.time < 0.08                       # begin's 50 ms and waits, and 100 us a half after that
    r = uno.now()
    assert not r.problems and 'It shows "hello, world!" and "1234".' in r.explain("LCD1")


def test_unwired_d0_to_d3_are_held_by_pull_ups_and_draw_is_small():
    c, uno, part, lcd = _wired()
    r = uno.now()
    assert not [p for p in r.problems if p.part == "LCD1" or p.part.startswith("LCD1.")]
    assert abs(r.v("LCD1.D0") - 5.0) < 0.01
    assert 0.001 < r.part("LCD1")["amps"] < 0.004


def test_contrast_from_vo():
    c, uno, part, lcd = _wired(contrast=0.9)
    lcd.begin(16, 2)
    lcd.print("hi")
    assert part.contrast()[0] == 0 and part.text()[0].strip() == ""
    assert "nothing shows at all" in uno.now().explain("LCD1")
    c["CONTRAST"].turn = 0.0                           # VO at GND: full contrast, the unlit dots show a little
    uno.now()
    lit, unlit = part.contrast()
    assert lit == 1.0 and 0 < unlit < lit and part.text()[0].startswith("hi")


def test_not_started_shows_a_row_of_boxes_and_says_why():
    c, uno, part, lcd = _wired()
    uno.advance(0.1)
    assert part.screen().overdriven
    assert "has not been started" in uno.now().explain("LCD1")


def test_sending_without_waiting_loses_what_comes_while_it_is_busy():
    c, uno, part, lcd = _wired()
    lcd.begin(16, 2)
    lcd._wait = lambda seconds: None
    lcd.clear()
    lcd.print("abc")
    assert part.controller.ignored == 3
    assert "3 instructions or characters arrived while it was still busy" in uno.now().explain("LCD1")


def test_power_off_and_on_starts_it_again():
    c = circuits.Circuit("LCD")
    c.battery("V+", "GND", 5.0, name="BAT")
    part = c.lcd("rs", "e", ["d4", "d5", "d6", "d7"], vdd="V+", rw="GND", backlight=None, name="LCD1")
    c.resistor("e", "GND", 10000)
    c.solve()
    assert part.powered
    c["BAT"].volts = 2.0
    c.solve()
    assert not part.powered and "too little to work" in c.solve().explain("LCD1")


def test_a_read_drives_the_data_pins_with_the_busy_flag():
    c = circuits.Circuit("LCD")
    uno = circuits.Uno(c, onboard_led=False)
    part = c.lcd("D12", "D11", ["D5", "D4", "D3", "D2"], rw="D10", name="LCD1")
    for pin in (12, 11, 10):
        uno.write(pin, 0)
    uno.write(10, 1)                                   # R/W HIGH: a read; RS LOW: the busy flag and the address
    uno.write(11, 1)                                   # E HIGH: it drives D7 to D4 (just powered: busy)
    assert uno.digital_read(2) == 1                    # D7: the busy flag
    uno.write(11, 0)
    assert part.controller.output() is None


def test_the_a00_module_is_what_repaths_table_gives():
    import os
    import sys
    tool = os.path.join(os.path.dirname(__file__), "..", "tools", "repath", "make_a00.py")
    if not os.path.exists(tool) or not os.path.exists(os.path.join(os.path.dirname(tool), "..", "..",
                                                                    "third_party")):
        return                                         # not in a checkout (Pyodide): nothing to compare with
    sys.path.insert(0, os.path.dirname(tool))
    try:
        import make_a00
        assert make_a00.make() == open(make_a00.TARGET, encoding="utf-8").read()
    finally:
        sys.path.pop(0)
    assert hd44780.EXECUTION == 37e-6 and hd44780.LONG_EXECUTION == 1.52e-3
