# The night light, live on a breadboard: the bench draws the parts where 04_night_light.breadboard.json puts them,
# glowing and metered from the same live answer as its cards. Slide the light sensor's card (point at LDR1 on the
# breadboard first) and watch the code decide. B switches to the cards and back.
import json
from pathlib import Path

import funground as f
import funground_circuits as circuits
from funground_circuits import breadboard

HERE = Path(__file__).resolve().parent
document = HERE / "04_night_light.json"
c = circuits.Circuit.from_dict(json.loads(document.read_text(encoding="utf-8")))
nano = c.board
layout = breadboard.Layout.load(breadboard.beside(str(document)), c)
bench = circuits.Bench(nano, scope=["A0", "a"], breadboard=layout)
bench.selected = c["LDR1"]                     # its card, with the light slider, is under the board from the start

DARK = 512                                     # as lesson 4: about 10 lux, where A0 is half of 5 V


def setup():
    f.size(960, 600)


def draw():
    light = nano.analog_read("A0")
    nano.write(9, 1 if light < DARK else 0)
    bench.update()
    bench.draw()


f.run()
