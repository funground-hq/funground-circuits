# Learner ladder, 3 days, day 1 (FC-S-020): a night light that fades in as the room gets darker.
#
#   python examples/ladder/night_light_fade.py
#
# Drag the light sensor's slider from bright to dark. Below the line (A0 reads 512, about 10 lux) the LED fades in:
# the darker, the brighter, by PWM on pin 9 (lesson 10). Every number on the bench is simulated.
import os
import sys

import funground as f
import funground_circuits as circuits

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from night_light import ORIGINAL, build, fade_level   # noqa: E402

circuit, nano = build(lux=300)
bench = circuits.Bench(nano, scope=["A0", "a"])


def setup():
    f.size(960, 600)


def draw():
    reading = nano.analog_read("A0")
    level = fade_level(reading, ORIGINAL["dark"])
    nano.analog_write(9, level)
    bench.update()
    bench.draw()
    f.fill(40)
    f.text_size(16)
    f.text("A0 reads %d, so analog_write(9, %d): %s (simulated)"
           % (reading, level, "off" if level == 0 else "on %d %% of the time" % round(level / 255 * 100)), 40, 470)


f.run()
