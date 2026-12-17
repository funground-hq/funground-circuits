# A counter: a 74HC393 counts the board's clock pulses in binary on four LEDs (CIR-14, lesson 42).
#
#   python examples/45_counter.py
#
# Each time pin 2 falls (HIGH to LOW), the counter adds one. Its outputs Q0 to Q3 are the count in binary: Q0 is the
# 1s, Q1 the 2s, Q2 the 4s, Q3 the 8s. After 15 it starts again at 0. Pin 3 on MR (master reset) sets it back to 0.
# Then its second counter, clocked by the first's Q3, makes it count to 255.
import funground_circuits as circuits

c = circuits.Circuit("A counter")
uno = circuits.Uno(c, onboard_led=False)
c.counter("5V", "GND", "D2", ["q0", "q1", "q2", "q3"], mr="D3",
          second=("q3", ["h0", "h1", "h2", "h3"], "D3"), name="U1")   # the second counts each time Q3 falls
for k in range(4):                               # an LED on each of the first counter's outputs, Q3 on the left
    c.resistor("q%d" % k, "led%d" % k, 1000, name="R%d" % k)
    c.led("led%d" % k, "GND", color="red", name="LED%d" % k)
chip = c["U1"]


def leds():
    """The four LEDs as they look, Q3 on the left: # lit, . dark."""
    r = uno.now()
    return "".join("#" if c["LED%d" % k].brightness(r.solution) > 0.05 else "." for k in range(3, -1, -1))


def tick():
    """One clock pulse: pin 2 HIGH, then LOW. The fall is what counts."""
    uno.write(2, 1)
    uno.write(2, 0)


uno.write(2, 0)
print("at power-up:   %s  count %d (whatever it was)" % (leds(), chip.count(1)))
uno.write(3, 1)                                  # MR HIGH: back to 0, and held there
uno.write(3, 0)
print("after reset:   %s  count %d" % (leds(), chip.count(1)))
uno.write(2, 1)
print("pin 2 rises:   %s  count %d (a rise does nothing)" % (leds(), chip.count(1)))
uno.write(2, 0)
print("pin 2 falls:   %s  count %d" % (leds(), chip.count(1)))
for n in range(2, 18):
    tick()
    print("pulse %2d:      %s  count %2d%s" % (n, leds(), chip.count(1), "  (16 is 0 again: four bits hold 0 to 15)"
                                                if n == 16 else ""))
print()
uno.write(3, 1)
uno.write(3, 0)
for n in range(200):
    tick()
both = chip.count(2) * 16 + chip.count(1)
print("200 pulses on two counters: second %s, first %s, together %s = %d"
      % (format(chip.count(2), "04b"), format(chip.count(1), "04b"), format(both, "08b"), both))
print()
print(uno.now().explain("U1"))
