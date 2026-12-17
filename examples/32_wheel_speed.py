# How fast is the wheel turning? A slotted optical sensor and an interrupt counter (FC-S-050, CIR-5).
#
#   python examples/32_wheel_speed.py
#
# A 20-slot wheel turns in the sensor's slot: its OUT goes LOW each time a slot lets the beam through. Count those
# pulses for a second and you have the speed. An interrupt counts every one; reading the pin in a loop can miss them.
import funground_circuits as circuits

SLOTS = 20

c = circuits.Circuit("Wheel speed")
uno = circuits.Uno(c, onboard_led=False)
sensor = c.slot_sensor("5V", "GND", "D2", slots=SLOTS, name="U1")      # OUT on pin 2: it has an interrupt


def by_interrupt(seconds=1.0):
    """attachInterrupt(digitalPinToInterrupt(2), count, FALLING), wait, read the count."""
    uno.count_pulses(2, "FALLING")
    uno.advance(seconds)
    return uno.pulses(2)


def by_polling(reads_a_second, seconds=1.0):
    """A loop that reads the pin and looks for HIGH then LOW, ``reads_a_second`` times a second."""
    last, seen = uno.digital_read(2), 0
    for _ in range(int(reads_a_second * seconds)):
        uno.advance(1.0 / reads_a_second)
        level = uno.digital_read(2)
        seen += last == 1 and level == 0
        last = level
    return seen


for speed in (0.5, 2.0, 5.0):
    sensor.turns_per_second = speed
    n = by_interrupt()
    print("turning %.1f turns/s: interrupt counted %3d pulses -> %5.1f turns/s, %4.0f RPM"
          % (speed, n, n / SLOTS, 60 * n / SLOTS))
print()
sensor.turns_per_second = 5.0                       # 100 pulses a second
for rate in (50, 70, 300, 1000):
    print("polling %4d times a second saw %3d of 100 pulses" % (rate, by_polling(rate)))
print()
print(uno.now().explain("U1").split(" No rating")[0])
