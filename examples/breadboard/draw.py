# The first lessons' circuits on a breadboard: each circuit document (NAME.json) has its layout beside it
# (NAME.breadboard.json). This reads both, solves the circuit, does once what the lesson's code does, and writes
# NAME.svg: the breadboard with the LEDs glowing and the volts on every row in use. No window; no funground needed.
#
#     python examples/breadboard/draw.py [folder to write the pictures to]
import json
import sys
from pathlib import Path

import funground_circuits as circuits
from funground_circuits import breadboard

HERE = Path(__file__).resolve().parent
LESSONS = ["01_first_circuit", "02_bench_led", "03_knob_colour", "04_night_light"]


def what_the_code_does(stem, c):
    """The one step of each lesson's draw() that changes the circuit (in memory: the files are not touched)."""
    nano = c.board
    if stem == "02_bench_led":
        nano.write(9, 1)                                       # the blink, caught while the LED is on
    if stem == "04_night_light":
        c["LDR1"].lux = 5                                      # a dark room: about 5 lux
        nano.write(9, 1 if nano.analog_read("A0") < 512 else 0)


def draw(stem, folder):
    document = HERE / (stem + ".json")
    c = circuits.Circuit.from_dict(json.loads(document.read_text(encoding="utf-8")))
    layout = breadboard.Layout.load(breadboard.beside(str(document)), c)
    what_the_code_does(stem, c)
    result = c.board.result if c.board is not None else c.solve()
    path = Path(folder) / (stem + ".svg")
    path.write_text(breadboard.svg(layout, result), encoding="utf-8")
    return path, result


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "."
    for stem in LESSONS:
        path, result = draw(stem, folder)
        leds = [p for p in result.circuit.parts if isinstance(p, circuits.LED) and not getattr(p, "board_part", False)]
        print(path, "·", "; ".join("%s %.1f mA" % (p.name, 1000 * result.amps(p.name)) for p in leds) or "no LED")
