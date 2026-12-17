"""FC-S-044 (CIR-5): an MPU-6050 motion sensor module on the board's I2C master.

Register numbers, power-up values, full scales and the temperature formula are the MPU-6050's register map and
datasheet: WHO_AM_I (0x75) is 0x68; PWR_MGMT_1 (0x6B) starts at 0x40, asleep; ACCEL_XOUT_H (0x3B) starts fourteen
bytes of acceleration, temperature and turning, each a signed 16-bit number, high byte first.
"""
from __future__ import annotations

import math

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit


def s16(high, low):
    v = (high << 8) | low
    return v - 65536 if v > 32767 else v


def sensor(**tilt):
    c = Circuit("motion")
    uno = circuits.Uno(c, onboard_led=False)
    c.mpu6050("5V", "GND", "A4", "A5", name="IMU1", **tilt)
    return c, uno


def readings(uno, address=0x68):
    r = uno.i2c_read(address, 14, register=0x3B)
    return [s16(r[i], r[i + 1]) for i in range(0, 14, 2)]


def awake(**tilt):
    c, uno = sensor(**tilt)
    assert uno.i2c_write(0x68, [0x6B, 0])
    return c, uno


def test_it_says_who_it_is_and_wakes_up_asleep():
    c, uno = sensor()
    assert uno.i2c_read(0x68, 1, register=0x75) == [0x68]
    assert uno.i2c_read(0x68, 1, register=0x6B) == [0x40]
    assert readings(uno) == [0] * 7                                  # asleep: everything reads 0
    assert "is asleep, as it starts" in uno.now().explain("IMU1")
    uno.i2c_write(0x68, [0x6B, 0])
    assert readings(uno)[2] == 16384                                 # awake, flat: 1 g up its z axis at 2 g scale


def test_tilting_it_moves_gravity_between_its_axes():
    c, uno = awake(roll=30)
    ax, ay, az = readings(uno)[:3]
    assert (ax, ay, az) == (0, round(16384 * math.sin(math.radians(30))), round(16384 * math.cos(math.radians(30))))
    c["IMU1"].pitch, c["IMU1"].roll = 90, 0                          # standing on its tail: gravity along -x
    assert readings(uno)[:3] == [-16384, 0, 0]


def test_a_program_works_the_angle_back_out():
    c, uno = awake(pitch=0, roll=-20)
    ax, ay, az = readings(uno)[:3]
    assert math.degrees(math.atan2(ay, az)) == __import__("pytest").approx(-20, abs=0.01)


def test_its_full_scale_registers_change_the_counts():
    c, uno = awake()
    uno.i2c_write(0x68, [0x1C, 0x18])                                # AFS_SEL = 3: ±16 g, 2048 counts a g
    assert readings(uno)[2] == 2048
    c["IMU1"].turn = (10.0, -250.0, 300.0)
    assert readings(uno)[4:] == [1310, -32750, 32767]                # 131 a degree a second; 300 °/s is off the scale
    uno.i2c_write(0x68, [0x1B, 0x18])                                # FS_SEL = 3: ±2000 °/s, 16.4 counts
    assert readings(uno)[4:] == [164, -4100, 4920]


def test_its_temperature_by_its_datasheet_formula():
    c, uno = awake()
    c["IMU1"].celsius = 21.0
    raw = readings(uno)[3]
    assert raw == round((21.0 - 36.53) * 340) and abs(raw / 340 + 36.53 - 21.0) < 0.01


def test_a_reset_puts_it_back_to_sleep_and_its_readings_are_read_only():
    c, uno = awake()
    uno.i2c_write(0x68, [0x3B, 1, 2])
    assert readings(uno)[0] == 0
    uno.i2c_write(0x68, [0x6B, 0x80])
    assert uno.i2c_read(0x68, 1, register=0x6B) == [0x40] and readings(uno) == [0] * 7


def test_ad0_high_moves_it_to_0x69():
    c = Circuit("two")
    uno = circuits.Uno(c, onboard_led=False)
    c.mpu6050("5V", "GND", "A4", "A5", ad0=True, name="IMU1")
    assert uno.i2c_read(0x68, 1, register=0x75) is None and uno.i2c_read(0x69, 1, register=0x75) == [0x68]


def test_two_parts_at_one_address_both_answer_and_the_board_says_so():
    c, uno = sensor()
    c.clock_module("5V", "GND", "A4", "A5", name="RTC1")             # a DS3231 is at 0x68 too
    who = uno.i2c_read(0x68, 1, register=0x75)
    assert who != [0x68]                                             # two answers mixed on the open-drain line
    assert uno.i2c_problem.startswith("IMU1 and RTC1 both answer at address 0x68")
    c["IMU1"].ad0 = True
    assert uno.i2c_read(0x69, 1, register=0x75) == [0x68] and uno.i2c_problem == ""


def test_its_module_s_pull_ups_and_draw():
    c, uno = sensor()
    uno.i2c_read(0x68, 1, register=0x75)
    r = uno.now()
    assert r.v("A4") > 4.99 and abs(r.part("IMU1")["amps"] - 5.0 / P.MPU6050["supply_ohms"]) < 1e-6


def test_its_record_is_honest_and_says_what_its_noise_and_bias_are():
    rec = P.MotionSensor6050("IMU1").record()
    assert rec.untraced() == [] and P.KINDS["mpu6050"] is P.MotionSensor6050
    assert "400 µg and 0.005 °/s per root hertz" in str(rec) and "No drift" in str(rec)


def test_it_goes_into_and_comes_out_of_a_document():
    c, uno = sensor(pitch=12.5)
    c["IMU1"].turn = (1.0, 2.0, 3.0)
    back = Circuit.from_dict(c.to_dict())
    assert back["IMU1"].pitch == 12.5 and tuple(back["IMU1"].turn) == (1.0, 2.0, 3.0)
