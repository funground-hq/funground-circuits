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


def test_the_shift_register_example_latches_and_counts(capsys):
    runpy.run_path(str(EXAMPLES / "29_shift_register.py"))
    out = capsys.readouterr().out
    assert "shifted, not latched:  ...##...  shift register holds 10110001" in out
    assert "latched:               #.##...#" in out and "count 5: .....#.#" in out
    assert "all eight: ########" in out and "puts out 23.8 mA at VCC" in out


def test_the_lcd_example_shows_text_and_the_three_classic_faults(capsys):
    """FC-S-052: LiquidCrystal on six pins; the contrast knob, a missing begin(), and sending too fast."""
    runpy.run_path(str(EXAMPLES / "34_lcd.py"))
    out = capsys.readouterr().out
    assert "1. Working: begin() took 62 ms of the board's time; all of it took 69 ms." in out
    assert "  |Temp: 21.5?C    |\n  |I ? Arduino     |" in out
    assert "nothing shows at all: VO is too near VDD" in out
    assert "Its controller has not been started" in out
    assert "4. No waits after begin(): 8 of 9 instructions and characters were lost." in out
