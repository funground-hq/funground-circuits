# A button that bounces, and a 74HC14 that cleans it up (FC-S-063, lesson 44).
#
#   python examples/47_debounce.py
#
# A push button's metal contacts spring apart and together a few times each time it is pressed or let go: it
# bounces, for a few milliseconds. A person never sees it, but a counter does: every bounce is another fall on its
# clock. Part 1 watches a bounce and counts five presses with the button straight on a 74HC393's clock.
# Part 2 puts a resistor and a capacitor (an RC) after the button, so the voltage changes slowly, and a 74HC14
# Schmitt-trigger inverter turns that slow change into one clean edge. Five presses count five.
import funground_circuits as circuits

BOUNCE_MS = 5                                  # typical: most switches stop bouncing within a few milliseconds


def build(debounced):
    c = circuits.Circuit("Debounce" if debounced else "A bouncing button")
    uno = circuits.Uno(c, onboard_led=False)
    c.resistor("5V", "N", 10000, name="R1")              # pull-up: the button's end is HIGH until it is pressed
    c.button("N", "GND", name="BTN", bounce_ms=BOUNCE_MS)
    clock = "N"
    if debounced:
        c.resistor("N", "C", 10000, name="R2")           # the RC: C follows N slowly (R2 x C1 = 10 ms)
        c.capacitor("C", "GND", 1e-6, name="C1")
        c.schmitt("5V", "GND", [("C", "X"), ("X", "CLK")], name="U2")   # two inverters: clean, then the right way up
        clock = "CLK"
    c.counter("5V", "GND", clock, [], mr="D3", second=("%s.1Q3" % "U1", [], "D3"), name="U1")   # 8 bits
    uno.write(3, 1)                                      # reset both counters, then let them count
    uno.advance(0.1)
    uno.write(3, 0)
    return c, uno


def count(c):
    return c["U1"].count(2) * 16 + c["U1"].count(1)


def trace(c, uno, net, ms, every_ms=0.25, high=None, low=None):
    """A net's voltage over the next ``ms`` milliseconds, as a row of characters: one per ``every_ms``."""
    row = ""
    for _ in range(int(ms / every_ms)):
        uno.advance(every_ms / 1000.0)
        v = uno.now().v(net)
        if high is None:
            row += "‾" if v > 2.5 else "_"
        else:
            row += "‾" if v >= high else "_" if v <= low else "-"
    return row


# Part 1: what a bounce looks like, and what it does to a counter.
c, uno = build(debounced=False)
c["BTN"].closed = True
print("N after a press, every 0.1 ms (‾ HIGH, _ LOW):")
print("  " + trace(c, uno, "N", 6, 0.1))
c["BTN"].closed = False
print("N after letting go:")
print("  " + trace(c, uno, "N", 6, 0.1))
c, uno = build(debounced=False)
for _ in range(5):
    c["BTN"].closed = True
    uno.advance(0.05)
    c["BTN"].closed = False
    uno.advance(0.05)
print("five presses, the button straight on the counter: it counted %d" % count(c))
print()

# Part 2: the RC and the 74HC14.
c, uno = build(debounced=True)
c["BTN"].closed = True
volts = c["U2"].thresholds
print("C after a press, every 1 ms (‾ above %.2f V, _ below %.2f V, - in between):" % (5 * volts[0], 5 * volts[1]))
print("  " + trace(c, uno, "C", 40, 1.0, 5 * volts[0], 5 * volts[1]))
c["BTN"].closed = False
uno.advance(0.1)
c, uno = build(debounced=True)
for _ in range(5):
    c["BTN"].closed = True
    uno.advance(0.05)
    c["BTN"].closed = False
    uno.advance(0.05)
print("five presses through the RC and the 74HC14: it counted %d" % count(c))
print()
print(uno.now().explain("U2"))
