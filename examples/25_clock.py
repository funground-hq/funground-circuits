# A clock on I2C: a DS3231 module read and set register by register (FC-S-043, CIR-5).
#
#   python examples/25_clock.py
#
# The DS3231 keeps the date and time and answers at I2C address 0x68. Its registers hold the time in BCD. This is
# what a [regs] helper over fg_link does, with the board's own I2C calls (the same meaning as fg_link's I2C W and R).
import funground_circuits as circuits

ADDRESS = 0x68
DAYS = ["", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]       # register 3 counts 1 to 7; which is Monday is ours


def from_bcd(b):
    """Two decimal digits, four bits each: 0x59 is 59."""
    return (b >> 4) * 10 + (b & 0x0F)


def to_bcd(n):
    return ((n // 10) << 4) | (n % 10)


def read_clock(board):
    r = board.i2c_read(ADDRESS, 7, register=0)                      # registers 0 to 6: s, min, h, day, date, month, year
    if r is None:
        return "no answer: " + board.i2c_problem
    return "%s 20%02d-%02d-%02d %02d:%02d:%02d" % (DAYS[r[3]], from_bcd(r[6]), from_bcd(r[5]), from_bcd(r[4]),
                                                   from_bcd(r[2] & 0x3F), from_bcd(r[1]), from_bcd(r[0]))


c = circuits.Circuit("A clock")
uno = circuits.Uno(c, onboard_led=False)
c.clock_module("5V", "GND", "A4", "A5", time="2026-12-31 23:59:55", name="RTC1")   # SDA to A4, SCL to A5

print("raw registers 0 to 6:", ["0x%02X" % b for b in uno.i2c_read(ADDRESS, 7, register=0)])
uno.i2c_write(ADDRESS, [3, 4])                                      # say today (the 31st) is a Thursday
print("now:            ", read_clock(uno))
uno.advance(10)
print("10 s later:     ", read_clock(uno))

# Set it: write from register 0, seconds first, each value in BCD.
uno.i2c_write(ADDRESS, [0, to_bcd(0), to_bcd(30), to_bcd(7), 3, to_bcd(17), to_bcd(6), to_bcd(26)])
print("after setting:  ", read_clock(uno))
uno.advance(90)
print("90 s later:     ", read_clock(uno))

t = uno.i2c_read(ADDRESS, 2, register=17)                           # whole degrees, then quarters in the top two bits
print("temperature:     %.2f C" % (t[0] + (t[1] >> 6) * 0.25))
print()
print("asking address 0x57:", uno.i2c_read(0x57, 1), "-", uno.i2c_problem)
print(uno.now().explain("RTC1"))
