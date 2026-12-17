"""CIR-10: find the fault. Three broken circuits; a learner finds each fault with the meters and says why, quoting what
they measured; the answers go into a log a teacher can read."""
from __future__ import annotations

import pytest

from funground_circuits import faults

WINNING = {                                   # a right part, the right fault, and a why that quotes real readings
    "dark LED": ("LED1", "backwards", "LED1 has -9 V across it and 0 A through it"),
    "broken wire": ("R1", "open", "V(a) is 5 V but V(b) is 0 V, and R1 carries 0 A"),
    "dim LED": ("R1", "wrong value", "LED1 carries only 0.146 mA, with 3.22 V across R1"),
}


def test_there_are_three_cases_and_a_learner_can_find_and_explain_all_three():
    log = faults.Log("a learner")
    for name, (part, fault, why) in WINNING.items():
        answer = faults.case(name, log).answer(part, fault, why)
        assert answer.right and answer.backed, answer.feedback
    assert log.solved() == sorted(WINNING)
    assert str(log).startswith("a learner: 3 of 3 cases found and explained")


@pytest.mark.parametrize("name", sorted(faults.CASES))
def test_each_case_is_really_broken_and_the_solver_agrees(name):
    ex = faults.case(name)
    assert ex.result.ok
    c = faults.CASES[name]
    assert c.fault in faults.FAULTS and set(c.parts) <= set(ex.probe.parts)
    led = ex.probe.amps("LED1")
    assert led < 0.002                                         # in all three the LED is dark or nearly so


def test_the_solver_s_own_problems_name_the_fault_where_it_can():
    kinds = {name: {q.kind for q in faults.case(name).result.problems} for name in faults.CASES}
    assert "reversed" in kinds["dark LED"] and "open" in kinds["broken wire"]
    assert kinds["dim LED"] == set()                           # nothing is broken: only measuring finds it


def test_the_probe_has_meters_but_no_problems_or_explanations():
    probe = faults.case("dark LED").probe
    assert not any(hasattr(probe, name) for name in ("problems", "explain", "assumptions", "_diagnose"))
    assert probe.volts("a", "GND") == pytest.approx(9.0, abs=1e-3)              # the LED's cathode is at a
    assert "LED1  -9 V across, 0 A through" in probe.table()


def test_a_why_must_quote_a_reading_the_meters_show():
    ex = faults.case("dim LED")
    guess = ex.answer("R1", "wrong value", "the resistor looks wrong")
    assert guess.right and not guess.backed and "quotes no reading" in guess.feedback
    wrong_number = ex.answer("R1", "wrong value", "LED1 carries 0.136 mA")
    assert not wrong_number.backed
    assert ex.answer("R1", "wrong value", "only 146 µA flows through LED1").quoted == ("LED1 amps = 146 µA",)


def test_a_number_is_read_with_its_unit_and_to_the_figures_written():
    ex = faults.case("dim LED")
    assert ex.answer("R1", "wrong value", "R1 has 3.2 volts").quoted == ("R1 volts = 3.2 volts",)
    assert ex.answer("R1", "wrong value", "LED1: 0.15 mA").quoted == ("LED1 amps = 0.15 mA",)
    assert ex.answer("R1", "wrong value", "R1 is 22 kΩ, not 220 Ω").quoted == ()   # values, not readings
    assert ex.answer("R1", "wrong value", "R1 has 3.22 mA").quoted == ()           # a voltage is not a current


def test_zero_quotes_nothing_flowing():
    ex = faults.case("broken wire")
    assert ex.answer("LED1", "open", "LED1 carries 0 mA").quoted == ("LED1 amps = 0 mA",)
    assert ex.answer("LED1", "open", "V(plus) is 0 V").quoted == ()                # it is 5 V


def test_feedback_points_the_right_way():
    ex = faults.case("dark LED")
    assert ex.answer("LED1", "open", "x").feedback.startswith("Right part, LED1, but not open")
    assert ex.answer("R1", "backwards", "x").feedback.startswith("It is a fault of that kind (backwards), but not in R1")
    assert ex.answer("R1", "open", "x").feedback.startswith("Not R1, open. Measure the current through LED1")
    assert ex.hint().startswith("Now measure the voltage across LED1")


def test_either_end_of_a_broken_wire_is_a_right_answer():
    for part in ("R1", "LED1"):
        assert faults.case("broken wire").answer(part, "open", "LED1 carries 0 A").right


def test_the_solver_s_explanation_comes_only_after_a_right_answer():
    ex = faults.case("dark LED")
    assert ex.explain().startswith("Find the fault first")
    ex.answer("LED1", "backwards", "LED1 has -9 V")
    assert "LED1 is reverse biased" in ex.explain()


def test_bad_answers_are_refused_with_the_choices():
    ex = faults.case("dark LED")
    with pytest.raises(ValueError, match="fault is one of 'backwards'"):
        ex.answer("LED1", "broken", "x")
    with pytest.raises(ValueError, match="no part called 'LED2'"):
        ex.answer("LED2", "backwards", "x")
    with pytest.raises(ValueError, match="the cases are"):
        faults.case("no such case")


def test_the_log_saves_and_loads(tmp_path):
    log = faults.Log("a learner")
    faults.case("dark LED", log).answer("LED1", "backwards", "LED1 has -9 V")
    path = tmp_path / "log.json"
    log.save(path)
    again = faults.Log.load(path)
    assert again.learner == "a learner" and again.answers == log.answers
    assert again.solved() == ["dark LED"]
