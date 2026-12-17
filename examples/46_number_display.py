# A number display: a counter, a decoder and one seven-segment digit, counting 0 to 9 (CIR-14, lesson 43).
#
#   python examples/46_number_display.py
#
# The 74HC393 counts the falls of pin 2 (lesson 42). Its four outputs are a number in binary; a 74HC4511 turns that
# number into the seven segments that draw it, and the digit shows it. A counter of four bits goes to 15, but a digit
# only shows 0 to 9: an AND gate sees 10 (binary 1010: Q1 and Q3 both HIGH) and resets the counter at once, so it
# counts 0 to 9 and starts again. Three chips, no program logic: the counting is all in the wiring.
import funground_circuits as circuits

c = circuits.Circuit("A number display")
uno = circuits.Uno(c, onboard_led=False)
COUNT = ["b0", "b1", "b2", "b3"]                 # the count in binary, b0 the 1s
c.counter("5V", "GND", "D2", COUNT, mr="ten", name="U1")
c.gates("74hc08", "5V", "GND", [("b1", "b3", "ten")], name="U2")   # 10 = 8 + 2: Q3 and Q1 HIGH together
c.decoder("5V", "GND", COUNT, {s: "U3 " + s for s in "abcdefg"}, name="U3")
for s in "abcdefg":                              # a resistor for each segment, as for any LED
    c.resistor("U3 " + s, "digit " + s, 1000, name="R " + s)
digit = circuits.OneDigitDisplay(c, name="digit", pins={"common": "GND", "dp": "GND"})   # common cathode, no dot


def look():
    """Let 0.25 s pass, so the digit is seen, and draw it."""
    uno.advance(0.25)
    return digit.art().split("\n")


def row(arts, labels):
    """Digits side by side, each with its label under it."""
    for k in range(3):
        print("   ".join(a[k] for a in arts))
    print("   ".join("%-3s" % s for s in labels))


uno.write(2, 1)
arts, labels = [], []
for n in range(13):
    if n:
        uno.write(2, 0)                           # one pulse: the fall counts
        uno.write(2, 1)
    arts.append(look())
    labels.append(str(c["U1"].count(1)))
print("13 pulses, the count under each:")
row(arts, labels)
print("(the 74HC4511 draws its 6 without the top bar and its 9 without the bottom one: read alone, its 6 is a b)")
print()
print(uno.now().explain("U3"))
print(uno.now().explain("digit 1a"))
print()

# Without the AND gate: the counter goes on to 15, and the decoder shows nothing for 10 to 15.
c.remove("U2")
c.resistor("ten", "GND", 10000, name="R ten")    # MR held LOW: never reset
arts, labels = [], []
for n in range(16):
    uno.write(2, 0)
    uno.write(2, 1)
    arts.append(look())
    labels.append(str(c["U1"].count(1)))
print("without the AND gate, the count goes past 9:")
row(arts[-8:], labels[-8:])
print()

# Lamp test: L-bar-T LOW lights every segment, to see that none is broken.
c2 = circuits.Circuit("Lamp test")
uno2 = circuits.Uno(c2, onboard_led=False)
c2.decoder("5V", "GND", ["GND"] * 4, {s: "U1 " + s for s in "abcdefg"}, lt="D4", name="U1")
for s in "abcdefg":
    c2.resistor("U1 " + s, "test " + s, 1000, name="R " + s)
test = circuits.OneDigitDisplay(c2, name="test", pins={"common": "GND", "dp": "GND"})
uno2.write(4, 0)
uno2.advance(0.25)
print("lamp test (L-bar-T LOW):")
print(test.art())
print(uno2.now().explain("U1"))
