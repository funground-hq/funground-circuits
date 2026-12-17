"""How far something leans, from an MPU-6050's accelerometer and gyroscope (CIR-29).

This is the sketch's side, not the circuit's: what a program on the board does with the fourteen bytes it reads. It
is written in plain Python with nothing a microcontroller lacks (no lists of samples, no libraries), so that SIM-33 can
turn it into C line by line.

The two sensors are wrong in opposite ways:

- the accelerometer knows which way is down, so its lean never wanders off, but every reading is noisy (and any
  shaking adds to gravity);
- the gyroscope's turning, added up over time, is smooth, but any offset in it (its bias) adds up too, so the lean it
  gives drifts away.

A complementary filter takes the best of each: mostly the gyroscope's lean, moved on by its turning, pulled a little
each time (``1 - alpha``) towards the accelerometer's. With ``alpha`` 0.98 at 30 readings a second the pull has a time
constant of about 1.6 s: quicker than any drift, slower than the noise.
"""
import math

ACCEL_LSB_PER_G = 16384.0      # at its power-up full scale, ±2 g (register 0x1C's AFS_SEL 0)
GYRO_LSB_PER_DPS = 131.0       # at its power-up full scale, ±250 °/s (register 0x1B's FS_SEL 0)


def signed(high, low):
    """Two bytes, high first, as one signed 16-bit number (-32768 to 32767)."""
    v = (high << 8) | low
    return v - 65536 if v > 32767 else v


def counts(data):
    """Its fourteen measurement bytes (from register 0x3B) as seven signed numbers: acceleration x, y, z,
    temperature, turning x, y, z."""
    return [signed(data[i], data[i + 1]) for i in range(0, 14, 2)]


def pitch_from_accel(ax, ay, az):
    """The pitch, in degrees, that gravity alone says (the MPU-6050 part's ``pitch``)."""
    return math.degrees(math.atan2(-ax, math.hypot(ay, az)))


class LeanFilter:
    """A complementary filter: ``update`` takes one reading's counts and the seconds since the last, and returns the
    lean (pitch) in degrees; it keeps how fast it leans (``rate``, degrees a second) for a controller. ``bias``
    (degrees a second) is taken off the gyroscope's turning: ``calibrate`` measures it from readings taken while
    still. ``gyro_lsb`` is the gyroscope's counts a degree a second, for the full scale the sketch set.
    """

    def __init__(self, alpha=0.98, bias=0.0, gyro_lsb=GYRO_LSB_PER_DPS):
        self.alpha = alpha
        self.bias = bias
        self.gyro_lsb = gyro_lsb                       # counts a degree a second: 131 at ±250 °/s, 65.5 at ±500
        self.lean = None                               # None until the first reading
        self.rate = 0.0                                # how fast it leans, degrees a second: the last turning read

    def calibrate(self, readings):
        """Set ``bias`` from a few readings' counts taken while it is still: the average turning about y."""
        total = 0.0
        n = 0
        for r in readings:
            total += r[5] / self.gyro_lsb
            n += 1
        self.bias = total / n
        return self.bias

    def update(self, reading, seconds):
        ax, ay, az = reading[0], reading[1], reading[2]
        accel = pitch_from_accel(ax, ay, az)
        if self.lean is None:                          # the first reading: gravity is all there is to go on
            self.lean = accel
            return self.lean
        turning = reading[5] / self.gyro_lsb - self.bias       # degrees a second about y: the pitch's rate
        self.rate = turning
        self.lean = self.alpha * (self.lean + turning * seconds) + (1 - self.alpha) * accel
        return self.lean
