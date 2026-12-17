# Eight LEDs from three pins: a 74HC595 shift register (FC-S-047, CIR-5).
#
#   python examples/29_shift_register.py
#
# Send a byte out one bit at a time (shiftOut), then latch it: the eight LEDs show its bits. Then count in binary,
# and see what happens when all eight are lit at once.
import funground_circuits as circuits

DATA, CLOCK, LATCH = 11, 12, 8          # the 74HC595's SER (pin 14), SRCLK (pin 11) and RCLK (pin 12)

c = circuits.Circuit("Shift register")
uno = circuits.Uno(c, onboard_led=False)
chip = c.shift_register("5V", "GND", "D11", "D12", "D8", ["q%d" % k for k in range(8)], name="U1")
for k in range(8):                       # an LED on every output, each with its own 1 kilohm resistor
    c.resistor("q%d" % k, "led%d" % k, 1000, name="R%d" % (k + 1))
    c.led("led%d" % k, "GND", color="red", name="LED%d" % (k + 1))


def leds():
    """The LEDs as they look, Q7 on the left: # lit, . dark."""
    r = uno.now()
    return "".join("#" if c["LED%d" % (k + 1)].brightness(r.solution) > 0.05 else "." for k in range(7, -1, -1))


def show(value):
    uno.shift_out(DATA, CLOCK, value, "MSBFIRST")
    uno.write(LATCH, 1)                  # the rise of the latch copies the eight bits to the outputs
    uno.write(LATCH, 0)


uno.write(CLOCK, 0)
uno.write(LATCH, 0)
print("at power-up:          ", leds(), " (whatever it held)")
uno.shift_out(DATA, CLOCK, 0b10110001)
print("shifted, not latched: ", leds(), " shift register holds", format(chip.shift, "08b"))
uno.write(LATCH, 1)
uno.write(LATCH, 0)
print("latched:              ", leds())
print()
for n in range(6):
    show(n)
    print("count %d: %s" % (n, leds()))
show(1 << 7)
print("one LED: ", leds())
show(0xFF)
print("all eight:", leds())
print()
print(uno.now().explain("U1"))
