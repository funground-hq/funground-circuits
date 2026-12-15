# A capacitor charging and emptying. Pin 9 switches every two seconds; the scope shows the curve, not a jump.
# The time constant is R x C = 10,000 ohms x 100 microfarads = 1 second.
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("Charging a capacitor")
nano = circuits.Nano(c)
c.resistor("D9", "A0", 10_000)
c.capacitor("A0", "GND", 100e-6)
bench = circuits.Bench(nano, scope=["D9", "A0"], scope_seconds=8)


def setup():
    f.size(960, 600)


def draw():
    nano.write(9, int(c.time // 2) % 2 == 0)  # the circuit's own clock, not the frame count
    bench.update()
    bench.draw()


f.run()
