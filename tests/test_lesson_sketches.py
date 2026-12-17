"""funground's board lessons, unchanged, against the simulated Nano and Uno (spike FC-01's "coupled" bar; on the Uno
since FC-S-029, closing CIR-11 out against the Uno work).

The lesson files are read from a funground checkout: set FUNGROUND_EXAMPLES to its ``examples/lessons/board`` folder.
Skipped when funground is not installed or the folder is not given. Nothing in the sketches is edited: ``plug_in``
puts the simulated board where pyserial would be, and the sketch's own ``board.connect("COM4")`` finds it.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

import funground_circuits as circuits

FOLDER = Path(os.environ.get("FUNGROUND_EXAMPLES", "")).expanduser()
funground = pytest.importorskip("funground")
pytestmark = pytest.mark.skipif(not (FOLDER / "board.py").exists(), reason="FUNGROUND_EXAMPLES is not set")


def run_lesson(name, frames):
    """Run a lesson file as Play would, for ``frames`` frames, with its folder importable. Returns its globals."""
    from funground import api

    os.environ["FUNGROUND_HEADLESS"] = "1"
    path = FOLDER / name
    namespace = {"__name__": "__sketch__", "__file__": str(path)}
    original = funground.run

    def harness_run(*, fps=1000, max_frames=frames):
        api.active_sketch().run_namespace(namespace, fps=fps, max_frames=max_frames)

    funground.run = harness_run
    sys.path.insert(0, str(FOLDER))
    try:
        exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), namespace)
    finally:
        funground.run = original
        sys.path.remove(str(FOLDER))
    return namespace


@pytest.fixture(params=[circuits.Nano, circuits.Uno], ids=["nano", "uno"])
def nano(request):
    """The board the lesson talks to: each test runs on a Nano and on an Uno, unchanged."""
    c = circuits.Circuit("lesson bench")
    board = request.param(c)
    yield board
    sys.modules.pop("serial", None)
    sys.modules.pop("board", None)


def test_the_knob_lesson_reads_a_solved_voltage(nano):
    nano.circuit.potentiometer("5V", "A0", "GND", ohms=10_000, turn=0.3)
    circuits.plug_in(nano)
    run_lesson("04_knob.py", frames=5)
    helper = sys.modules["board"]
    assert helper.found is True
    assert helper.read("A0") == nano.analog_read("A0")
    assert 300 <= helper.read("A0") <= 310                     # 0.3 x 1024 = 307, from the solver


def test_the_light_lesson_lights_an_led_on_pin_13(nano):
    nano.circuit.resistor("D13", "x", 330)
    nano.circuit.led("x", "GND", color="green", name="mine")
    circuits.plug_in(nano)
    sketch = run_lesson("02_light.py", frames=3)
    assert nano.result.amps("mine") < 1e-9
    sketch["mouse_pressed"]()                                  # the learner clicks: the sketch sends "LED 1"
    sys.modules["board"].listen()
    assert 0.006 < nano.result.amps("mine") < 0.010


def test_the_wire_lesson_sees_a_switch_closed_in_the_circuit(nano):
    button = nano.circuit.switch("D2", "GND", closed=False)
    circuits.plug_in(nano)
    run_lesson("03_wire.py", frames=3)
    helper = sys.modules["board"]
    assert helper.wire is False
    button.closed = True
    helper.listen()
    assert helper.wire is True
