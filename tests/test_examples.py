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


def test_the_clock_example_reads_sets_and_rolls_over(capsys):
    runpy.run_path(str(EXAMPLES / "25_clock.py"))
    out = capsys.readouterr().out
    assert "raw registers 0 to 6: ['0x55', '0x59', '0x23', '0x01', '0x31', '0x12', '0x26']" in out
    assert "10 s later:      Fri 2027-01-01 00:00:05" in out and "90 s later:      Wed 2026-06-17 07:31:30" in out
    assert "nothing answers at address 0x57 (a NACK)" in out


def test_the_i2c_lcd_clock_example_scans_finds_and_shows_the_time(capsys):
    """FC-S-053: a DS3231 and an LCD backpack on one bus; the scanner, a wrong address, then the clock."""
    runpy.run_path(str(EXAMPLES / "35_lcd_i2c_clock.py"))
    out = capsys.readouterr().out
    assert "1. I2C scanner: found 0x27, 0x68" in out
    assert "acknowledged False: nothing answers at address 0x3F (a NACK)" in out
    assert "3. init() and the first line took 1065 ms of the board's time" in out
    assert "  |Clock on I2C    |\n  |09:30:04        |" in out
    assert "It draws 21.5 mA with its backlight on." in out
