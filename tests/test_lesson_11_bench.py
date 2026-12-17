"""Lesson 11 on the drawn bench (CIR-9): tools/lesson11_run.py drives the lesson's sketch as a learner would (the
voltmeter's card, the scope's marker and cursor, pointing at C1) and checks every reading the lesson promises. Runs on
every desktop CI, Linux and Windows; needs funground."""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "lesson11_run.py"


def test_every_step_of_lesson_11_passes_on_the_bench():
    pytest.importorskip("funground")
    os.environ["FUNGROUND_HEADLESS"] = "1"
    spec = importlib.util.spec_from_file_location("lesson11_run", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module                      # its dataclass looks its module up
    spec.loader.exec_module(module)
    steps = module.run()
    assert len(steps) == 7
    assert [s.what for s in steps if not s.ok] == []
