"""FC-S-004f: breadboard checks in checks.run. A layout that does not match the circuit, or is not finished, is a
failed check with its reasons as explain() lines, never an exception. Pure Python: Pyodide runs these too."""
from __future__ import annotations

import funground_circuits as fc
from funground_circuits import breadboard as bb
from funground_circuits import checks


def night_light(lux=2.0):
    c = fc.Circuit("Night light")
    uno = fc.Uno(c)
    c.light_sensor("5V", "A0", lux=lux)
    c.resistor("A0", "GND", 10000)
    c.resistor("D9", "a", 220)
    c.led("a", "GND", color="yellow")
    layout = bb.Layout(c)
    layout.place("LDR1", "c5", "c8").place("R1", "d8", "d12").place("R2", "c20", "c24").place("LED1", "d24", "d25")
    for a, b in [("pin:5V", "T+1"), ("pin:GND", "T-1"), ("T+5", "a5"), ("a12", "T-12"), ("pin:A0", "a8"),
                 ("pin:D9", "a20"), ("a25", "T-25")]:
        layout.wire(a, b)
    return c, uno, layout


def program(board, t):
    board.write(9, 1 if board.analog_read("A0") < 512 else 0)


def run(uno, layout, *more):
    return checks.run(uno, program, [*checks.breadboard(layout), *more], seconds=0.01)


def outcome(report, name):
    return next(o for o in report.outcomes if o.check.name == name)


MATCHES = "the breadboard matches the circuit"
PLACED = "every part is on the breadboard and every join is made"


def test_a_right_breadboard_passes_beside_the_program_s_checks():
    c, uno, layout = night_light()
    report = run(uno, layout, checks.lit("LED1", at=0.005))
    assert report.passed, str(report)
    assert outcome(report, MATCHES).detail.startswith("yes")
    assert outcome(report, PLACED).explain() == "PASS  " + PLACED + ": yes"
    assert "All 3 checks passed" in str(report)


def test_a_rewired_circuit_makes_the_layout_fail_with_reasons_not_an_exception():
    c, uno, layout = night_light()
    c["LED1"].nodes = ("GND", "a")                          # the circuit now has the LED the other way round
    report = run(uno, layout)
    o = outcome(report, MATCHES)
    assert not o.passed and o.time is None
    assert "joins what the circuit does not" in o.detail
    assert any("LED1's anode leg (d24)" in line and "different nets" in line for line in o.lines)
    text = str(report)
    assert "      - " in text and "First failure: " + MATCHES in text


def test_an_unfinished_breadboard_fails_all_placed_and_still_matches():
    c, uno, layout = night_light()
    layout.lift("LED1").unwire("a12", "T-12")
    report = run(uno, layout)
    assert outcome(report, MATCHES).passed
    o = outcome(report, PLACED)
    assert not o.passed and o.detail == "the breadboard is not finished"
    assert o.lines[0] == "not placed yet: LED1"
    assert any(line.startswith("net GND is in places not joined yet") for line in o.lines)
    assert o.explain().splitlines()[1] == "      - not placed yet: LED1"


def test_a_layout_for_another_circuit_or_one_too_broken_to_read_is_a_failure():
    _c, uno, _layout = night_light()
    _other, _uno2, other_layout = night_light()
    o = outcome(run(uno, other_layout), MATCHES)
    assert not o.passed and o.detail == "the layout is for another circuit"
    _c, uno, layout = night_light()
    layout.parts["R1"] = {"a": "z99", "b": "d12"}            # a hand-edited layout, never checked
    report = run(uno, layout)
    o = outcome(report, MATCHES)
    assert not o.passed and o.detail == "the layout cannot be read" and "z99" in o.lines[0]


def test_a_timed_failure_still_comes_first():
    c, uno, layout = night_light(lux=300.0)                  # light: the code keeps the LED off
    layout.lift("LED1")
    report = run(uno, layout, checks.lit("LED1", at=0.005))
    assert [o.check.name for o in report.failures] == ["LED1 is lit at 0.005 s", PLACED]
    assert report.first_failure.check.name == "LED1 is lit at 0.005 s"


def test_the_example_checks_a_program_and_its_breadboard_together():
    import runpy
    from pathlib import Path
    example = Path(__file__).resolve().parent.parent / "examples" / "breadboard" / "check_night_light.py"
    if not example.exists():                                 # Pyodide's copy has the package and tests only
        return
    ns = runpy.run_path(str(example))
    good, bad = ns["check"](), ns["check"](ns["led_turned_round"])
    assert good.passed
    assert [o.check.name for o in bad.failures] == [MATCHES, PLACED]
    assert bad.first_failure.check.name == MATCHES and "column 24" in bad.first_failure.explain()
    assert all(o.passed for o in bad.outcomes if o.check.name.startswith("LED1"))   # the program is still right
