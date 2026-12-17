# Turning by steps: a 28BYJ-48 stepper motor on a ULN2003 board (FC-S-049, CIR-5).
#
#   python examples/31_stepper.py
#
# Four pins each switch one of the motor's coils on through the ULN2003. Switch them on in turn, and its rotor
# follows, a half step at a time: 4096 half steps turn its shaft once. Too fast, and it can't keep up.
import funground_circuits as circuits

PINS = (8, 9, 10, 11)                           # the board's IN1 to IN4
HALF_STEPS = [(1, 0, 0, 0), (1, 1, 0, 0), (0, 1, 0, 0), (0, 1, 1, 0),
              (0, 0, 1, 0), (0, 0, 1, 1), (0, 0, 0, 1), (1, 0, 0, 1)]     # A, AB, B, BC, C, CD, D, DA

c = circuits.Circuit("Stepper")
uno = circuits.Uno(c, onboard_led=False)
c.uln2003("GND", "5V", ["D8", "D9", "D10", "D11"], ["blue", "pink", "yellow", "orange"], name="U1")
motor = c.stepper("5V", "blue", "pink", "yellow", "orange", name="M1")    # its red wire to 5V


at = 0                                          # which pattern is on the coils now


def steps(n, wait=0.002):
    """Move ``n`` half steps (negative: the other way), waiting ``wait`` seconds after each (a sketch's delay)."""
    global at
    for _ in range(abs(n)):
        at += 1 if n > 0 else -1
        for pin, on in zip(PINS, HALF_STEPS[at % 8]):
            uno.write(pin, on)
        if wait:
            uno.advance(wait)


for pin, on in zip(PINS, HALF_STEPS[0]):        # coil A on: the rotor lines up with it, at 0
    uno.write(pin, on)
uno.advance(0.002)
steps(8)
print("8 half steps, 2 ms apart:   %4d half steps, shaft at %.3f°, missed %d" % (motor.position, motor.degrees,
                                                                                motor.missed))
steps(504)
print("504 more:                   %4d half steps, shaft at %.1f° (an eighth of a turn)" % (motor.position,
                                                                                         motor.degrees))
steps(-256)
print("256 back the other way:     %4d half steps, shaft at %.1f°" % (motor.position, motor.degrees))
start = motor.position
steps(64, wait=0)                               # no delay: far too fast
print("64 more with no delay:      moved %d, missed %d" % (motor.position - start, motor.missed))
print()
print(uno.now().explain("M1").split(" No rating")[0])
print(uno.now().explain("U1"))
