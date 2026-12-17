# Check a program in the simulator before you put it on a board (FC-S-022).
#
#   python examples/13_checking_a_program.py
#
# Say what the board should do as a list of checks; the runner runs the program on a simulated Uno, in the circuit's
# own time, and says which check failed first and when. Every number is simulated.
import funground_circuits as circuits
from funground_circuits import checks


# --- 1. Blink: the first program on any board ---------------------------------------------------------------------

def blink(board):
    """Arduino's Blink. Each `yield seconds` is delay()."""
    board.mode(13, "output")
    while True:
        board.write(13, 1)
        yield 0.5
        board.write(13, 0)
        yield 0.5


def blink_with_a_slip(board):
    """The same, with a typo: 0.6 instead of 0.5 for the LOW half."""
    while True:
        board.write(13, 1)
        yield 0.5
        board.write(13, 0)
        yield 0.6


BLINK = [
    checks.high("D13", at=0.25),
    checks.low("D13", at=0.75),
    checks.toggles("D13", every=0.5),
    checks.lit("L", at=0.25),
    checks.dark("L", during=(0.55, 0.95)),
]

print("Blink:")
print(checks.run(circuits.Uno(), blink, BLINK, seconds=3))
print()
print("Blink with a slip:")
print(checks.run(circuits.Uno(), blink_with_a_slip, BLINK, seconds=3))
print()

# --- 2. The night light: it must come on when the room goes dark -------------------------------------------------

c = circuits.Circuit("Night light")
uno = circuits.Uno(c)
c.light_sensor("5V", "A0", lux=300.0)          # a desk: bright
c.resistor("A0", "GND", 10000)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="yellow")


def night_light(board, t):
    """A loop: the runner calls it every step, with t the time in seconds."""
    board.write(9, 1 if board.analog_read("A0") < 512 else 0)


print("Night light (the room goes dark at 1 s):")
print(checks.run(uno, night_light, [
    checks.low("D9", during=(0, 0.999)),
    checks.becomes("D9", 1, after=1.0, within=0.01),
    checks.lit("LED1", at=1.5),
    checks.amps("LED1", low=0.011, high=0.013, at=1.5),
], seconds=2, events=[checks.at(1.0, checks.set_lux("LDR1", 2.0))]))
