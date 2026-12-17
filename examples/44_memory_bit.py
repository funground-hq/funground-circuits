# A memory bit: two NAND gates that hold what they were last told, then a 74HC74 flip-flop (CIR-14, lesson 41).
#
#   python examples/44_memory_bit.py
#
# Part 1, a latch. Two NAND gates of a 74HC00, each output wired back into the other's input. Two push buttons, SET
# and RESET, each with a 10 kilohm pull-up: pressed is LOW. Press SET and the LED comes on; let go and it stays on.
# That is memory: the gates keep each other where they are.
#
# Part 2, a D flip-flop. A 74HC74 takes what its D pin is at the rise of its clock, and holds it until the next rise.
# The board's pin 3 is D and pin 2 the clock. Wire Q-bar back into D, and each rise flips it: half as many flips as
# clock rises, the first step of a counter.
import funground_circuits as circuits

c = circuits.Circuit("A memory bit")
uno = circuits.Uno(c, onboard_led=False)
c.resistor("5V", "S", 10000, name="R set")
c.button("S", "GND", name="SET")                 # pressed: S is LOW
c.resistor("5V", "R", 10000, name="R reset")
c.button("R", "GND", name="RESET")               # pressed: R is LOW
c.gates("74hc00", "5V", "GND", [("S", "QN", "Q"), ("R", "Q", "QN")], name="U1")   # each output into the other
c.resistor("Q", "led q", 1000, name="R q")
c.led("led q", "GND", color="red", name="LED Q")


def latch(say):
    r = c.solve()
    q, qn = c["U1"].bit("1y"), c["U1"].bit("2y")
    print("%-32s Q %d  Q-bar %d  LED %s" % (say, q, qn, "on" if c["LED Q"].brightness(r.solution) > 0.05 else "off"))
    return r


def press(*names, down=True):
    for n in names:
        c[n].closed = down


latch("at power-up (whatever it was):")
press("SET"), latch("SET held:")
press("SET", down=False), latch("SET let go (it remembers):")
press("RESET"), latch("RESET held:")
press("RESET", down=False), latch("RESET let go (it remembers):")
press("SET", "RESET"), latch("both held (not a bit at all):")
r = (press("SET", "RESET", down=False), latch("both let go at once:"))[1]
print("  ...the faster of the two gates won; a real pair may land either way.")
print()

# Part 2: a D flip-flop on the board's pins.
c2 = circuits.Circuit("A D flip-flop")
uno2 = circuits.Uno(c2, onboard_led=False)
c2.flip_flops("5V", "GND", [dict(d="D3", cp="D2", q="Q"), dict(d="T", cp="D2", q="Q2", qn="T")], name="U2")
for q in ("Q", "Q2"):
    c2.resistor(q, "led " + q, 1000, name="R " + q)
    c2.led("led " + q, "GND", color="red", name="LED " + q)
ff = c2["U2"]
uno2.write(2, 0)
uno2.write(3, 0)
uno2.write(2, 1)
print("D 0, clock rises:        Q %d   (it took D)" % ff.held(1))
uno2.write(3, 1)
print("D goes to 1, no rise:    Q %d   (D can do anything between rises)" % ff.held(1))
uno2.write(2, 0)
print("clock falls:             Q %d   (only the rise counts)" % ff.held(1))
uno2.write(2, 1)
print("clock rises:             Q %d   (now it takes the 1)" % ff.held(1))
uno2.write(3, 0)
print("D goes to 0, no rise:    Q %d   (it holds the 1)" % ff.held(1))
print()
print("flip-flop 2, Q-bar into D: it flips at each rise")
flips = []
for k in range(8):
    uno2.write(2, 0)
    uno2.write(2, 1)
    flips.append(str(ff.held(2)))
print("  after each of 8 rises:", " ".join(flips))
print()
print(uno2.now().explain("U2"))
