"""Every example runs: the console one prints, and each bench sketch draws frames with no window (needs funground)."""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
BENCH = sorted(p for p in EXAMPLES.glob("0*.py") if p.name not in ("01_first_circuit.py",
                                                                  "08_board_lesson_simulated.py"))
BENCH += [EXAMPLES / "ladder" / "night_light_fade.py"]          # the learner ladder's one drawn sketch (FC-S-020)
BENCH += [EXAMPLES / "15_smoothing_pwm.py"]                     # lesson 14: an RC filter, a scope time base (FC-S-028)


def test_first_circuit_prints_explanations(capsys):
    runpy.run_path(str(EXAMPLES / "01_first_circuit.py"))
    out = capsys.readouterr().out
    assert "14.4 mA" in out and "rated" in out


def test_transistor_switches_print_what_each_does_to_the_pin(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("transistors are solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "18_transistor_switches.py"))
    out = capsys.readouterr().out
    assert "pin D9 gives 54.45 mA" in out and "more than the 20 mA" in out
    assert "pin D9 gives 4.11 mA" in out and "fully on (saturated)" in out
    assert "pin D9 gives 0.50 mA" in out and "part-way on" in out and "becomes heat" in out


def test_project_parts_example_reads_points_and_warns(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("the servo and the TMP36 are solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "19_project_parts.py"))
    out = capsys.readouterr().out
    assert "A0 reads 153" in out and "near A5" in out and "500 mA" in out


def test_distance_example_measures_and_shows_the_mistakes(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("the HC-SR04 is solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "20_distance.py"))
    out = capsys.readouterr().out
    assert "the sketch says 42.2 cm" in out and "lasts 38000 µs" in out and "pulse_in gives 0" in out


@pytest.mark.parametrize("path", BENCH, ids=lambda p: p.name)
def test_bench_examples_draw(path):
    funground = pytest.importorskip("funground")
    from funground import api

    os.environ["FUNGROUND_HEADLESS"] = "1"
    namespace = {"__name__": "__sketch__", "__file__": str(path)}
    original = funground.run
    funground.run = lambda **_: api.active_sketch().run_namespace(namespace, fps=1000, max_frames=20)
    try:
        exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), namespace)
    finally:
        funground.run = original
    bench = namespace["bench"]
    assert bench.result is not None and bench.result.ok
    sys.modules.pop("serial", None)


def test_find_the_fault_example_answers_one_case_and_saves_the_log(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(EXAMPLES / "17_find_the_fault.py"))
    out = capsys.readouterr().out
    assert "Right: LED1, backwards." in out and "me: 1 of 3 cases found and explained" in out
    assert (tmp_path / "find_the_fault.json").exists()


def test_battery_life_example_prints_hours_days_and_problems(capsys):
    runpy.run_path(str(EXAMPLES / "16_battery_life.py"))
    out = capsys.readouterr().out
    assert "lasts about 29.6 hours" in out and "lasts about 5.71 days" in out
    assert "capacity is not known" in out and "! B1 is shorted" in out and "No rating is known for B1" in out
