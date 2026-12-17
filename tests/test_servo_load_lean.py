"""CIR-29: a servo carrying a load (it slows, and can stall), an MPU-6050 with its datasheet noise, and a lean from
accelerometer plus gyroscope. The servo is #26's (Repath only); the sensor is #35's."""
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
from funground_circuits.lean import LeanFilter, counts, pitch_from_accel

repath = pytest.mark.skipif(os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native",
                            reason="the servo is solved by the repath engine only")
EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "43_lean_servo.py"


# --- the servo's arm, on its own (no circuit: the part's motion alone) -------------------------------------------------

def test_with_nothing_on_its_arm_it_turns_at_its_datasheet_speed():
    s = P.Servo("S", angle=0)
    amps = s.move(90, 0.1)
    assert s.angle == pytest.approx(60) and s.load == "moving" and amps == pytest.approx(0.250)
    s.move(90, 0.1)
    assert s.angle == pytest.approx(90)
    amps = s.move(90, 0.1)
    assert s.load == "idle" and not s.moving and amps == pytest.approx(0.010)


def test_a_load_slows_it_and_makes_it_draw_more():
    free, loaded = P.Servo("A", angle=0), P.Servo("B", angle=0, mass_g=100, arm_mm=50, upright=90)
    free_amps, loaded_amps = free.move(90, 0.05), loaded.move(90, 0.05)
    assert loaded.angle < free.angle and loaded_amps > free_amps
    # lifting 100 g at 50 mm from level: gravity takes 28 % of its stall torque, so it turns at most 72 % as fast
    pull = 0.1 * P.GRAVITY * 0.05 / P.SERVO["stall_newton_metres"]
    assert pull == pytest.approx(0.278, abs=1e-3)
    assert loaded.speed < (1 - pull * math.cos(math.radians(loaded.angle))) * 600 + 1


def test_too_heavy_a_load_stalls_it_at_its_stall_current():
    s = P.Servo("S", angle=0, mass_g=400, arm_mm=50, upright=90)   # 0.196 N·m at level: more than its 0.18
    assert abs(s.gravity_torque()) > P.SERVO["stall_newton_metres"]
    amps = s.move(90, 0.5)
    assert s.angle == 0 and s.load == "stalled" and amps == pytest.approx(0.650)


def test_held_still_against_gravity_it_draws_for_the_torque_it_gives():
    s = P.Servo("S", angle=120, mass_g=49, arm_mm=50, upright=90)
    s.move(120, 0.5)
    amps = s.move(120, 0.1)
    share = abs(s.gravity_torque()) / P.SERVO["stall_newton_metres"]
    assert s.load == "idle" and abs(s.angle - 120) < 0.5
    assert amps == pytest.approx(0.010 + 0.640 * share, rel=0.02)


def test_a_loaded_arm_stops_at_its_stops():
    s = P.Servo("S", angle=170, mass_g=200, arm_mm=50, upright=90)
    s.move(180, 0.5)
    assert s.angle <= 180.0


def test_its_record_traces_every_number():
    rec = P.Servo("S").record()
    assert rec.untraced() == []
    assert "1.8 kgf·cm" in str(rec) and "600 degrees a second" in str(rec)


def test_its_mass_and_arm_cannot_be_negative():
    with pytest.raises(ValueError, match="cannot be negative"):
        P.Servo("S", mass_g=-1)


# --- the servo on an Uno -----------------------------------------------------------------------------------------------

@repath
def test_on_the_board_its_current_follows_its_load_and_the_supply_sees_it():
    c = Circuit()
    uno = circuits.Uno(c, onboard_led=False)
    s = c.servo("5V", "GND", "D9", angle=0, mass_g=400, arm_mm=50, upright=90, name="ARM")
    uno.servo_write(9, 90)
    uno.advance(0.2)
    r = uno.result
    assert s.load == "stalled" and r.part("ARM")["amps"] == pytest.approx(0.650, rel=0.01)
    assert any(q.kind == "over_rating" and q.part == "5V supply" for q in r.problems)   # past USB's 500 mA
    assert "carrying 400 g at 50 mm" in r.explain("ARM") and "stalled" in r.explain("ARM")


@repath
def test_made_stalled_its_arm_is_held():
    c = Circuit()
    uno = circuits.Uno(c, onboard_led=False)
    s = c.servo("5V", "GND", "D9", load="stalled", angle=30, name="ARM")
    uno.servo_write(9, 150)
    uno.advance(0.5)
    assert s.angle == 30 and s.held and uno.result.amps("ARM") == pytest.approx(0.650, rel=0.01)


@repath
def test_a_loaded_servo_goes_into_a_document_and_comes_back():
    c = Circuit()
    circuits.Uno(c, onboard_led=False)
    c.servo("5V", "GND", "D9", angle=45, mass_g=49, arm_mm=50, upright=80, name="ARM")
    back = Circuit.from_dict(c.to_dict())["ARM"]
    assert (back.angle, back.mass_g, back.arm_mm, back.upright, back.held) == (45, 49, 50, 80, False)


# --- the MPU-6050's noise ----------------------------------------------------------------------------------------------

def awake(**kw):
    c = Circuit()
    uno = circuits.Uno(c, onboard_led=False)
    imu = c.mpu6050("5V", "GND", "A4", "A5", name="IMU1", **kw)
    uno.i2c_write(0x68, [0x6B, 0])
    return c, uno, imu


def readings(uno, n, dlpf=0):
    uno.i2c_write(0x68, [0x1A, dlpf])
    out = []
    for _ in range(n):
        out.append(counts(uno.i2c_read(0x68, 14, register=0x3B)))
        uno.advance(0.01)
    return out


def rms(values):
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values)), mean


def test_its_noise_is_its_datasheet_density_over_its_filter_s_bandwidth():
    c, uno, imu = awake(noise=True, seed=1)
    accel, gyro = imu.noise_rms()
    assert accel == pytest.approx(400e-6 * math.sqrt(260)) and gyro == pytest.approx(0.005 * math.sqrt(256))
    r = readings(uno, 600)
    ax_rms, ax_mean = rms([x[0] / 16384 for x in r])
    gy_rms, gy_mean = rms([x[5] / 131 for x in r])
    assert ax_rms == pytest.approx(0.0064, rel=0.15) and abs(ax_mean) < 0.002
    assert gy_rms == pytest.approx(0.08, rel=0.15) and abs(gy_mean) < 0.02
    imu.registers[0x1A] = 6                                        # its filter at 5 Hz: much less noise
    assert imu.noise_rms()[1] == pytest.approx(0.005 * math.sqrt(5))


def test_its_noise_is_the_same_for_every_read_at_one_moment_and_repeats_from_its_seed():
    c, uno, imu = awake(noise=True, seed=7)
    first = uno.i2c_read(0x68, 14, register=0x3B)
    assert uno.i2c_read(0x68, 14, register=0x3B) == first          # no time has passed: the same sample
    again = awake(noise=True, seed=7)[1].i2c_read(0x68, 14, register=0x3B)
    assert again == first


def test_without_noise_it_reads_exactly_and_a_bias_offsets_its_turning():
    c, uno, imu = awake(gyro_bias=2.0)
    imu.turn = (0, 10, 0)
    r = counts(uno.i2c_read(0x68, 14, register=0x3B))
    assert r[0:3] == [0, 0, 16384] and r[4:] == [262, 1572, 262]   # 2 °/s and 12 °/s, at 131 counts per °/s


# --- the lean, from both ----------------------------------------------------------------------------------------------

def test_the_accelerometer_s_pitch_is_the_part_s():
    c, uno, imu = awake()
    imu.pitch = -17.0
    r = counts(uno.i2c_read(0x68, 14, register=0x3B))
    assert pitch_from_accel(*r[:3]) == pytest.approx(-17.0, abs=0.01)


def test_the_filter_follows_a_turn_and_does_not_drift_with_a_bias():
    c, uno, imu = awake(noise=True, gyro_bias=3.0, seed=3)
    uno.i2c_write(0x68, [0x1A, 5])                                 # its filter at 10 Hz
    f = LeanFilter()
    f.calibrate([counts(uno.i2c_read(0x68, 14, register=0x3B)) for _ in range(1)])
    assert f.bias == pytest.approx(3.0, abs=0.2)
    lean = None
    for n in range(300):                                           # 10 s at 30 a second: leaning 20 ° and back
        imu.pitch = 20.0 * math.sin(2 * math.pi * n / 150)
        imu.turn_y = 20.0 * 2 * math.pi / 5 * math.cos(2 * math.pi * n / 150)
        lean = f.update(counts(uno.i2c_read(0x68, 14, register=0x3B)), 1 / 30)
        uno.advance(1 / 30)
        if n > 30:
            assert abs(lean - imu.pitch) < 1.5
    unfiltered = LeanFilter(alpha=1.0)                             # the gyroscope alone, uncalibrated: it drifts
    unfiltered.update([0, 0, 16384, 0, 0, 0, 0], 0)
    for _ in range(300):
        unfiltered.update([0, 0, 16384, 0, 0, round(3.0 * 131), 0], 1 / 30)
    assert unfiltered.lean == pytest.approx(30.0, rel=0.01)        # 3 °/s for 10 s


# --- the example: the sketch SIM-33 turns into C ----------------------------------------------------------------------

@repath
@pytest.mark.skipif(not EXAMPLE.exists(), reason="the examples are not here (Pyodide copies the tests alone)")
def test_the_example_keeps_the_body_upright_on_a_rocking_foot():
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        runpy.run_path(str(EXAMPLE), run_name="__main__")
    out = printed.getvalue()
    worst = float(out.split("the body leans at most ")[1].split(" degrees")[0])
    assert worst < 3.0 and "rocks 8 degrees" in out and "carrying 49 g at 50 mm" in out
