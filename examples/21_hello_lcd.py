# Hello on a 16x2 display: a compiled Arduino sketch talks to an I2C LCD on an Uno (FC-S-038).
#
#   python examples/21_hello_lcd.py
#
# The sketch is tests/firmware/arduino/hello_lcd.ino, compiled for a real Uno (its .hex is beside it). It runs on
# Repath's simulated ATmega328P, which sends its I2C messages to the display. Then the three wiring mistakes learners
# make most: the wrong address, SDA and SCL swapped, and too many modules each with its own pull-ups.
from pathlib import Path

import funground_circuits as circuits
from funground_circuits import firmware

SKETCH = (Path(__file__).resolve().parents[1] / "tests" / "firmware" / "arduino" / "hello_lcd.hex").read_text()


def try_it(title, sda="A4", scl="A5", address=0x27, modules=1, note=None):
    c = circuits.Circuit(title)
    circuits.Uno(c)
    for k in range(modules):
        c.i2c_lcd("5V", "GND", sda, scl, address=address if k == 0 else 0x20 + k, name="LCD%d" % (k + 1))
    run = firmware.run(c, SKETCH, 0.3)          # 0.3 s of the chip's time
    print(title)
    print(run.lcd("LCD1"))
    print("pin 13's light:", "on (every message answered)" if run.v("L") > 1.5 else "off")
    for problem in run.problems:
        print("  !", problem)
    if note:
        print("  ", note)
    print()


try_it("Wired as the module's label says: VCC to 5V, GND, SDA to A4, SCL to A5")
try_it("The display is at 0x3F, but the sketch sends to 0x27", address=0x3F)
try_it("SDA and SCL swapped", sda="A5", scl="A4")
try_it("Four displays, each with its own 4.7 kΩ pull-ups", modules=4,
       note="The screen still fills here: the simulation sends whole messages, not the voltages on the wires. "
            "On a real bus a LOW this weak may be misread.")
