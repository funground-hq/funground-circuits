"""FC-S-043 (CIR-5): a DS3231 clock module on I2C, and the board's register-level I2C master.

The board's ``i2c_write`` and ``i2c_read`` mean what fg_link's ``I2C W`` and ``I2C R`` mean (and Arduino's ``Wire``):
a write's first byte is the register to start at. Register numbers and power-up values are the DS3231 datasheet's.
"""
from __future__ import annotations

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit


def bcd(b):
    return (b >> 4) * 10 + (b & 0x0F)


def clock(time="2026-12-31 23:59:50", sda="A4", scl="A5"):
    c = Circuit("clock")
    uno = circuits.Uno(c, onboard_led=False)
    c.clock_module("5V", "GND", sda, scl, time=time, name="RTC1")
    return c, uno


def read_time(uno):
    r = uno.i2c_read(0x68, 7, register=0)
    return (2000 + bcd(r[6]), bcd(r[5]), bcd(r[4]), bcd(r[2] & 0x3F), bcd(r[1]), bcd(r[0])), r[3]


def test_it_reads_the_time_it_was_set_to_in_bcd():
    c, uno = clock()
    assert read_time(uno) == ((2026, 12, 31, 23, 59, 50), 1)
    assert uno.i2c_read(0x68, 1, register=0) == [0x50]             # 50 seconds is 0x50 in BCD, not 50


def test_it_keeps_the_circuit_s_time_across_midnight_and_the_new_year():
    c, uno = clock()
    uno.advance(15)
    assert read_time(uno) == ((2027, 1, 1, 0, 0, 5), 2)            # the day of the week moves on at midnight too


def test_a_program_sets_it_by_writing_registers_from_zero():
    c, uno = clock()
    #                 register 0: seconds, minutes, hours, day, date, month, year
    assert uno.i2c_write(0x68, [0, 0x30, 0x15, 0x09, 3, 0x17, 0x06, 0x26])
    assert read_time(uno) == ((2026, 6, 17, 9, 15, 30), 3)
    uno.advance(60)
    assert read_time(uno) == ((2026, 6, 17, 9, 16, 30), 3)


def test_twelve_hour_mode_reads_with_its_pm_bit():
    c, uno = clock("2026-03-01 21:05:00")
    uno.i2c_write(0x68, [2, 0x40 | 0x20 | 0x09])                   # 12-hour mode, PM, 9
    hours = uno.i2c_read(0x68, 1, register=2)[0]
    assert hours & 0x40 and hours & 0x20 and bcd(hours & 0x1F) == 9
    uno.advance(3 * 3600)
    hours = uno.i2c_read(0x68, 1, register=2)[0]
    assert not hours & 0x20 and bcd(hours & 0x1F) == 12            # midnight is 12 AM


def test_a_read_carries_on_from_where_the_last_left_off():
    c, uno = clock("2026-05-04 03:02:01")
    assert uno.i2c_read(0x68, 2, register=0) == [0x01, 0x02]
    assert uno.i2c_read(0x68, 1) == [0x03]                         # the pointer moved on to register 2


def test_its_temperature_and_power_up_registers():
    c, uno = clock()
    c["RTC1"].celsius = 21.75
    assert uno.i2c_read(0x68, 2, register=17) == [21, 0b11000000]  # whole degrees, then quarters in the top bits
    assert uno.i2c_read(0x68, 2, register=14) == [0x1C, 0x88]      # control, and status with OSF set
    uno.i2c_write(0x68, [15, 0x08])                                # clearing OSF: it can only be cleared
    assert uno.i2c_read(0x68, 1, register=15) == [0x08]
    uno.i2c_write(0x68, [17, 99])                                  # the temperature is read-only
    assert uno.i2c_read(0x68, 1, register=17) == [21]


def test_an_impossible_date_is_not_taken():
    c, uno = clock("2026-02-10 00:00:00")
    uno.i2c_write(0x68, [4, 0x31])                                 # the 31st of February
    assert read_time(uno)[0][1:3] == (2, 10)


# --- the bus --------------------------------------------------------------------------------------------------------
def test_nothing_answers_at_another_address_and_the_board_says_so():
    c, uno = clock()
    assert uno.i2c_read(0x27, 1) is None and uno.i2c_write(0x27, [0]) is False
    assert uno.i2c_problem == "nothing answers at address 0x27 (a NACK)"


def test_swapped_wires_mean_no_answer_and_the_reason_names_the_pins():
    c, uno = clock(sda="A5", scl="A4")
    assert uno.i2c_read(0x68, 1, register=0) is None
    assert "its SDA is on A5 and its SCL on A4: they must go to A4 and A5" in uno.i2c_problem
    assert "a board cannot reach it" in uno.now().explain("RTC1")


def test_a_line_held_low_stops_the_bus():
    c, uno = clock()
    c.resistor("A4", "GND", 100, name="R1")                        # a short-ish to GND on SDA
    assert uno.i2c_read(0x68, 1, register=0) is None
    assert uno.i2c_problem.startswith("SDA (A4) sits at 0.") and "must rest HIGH" in uno.i2c_problem


def test_unpowered_it_cannot_answer():
    c = Circuit("unpowered")
    uno = circuits.Uno(c, onboard_led=False)
    c.clock_module("vcc", "GND", "A4", "A5", name="RTC1")          # VCC joined to nothing that powers it
    c.resistor("vcc", "GND", 1000, name="R1")
    assert uno.i2c_read(0x68, 1, register=0) is None
    assert "below the 2.3 V it needs" in uno.i2c_problem


def test_its_module_draws_and_its_pull_ups_hold_the_lines_up():
    c, uno = clock()
    uno.i2c_read(0x68, 1, register=0)                              # Wire.begin(): A4 and A5 become pulled-up inputs
    r = uno.now()
    assert r.v("A4") > 4.99 and r.v("A5") > 4.99
    assert abs(r.part("RTC1")["amps"] - 5.0 / P.DS3231["supply_ohms"]) < 1e-6           # about 110 µA


def test_the_module_agrees_with_ngspice():
    from funground_circuits import ngspice
    if not ngspice.available():
        return
    c, uno = clock()
    c.resistor("A4", "GND", 10000, name="R1")
    r, spice = c.solve(), ngspice.operating_point(c)
    assert abs(r.v("A4") - spice["A4"]) < 1e-4


# --- the part -------------------------------------------------------------------------------------------------------
def test_its_record_is_honest():
    rec = P.RealTimeClock("RTC1").record()
    assert rec.untraced() == [] and P.KINDS["ds3231"] is P.RealTimeClock
    assert "no alarm ever goes off" in str(rec) and "drifts by up to 2 ppm" in str(rec)


def test_it_goes_into_and_comes_out_of_a_document_still_on_time():
    c, uno = clock()
    uno.advance(15)
    uno.i2c_write(0x68, [0, 0x00])                                 # set the seconds: it is now 00:00:00 on 2027-01-01
    back = Circuit.from_dict(c.to_dict())
    assert back["RTC1"].now(c.time)[0].isoformat(sep=" ") == "2027-01-01 00:00:00"


def test_its_explanation():
    c, uno = clock()
    uno.advance(15)
    text = uno.now().explain("RTC1")
    assert "a DS3231 at I2C address 0x68, holds 2027-01-01 00:00:05 (day 2 of the week)" in text
