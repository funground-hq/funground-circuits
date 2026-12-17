# Stand up straight: a servo at an ankle keeps a body upright on a rocking foot, from an MPU-6050's lean (CIR-29).
#
#   python examples/43_lean_servo.py
#
# THE SHAPE OF THE SKETCH THAT SIM-33 TURNS INTO C. Everything in sketch_setup() and sketch_loop() is what the Uno's
# program does, written in Python with only what C has: the board's own calls stand in for Arduino's (i2c_write for
# Wire.beginTransmission/write/endTransmission, i2c_read for Wire.requestFrom, servo_write for Servo.write), and
# funground_circuits.lean is the filter's C, line for line. The rest (the rocking foot, and moving the sensor with the
# body) is the world, which physics simulates; here it is a stand-in, said as such.
#
# Physics' one-servo stand-in (physics #37 and #38): an SG90 at the ankle; a body of about 49 g on it, on a 100 mm
# rocker foot; 30 decisions a second, against the servo's 50 Hz pulses. The body's centre of mass is taken as 50 mm
# above the ankle (assumed), and the foot is made to rock 8 degrees each way, twice in 4 seconds (a stand-in for the
# rocker, which is not simulated here).
import math

import funground_circuits as circuits
from funground_circuits.lean import LeanFilter, counts

ADDRESS, PWR_MGMT_1, CONFIG, ACCEL_XOUT_H = 0x68, 0x6B, 0x1A, 0x3B
DECISIONS = 30                        # a second: physics' 30 decisions, against the servo's 50 Hz pulses
GAIN = 0.5                            # of the lean taken off the ankle's angle at each decision (assumed, tuned here)
BODY_G, BODY_MM = 49, 50              # the body: physics' 49 g, its centre 50 mm above the ankle (assumed)
ROCK_DEGREES, ROCK_HZ = 8.0, 0.5      # the foot's rocking: the world's stand-in, not physics' rocker

c = circuits.Circuit("Stand up straight")
uno = circuits.Uno(c, onboard_led=False)
ankle = c.servo("5V", "GND", "D9", angle=90, mass_g=BODY_G, arm_mm=BODY_MM, name="ANKLE")   # orange to D9
imu = c.mpu6050("5V", "GND", "A4", "A5", noise=True, gyro_bias=1.5, seed=29, name="IMU1")  # on the body


# --- the sketch: this part becomes C ----------------------------------------------------------------------------------
lean_filter = LeanFilter(alpha=0.98)
ankle_angle = 90.0


def read_imu():
    return counts(uno.i2c_read(ADDRESS, 14, register=ACCEL_XOUT_H))


def sketch_setup():
    uno.i2c_write(ADDRESS, [PWR_MGMT_1, 0])            # wake the MPU-6050: it starts asleep
    uno.i2c_write(ADDRESS, [CONFIG, 5])                # its low-pass filter to 10 Hz: less noise, 30 readings a second
    uno.servo_write(9, ankle_angle)
    still = []
    for _ in range(30):                                # a second standing still: what its gyroscope reads is its bias
        still.append(read_imu())
        world(1 / DECISIONS)
    lean_filter.calibrate(still)


def sketch_loop():
    """One decision: read the lean, turn the ankle against it."""
    global ankle_angle
    lean = lean_filter.update(read_imu(), 1 / DECISIONS)
    ankle_angle = min(180.0, max(0.0, ankle_angle - GAIN * lean))
    uno.servo_write(9, ankle_angle)
    return lean


# --- the world: physics' part, a stand-in here ------------------------------------------------------------------------
clock = {"t": 0.0, "rocking": False}


def foot(t):
    """The foot's tilt (degrees) and how fast it tilts (degrees a second)."""
    if not clock["rocking"]:
        return 0.0, 0.0
    w = 2 * math.pi * ROCK_HZ
    return ROCK_DEGREES * math.sin(w * t), ROCK_DEGREES * w * math.cos(w * t)


def world(seconds, slices=3):
    """Move time on: the foot rocks, the ankle's servo turns (the circuit), and the body carries the sensor.

    The sensor is given the body's lean at the end, and its average turning over the whole time: roughly what its
    low-pass filter, set to 10 Hz by the sketch, passes on (a stand-in: the filter itself is not modelled)."""
    before = true_lean()
    for _ in range(slices):
        ankle.upright = 90.0 - foot(clock["t"])[0]     # the servo angle at which the body is straight up
        uno.advance(seconds / slices)                  # the servo turns, under the body's weight
        clock["t"] += seconds / slices
    imu.pitch = true_lean()                            # the body's lean
    imu.turn_y = (imu.pitch - before) / seconds        # and how fast it leaned


def true_lean():
    return foot(clock["t"])[0] + ankle.angle - 90.0


if __name__ == "__main__":
    sketch_setup()
    print("gyroscope bias found while still: %.2f deg/s (the part was given 1.5)" % lean_filter.bias)
    clock["rocking"], clock["t"] = True, 0.0
    print("  time   foot  ankle  lean (filter)  lean (true)   servo")
    worst = 0.0
    for n in range(4 * DECISIONS):
        estimate = sketch_loop()
        world(1 / DECISIONS)
        worst = max(worst, abs(true_lean())) if n >= DECISIONS else worst
        if n % 10 == 0:
            print("%6.2f %6.1f %6.1f %10.2f %12.2f   %s, %3.0f mA"
                  % (clock["t"], foot(clock["t"])[0], ankle.angle, estimate, true_lean(), ankle.load,
                     uno.result.amps("ANKLE") * 1000))
    print()
    print("the foot rocks %g degrees each way; after the first second the body leans at most %.1f degrees"
          % (ROCK_DEGREES, worst))
    print(uno.result.explain("ANKLE"))
