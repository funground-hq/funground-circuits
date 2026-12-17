# Tilt: an MPU-6050 motion sensor read over I2C (FC-S-044, CIR-5).
#
#   python examples/26_tilt.py
#
# Wake it up, read its fourteen measurement bytes, and turn gravity into angles. This is what a [regs] helper over
# fg_link does, with the board's own I2C calls (the same meaning as fg_link's I2C W and R).
import math

import funground_circuits as circuits

ADDRESS = 0x68
PWR_MGMT_1, ACCEL_XOUT_H, WHO_AM_I = 0x6B, 0x3B, 0x75


def signed(high, low):
    """Two bytes, high first, as one signed 16-bit number (-32768 to 32767)."""
    v = (high << 8) | low
    return v - 65536 if v > 32767 else v


def read_all(board):
    r = board.i2c_read(ADDRESS, 14, register=ACCEL_XOUT_H)
    ax, ay, az, t, gx, gy, gz = (signed(r[i], r[i + 1]) for i in range(0, 14, 2))
    return ax, ay, az, t / 340 + 36.53, gx / 131, gy / 131, gz / 131    # 2 g and 250 °/s scales: its power-up ones


def angles(ax, ay, az):
    """Roll and pitch, in degrees, from where gravity points."""
    return math.degrees(math.atan2(ay, az)), math.degrees(math.atan2(-ax, math.hypot(ay, az)))


c = circuits.Circuit("Tilt")
uno = circuits.Uno(c, onboard_led=False)
imu = c.mpu6050("5V", "GND", "A4", "A5", name="IMU1")            # a GY-521: SDA to A4, SCL to A5

print("who am I:", ["0x%02X" % b for b in uno.i2c_read(ADDRESS, 1, register=WHO_AM_I)])
print("asleep, it reads:", read_all(uno)[:3])
uno.i2c_write(ADDRESS, [PWR_MGMT_1, 0])                          # wake it up: the first thing every program does
print()
for pitch, roll in ((0, 0), (0, 30), (-45, 0), (20, -60)):
    imu.pitch, imu.roll = pitch, roll
    ax, ay, az, celsius, *turn = read_all(uno)
    r, p = angles(ax, ay, az)
    print("tilted pitch %4d roll %4d -> reads x %6d y %6d z %6d -> roll %6.1f pitch %6.1f"
          % (pitch, roll, ax, ay, az, r, p))
imu.turn = (0, 0, 90)                                            # spinning flat, a quarter turn a second
print("turning:", ["%.1f deg/s" % w for w in read_all(uno)[4:]], " temperature: %.2f C" % read_all(uno)[3])
