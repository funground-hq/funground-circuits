# A capacitor charging and emptying. Pin 9 switches every two seconds; the scope shows the curve, not a jump.
# The time constant is R x C = 10,000 ohms x 100 microfarads = 1 second.
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("Charging a capacitor")
nano = circuits.Nano(c)
c.resistor("D9", "A0", 10_000)
c.capacitor("A0", "GND", 100e-6)
# The voltmeter starts across R1 (D9 to A0); click its card to move its leads. Point at the scope to read a moment;
# click there to leave a marker, then point one time constant later: A0 has climbed about 63 % of the way.
bench = circuits.Bench(nano, scope=["D9", "A0"], scope_seconds=8, voltmeter=("D9", "A0"))


def setup():
    f.size(960, 600)


def draw():
    nano.write(9, int(c.time // 2) % 2 == 0)  # the circuit's own clock, not the frame count
    bench.update()
    bench.draw()


f.run()
