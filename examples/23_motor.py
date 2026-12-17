# A motor kicks back: a DC motor driven from a pin by a TIP120, over time (FC-S-041, CIR-26).
#
#   python examples/23_motor.py
#
# A 6 V battery pack, a small hobby motor, a TIP120 switched from pin D9 through 1 kΩ, and a 1N4007 across the motor.
# Watch the current at start-up fall as the motor speeds up, hold it still to see the stall current, then switch it
# off with and without the diode. Every number is simulated by Repath; the motor's are typical, not one maker's.
import funground_circuits as circuits


def build(flyback=True):
    c = circuits.Circuit("Motor")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("6V", "GND", 6, name="B1")              # four AA cells; its GND joined to the Uno's
    c.motor("6V", "k", name="M1")
    if flyback:
        c.diode("k", "6V", model="1N4007", name="D1")  # stripe (cathode) to +6 V
    c.resistor("D9", "b", 1000, name="RB")
    c.npn("k", "b", "GND", model="TIP120", name="Q1")
    return c, uno


c, uno = build()
uno.write(9, 1)                                        # digitalWrite(9, HIGH);
print("== Starting up ==")
elapsed = 0.0
for step in (0.001, 0.009, 0.09, 0.4, 0.5):
    uno.advance(step)
    elapsed += step
    m = uno.now().part("M1")
    print("after %5.0f ms: %5.0f rpm, %.2f A" % (elapsed * 1000, m["rpm"], m["amps"]))
print(uno.now().explain("M1"))
print()

print("== Held still (stalled) ==")
c["M1"].stalled = True
uno.advance(0.01)
print(uno.now().explain("M1"))
print(uno.now().explain("Q1"))
c["M1"].stalled = False
uno.advance(1.0)
print()

for flyback in (False, True):
    c, uno = build(flyback)
    uno.write(9, 1)
    uno.advance(1.0)
    uno.write(9, 0)                                    # digitalWrite(9, LOW);
    uno.advance(0.001)
    print("== Switched off, %s ==" % ("with the 1N4007" if flyback else "without a diode"))
    print("Q1's collector reached %.1f V." % c["Q1"].peak_volts)
    for problem in uno.now().problems:
        print("  !", problem)
    print()
