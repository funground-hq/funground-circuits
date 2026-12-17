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


def test_line_follower_stays_on_the_line_only_when_it_steers(capsys):
    """FC-S-051: two line sensors either side of the tape; steering keeps the line between them."""
    runpy.run_path(str(EXAMPLES / "33_line_follower.py"))
    out = capsys.readouterr().out
    assert "white paper reflects  80%: A0 reads 113" in out and "black tape  reflects   5%: A0 reads 682" in out
    assert "  looks with the line lost: 0\n" in out and "  looks with the line lost: 52\n" in out
    assert "so it sees white and DO is LOW" in out
