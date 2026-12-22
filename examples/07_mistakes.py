# Three mistakes on one bench, found from the solved circuit: an LED with no resistor, an LED the wrong way round,
# and a wire left loose. Point at each card to read why.
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("What went wrong?")
uno = circuits.Uno(c, onboard_led=False)
c.led("D9", "GND", color="red", name="no resistor")
c.resistor("D10", "b", 220)
c.led("GND", "b", color="green", name="backwards")
c.resistor("D11", "loose", 220, name="loose wire")
uno.write(9, 1)
uno.write(10, 1)
uno.write(11, 1)
bench = circuits.Bench(uno)


def setup():
    f.size(960, 600)


def draw():
    bench.update()
    bench.draw()


f.run()
