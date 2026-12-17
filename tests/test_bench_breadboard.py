"""FC-S-004b: the breadboard as a live pane of the bench. The pane draws from the bench's own live answer each frame,
with the cards' glow and a voltmeter panel; pointing at a part on it shows that part's card (meters and controls)
under the board; B switches views; a layout for another circuit, or one that breaks the breadboard rule, is refused.
Needs funground (the bench draws with it), so it is skipped where funground is missing."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import funground_circuits as fc
from funground_circuits import breadboard as BB

LESSONS = Path(__file__).resolve().parent.parent / "examples" / "breadboard"

SKETCH = '''
import funground as f
import funground_circuits as circuits
from funground_circuits import breadboard

c = circuits.Circuit("Night light")
nano = circuits.Nano(c)
c.light_sensor("5V", "A0", lux=300)
c.resistor("A0", "GND", 10_000)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="yellow")
c.button("D2", "GND")
layout = breadboard.Layout(c)
layout.place("LDR1", "c5", "c8").place("R1", "d8", "d12").place("R2", "c20", "c24").place("LED1", "d24", "d25")
layout.place("BTN1", "f14", "f17")
for a, b in [("pin:5V", "T+1"), ("pin:GND", "T-1"), ("T+5", "a5"), ("a12", "T-12"), ("pin:A0", "a8"),
             ("pin:D9", "a20"), ("a25", "T-25"), ("pin:D2", "j14"), ("j17", "B-17"), ("pin:GND", "B-1")]:
    layout.wire(a, b)
bench = circuits.Bench(nano, scope=["A0"], breadboard=layout)
bench.frame_seconds = 0.05


def setup():
    f.size(960, 600)


def draw():
    nano.write(9, 1 if nano.analog_read("A0") < 512 else 0)
    bench.update()
    bench.draw()
    while then:
        then.pop(0)(bench)


then = []
f.run()
'''


class Sketch:
    def __init__(self, funground, api):
        self.namespace = {"__name__": "__sketch__"}
        self._run = lambda frames: api.active_sketch().run_namespace(self.namespace, fps=1000, max_frames=frames)
        original = funground.run
        funground.run = lambda **_: self._run(10)
        try:
            exec(compile(SKETCH, "bench_breadboard_sketch", "exec"), self.namespace)
        finally:
            funground.run = original
        self.bench = self.namespace["bench"]
        self.c = self.namespace["c"]

    def in_a_frame(self, check):
        self.namespace["then"].append(check)
        self._run(1)
        assert not self.namespace["then"], "the check did not run"

    def frames(self, n):
        self._run(n)


@pytest.fixture
def sketch():
    funground = pytest.importorskip("funground")
    from funground import api

    os.environ["FUNGROUND_HEADLESS"] = "1"
    return Sketch(funground, api)


class Input:
    """funground as the bench sees it, with the mouse and keys set by the test (everything else is the real one)."""

    def __init__(self, real, x=-1, y=-1, pressed=False, keys=()):
        self._real, self.mouse_x, self.mouse_y, self.is_mouse_pressed, self._keys = real, x, y, pressed, set(keys)

    def key_down(self, key):
        return key in self._keys

    def __getattr__(self, name):
        return getattr(self._real, name)


def point(monkeypatch, bench, name=None, xy=None, pressed=False, keys=()):
    """Set the mouse on a part's body on the breadboard pane (or at ``xy``) and work the bench's mouse once."""
    import funground_circuits.bench as bench_module
    if name is not None:
        xy = bench._pane_xy(*BB.body_xy(bench.breadboard, name))
    monkeypatch.setattr(bench_module, "f", Input(bench_module.f, *(xy or (-1, -1)), pressed, keys))
    bench._mouse()
    monkeypatch.undo()


def test_a_bench_given_a_layout_opens_on_the_breadboard(sketch):
    bench = sketch.bench
    assert bench.view == "breadboard"
    assert bench.shown() == []                              # no part pointed at yet: no card under the board
    assert bench.result.ok


def test_the_pane_draws_from_the_bench_s_live_answer_every_frame(sketch, monkeypatch):
    seen = []
    real = BB.meters
    monkeypatch.setattr(BB, "meters", lambda layout, sol: seen.append(sol) or real(layout, sol))
    sketch.frames(3)
    bench = sketch.bench
    assert len(seen) == 3 and seen[-1] is bench.result.solution
    readings = {net: volts for net, volts, _ in real(bench.breadboard, bench.result.solution)}
    assert readings["A0"] == pytest.approx(bench.result.v("A0"))
    assert BB.glow_of(sketch.c["LED1"], bench.result.solution) == 0       # light room: the code keeps it off

    sketch.c["LDR1"].lux = 3                                              # dark: the code turns D9 on
    sketch.frames(3)
    led = sketch.c["LED1"]
    glow = BB.glow_of(led, bench.result.solution)
    assert glow == pytest.approx(min(1.0, led.brightness(bench.result.solution)))   # the cards' formula
    assert glow > 0.5
    assert seen[-1] is bench.result.solution


def test_pointing_at_a_part_on_the_breadboard_shows_its_card_under_the_board(sketch, monkeypatch):
    bench = sketch.bench
    point(monkeypatch, bench, "LDR1")
    assert bench.hover is sketch.c["LDR1"] and bench.selected is sketch.c["LDR1"]
    (part, (x, y, w, h)), = bench.shown()
    assert part is sketch.c["LDR1"] and y > bench._pane_bottom()
    point(monkeypatch, bench, xy=(5, 5))                                  # off every part: the card stays
    assert bench.hover is None and bench.selected is sketch.c["LDR1"]
    sketch.in_a_frame(lambda b: b.draw())


def test_the_selected_card_s_slider_works_the_part(sketch, monkeypatch):
    bench = sketch.bench
    point(monkeypatch, bench, "LDR1")
    (_, (x, y, w, h)), = bench.shown()
    point(monkeypatch, bench, xy=(x + 10, y + h - 10), pressed=True)      # grab the slider at its left end
    point(monkeypatch, bench, xy=(x + 10, y + h - 10), pressed=True)
    assert sketch.c["LDR1"].lux == pytest.approx(1.0)


def test_a_button_on_the_breadboard_is_pressed_while_held(sketch, monkeypatch):
    bench = sketch.bench
    button = sketch.c["BTN1"]
    point(monkeypatch, bench, "BTN1", pressed=True)
    assert button.closed
    point(monkeypatch, bench, xy=(5, 5), pressed=False)
    assert not button.closed


def test_b_switches_between_the_breadboard_and_the_cards(sketch, monkeypatch):
    import funground_circuits.bench as bench_module
    bench = sketch.bench
    real = bench_module.f
    for keys, view in ((("b",), "cards"), ((), "cards"), (("b",), "breadboard")):
        monkeypatch.setattr(bench_module, "f", Input(real, keys=keys))
        bench.update(0.0)
        monkeypatch.undo()
        assert bench.view == view
    bench.view = "cards"
    assert len(bench.shown()) == len(bench.cards())
    sketch.in_a_frame(lambda b: b.draw())


def test_b_does_nothing_without_a_layout():
    pytest.importorskip("funground")
    os.environ["FUNGROUND_HEADLESS"] = "1"
    c = fc.Circuit("no layout")
    c.battery("p", "GND", volts=3)
    c.resistor("p", "GND", 100)
    bench = fc.Bench(c)
    assert bench.view == "cards" and bench.breadboard is None


def test_a_layout_for_another_circuit_or_one_that_breaks_the_rule_is_refused():
    pytest.importorskip("funground")
    os.environ["FUNGROUND_HEADLESS"] = "1"
    c = fc.Circuit("one")
    c.battery("p", "GND", volts=3)
    c.resistor("p", "GND", 100)
    other = fc.Circuit("two")
    other.battery("p", "GND", volts=3)
    other.resistor("p", "GND", 100)
    with pytest.raises(ValueError, match="for circuit 'two'"):
        fc.Bench(c, breadboard=BB.Layout(other))
    layout = BB.Layout(c).place("B1", "T+1", "T-1").place("R1", "T+5", "T-5")
    c.remove("R1")
    with pytest.raises(BB.PlacementError, match="R1 is on the breadboard but not in the circuit"):
        fc.Bench(c, breadboard=layout)


@pytest.mark.skipif(not LESSONS.is_dir(), reason="no examples folder here")
def test_the_lesson_files_open_live_on_the_bench():
    pytest.importorskip("funground")
    os.environ["FUNGROUND_HEADLESS"] = "1"
    document = LESSONS / "04_night_light.json"
    c = fc.Circuit.from_dict(json.loads(document.read_text(encoding="utf-8")))
    bench = fc.Bench(c.board, breadboard=BB.Layout.load(BB.beside(str(document)), c))
    assert bench.view == "breadboard" and bench.result.ok


@pytest.mark.skipif(not LESSONS.is_dir(), reason="no examples folder here")
def test_an_uno_lesson_on_the_bench_draws_its_headers_and_parts_are_still_found(monkeypatch):
    pytest.importorskip("funground")
    os.environ["FUNGROUND_HEADLESS"] = "1"
    document = LESSONS / "12_uno.json"
    c = fc.Circuit.from_dict(json.loads(document.read_text(encoding="utf-8")))
    bench = fc.Bench(c.board, breadboard=BB.Layout.load(BB.beside(str(document)), c))
    x_min = bench._pane_bounds()[0]
    assert x_min < 0                                                  # the Uno lies left of the breadboard
    point(monkeypatch, bench, "LED1")
    assert bench.selected is c["LED1"]
    x, y = bench._pane_xy(*BB.end_xy(bench.breadboard, "pin:D9"))
    assert bench.x + 16 <= x < bench._pane_xy(BB.LEFT, BB.TOP)[0]     # the ~9 pin, on the Uno, left of the board
