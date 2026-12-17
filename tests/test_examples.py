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
BENCH += [EXAMPLES / "breadboard" / "night_light_bench.py"]     # the breadboard as the bench's live pane (FC-S-004b)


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


BREADBOARD = sorted((EXAMPLES / "breadboard").glob("*.breadboard.json"))


@pytest.mark.parametrize("layout_file", BREADBOARD, ids=lambda p: p.name)
def test_every_lesson_s_breadboard_layout_checks_and_is_complete(layout_file):
    """FC-S-004e: each lesson's layout beside its circuit document passes check(), places every part and makes
    every join, and draws."""
    import json

    from funground_circuits import Circuit, breadboard

    document = layout_file.with_name(layout_file.name.replace(".breadboard.json", ".json"))
    c = Circuit.from_dict(json.loads(document.read_text(encoding="utf-8")))
    layout = breadboard.Layout.load(str(layout_file), c).check()
    assert layout.unplaced() == [] and layout.gaps() == []
    result = c.board.result if c.board is not None else c.solve()
    assert result.ok
    assert breadboard.svg(layout, result).startswith("<svg")


def test_every_lesson_with_a_circuit_has_a_breadboard_layout():
    stems = {p.name.replace(".breadboard.json", "") for p in BREADBOARD}
    examples = {p.stem for p in EXAMPLES.glob("[01]*.py")}
    assert examples == stems, "lessons without a layout: %s" % sorted(examples - stems)
