# A clock on an LCD over two wires: a DS3231 and a 16x2 LCD with an I2C backpack, both on A4 and A5 (FC-S-053).
#
#   python examples/35_lcd_i2c_clock.py
#
# One bus, two addresses: the clock answers at 0x68, the LCD's backpack (a PCF8574) at 0x27. Each byte written to the
# backpack sets eight pins on the LCD: RS, R/W, E, the backlight, and D4 to D7.
import funground_circuits as circuits
from funground_circuits.liquid_crystal_i2c import LiquidCrystal_I2C

c = circuits.Circuit("Clock on an I2C LCD")
uno = circuits.Uno(c, onboard_led=False)
c.clock_module("5V", "GND", "A4", "A5", time="2026-12-17 09:30:00", name="RTC")
screen = c.lcd_backpack("5V", "GND", "A4", "A5", name="LCD1")


def glass():
    top, bottom = screen.text()
    return "  +----------------+\n  |%s|\n  |%s|\n  +----------------+" % (top, bottom)


# 1. Which addresses answer? The I2C scanner every LCD tutorial starts with.
found = [address for address in range(1, 128) if uno.i2c_write(address, [])]
print("1. I2C scanner: found " + ", ".join("0x%02X" % a for a in found))

# 2. A wrong address: the other common backpack chip, the PCF8574A, answers at 0x3F.
wrong = LiquidCrystal_I2C(uno, 0x3F, 16, 2)
wrong.init()
print("2. LiquidCrystal_I2C(0x3F): acknowledged %s: %s" % (wrong.acknowledged, uno.i2c_problem))

# 3. The right address: the time, read from the clock, written to the LCD, once a second for three seconds.
lcd = LiquidCrystal_I2C(uno, 0x27, 16, 2)
before = c.time
lcd.init()
lcd.backlight()
lcd.print("Clock on I2C")
took = c.time - before
for _ in range(3):
    seconds, minutes, hours = uno.i2c_read(0x68, 3, register=0)    # BCD: 0x09 is 9, written as hex it reads as time
    lcd.set_cursor(0, 1)
    lcd.print("%02x:%02x:%02x" % (hours, minutes, seconds))
    uno.advance(1.0)
print("3. init() and the first line took %d ms of the board's time; the LCD shows:" % round(1000 * took))
print(glass())
print("  " + uno.now().explain("LCD1").split(" No rating")[0])
print("  It draws %.1f mA with its backlight on." % (1000 * uno.now().part("LCD1")["amps"]))
