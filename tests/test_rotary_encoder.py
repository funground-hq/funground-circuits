"""FC-S-054 (QUAD): a rotary encoder module, and the board counting its turns as the Encoder library does."""
from __future__ import annotations

import pytest

from funground_circuits import Circuit
from funground_circuits import parts as P
from funground_circuits.board import Nano, Uno


def knob(board=Uno, sw_pullup=True):
    c = Circuit()
    b = board(c)
    k = c.rotary_encoder("5V", "GND", "D2", "D3", "D4")
    b.sync()
    if sw_pullup:
        b.mode(4, "input_pullup")
    return b, k


def levels(b):
    return b.digital_read(2), b.digital_read(3)


# --- the part on the circuit ----------------------------------------------------------------------------------------

def test_at_rest_both_contacts_are_open_and_the_pull_ups_hold_clk_and_dt_high():
    b, k = knob()
    assert levels(b) == (1, 1)
    assert b.volts("D2") == pytest.approx(5.0, abs=0.05)


def test_clockwise_clk_goes_low_before_dt_and_anticlockwise_dt_first():
    b, k = knob()
    k.turn(1)
    seen = [levels(b)]
    for _ in range(4):
        b.advance(k.step_seconds)
        seen.append(levels(b))
    assert seen == [(1, 1), (0, 1), (0, 0), (1, 0), (1, 1)]
    k.turn(-1)
    b.advance(k.step_seconds)
    assert levels(b) == (1, 0)


def test_a_closed_contact_pulls_its_pin_to_almost_nothing():
    b, k = knob()
    k.turn(1)
    b.advance(k.step_seconds)
    assert b.volts("D2") < 0.01
    assert b.now().amps("K1") == pytest.approx(5.0 / 10000.0, rel=0.01)    # CLK's pull-up, across 5 V


def test_sw_needs_input_pullup_the_module_has_no_pull_up_of_its_own():
    b, k = knob(sw_pullup=False)
    assert b.digital_read(4) == 0                       # unpressed, yet LOW: nothing holds it up
    b.mode(4, "input_pullup")
    assert b.digital_read(4) == 1
    k.pressed = True
    assert b.digital_read(4) == 0


def test_a_turn_takes_the_circuit_s_own_time():
    b, k = knob()
    k.turn(2)                                           # 50 ms a click
    b.advance(0.05)
    assert k.clicks == 1 and k.next_step() == 1
    b.advance(0.05)
    assert k.clicks == 2 and k.next_step() == 0 and k.target is None


def test_a_turn_s_own_time_does_not_change_the_knob_s_pace():
    b, k = knob()
    k.turn(5, seconds=0.05)
    assert k.step_seconds == pytest.approx(0.0025)
    b.advance(0.05)
    assert k.clicks == 5
    k.turn(1)
    assert k.step_seconds == pytest.approx(P.ENCODER["seconds_per_click"] / 4)


def test_turns_add_up_while_one_is_in_progress():
    b, k = knob()
    k.turn(2)
    k.turn(-3)
    b.advance(1.0)
    assert k.clicks == -1


def test_a_turn_with_no_time_is_refused():
    _b, k = knob()
    with pytest.raises(ValueError, match="more than 0"):
        k.turn(1, seconds=0)


# --- the board: tracking as the Encoder library does ----------------------------------------------------------------

@pytest.mark.parametrize("board", [Uno, Nano])
def test_tracked_it_counts_four_changes_a_click_each_way(board):
    b, k = knob(board)
    b.track_encoder(2, 3)
    k.turn(3)
    b.advance(0.2)
    assert b.encoder_read(2) == 12
    k.turn(-5, seconds=0.1)
    b.advance(0.1)
    assert b.encoder_read(2) == -8 and b.encoder_missed(2) == 0


def test_swapped_pins_count_the_other_way():
    b, k = knob()
    b.track_encoder(3, 2)
    k.turn(2)
    b.advance(0.1)
    assert b.encoder_read(3) == -8


def test_even_a_very_fast_turn_is_counted_whole_on_interrupts():
    b, k = knob()
    b.track_encoder(2, 3)
    k.turn(20, seconds=0.02)                            # a whole turn in 20 ms: 1 ms a click
    b.advance(1 / 60)                                   # one frame of a sketch
    b.advance(1 / 60)
    assert b.encoder_read(2) == 80


def test_a_program_that_reads_the_pins_itself_too_slowly_loses_count():
    b, k = knob()
    b.track_encoder(2, 3)
    order = ((1, 1), (0, 1), (0, 0), (1, 0))
    count, missed, was = 0, 0, levels(b)
    k.turn(10, seconds=0.1)                             # 2.5 ms a change; the program looks every 4 ms
    for _ in range(30):
        b.advance(0.004)
        now = levels(b)
        moved = (order.index(now) - order.index(was)) % 4
        count += {1: 1, 3: -1}.get(moved, 0)
        missed += moved == 2
        was = now
    assert b.encoder_read(2) == 40
    assert count != 40 and missed > 0


def test_write_sets_the_count():
    b, k = knob()
    b.track_encoder(2, 3)
    k.turn(1)
    b.advance(0.1)
    b.encoder_write(2, 0)
    assert b.encoder_read(2) == 0


def test_only_pins_2_and_3_can_track_and_each_mistake_says_why():
    b, _k = knob()
    with pytest.raises(ValueError, match="only pins 2 and 3 have an interrupt"):
        b.track_encoder(2, 4)
    with pytest.raises(ValueError, match="two different pins"):
        b.track_encoder(2, 2)
    with pytest.raises(ValueError, match=r"call track_encoder\(2, dt\) first"):
        b.encoder_read(2)


# --- its record, its sentence and the document ----------------------------------------------------------------------

def test_its_record_traces_every_number_and_names_its_labels():
    _b, k = knob()
    r = k.record()
    assert r.untraced() == []
    text = " ".join(a.text for a in r.lines)
    assert "INPUT_PULLUP" in text and "never bounce" in text
    assert P.RotaryEncoder.sources["pullup_ohms"][0] == "typical"


def test_explain_says_where_the_knob_is():
    b, k = knob()
    k.turn(-1)
    b.advance(k.step_seconds * 6)
    assert b.now().explain("K1").startswith("K1 is -1 click from where it started (-4 changes); A is open, B is open")


def test_the_document_keeps_where_the_knob_is():
    b, k = knob()
    k.turn(2)
    b.advance(0.075)
    again = Circuit.from_dict(b.circuit.to_dict())["K1"]
    assert (again.steps, again.target) == (k.steps, k.target)


# --- on the bench, with no window -----------------------------------------------------------------------------------
BENCH = '''
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("knob")
uno = circuits.Uno(c)
k = c.rotary_encoder("5V", "GND", "D2", "D3", "D4")
uno.sync()
uno.track_encoder(2, 3)
bench = circuits.Bench(uno)
bench.frame_seconds = 0.02
seen = []


def setup():
    f.size(960, 600)


def draw():
    bench.update()
    bench.draw()
    seen.append(bench._readings(k))


f.run()
'''


def test_on_the_bench_a_turn_goes_round_frame_by_frame_and_its_card_says_where_it_is():
    funground = pytest.importorskip("funground")
    import os

    from funground import api
    os.environ["FUNGROUND_HEADLESS"] = "1"
    namespace = {"__name__": "__sketch__"}
    original = funground.run
    funground.run = lambda **_: api.active_sketch().run_namespace(namespace, fps=1000, max_frames=2)
    try:
        exec(compile(BENCH, "knob_sketch", "exec"), namespace)
        namespace["k"].turn(2)                          # 100 ms: five frames of 20 ms
        api.active_sketch().run_namespace(namespace, fps=1000, max_frames=8)
    finally:
        funground.run = original
    k, uno, seen = namespace["k"], namespace["uno"], namespace["seen"]
    assert k.clicks == 2 and uno.encoder_read(2) == 8
    assert seen[-1][-1] == "+2 clicks · A off B off"
    assert any(line[-1].startswith("+1 clicks") for line in seen)
