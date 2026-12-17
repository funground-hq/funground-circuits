# Logic gates: AND, OR, XOR and NAND, each in a 74HC chip, and an LED on each output (CIR-14, lesson 40).
#
#   python examples/43_logic_gates.py
#
# Two switches are the inputs A and B: closed is HIGH (5 V), open is LOW (its 10 kilohm resistor pulls it to GND).
# Flip them through all four ways and read the LEDs: that is each gate's truth table. Then two gates together add two
# bits, and an input left without its resistor shows why every input needs one.
import funground_circuits as circuits

c = circuits.Circuit("Logic gates")
uno = circuits.Uno(c, onboard_led=False)        # the board gives the 5 V and GND; no pin is used
for name, net in (("SA", "A"), ("SB", "B")):
    c.switch("5V", net, name=name)              # closed: 5 V on the input
    c.resistor(net, "GND", 10000, name="R" + net)   # open: this pulls the input down to GND, a clear LOW
c.gates("74hc08", "5V", "GND", [("A", "B", "and")], name="U1")
c.gates("74hc32", "5V", "GND", [("A", "B", "or")], name="U2")
c.gates("74hc86", "5V", "GND", [("A", "B", "xor")], name="U3")
c.gates("74hc00", "5V", "GND", [("A", "B", "nand"), ("A", "A", "not")], name="U4")   # gate 2: a NAND as a NOT
OUTPUTS = ("and", "or", "xor", "nand", "not")
for y in OUTPUTS:                               # an LED on every output, each with its own 1 kilohm resistor
    c.resistor(y, "led " + y, 1000, name="R " + y)
    c.led("led " + y, "GND", color="red", name="LED " + y)


def lit(r, y):
    """1 if the LED on output ``y`` is lit, as a person sees it."""
    return int(c["LED " + y].brightness(r.solution) > 0.05)


print(" A B | AND  OR  XOR  NAND | NOT A")
for a in (0, 1):
    for b in (0, 1):
        c["SA"].closed, c["SB"].closed = bool(a), bool(b)
        r = c.solve()
        print(" %d %d |  %d    %d    %d    %d   |   %d" % (a, b, *(lit(r, y) for y in OUTPUTS)))
print()
print(r.explain("U4"))
print(r.explain("LED and"))
print()

# Adding two bits: XOR gives the sum's 1s, AND the carry. 1 + 1 = 10 in binary: sum 0, carry 1.
print("half adder: A + B = carry sum")
for a in (0, 1):
    for b in (0, 1):
        c["SA"].closed, c["SB"].closed = bool(a), bool(b)
        r = c.solve()
        print("  %d + %d = %d%d" % (a, b, lit(r, "and"), lit(r, "xor")))
print()

# The mistake: take B's resistor away. With its switch open, nothing sets B: it floats.
c.remove("RB")
c["SA"].closed, c["SB"].closed = True, False
r = c.solve()
for q in r.problems:
    if q.kind == "floating":
        print(q.message)
