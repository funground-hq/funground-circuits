"""FC-S-053: a 16x2 LCD on an I2C backpack (a PCF8574 at 0x27), its controller the HD44780 ported from Repath."""
from __future__ import annotations

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.liquid_crystal_i2c import LiquidCrystal_I2C


def _wired(address=0x27, sda="A4", scl="A5", contrast=0.85):
    c = circuits.Circuit("LCD I2C")
    uno = circuits.Uno(c, onboard_led=False)
    part = c.lcd_backpack("5V", "GND", sda, scl, address=address, contrast=contrast, name="LCD1")
    return c, uno, part


def test_liquid_crystal_i2c_shows_what_it_printed_and_takes_the_library_s_second():
    c, uno, part = _wired()
    lcd = LiquidCrystal_I2C(uno, 0x27, 16, 2)
    lcd.init()
    lcd.print("hello, world!")
    lcd.set_cursor(0, 1)
    lcd.print(42)
    assert part.text() == ["hello, world!   ", "42              "]
    assert part.controller.ignored == 0 and lcd.acknowledged
    assert 1.05 < c.time < 1.1                         # 50 ms, the library's 1 s with the pins low, then the rest
    assert 'It shows "hello, world!" and "42".' in uno.now().explain("LCD1")


def test_each_byte_sets_the_pins_rs_rw_e_backlight_and_d4_to_d7():
    part = P.LcdBackpack("LCD9")
    assert part.port == 0xFF and part.backlight        # a PCF8574 wakes HIGH: backlight on, E HIGH
    part.i2c_write([0x30 | 0x04, 0x30], 0.02)          # 0x3 on D7-D4 with E HIGH, then E falls: half an instruction
    assert part.port == 0x30 and not part.backlight
    assert part.controller.second_half is False         # 8-bit mode at power-up: that was a whole "function set"
    part.i2c_write([0x20 | 0x04, 0x20], 0.03)          # 0x2: now 4-bit
    assert not part.controller.eight_bit


def test_bytes_in_one_transfer_are_90_us_apart_so_a_clear_then_a_character_is_lost():
    part = P.LcdBackpack("LCD9")
    t = 0.02
    for half in (0x30, 0x30, 0x30, 0x20):
        part.i2c_write([half | 0x04, half], t)
        t += 0.005
    sends = []
    for byte, rs in ((0x28, 0), (0x0C, 0), (0x01, 0), (ord("A"), 1)):
        for half in (byte & 0xF0, (byte << 4) & 0xF0):
            sends += [half | rs | 0x0C, half | rs | 0x08]   # E HIGH then LOW, backlight on
    part.i2c_write(sends, t)                           # all in one transfer: the clear has 1.52 ms, gets 360 us
    assert part.controller.ignored == 1 and part.controller.text()[0].strip() == ""


def test_the_backlight_bit_draws_20_ma_more():
    c, uno, part = _wired()
    lcd = LiquidCrystal_I2C(uno, 0x27, 16, 2)
    lcd.init()
    on = uno.now().part("LCD1")["amps"]
    lcd.no_backlight()
    off = uno.now().part("LCD1")["amps"]
    assert 0.018 < on - off < 0.022 and off < 0.0025


def test_a_wrong_address_is_a_nack_and_the_scanner_finds_the_right_one():
    c, uno, part = _wired()
    lcd = LiquidCrystal_I2C(uno, 0x3F, 16, 2)
    lcd.init()
    assert not lcd.acknowledged and "0x3F" in uno.i2c_problem
    assert [a for a in range(1, 128) if uno.i2c_write(a, [])] == [0x27]
    c2, uno2, part2 = _wired(address=0x3F)
    assert [a for a in range(1, 128) if uno2.i2c_write(a, [])] == [0x3F]


def test_not_started_contrast_and_wrong_pins_are_explained():
    c, uno, part = _wired()
    assert part.screen().overdriven and "has not been started" in uno.now().explain("LCD1")
    c, uno, part = _wired(contrast=0.5)
    lcd = LiquidCrystal_I2C(uno, 0x27, 16, 2)
    lcd.init()
    lcd.print("hi")
    assert part.text()[0].strip() == "" and "nothing shows: turn the trimmer" in uno.now().explain("LCD1")
    c, uno, part = _wired(sda="A2", scl="A3")
    assert "they go to A4 and A5" in uno.now().explain("LCD1")
    assert not LiquidCrystal_I2C(uno, 0x27).board.i2c_write(0x27, [0])


def test_a_read_gives_the_pins_and_the_busy_flag_while_e_is_high():
    part = P.LcdBackpack("LCD9")
    part.i2c_write([0xF2 | 0x04], 0.0)                 # R/W HIGH, RS LOW, E HIGH: it drives D7-D4 (just powered: busy)
    value = part.i2c_read(1, 0.0)[0]
    assert value & 0x80 and value & 0x0F == 0x06
    part.i2c_write([0xF2], 0.0)
    assert part.controller.output() is None


def test_the_controller_and_rom_are_the_same_files_as_the_parallel_lcd_s():
    from funground_circuits import a00, hd44780
    assert hd44780.EXECUTION == 37e-6 and a00.glyph(0x41)[0] == 0x0E
