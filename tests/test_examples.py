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


def test_big_loads_example_switches_a_lamp_and_explains_the_diode(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("transistors are solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "22_big_loads.py"))
    out = capsys.readouterr().out
    assert "941 mA flows" in out and "backwards on purpose" in out and "Pin D9 gives 3.6 mA" in out
    assert "more than its 2 W rating" in out and "more than the 600 mA" in out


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
