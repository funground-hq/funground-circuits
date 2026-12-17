# Check a program and its breadboard together: lesson 13's night light on the Uno, with the layout beside its
# document. The program is checked in the circuit's time; the breadboard is checked against the circuit. Then the
# same checks again on a breadboard with a mistake in it: the LED turned round. No window.
#
# Last (FC-S-004i), the program runs on the circuit the breadboard really builds (``as_built=layout``): right, it
# gives the same answers as the document; with the LED one column off, the LED really stays dark.
import json
from pathlib import Path

import funground_circuits as circuits
from funground_circuits import breadboard, checks

HERE = Path(__file__).resolve().parent
document = HERE / "13_checking_a_program.json"


def night_light(board, t):
    board.write(9, 1 if board.analog_read("A0") < 512 else 0)


def check(layout_changes=None, as_built=False):
    c = circuits.Circuit.from_dict(json.loads(document.read_text(encoding="utf-8")))
    layout = breadboard.Layout.load(breadboard.beside(str(document)), c)
    if layout_changes:
        layout_changes(layout)
    expect = [*checks.breadboard(layout), checks.dark("LED1", at=0.5), checks.lit("LED1", at=1.5)]
    return checks.run(c.board, night_light, expect, seconds=2, step=0.01,
                      events=[checks.at(1.0, checks.set_lux("LDR1", 2.0))], as_built=layout if as_built else None)


def led_turned_round(layout):
    layout.parts["LED1"] = {"anode": "d25", "cathode": "d24"}    # as if the file were edited by hand


def led_one_column_off(layout):
    anode, cathode = layout.parts["LED1"]["anode"], layout.parts["LED1"]["cathode"]
    column = int(anode[1:])
    layout.place("LED1", anode="%s%d" % (anode[0], column - 1), cathode=cathode)   # an easy slip, and allowed


if __name__ == "__main__":
    print(check())
    print()
    print(check(led_turned_round))
    print()
    print(check(as_built=True))
    print()
    print(check(led_one_column_off, as_built=True))
