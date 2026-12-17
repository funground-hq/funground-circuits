"""FC-S-004j: a mistake made on purpose on the breadboard (lesson 7). place() and wire() still refuse a join the
circuit does not make; on_purpose=True makes it anyway, keeps it in the file, and the built run shows what it does.
Pure Python: Pyodide runs these too."""
from __future__ import annotations

import json

import pytest

from funground_circuits import breadboard as bb
from funground_circuits import checks
from test_built_breadboard import night_light, program


def problems(built, kind):
    return [q for q in built.circuit.board.now().problems if q.kind == kind]


def test_a_join_the_circuit_does_not_make_is_still_refused_by_default():
    c, uno, layout = night_light()
    with pytest.raises(bb.PlacementError, match="Move one of them"):
        layout.place("LED1", "d25", "d24")
    with pytest.raises(bb.PlacementError, match="5V and GND"):
        layout.wire("T+3", "T-3")                      # the 5V and GND rails: two of the board's pins joined
    assert layout.on_purpose == set() and layout.mistakes() == []
    layout.wire("T+3", "T-3", on_purpose=True)
    assert "the board's GND and 5V pins are joined on the breadboard (through wires): a short. Made on purpose." \
        in layout.mistakes()


def test_an_led_turned_round_on_purpose_is_reversed_in_the_built_run():
    c, uno, layout = night_light()
    layout.place("LED1", "d25", "d24", on_purpose=True)
    assert layout.on_purpose == {"LED1"} and len(layout.mistakes()) == 2
    assert all(m.endswith("Made on purpose.") for m in layout.mistakes())
    layout.check()                                     # a mistake made on purpose is not refused
    report = checks.run(uno, program, [*checks.breadboard(layout), checks.lit("LED1", at=0.05)], seconds=0.1,
                        step=0.01, as_built=layout)
    by_name = {o.check.name: o for o in report.outcomes}
    assert not by_name["LED1 is lit at 0.05 s"].passed
    assert by_name["the breadboard matches the circuit"].detail.endswith("(all made on purpose)")
    built = report.built
    assert built.circuit["LED1"].nodes == ("GND", "a")
    [reversed_] = problems(built, "reversed")
    assert reversed_.part == "LED1" and "reverse biased" in str(reversed_)
    assert "in column 24, a–e, the breadboard puts legs the document has on GND and a together" in str(report)


def test_a_short_across_the_rails_on_purpose_overloads_the_supply():
    c, uno, layout = night_light()
    layout.wire("T+3", "T-3", on_purpose=True)
    built = bb.build(layout)
    assert "wires join the board's GND and 5V pins on the breadboard: a short" in built.differences()[0]
    first = built.circuit.board.now().problems[0]      # a learner reads "short" first
    assert first.kind == "short" and first.part == "5V supply" and "is shorted" in str(first)
    [over] = [q for q in problems(built, "over_rating") if q.part == "5V supply"]
    assert "more than the 500 mA it is rated for" in str(over)
    assert not [q for q in problems(built, "over_rating") if q.part.startswith("breadboard join")]   # a wire


def test_a_resistor_in_one_strip_on_purpose_is_shorted_out():
    c, uno, layout = night_light()
    layout.place("R2", "c20", "b20", on_purpose=True)  # both legs in column 20: the resistor does nothing
    uno.write(9, 1)
    built = bb.build(layout)
    assert built.circuit["R2"].nodes == ("D9", "D9")
    assert [q.part for q in problems(built, "open")] == ["LED1"]


def test_on_purpose_is_kept_in_the_file_and_a_file_without_it_is_refused():
    c, uno, layout = night_light()
    layout.place("LED1", "d25", "d24", on_purpose=True).wire("T+3", "T-3", on_purpose=True)
    data = json.loads(layout.to_json())
    assert data["on_purpose"] == {"parts": ["LED1"], "wires": [["T+3", "T-3"]]}
    back = bb.Layout.from_dict(data, c)
    assert back.on_purpose == layout.on_purpose and back.mistakes() == layout.mistakes()
    del data["on_purpose"]
    with pytest.raises(bb.PlacementError):
        bb.Layout.from_dict(data, c)
    assert "on_purpose" not in night_light()[2].to_dict()      # a layout with none: the file as before


def test_placing_or_taking_it_out_again_ends_the_mistake():
    c, uno, layout = night_light()
    layout.place("LED1", "d25", "d24", on_purpose=True)
    with pytest.raises(bb.PlacementError):
        layout.place("LED1", "d25", "d24")             # placed again without it: checked as usual, and refused
    assert layout.on_purpose == {"LED1"}               # refused whole: still as it was
    layout.place("LED1", "d24", "d25")                 # put right
    assert layout.on_purpose == set() and layout.mistakes() == [] and bb.build(layout).same
    layout.wire("T+3", "T-3", on_purpose=True).unwire("T-3", "T+3")
    assert layout.on_purpose == set()


def test_a_taken_hole_is_refused_even_on_purpose():
    c, uno, layout = night_light()
    with pytest.raises(bb.PlacementError, match="already holds"):
        layout.place("LED1", "c20", "d25", on_purpose=True)


def test_the_example_makes_three_mistakes_and_shows_each_one_s_consequence():
    import runpy
    from pathlib import Path
    example = Path(__file__).resolve().parent.parent / "examples" / "breadboard" / "mistakes_on_purpose.py"
    if not example.exists():                                 # Pyodide's copy has the package and tests only
        return
    ns = runpy.run_path(str(example))
    seen = {title: ns["try_mistake"](make) for title, make in ns["MISTAKES"].items()}
    for refusal, report, problems in seen.values():
        assert "Move one of them" in refusal               # each one is a slip the breadboard refuses
    refusal, report, problems = seen["An LED turned round"]
    assert not report.passed and any("reverse biased" in p for p in problems)
    refusal, report, problems = seen["A resistor with both legs in one column"]
    assert not report.passed and any("open circuit" in p for p in problems)
    refusal, report, problems = seen["A wire across the rails"]
    assert "5V supply is shorted" in problems[0] and any("5V supply carries" in p and "500 mA" in p for p in problems)
