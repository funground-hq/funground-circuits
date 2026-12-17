"""FC-S-045 (CIR-5): an SSD1306 128x64 OLED display module on the board's I2C master.

Commands, their bytes, power-up values and the memory's layout are the SSD1306 datasheet's: a control byte (0x00
commands, 0x40 data; with bit 7, one byte then another control byte); display off (0xAE) and charge pump off
(0x8D 0x10) at reset; page addressing (0x20 0x02) at reset; 8 pages of 128 bytes, bit 0 the top row of a page.
"""
from __future__ import annotations

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit

ON = [0x00, 0x8D, 0x14, 0xA1, 0xC8, 0xAF]           # charge pump on, mirrored both ways, display on


def display(**kw):
    c = Circuit("oled")
    uno = circuits.Uno(c, onboard_led=False)
    c.oled("5V", "GND", "A4", "A5", name="OLED1", **kw)
    return c, uno, c["OLED1"]


def cleared():
    c, uno, oled = display()
    assert uno.i2c_write(0x3C, ON)
    uno.i2c_write(0x3C, [0x00, 0x20, 0x00])          # horizontal addressing
    for _ in range(64):
        uno.i2c_write(0x3C, [0x40] + [0] * 16)
    return c, uno, oled


def test_it_starts_dark_until_its_charge_pump_and_display_are_on():
    c, uno, oled = display()
    assert oled.address == 0x3C and not any(map(any, oled.pixels()))
    assert "is dark: its display is off" in uno.now().explain("OLED1")
    assert uno.i2c_read(0x3C, 1) == [0x40]                         # status: bit 6, display off
    uno.i2c_write(0x3C, [0x00, 0xAF])
    assert "charge pump is off" in oled.dark and not any(map(any, oled.pixels()))
    uno.i2c_write(0x3C, [0x00, 0x8D, 0x14])
    assert oled.dark == "" and uno.i2c_read(0x3C, 1) == [0x00]
    assert 1000 < sum(map(sum, oled.pixels())) < 7000             # its memory was never cleared: noise


def test_a_data_byte_is_eight_pixels_down_a_column():
    c, uno, oled = cleared()
    uno.i2c_write(0x3C, [0x00, 0x21, 5, 127, 0x22, 1, 7])         # column 5, page 1
    uno.i2c_write(0x3C, [0x40, 0b10000001])
    lit = [(x, y) for y, row in enumerate(oled.pixels()) for x, v in enumerate(row) if v]
    assert lit == [(5, 8), (5, 15)]                               # page 1 is rows 8 to 15; bit 0 at its top
    assert "shows 2 of its 8192 pixels lit" in uno.now().explain("OLED1")


def test_horizontal_addressing_runs_on_to_the_next_page_inside_its_window():
    c, uno, oled = cleared()
    uno.i2c_write(0x3C, [0x00, 0x21, 10, 11, 0x22, 2, 3])
    uno.i2c_write(0x3C, [0x40, 1, 2, 3, 4, 5])                    # the fifth wraps back to the window's start
    assert [oled.ram[2][10], oled.ram[2][11], oled.ram[3][10], oled.ram[3][11]] == [5, 2, 3, 4]


def test_vertical_and_page_addressing():
    c, uno, oled = cleared()
    uno.i2c_write(0x3C, [0x00, 0x20, 0x01, 0x21, 0, 127, 0x22, 6, 7])
    uno.i2c_write(0x3C, [0x40, 0xA, 0xB, 0xC])                    # down page 6, 7, then the next column
    assert (oled.ram[6][0], oled.ram[7][0], oled.ram[6][1]) == (0xA, 0xB, 0xC)
    uno.i2c_write(0x3C, [0x00, 0x20, 0x02, 0xB4, 0x0F, 0x17])     # page mode: page 4, column 0x7F
    uno.i2c_write(0x3C, [0x40, 0x11, 0x22])                       # off the end of the page, back to column 0
    assert (oled.ram[4][127], oled.ram[4][0], oled.page) == (0x11, 0x22, 4)


def test_a_command_can_wait_for_its_byte_in_the_next_write():
    c, uno, oled = display()
    for byte in (0x8D, 0x14, 0x81, 0x30, 0xAF):                   # one byte a write, as some libraries do
        uno.i2c_write(0x3C, [0x00, byte])
    assert oled.pump and oled.contrast == 0x30 and oled.on


def test_single_byte_control_bytes_switch_between_commands_and_data():
    c, uno, oled = cleared()
    uno.i2c_write(0x3C, [0x80, 0x21, 0x80, 3, 0x80, 3, 0x80, 0x22, 0x80, 0, 0x80, 0, 0xC0, 0xFF])
    assert oled.ram[0][3] == 0xFF and oled.ram[0][4] == 0


def test_without_mirroring_the_picture_is_upside_down():
    c, uno, oled = cleared()
    uno.i2c_write(0x3C, [0x00, 0xA0, 0xC0, 0x21, 0, 127, 0x22, 0, 7])
    uno.i2c_write(0x3C, [0x40, 0x01])                             # column 0, row 0
    assert oled.lit(127, 63) and not oled.lit(0, 0)
    assert "upside down" in uno.now().explain("OLED1")
    uno.i2c_write(0x3C, [0x00, 0xA1])
    assert oled.lit(0, 63) and "mirrored" in uno.now().explain("OLED1")


def test_invert_and_all_on():
    c, uno, oled = cleared()
    uno.i2c_write(0x3C, [0x00, 0xA7])
    assert all(map(all, oled.pixels()))
    uno.i2c_write(0x3C, [0x00, 0xA6, 0xA5])
    assert all(map(all, oled.pixels()))
    uno.i2c_write(0x3C, [0x00, 0xA4])
    assert not any(map(any, oled.pixels()))
    assert oled.picture()[0] == "." * 128


def test_its_address_jumper_and_a_wrong_address():
    c, uno, oled = display(sa0=True)
    assert oled.address == 0x3D and uno.i2c_write(0x3D, ON)
    assert not uno.i2c_write(0x3C, ON) and "0x3C" in uno.i2c_problem


def test_it_sits_on_the_bus_with_a_clock_and_a_motion_sensor():
    c, uno, oled = display()
    c.clock_module("5V", "GND", "A4", "A5", name="RTC1")
    c.mpu6050("5V", "GND", "A4", "A5", ad0=True, name="IMU1")
    assert uno.i2c_write(0x3C, ON) and oled.on
    assert uno.i2c_read(0x69, 1, register=0x75) == [0x68]    # the MPU-6050 at 0x69 answers WHO_AM_I
    assert uno.i2c_read(0x68, 1, register=0x0E) is not None        # the clock


def test_its_record_and_document():
    c, uno, oled = display()
    assert oled.record().untraced() == []
    assert oled.to_dict() == {"kind": "ssd1306", "name": "OLED1",
                              "nodes": {"vcc": "5V", "gnd": "GND", "sda": "A4", "scl": "A5"}, "params": {"sa0": False}}
    assert P.KINDS["ssd1306"] is P.OledDisplay
    r = P.report(oled, uno.now().solution)
    assert 0.009 < r["volts"] / oled.supply_ohms < 0.011             # about 10 mA of its own
