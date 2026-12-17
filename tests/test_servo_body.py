"""CIR-30: physics' body on the servo (its gravity and its inertia about the ankle), the MPU-6050 riding on it
(it leans and turns with the body, feels its swing, through its own filter), and a PD controller at 30 decisions a
second (examples/44_stand_on_a_servo.py)."""
from __future__ import annotations

import contextlib
import io
import math
import os
import runpy
from pathlib import Path

import pytest

import funground_circuits as circuits
from funground_circuits import Circuit
from funground_circuits import parts as P
from funground_circuits.body import STAND_IN, Block, Body, Point
from funground_circuits.lean import LeanFilter, counts, pitch_from_accel

repath = pytest.mark.skipif(os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native",
                            reason="the servo is solved by the repath engine only")
EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "44_stand_on_a_servo.py"


# --- a body from its pieces --------------------------------------------------------------------------------------------

def test_physics_body_adds_up():
    b = STAND_IN
    assert b.mass_g == pytest.approx(50.9) and b.centre_mm == pytest.approx(95.3)
    own = 48.9 * (30 ** 2 + 220 ** 2) / 12 / 100                    # the block's own, g·cm²: the sensor sits at its centre
    assert b.inertia_g_cm2 == pytest.approx(own)
    assert b.about_shaft_g_cm2 == pytest.approx(own + 50.9 * 9.53 ** 2)
    assert b.about_shaft_g_cm2 / (50.9 * 9.53 ** 2) == pytest.approx(1.43, abs=0.01)   # 43 % harder than a point
    assert b.servo_load() == {"mass_g": b.mass_g, "arm_mm": b.centre_mm, "inertia_g_cm2": b.inertia_g_cm2}


def test_pieces_apart_have_inertia_about_their_centre():
    b = Body(Point(10, at_mm=0), Point(10, at_mm=100))
    assert b.centre_mm == 50 and b.inertia_g_cm2 == pytest.approx(2 * 10 * 5.0 ** 2)
    assert Body(Point(5, at_mm=40)).inertia_g_cm2 == 0
    assert Block(12, centre_mm=0, size_mm=(0, 100)).own_g_cm2 == pytest.approx(12 * 10.0 ** 2 / 12)
    with pytest.raises(ValueError):
        Body()


def test_the_servo_carries_the_body_s_own_inertia_too():
    s = P.Servo("S", **STAND_IN.servo_load())
    assert s.inertia == pytest.approx(STAND_IN.about_shaft_g_cm2 * 1e-7)
    point = P.Servo("A", angle=90, mass_g=50.9, arm_mm=95.3)
    body = P.Servo("B", angle=90, **STAND_IN.servo_load())
    point.move(100, 0.02)
    body.move(100, 0.02)
    assert body.angle < point.angle                                   # harder to get turning
    with pytest.raises(ValueError, match="cannot be negative"):
        P.Servo("S", inertia_g_cm2=-1)


def test_its_records_trace_every_number():
    assert P.Servo("S").record().untraced() == []
    assert P.MotionSensor6050("I").record().untraced() == []


# --- the foot under it: the angle at which the body is upright moves --------------------------------------------------

@repath
def test_held_still_the_body_leans_as_the_foot_tilts():
    c = Circuit()
    uno = circuits.Uno(c, onboard_led=False)
    s = c.servo("5V", "GND", "D9", name="ANKLE", **STAND_IN.servo_load())   # no pulses: it holds where it is
    s.upright_turn = -10.0                                             # the foot tilts the servo 10 degrees a second
    uno.advance(0.5)
    assert s.angle == 90 and s.upright == pytest.approx(85) and s.lean == pytest.approx(5)


# --- the MPU-6050 riding on the body -----------------------------------------------------------------------------------

def standing(dlpf=3, gyro_fs=1, angle=80.0, noise=False):
    c = Circuit()
    uno = circuits.Uno(c, onboard_led=False)
    s = c.servo("5V", "GND", "D9", angle=angle, name="ANKLE", **STAND_IN.servo_load())
    imu = c.mpu6050("5V", "GND", "A4", "A5", on="ANKLE", at_mm=95.3, noise=noise, seed=4, name="IMU1")
    uno.i2c_write(0x68, [0x6B, 0])
    uno.i2c_write(0x68, [0x1A, dlpf])
    uno.i2c_write(0x68, [0x1B, gyro_fs << 3])
    uno.servo_write(9, angle)
    uno.advance(0.5)                                                   # settled: with the body on it, it rings a little
    return uno, s, imu


def read(uno):
    return counts(uno.i2c_read(0x68, 14, register=0x3B))


@repath
def test_still_it_reads_the_body_s_lean():
    uno, s, imu = standing()
    r = read(uno)
    assert imu.pitch == pytest.approx(s.lean) and s.lean == pytest.approx(-10, abs=0.2)
    assert pitch_from_accel(*r[:3]) == pytest.approx(s.lean, abs=0.05) and abs(r[5]) <= 1


@repath
def test_turning_it_reads_the_body_s_turning_through_its_filter():
    uno, s, imu = standing(dlpf=5)
    uno.servo_write(9, 90)
    uno.advance(0.02)
    gyro = read(uno)[5] / 65.5
    assert imu.turn_y == pytest.approx(s.speed - s.upright_turn)
    assert 0 < gyro < s.speed                                           # it lags: 10 Hz, about 16 ms
    assert imu.lag()[1] == pytest.approx(1 / (2 * math.pi * 10))
    uno.servo_write(9, 90)
    uno.advance(1.0)
    assert abs(read(uno)[5]) <= 1                                       # still again: it catches up


@repath
def test_a_snap_of_the_ankle_is_past_the_gyroscope_s_power_up_scale():
    peaks = []
    for fs in (0, 1):                                                  # ±250 °/s, then ±500
        uno, s, imu = standing(dlpf=3, gyro_fs=fs)
        uno.servo_write(9, 90)
        most = 0
        for _ in range(20):
            uno.advance(1 / 300)
            most = max(most, abs(read(uno)[5]))
        peaks.append(most)
    assert peaks[0] == 32767 and peaks[1] < 32767                      # clipped at 250 °/s; not at 500


def test_it_feels_the_swing_as_well_as_gravity():
    imu = P.MotionSensor6050("I")
    still = imu.felt()
    assert still[0] == pytest.approx(0) and still[1] == pytest.approx(0) and still[2] == pytest.approx(1)
    across = imu.felt((P.GRAVITY, 0.0))
    inward = imu.felt((0.0, P.GRAVITY / 2))
    assert across[0] == pytest.approx(1.0) and inward[2] == pytest.approx(0.5)
    imu.carry(0.0, 100.0, 1000.0, 0.001, 95.3)                         # its first carry: settled on what it feels
    r, a = 0.0953, math.radians(1000.0)
    assert imu._felt[0] == pytest.approx(r * a / P.GRAVITY) and imu._felt[4] == 100.0


@repath
def test_a_riding_sensor_goes_into_a_document_and_comes_back():
    uno, s, imu = standing()
    back = Circuit.from_dict(uno.circuit.to_dict())
    assert (back["IMU1"].on, back["IMU1"].at_mm) == ("ANKLE", 95.3)
    assert back["ANKLE"].inertia_g_cm2 == pytest.approx(STAND_IN.inertia_g_cm2)


def test_the_filter_keeps_how_fast_it_leans_at_any_gyroscope_scale():
    f = LeanFilter(gyro_lsb=65.5)
    f.update([0, 0, 16384, 0, 0, 0, 0], 0)
    f.update([0, 0, 16384, 0, 0, 655, 0], 0.01)
    assert f.rate == pytest.approx(10.0) and f.lean == pytest.approx(0.98 * 0.1)


# --- the example: a PD controller at 30 decisions a second ------------------------------------------------------------

@repath
@pytest.mark.skipif(not EXAMPLE.exists(), reason="the examples are not here (Pyodide copies the tests alone)")
def test_the_example_stands_the_body_up_and_keeps_it_up():
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        runpy.run_path(str(EXAMPLE), run_name="__main__")
    out = printed.getvalue()
    settled = float(out.split("after a second it leans at most ")[1].split(" degrees")[0])
    worst = float(out.split("the body leans at most ")[1].split(" degrees")[0])
    assert settled < 1.0 and worst < 3.0
    assert "6632 g·cm² about the shaft" in out and "carrying 50.9 g at 95.3 mm" in out
