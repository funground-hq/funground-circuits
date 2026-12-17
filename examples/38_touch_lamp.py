# A touch lamp from a square of foil (FC-S-056): the foil on pin 2, a 1 megohm resistor from pin 4 to pin 2, and the
# Uno's L light on pin 13. Hold the mouse on the foil's card to touch it.
#
# The sketch times the resistor charging the foil, as the CapacitiveSensor library does. It takes the first reading,
# untouched, as its baseline, and calls anything over three times that a touch.
#
# On a real board this sketch's firmware side is not there yet: fg_link has no command for touch sensing (DEV-28).
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("A touch lamp")
uno = circuits.Uno(c)
c.resistor("D4", "D2", 1_000_000, name="R send")
foil = c.touch_plate("D2", name="foil")
uno.sync()
uno.write(13, 0)                                        # the lamp: the L light, off to start
bench = circuits.Bench(uno)

baseline = uno.capacitive_sense(4, 2, samples=30)       # untouched: about 630 µs
reading = baseline


def setup():
    f.size(960, 600)


def draw():
    global reading
    bench.update()
    reading = uno.capacitive_sense(4, 2, samples=30)
    uno.write(13, reading > 3 * baseline)
    bench.draw()
    f.fill(40)
    f.text_size(24)
    f.text("reading %d µs (untouched %d) · lamp %s" % (reading, baseline, "on" if reading > 3 * baseline else "off"),
           40, 470)


f.run()
