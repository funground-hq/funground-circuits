# A night light: a light sensor and a resistor make a voltage on A0; when it is dark, the code lights the LED.
# Slide the light sensor's light on the bench and watch the code decide.
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("Night light")
nano = circuits.Nano(c)
c.light_sensor("5V", "A0", lux=300)          # more light, less resistance, higher A0
c.resistor("A0", "GND", 10_000)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="yellow")
DARK = 512                                     # about 10 lux: the sensor is 10 kilohms, so A0 is half of 5 V
bench = circuits.Bench(nano, scope={"A0": DARK, "a": None})     # a dict adds a dashed limit line to the chart


def setup():
    f.size(960, 600)


def draw():
    light = nano.analog_read("A0")
    nano.write(9, 1 if light < DARK else 0)
    bench.update()
    bench.draw()
    f.fill(40)
    f.text_size(16)
    f.text("A0 reads %d: %s" % (light, "dark, so the light is on" if light < DARK else "light enough"), 40, 470)


f.run()
