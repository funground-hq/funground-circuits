"""FC-S-016: the instruments. Which way a current flows, a voltmeter between two chosen nets, a scope read at a moment,
and a part whose limits are unknown said so. The bench tests at the end draw with no window (they need funground)."""
from __future__ import annotations

import os

import pytest

import funground_circuits as circuits
from funground_circuits import instruments as I


def battery_and_resistor():
    c = circuits.Circuit("battery")
    c.battery("plus", "GND", 9.0)
    c.resistor("plus", "GND", 1000)
    return c, c.solve()


# --- which way the current flows ----------------------------------------------------------------------------------
def test_a_current_flows_from_plus_through_the_resistor_and_from_minus_to_plus_inside_the_battery():
    _, r = battery_and_resistor()
    resistor, battery = r.flow("R1"), r.flow("B1")
    assert (resistor.source, resistor.to) == ("plus", "GND")
    assert (battery.source, battery.to) == ("GND", "plus")              # inside a battery: minus to plus
    assert resistor.amps == pytest.approx(0.009, rel=1e-6) == battery.amps
    assert str(resistor) == "The current flows through R1 from plus to GND."


def test_turning_a_resistor_round_does_not_turn_its_current_round():
    c = circuits.Circuit("backwards")
    c.battery("plus", "GND", 9.0)
    c.resistor("GND", "plus", 1000)                                     # its first end is on GND this time
    f = c.solve().flow("R1")
    assert (f.source, f.to) == ("plus", "GND")


def test_a_pin_sends_current_out_of_the_board_and_takes_it_back_in():
    c = circuits.Circuit("pins")
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "D10", 1000)
    nano.write(9, 1)
    nano.write(10, 0)
    r = nano.result
    out, back = r.flow("pin D9"), r.flow("pin D10")
    assert (out.source, out.to) == (I.BOARD, "D9")
    assert (back.source, back.to) == ("D10", I.BOARD)
    assert str(back) == "The current flows into the board through pin D10."
    assert (r.flow("R1").source, r.flow("R1").to) == ("D9", "D10")


def test_an_open_switch_has_no_direction_to_show():
    c = circuits.Circuit("open")
    c.battery("plus", "GND", 5.0)
    c.switch("plus", "GND", closed=False)
    f = c.solve().flow("S1")
    assert f.still and f.source is None and f.amps < I.STILL_AMPS        # it leaks picoamps, not a direction


def test_a_switching_pin_gives_the_direction_of_its_average_current():
    c = circuits.Circuit("pwm")
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "a", 220)
    c.led("a", "GND")
    nano.analog_write(9, 128)
    f = nano.result.flow("LED1")
    assert (f.source, f.to) == ("a", "GND") and f.amps == pytest.approx(nano.result.amps("LED1"))


# --- a voltmeter between two chosen nets ---------------------------------------------------------------------------
def test_a_voltmeter_reads_between_any_two_nets_and_its_leads_move():
    c = circuits.Circuit("divider")
    c.battery("top", "GND", 9.0)
    c.resistor("top", "mid", 1000)
    c.resistor("mid", "GND", 2000)
    r = c.solve()
    meter = I.Voltmeter("top", "mid")
    assert meter.read(r) == pytest.approx(3.0, rel=1e-6)
    nets = I.ground_first(c.nets)
    assert nets[0] == "GND"
    meter.move("minus", nets)                                            # mid is last, so round to the first: GND
    assert meter.minus == "GND" and meter.read(r) == pytest.approx(9.0, rel=1e-6)
    meter.move("plus", nets)
    assert meter.plus == nets[nets.index("top") + 1]


def test_a_voltmeter_on_a_floating_net_reads_nothing_rather_than_a_made_up_number():
    c = circuits.Circuit("floating")
    c.battery("plus", "GND", 5.0)
    c.resistor("plus", "GND", 1000)
    c.switch("plus", "loose", closed=False)
    r = c.solve()
    meter = I.Voltmeter("loose", "GND")
    assert meter.floating(r) == ["loose"] and meter.read(r) is None


# --- the scope at a moment ----------------------------------------------------------------------------------------
def test_the_scope_reads_the_last_sample_at_or_before_a_moment_never_a_blend():
    c = circuits.Circuit("rc")
    c.battery("plus", "GND", 5.0)
    c.resistor("plus", "a", 10_000)
    c.capacitor("a", "GND", 100e-6)
    scope = circuits.Scope(["a"], seconds=5)
    for _ in range(20):
        scope.sample(c.run(0.1))
    points = scope.trace("a")
    t0, v0 = points[4]
    t1, _ = points[5]
    assert scope.at("a", t0) == (t0, v0)
    assert scope.at("a", (t0 + t1) / 2) == (t0, v0)                      # between two samples: the earlier one
    assert scope.at("a", points[0][0] - 1) is None                       # before the first: nothing
    assert scope.last_time == points[-1][0]


# --- limits that are not known -------------------------------------------------------------------------------------
def test_a_part_with_no_known_rating_says_so_and_a_rated_one_does_not():
    c = circuits.Circuit("rc")
    c.battery("plus", "GND", 5.0)
    c.resistor("plus", "a", 10_000)
    c.capacitor("a", "GND", 100e-6)
    r = c.solve()
    assert "No rating is known for C1" in r.explain("C1")
    assert "No rating is known" in r.explain("B1")
    assert "No rating is known" not in r.explain("R1")
    assert "? No rating is known for B1, C1, so nothing warns if they are pushed too far." in r.table()


def test_the_board_s_own_parts_are_not_listed_as_unrated():
    c = circuits.Circuit("board")
    nano = circuits.Nano(c)
    c.resistor("D9", "a", 220)
    c.led("a", "GND")
    nano.write(9, 1)
    assert "No rating is known" not in nano.result.table()


# --- the bench, with no window ---------------------------------------------------------------------------------------
SKETCH = '''
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("instruments")
nano = circuits.Nano(c, onboard_led=False)
c.resistor("D9", "A0", 10_000)
c.capacitor("A0", "GND", 100e-6)
nano.write(9, 1)
bench = circuits.Bench(nano, scope=["D9", "A0"], scope_seconds=2, voltmeter=("A0", "GND"))
bench.frame_seconds = 0.05


def setup():
    f.size(960, 600)


def draw():
    bench.update()
    bench.draw()
    while then:                                     # a test's checks, inside a frame, where drawing is allowed
        then.pop(0)(bench)


then = []
f.run()
'''


class Sketch:
    """The sketch above, run for 30 frames with no window; ``in_a_frame(check)`` runs ``check(bench)`` in one more."""

    def __init__(self, funground, api):
        self.namespace = {"__name__": "__sketch__"}
        self._run = lambda frames: api.active_sketch().run_namespace(self.namespace, fps=1000, max_frames=frames)
        original = funground.run
        funground.run = lambda **_: self._run(30)
        try:
            exec(compile(SKETCH, "instruments_sketch", "exec"), self.namespace)
        finally:
            funground.run = original
        self.bench = self.namespace["bench"]

    def in_a_frame(self, check):
        self.namespace["then"].append(check)
        self._run(1)
        assert not self.namespace["then"], "the check did not run"


@pytest.fixture
def sketch():
    funground = pytest.importorskip("funground")
    from funground import api

    os.environ["FUNGROUND_HEADLESS"] = "1"
    return Sketch(funground, api)


def test_the_bench_shows_a_voltmeter_row_whose_leads_move_to_the_bench_s_nets(sketch):
    bench = sketch.bench
    assert bench._placed() is not None and bench.voltmeter in [p for p, _ in bench._hits]       # it has a row
    assert bench.voltmeter.read(bench.result) == pytest.approx(bench.result.v("A0"))
    nets = bench.meter_nets()
    assert nets[0] == "GND" and "A0" in nets and "D9" in nets
    bench.voltmeter.move("plus", nets)
    assert bench.voltmeter.plus == nets[(nets.index("A0") + 1) % len(nets)]


def test_pointing_at_the_scope_reads_a_moment_and_a_click_marks_it(sketch):
    def check(bench):
        x, y, w, h = bench._scope_box
        last, seconds = bench.scope.last_time, bench.scope.seconds
        bench._scope_mouse(x + 8 + (w - 16) / 2, y + h / 2, clicked=True)    # the middle: half the window ago
        assert bench.cursor == pytest.approx(last - seconds / 2)
        assert bench.marker == bench.cursor
        bench._scope_mouse(x + w - 8, y + h / 2, clicked=False)              # the right edge: now
        assert bench.cursor == pytest.approx(last)
        assert bench.marker == pytest.approx(last - seconds / 2)             # the marker stays where it was clicked
        bench.draw()                                                          # the cursor, the marker and Δt
        bench._scope_mouse(x - 50, y, clicked=False)                         # off the scope: no cursor
        assert bench.cursor is None

    sketch.in_a_frame(check)


def test_the_arrows_can_be_hidden_and_the_bench_still_draws(sketch):
    def check(bench):
        assert bench.arrows
        bench.arrows = False
        bench.draw()

    sketch.in_a_frame(check)


# --- a pin first written in draw(), after bench.update() (FC-S-057) -------------------------------------------------
NEW_PIN = '''
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("new pin")
board = circuits.Uno(c) if UNO else circuits.Nano(c, onboard_led=False)
c.resistor("D2", "GND", 10_000)
bench = circuits.Bench(board)
bench.frame_seconds = 0.02
frames = []


def setup():
    f.size(960, 600)


def draw():
    bench.update()
    board.write(13 if UNO else 9, len(frames) % 2)     # this pin's first write, after the bench took its answer
    bench.draw()
    frames.append(bench.result)


f.run()
'''


@pytest.mark.parametrize("uno", [True, False], ids=["uno pin 13", "nano pin 9"])
def test_a_pin_first_written_after_update_is_drawn_that_same_frame(uno):
    funground = pytest.importorskip("funground")
    from funground import api

    os.environ["FUNGROUND_HEADLESS"] = "1"
    namespace = {"__name__": "__sketch__", "UNO": uno}
    original = funground.run
    funground.run = lambda **_: api.active_sketch().run_namespace(namespace, fps=1000, max_frames=4)
    try:
        exec(compile(NEW_PIN, "new_pin_sketch", "exec"), namespace)
    finally:
        funground.run = original
    frames, board = namespace["frames"], namespace["board"]
    pin = "D13" if uno else "D9"
    assert len(frames) == 4
    assert frames[0].v(pin) == pytest.approx(0.0, abs=0.01)        # the frame that first wrote it shows it
    assert frames[1].v(pin) == pytest.approx(5.0, abs=0.05)
    assert namespace["bench"].result is board.result                # what was drawn is the board's answer now


def test_the_uno_l_light_buffer_has_a_flow_out_of_the_board():
    """The L light's buffer is one-ended, like a pin: its current comes out of the board (it crashed the arrow)."""
    from funground_circuits.board import Uno
    c = circuits.Circuit("L light")
    uno = Uno(c)
    uno.write(13, 1)
    buffer = next(p for p in c.parts if p.kind == "buffer")
    fl = I.flow(buffer, uno.result.solution)
    assert fl.source == I.BOARD and fl.to == buffer.nodes[0] and fl.amps > 1e-3
