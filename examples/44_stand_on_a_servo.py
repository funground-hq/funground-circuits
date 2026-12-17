# Stand up on a servo: physics' body on an SG90 at the ankle, its MPU-6050 riding on it, kept upright by a PD
# controller 30 times a second (CIR-30).
#
#   python examples/44_stand_on_a_servo.py
#
# The circuit's side of physics' one-servo stand-in (physics #38, solids' funground #60): the body is solids' block,
# 48.9 g, 30 x 220 mm, its centre 95.3 mm above the ankle, with the 2 g lean sensor on it (funground_circuits.body
# STAND_IN). The servo carries all of it: its gravity and its inertia about the shaft. The MPU-6050 is made ``on`` the
# servo, so it leans and turns with the body and feels its swing, through its own low-pass filter; nothing in the
# world sets its pitch by hand.
#
# HOW THIS DIFFERS FROM PHYSICS' FIGURE. Physics simulates the whole thing: the rocker foot rolls on the ground, the
# body's weight and the servo's push roll it, and with the servo held still it falls over (a median 29 of 180 steps).
# Here there is no rocking foot: the servo's case is fixed (or tilted by a stand-in that does not answer back), so a
# servo held still holds the body up for ever, and nothing the controller does can tip the foot. What this shows is
# the circuit's half: the servo under the body's load, how fast it can turn and what it draws, and the sensor and
# filter's lag between the body leaning and the program knowing. Coupling the two (fg_link, or one shared step) is a
# story of its own, not this example.
import math

import funground_circuits as circuits
from funground_circuits.body import STAND_IN
from funground_circuits.lean import LeanFilter, counts

ADDRESS, PWR_MGMT_1, CONFIG, GYRO_CONFIG, ACCEL_XOUT_H = 0x68, 0x6B, 0x1A, 0x1B, 0x3B
DECISIONS = 30                        # a second: physics' 30 decisions, against the servo's 50 Hz pulses
READS = 10                            # readings of the sensor for each decision: 300 a second
KP, KD = 0.5, 0.002                   # of the lean (degrees) and its change (degrees a second) off the ankle, each
#                                       decision (tuned here). The derivative is small: the servo's own position loop
#                                       already damps the body, and more of it adds the ankle's own ringing back in.
START = 80.0                          # the ankle's angle at the start: the body leans 10 degrees
ROCK_DEGREES, ROCK_HZ = 8.0, 0.5      # the foot's tilt, in the last part: a stand-in that does not answer back

c = circuits.Circuit("Stand up on a servo")
uno = circuits.Uno(c, onboard_led=False)
ankle = c.servo("5V", "GND", "D9", angle=START, name="ANKLE", **STAND_IN.servo_load())            # orange to D9
imu = c.mpu6050("5V", "GND", "A4", "A5", noise=True, gyro_bias=1.5, seed=30, on="ANKLE",
                at_mm=STAND_IN.pieces[1].at_mm, name="IMU1")                                    # on the body


# --- the sketch: this part becomes C ----------------------------------------------------------------------------------
lean_filter = LeanFilter(alpha=0.998, gyro_lsb=65.5)  # 300 readings a second: a 1.7 s pull towards gravity
ankle_angle = START
last_lean = 0.0


def read_imu():
    return counts(uno.i2c_read(ADDRESS, 14, register=ACCEL_XOUT_H))


def sketch_setup():
    uno.i2c_write(ADDRESS, [PWR_MGMT_1, 0])            # wake the MPU-6050: it starts asleep
    uno.i2c_write(ADDRESS, [CONFIG, 3])                # its low-pass filter to 44 Hz: a lag of about 4 ms
    uno.i2c_write(ADDRESS, [GYRO_CONFIG, 1 << 3])      # its gyroscope to ±500 °/s: the ankle turns faster than 250
    uno.servo_write(9, ankle_angle)
    still = []
    for _ in range(30):                                # a second held still: what its gyroscope reads is its bias
        world(1 / DECISIONS)
        still.append(read_imu())
    lean_filter.calibrate(still)
    global last_lean
    last_lean = lean_filter.update(read_imu(), 0)      # its first lean: gravity's


def sketch_read():
    """Between decisions: read the sensor and move the lean on. The ankle turns in a few tens of milliseconds, so a
    gyroscope read only at each decision would miss most of its turning (it would be over by then)."""
    return lean_filter.update(read_imu(), 1 / (DECISIONS * READS))


def sketch_decide():
    """One decision: the lean, and how much it changed since the last decision, and turn the ankle against both (a
    PD step). The change is taken over the whole decision, not from the gyroscope's turning at this instant: that
    is mostly the ankle's own last move, still ringing."""
    global ankle_angle, last_lean
    lean = lean_filter.lean
    leaning = (lean - last_lean) * DECISIONS           # degrees a second, over the last decision
    last_lean = lean
    ankle_angle = min(180.0, max(0.0, ankle_angle - KP * lean - KD * leaning))
    uno.servo_write(9, ankle_angle)


# --- the world: the foot under the servo, a stand-in ------------------------------------------------------------------
clock = {"t": 0.0, "rocking": False}


def foot(t):
    """The foot's tilt (degrees) and how fast it tilts (degrees a second)."""
    if not clock["rocking"]:
        return 0.0, 0.0
    w = 2 * math.pi * ROCK_HZ
    return ROCK_DEGREES * math.sin(w * t), ROCK_DEGREES * w * math.cos(w * t)


def world(seconds, slices=1):
    """Move time on: the foot tilts the servo's case, the servo turns under the body's weight, the sensor rides."""
    for _ in range(slices):
        tilt, rate = foot(clock["t"])
        ankle.upright, ankle.upright_turn = 90.0 - tilt, -rate     # the ankle's angle at which the body is upright
        uno.advance(seconds / slices)
        clock["t"] += seconds / slices


def run(seconds, label, peak, over):
    """Decide 30 times a second for ``seconds``; return the worst lean in the last half, the peak current, and how
    many readings' time it drew more than the USB supply's 500 mA."""
    worst = 0.0
    n_all = int(round(seconds * DECISIONS))
    for n in range(n_all):
        sketch_decide()
        most = 0.0
        for _ in range(READS):
            world(1 / (DECISIONS * READS))
            estimate = sketch_read()
            most = max(most, uno.result.amps("ANKLE") * 1000)
        amps, peak = most, max(peak, most)
        if most > 500:
            over += 1
        if n >= n_all // 2:
            worst = max(worst, abs(ankle.lean))
        if n % 6 == 0:
            print("%6.2f %6.1f %6.1f %10.2f %11.2f  %-8s %4.0f mA   %s"
                  % (clock["t"], foot(clock["t"])[0], ankle.angle, estimate, ankle.lean, ankle.load, amps, label))
    return worst, peak, over


if __name__ == "__main__":
    print("the body: %.1f g, its centre %.1f mm above the ankle, %.0f g·cm² about the shaft (a point: %.0f)"
          % (STAND_IN.mass_g, STAND_IN.centre_mm, STAND_IN.about_shaft_g_cm2,
             STAND_IN.mass_g * STAND_IN.centre_mm ** 2 / 100))
    sketch_setup()
    print("held still at %g degrees, the body leans %.1f; gyroscope bias found: %.2f deg/s (the part was given 1.5)"
          % (START, ankle.lean, lean_filter.bias))
    print("  time   foot  ankle  lean (read)  lean (true)  servo")
    clock["t"] = 0.0
    settled, peak, over = run(2.0, "standing up", 0.0, 0)
    clock["rocking"], clock["t"] = True, 0.0
    worst, peak, over = run(4.0, "foot rocking", peak, over)
    print()
    print("from a 10 degree lean, after a second it leans at most %.1f degrees" % settled)
    print("with the foot rocking %g degrees each way, after two seconds the body leans at most %.1f degrees"
          % (ROCK_DEGREES, worst))
    print("the servo drew at most %.0f mA; more than the USB supply's 500 mA in %d of %d decisions"
          % (peak, over, 6 * DECISIONS))
    if peak > 500:
        print("so on a real board give the servo its own 5 V supply, its GND joined to the Uno's: USB's 500 mA is not "
              "enough for it")
    print(uno.result.explain("ANKLE"))
