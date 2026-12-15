# Turn the knob on the bench: A0 reads a voltage the solver works out, and the code turns it into a colour.
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("A knob on A0")
nano = circuits.Nano(c)
c.potentiometer("5V", "A0", "GND", ohms=10_000, turn=0.3)
bench = circuits.Bench(nano, scope=["A0"])


def setup():
    f.size(960, 600)


def draw():
    bench.update()
    bench.draw()
    knob = nano.analog_read("A0")             # 0 to 1023, from the circuit, as a real Nano would read it
    f.no_stroke()
    f.fill(f.hsb(knob / 1023 * 360, 80, 95))
    f.circle(320, 470, 40 + knob / 8)
    f.fill(40)
    f.text_size(16)
    f.text("A0 reads " + str(knob), 40, 470)


f.run()
