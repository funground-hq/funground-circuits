# Mistakes on purpose (lesson 7, FC-S-004j): three classic breadboard mistakes, made on purpose on lesson 13's night
# light, and the program run on the circuit each breadboard really builds. The breadboard refuses each of them as a
# slip; ``on_purpose=True`` makes it anyway, so you can see what it would do. No window, and no board was harmed.
import json
from pathlib import Path

import funground_circuits as circuits
from funground_circuits import breadboard, checks

HERE = Path(__file__).resolve().parent
document = HERE / "13_checking_a_program.json"


def night_light(board, t):
    board.write(9, 1 if board.analog_read("A0") < 512 else 0)


def led_turned_round(layout):
    layout.place("LED1", anode="d25", cathode="d24", on_purpose=True)


def resistor_in_one_column(layout):
    layout.place("R2", "c20", "b20", on_purpose=True)       # both legs in column 20: it joins nothing to nothing


def wire_across_the_rails(layout):
    layout.wire("T+3", "T-3", on_purpose=True)              # 5V straight to GND


MISTAKES = {"An LED turned round": led_turned_round, "A resistor with both legs in one column": resistor_in_one_column,
            "A wire across the rails": wire_across_the_rails}


def try_mistake(make):
    c = circuits.Circuit.from_dict(json.loads(document.read_text(encoding="utf-8")))
    layout = breadboard.Layout.load(breadboard.beside(str(document)), c)
    try:
        make(as_a_slip(c))
        refusal = "(it was taken)"
    except breadboard.PlacementError as refused:              # the slip, as the breadboard refuses it
        refusal = str(refused)
    make(layout)                                               # and on purpose
    report = checks.run(c.board, night_light, [checks.lit("LED1", at=1.5)], seconds=2, step=0.01,
                        events=[checks.at(1.0, checks.set_lux("LDR1", 2.0))], as_built=layout)
    seen = [str(q) for q in report.built.circuit.board.now().problems if q.kind in ("reversed", "open",
                                                                                     "over_rating", "short")]
    return refusal, report, seen


def as_a_slip(c):
    """The same layout, with ``on_purpose`` taken away from its place and wire: the mistake made as a slip."""
    layout = breadboard.Layout.load(breadboard.beside(str(document)), c)
    real_place, real_wire = layout.place, layout.wire
    layout.place = lambda *a, on_purpose=False, **k: real_place(*a, **k)
    layout.wire = lambda *a, on_purpose=False: real_wire(*a)
    return layout


if __name__ == "__main__":
    for title, make in MISTAKES.items():
        refusal, report, seen = try_mistake(make)
        print("== %s ==" % title)
        print("As a slip, the breadboard refuses it:", refusal)
        print("On purpose, the program runs on what it builds:")
        print(report)
        for line in seen:
            print("  The circuit says:", line)
        print()
