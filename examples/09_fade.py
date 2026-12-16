# Dimming an LED with PWM. Turn the knob: A0 reads 0 to 1023, the code turns that into 0 to 255 for analog_write,
# and pin 9 switches on and off 490 times a second, on for that share of each period. The LED's card shows its
# average current: what your eye sees as brightness.
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("Dimming an LED with PWM")
nano = circuits.Nano(c)
c.potentiometer("5V", "A0", "GND", ohms=10_000, turn=0.25)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="green")
bench = circuits.Bench(nano, scope=["A0"])


def setup():
    f.size(960, 600)


def draw():
    knob = nano.analog_read("A0")             # 0 to 1023
    level = knob // 4                         # 0 to 255, as Arduino's analogWrite takes
    nano.analog_write(9, level)
    bench.update()
    bench.draw()
    f.fill(40)
    f.text_size(16)
    f.text("A0 reads %d, so analog_write(9, %d): on %d %% of the time" % (knob, level, round(level / 255 * 100)),
           40, 470)


f.run()
