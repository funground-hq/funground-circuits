"""FC-S-004i: a program run on the circuit the breadboard really builds. A layout that matches the document builds
the same circuit, so the run gives the same answers; a wrongly built one shows the real mistake. Pure Python: Pyodide
runs these too (the lesson files, where they are not copied, are skipped)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

import funground_circuits as fc
from funground_circuits import breadboard as bb
from funground_circuits import checks
from funground_circuits import parts as P

LESSONS = Path(__file__).resolve().parent.parent / "examples" / "breadboard"
DOCUMENTS = sorted(p for p in LESSONS.glob("*.json") if not p.name.endswith(".breadboard.json")) \
    if LESSONS.exists() else []


def same(a, b):
    """Two reports alike: the same keys, numbers equal to one part in 10^9 (a bigger circuit's nets can be solved in
    another order, which moves the last digits), anything else equal."""
    if set(a) != set(b):
        return False
    return all(math.isclose(a[k], b[k], rel_tol=1e-9, abs_tol=1e-15)
               if isinstance(a[k], float) and isinstance(b[k], float) else a[k] == b[k] for k in a)


def lesson(document):
    """A lesson's circuit from its document; skipped on the native engine if only Repath solves one of its parts."""
    try:
        return fc.Circuit.from_dict(json.loads(document.read_text(encoding="utf-8")))
    except ValueError as e:
        if "repath engine only" in str(e):
            pytest.skip("%s has a part only Repath solves" % document.name)
        raise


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


EXPECT = [lambda: checks.lit("LED1", at=0.03), lambda: checks.amps("R2", 0.010, 0.020, at=0.03),
          lambda: checks.high("D9", at=0.03)]


def run(uno, layout=None, events=(), more=()):
    return checks.run(uno, program, [e() for e in EXPECT] + list(more), seconds=0.1, step=0.01, events=events,
                      as_built=layout)


def lines(report):
    return [o.explain() for o in report.outcomes]


# --- a breadboard that matches: the same circuit, the same answers ----------------------------------------------------

def test_a_matching_breadboard_builds_the_document_s_circuit_exactly():
    c, uno, layout = night_light()
    uno.now()                                           # its pins are made at its first solve, as the built one's
    built = bb.build(layout)
    assert built.same and built.differences() == []
    b = built.circuit
    assert b is not c and type(b.board) is type(uno)
    assert [(p.name, p.kind, p.nodes, p.params()) for p in b.parts] == [(p.name, p.kind, p.nodes, p.params())
                                                                          for p in c.parts]


def test_a_matching_breadboard_s_run_gives_identical_results():
    c, uno, layout = night_light()
    dark = [checks.dark("LED1", at=0.08)]
    on_board = run(uno, layout, events=[checks.at(0.05, checks.set_lux("LDR1", 300.0))], more=dark)
    c2, uno2, _ = night_light()
    on_document = run(uno2, events=[checks.at(0.05, checks.set_lux("LDR1", 300.0))], more=dark)
    assert lines(on_board) == lines(on_document) and on_board.passed
    assert on_board.built.same and on_document.built is None
    assert str(on_board).startswith("Run on the circuit the breadboard builds: the same as the document's.")
    a, b = uno2.now(), on_board.built.circuit.board.now()
    for p in c2.parts:                                  # every part's every reading, to the last bit
        assert same(P.report(p, a.solution), P.report(on_board.built.circuit[p.name], b.solution)), p.name


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda p: p.stem)
def test_every_lesson_s_breadboard_builds_its_document_s_circuit(document):
    c = lesson(document)
    built = bb.build(bb.Layout.load(bb.beside(str(document)), c))
    assert built.same, built.differences()
    assert [(p.name, p.nodes) for p in built.circuit.parts] == [(p.name, p.nodes) for p in c.parts]
    a, b = c.now(), built.circuit.now()
    assert a.ok == b.ok and [str(q) for q in a.problems] == [str(q) for q in b.problems]
    for p in c.parts:
        if p.kind != "pin" and a.ok:
            assert same(P.report(p, a.solution), P.report(built.circuit[p.name], b.solution)), p.name


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda p: p.stem)
def test_every_lesson_s_built_circuit_steps_through_time_as_the_document_does(document):
    c = lesson(document)
    if c.board is None:
        pytest.skip("no board to drive")
    built = bb.build(bb.Layout.load(bb.beside(str(document)), c)).circuit
    for k in range(6):                                  # the same writes, the same steps, on both
        for board in (c.board, built.board):
            board.write(9, k % 2)
            board.write(13, (k // 2) % 2)
            board.advance(0.004)
        a, b = c.board.result, built.board.result
        assert a.ok == b.ok
        for p in c.parts:
            if a.ok:
                assert same(P.report(p, a.solution), P.report(built[p.name], b.solution)), (k, p.name)


# --- a breadboard built wrong: the run shows the real mistake ---------------------------------------------------------

def test_an_led_one_column_off_stays_dark_in_the_built_run():
    c, uno, layout = night_light()
    layout.place("LED1", "d26", "d25")                  # its anode one column past R2's end: nothing joins them
    assert layout._clashes() == []                      # not a clash, only a gap: the breadboard takes it
    report = run(uno, layout)
    assert not report.passed
    failed = {o.check.name for o in report.failures}
    assert any("LED1" in n and "lit" in n for n in failed) and any("R2" in n for n in failed)
    assert "net a is in 2 pieces the breadboard does not join" in str(report)
    assert "not the document's:" in str(report)
    assert run(night_light()[1]).passed                 # the document's circuit lights it
    problems = [str(q) for q in report.built.circuit.board.now().problems]
    assert any("LED1 (net a at column 26, a–e)" in q for q in problems)


def test_an_led_turned_round_on_the_breadboard_is_reversed_in_the_built_run():
    c, uno, layout = night_light()
    layout.parts["LED1"] = {"anode": "d25", "cathode": "d24"}   # as if the file were edited by hand
    report = run(uno, layout)
    lit = next(o for o in report.outcomes if o.check.name.startswith("LED1"))
    assert not lit.passed
    built = report.built
    assert built.joined and "puts legs the document has on" in "\n".join(built.differences())
    assert built.circuit["LED1"].nodes == ("GND", "a")


def test_a_pin_not_wired_leaves_its_net_on_a_strip_of_its_own():
    c, uno, layout = night_light()
    layout.unwire("pin:D9", "a20")
    built = bb.build(layout)
    assert built.renamed == {"D9": "D9 at column 20, a–e"} and built.circuit["R2"].nodes[0] == "D9 at column 20, a–e"
    assert "not joined to the board's D9 pin" in built.differences()[0]
    report = run(uno, layout)
    assert not report.passed and any(o.check.name.startswith("D9") and o.passed for o in report.outcomes)


def test_a_part_off_the_breadboard_is_left_out_and_a_loose_leg_is_joined_to_nothing():
    c, uno, layout = night_light()
    layout.lift("R1")
    layout.parts["LED1"] = {"anode": "d24"}
    built = bb.build(layout)
    assert built.left_out == ["R1"] and built.off_board == [("LED1", "cathode")]
    assert "R1" not in [p.name for p in built.circuit.parts]
    assert built.circuit["LED1"].nodes[1] == "LED1 cathode, off the breadboard"
    assert built.circuit["LDR1"].nodes == ("5V", "A0")
    assert "R1 is not on the breadboard" in built.differences()[0]


def test_two_of_the_board_s_pins_joined_on_the_breadboard_are_joined_in_the_built_circuit():
    c, uno, layout = night_light()
    layout.wires.append(("pin:D10", "b20"))             # into R2's column too, beside D9's wire
    built = bb.build(layout)
    join = built.circuit["breadboard join D9-D10"] if "breadboard join D10-D9" in [p.name for p in
                                                                                   built.circuit.parts] else None
    join = join or built.circuit["breadboard join D9-D10"]
    assert join.ohms == bb.JOIN_OHMS and set(join.nodes) == {"D9", "D10"}


def test_the_built_circuit_has_its_own_board_set_as_the_document_s_is_now():
    c, uno, layout = night_light()
    uno.write(9, 1)
    built = bb.build(layout)
    assert built.circuit.board is not uno and built.circuit.board.pin("D9").level == 1
    assert built.circuit.board.now().part("LED1")["amps"] == pytest.approx(uno.now().part("LED1")["amps"])
    assert c["LED1"].nodes == ("a", "GND")              # the document is never changed


def test_a_layout_for_another_circuit_is_refused():
    c, uno, layout = night_light()
    other, uno2, _ = night_light()
    with pytest.raises(ValueError, match="the layout is for"):
        checks.run(uno2, program, [], seconds=0.01, as_built=layout)


def test_the_breadboard_checks_judge_the_layout_on_a_built_run():
    c, uno, layout = night_light()
    report = checks.run(uno, program, checks.breadboard(layout), seconds=0.01, as_built=layout)
    assert report.passed, str(report)


def test_the_example_runs_the_program_on_the_built_breadboard():
    import runpy
    example = LESSONS / "check_night_light.py"
    if not example.exists():                                 # Pyodide's copy has the package and tests only
        return
    ns = runpy.run_path(str(example))
    right, off = ns["check"](as_built=True), ns["check"](ns["led_one_column_off"], as_built=True)
    assert right.passed and right.built.same
    assert [o.check.name for o in off.failures] == ["LED1 is lit at 1.5 s", "every part is on the breadboard and "
                                                                           "every join is made"]
    assert "net a is in 2 pieces" in str(off) and "(LED1 anode)" in str(off)
