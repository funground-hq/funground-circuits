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


def test_wheel_speed_counts_what_polling_misses(capsys):
    """FC-S-050: the interrupt counts every slot; slow polling sees none or a few (aliasing)."""
    runpy.run_path(str(EXAMPLES / "32_wheel_speed.py"))
    out = capsys.readouterr().out
    assert "turning 5.0 turns/s: interrupt counted 100 pulses ->   5.0 turns/s,  300 RPM" in out
    assert "polling   50 times a second saw   0 of 100 pulses" in out
    assert "polling   70 times a second saw  30 of 100 pulses" in out
    assert "polling 1000 times a second saw 100 of 100 pulses" in out
    assert "100 pulses a second on OUT" in out
