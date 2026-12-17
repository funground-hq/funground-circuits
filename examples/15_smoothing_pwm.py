# Smoothing PWM into a steady voltage: an RC filter (lesson 14). Pin 9 switches 490 times a second; a 10 kilohm
# resistor and a 10 microfarad capacitor average it. Turn the knob to change the PWM level and watch "out" glide to
# its new voltage: about 63 % of the way in one time constant, tau = R x C = 0.1 s, which the scope's grid of 100 ms
# divisions makes easy to see. Try a 100 microfarad capacitor: smoother, but ten times slower to follow the knob.
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("Smoothing PWM")
nano = circuits.Nano(c)
c.potentiometer("5V", "A0", "GND", ohms=10_000, turn=0.5)
c.resistor("D9", "out", 10_000)
c.capacitor("out", "GND", 10e-6)
bench = circuits.Bench(nano, scope=["out"], scope_time_base=0.1, voltmeter=("out", "GND"))


def setup():
    f.size(960, 600)


def draw():
    level = nano.analog_read("A0") // 4      # 0 to 255
    nano.analog_write(9, level)
    bench.update()
    bench.draw()
    tau = bench.result.time_constants()[0].seconds
    f.fill(40)
    f.text_size(16)
    f.text("analog_write(9, %d): out heads for 5 V x %d / 255 = %.2f V.  tau = R x C = %.2f s"
           % (level, level, 5 * level / 255, tau), 40, 470)


f.run()
