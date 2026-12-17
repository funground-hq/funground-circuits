# Minutes and seconds on a four-digit seven-segment display, multiplexed (FC-S-058): segments a to g and the dot on
# pins 2 to 9, each through 1.2 kilohms; the four digits' common cathodes on pins 10 to 13. A switch from A0 to ground
# makes the sketch wait 10 ms on each digit instead of 4: click it and the display flickers.
#
# Twelve pins reach 32 lights because only one digit is on at a time. Each frame the sketch lights the four digits in
# turn, waiting on each (``uno.advance`` is the circuit's own time going on, as ``delay`` is on a real board). The card
# shows each segment as bright as its average current, and how many times a second each digit comes on.
#
# On a real board this sketch's firmware side is not there yet: fg_link has no command for driving a multiplexed
# display (DEV-28).
import funground as f
import funground_circuits as circuits
from funground_circuits.display import pattern

SEGMENT_PINS = {"a": 2, "b": 3, "c": 4, "d": 5, "e": 6, "f": 7, "g": 8, "dp": 9}
DIGIT_PINS = [10, 11, 12, 13]                           # digit 1 (left) to digit 4 (right)

c = circuits.Circuit("Minutes and seconds on four digits")
uno = circuits.Uno(c)
for s, n in SEGMENT_PINS.items():
    c.resistor("D%d" % n, "display " + s, 1200, name="R " + s)
display = circuits.FourDigitDisplay(c, pins={str(k + 1): "D%d" % n for k, n in enumerate(DIGIT_PINS)})
c.switch("A0", "GND", name="slow")
uno.mode("A0", "input_pullup")
for n in DIGIT_PINS:
    uno.write(n, 1)                                     # common cathode: a digit pin HIGH keeps that digit dark
bench = circuits.Bench(uno, columns=5)


def setup():
    f.size(1280, 760)


def show(text, wait):
    """Light each digit in turn: every digit off, the next pattern on the segment pins, that digit on, wait."""
    for k, ch in enumerate(text):
        for n in DIGIT_PINS:
            uno.write(n, 1)
        on = pattern(ch)
        for s, n in SEGMENT_PINS.items():
            uno.write(n, s in on or (s == "dp" and k == 1))   # the dot after digit 2: minutes.seconds
        uno.write(DIGIT_PINS[k], 0)
        uno.advance(wait)


def draw():
    wait = 0.010 if uno.digital_read("A0") == 0 else 0.004
    seconds = int(c.time)                               # the circuit's own time, whole seconds
    show("%02d%02d" % (seconds // 60 % 100, seconds % 60), wait)
    bench.update(0)                                     # the sketch moved the circuit's time on itself
    bench.draw()
    f.fill(40)
    f.text_size(14)
    f.text(display.describe(), 16, 744)


f.run()
