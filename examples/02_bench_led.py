# An LED on pin 9, with a resistor you can see the numbers of. The code blinks it: half a second on, half off
# (at 60 frames a second, since it counts frames).
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("An LED on pin 9")
uno = circuits.Uno(c)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="red")
bench = circuits.Bench(uno, scope=["D9", "a"])


def setup():
    f.size(960, 600)


def draw():
    uno.write(9, f.frame_count // 30 % 2)       # on for half a second, off for half a second
    bench.update()
    bench.draw()


f.run()
