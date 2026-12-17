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


def test_project_parts_example_reads_points_and_warns(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("the servo and the TMP36 are solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "19_project_parts.py"))
    out = capsys.readouterr().out
    assert "A0 reads 153" in out and "near A5" in out and "500 mA" in out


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


def test_the_tilt_example_wakes_the_sensor_and_gets_its_angles_back(capsys):
    runpy.run_path(str(EXAMPLES / "26_tilt.py"))
    out = capsys.readouterr().out
    assert "who am I: ['0x68']" in out and "asleep, it reads: (0, 0, 0)" in out
    assert "tilted pitch   20 roll  -60 -> reads x  -5604 y -13333 z   7698 -> roll  -60.0 pitch   20.0" in out
    assert "'90.0 deg/s'" in out and "temperature: 25.00 C" in out
