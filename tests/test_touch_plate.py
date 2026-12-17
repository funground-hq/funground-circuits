"""FC-S-056 (CAP): a foil touch plate, read by timing a resistor charging it, as the CapacitiveSensor library does."""
from __future__ import annotations

import math

import pytest

from funground_circuits import Circuit
from funground_circuits import parts as P
from funground_circuits.board import PIN_MODEL, Nano, Uno


def touch(ohms=1e6, board=Uno):
    c = Circuit()
    b = board(c)
    c.resistor("D4", "D2", ohms, name="R send")
    plate = c.touch_plate("D2")
    b.sync()
    return b, plate


def ideal_cycle(ohms, farads):
    """One cycle by the RC formula: 0 V up to the HIGH threshold, then 5 V down to the LOW one. The receiving pin's
    own input (100 megohms to GND) is in parallel: it hardly matters at 1 megohm, and takes 2 % off at 10."""
    rin = PIN_MODEL["input_ohms"]
    v, high, low = PIN_MODEL["supply_volts"], PIN_MODEL["high_above"], PIN_MODEL["low_below"]
    top, tau = v * rin / (ohms + rin), ohms * rin / (ohms + rin) * farads
    return tau * (math.log(top / (top - high)) + math.log(v / low))


# --- the plate ------------------------------------------------------------------------------------------------------

def test_a_touch_adds_the_body_s_capacitance_and_letting_go_takes_it_away():
    plate = P.TouchPlate("F1")
    assert plate.farads == pytest.approx(10e-12)
    plate.touched = True
    assert plate.farads == pytest.approx(110e-12)
    plate.touched = False
    plate.plate_farads = 20e-12
    assert plate.farads == pytest.approx(20e-12)


def test_its_record_traces_every_number_and_says_the_body_is_not_really_to_gnd():
    plate = P.TouchPlate("F1")
    assert plate.record().untraced() == []
    text = " ".join(a.text for a in plate.record().lines)
    assert "not to the board's GND" in text
    assert P.TouchPlate.sources["body_farads"][0] == "typical"


# --- reading it, as CapacitiveSensor does ---------------------------------------------------------------------------

@pytest.mark.parametrize("touched", [False, True])
def test_each_edge_takes_the_rc_formula_s_time(touched):
    b, plate = touch()
    plate.touched = touched
    b.capacitive_sense(4, 2, samples=1)
    rise, fall = b.touch_last
    assert rise + fall == pytest.approx(ideal_cycle(1e6, plate.farads), rel=0.02)
    assert rise < fall                                  # 0 to 3 V is quicker than 5 down to 1.5 V


@pytest.mark.parametrize("board", [Uno, Nano])
def test_a_touch_reads_about_ten_times_more(board):
    b, plate = touch(board=board)
    untouched = b.capacitive_sense(4, 2)
    plate.touched = True
    touched = b.capacitive_sense(4, 2)
    assert untouched == pytest.approx(30 * ideal_cycle(1e6, 10e-12) * 1e6, rel=0.02)
    assert touched / untouched == pytest.approx(11, rel=0.03)


def test_the_samples_add_up_and_take_the_circuit_s_time():
    b, plate = touch()
    plate.touched = True
    one = b.capacitive_sense(4, 2, samples=1)
    start = b.circuit.time
    thirty = b.capacitive_sense(4, 2, samples=30)
    assert thirty == pytest.approx(30 * one, abs=30)
    assert b.circuit.time - start == pytest.approx(thirty * 1e-6 + 30 * 11e-6, rel=0.01)   # and 11 µs a cycle
                                                                                          # held LOW, then HIGH


def test_a_bigger_resistor_reads_more_and_takes_longer():
    b, plate = touch(ohms=10e6)
    plate.touched = True
    assert b.capacitive_sense(4, 2) == pytest.approx(30 * ideal_cycle(10e6, 110e-12) * 1e6, rel=0.02)


def test_without_its_resistor_it_times_out_with_the_library_s_minus_2():
    b, _plate = touch()
    b.circuit.remove("R send")
    assert b.capacitive_sense(4, 2) == -2
    assert "is there a resistor from D4 to D2?" in b.touch_problem


def test_bad_arguments_say_what_is_wrong():
    b, _ = touch()
    with pytest.raises(ValueError, match="two different pins"):
        b.capacitive_sense(2, 2)
    with pytest.raises(ValueError, match="samples must be 1 or more"):
        b.capacitive_sense(4, 2, samples=0)


# --- its sentence and the document ----------------------------------------------------------------------------------

def test_explain_says_whether_it_is_touched_and_what_it_holds():
    b, plate = touch()
    plate.touched = True
    assert b.now().explain("F1").startswith("F1, a foil touch plate, is touched: 110 pF to its surroundings")


def test_the_document_keeps_the_plate_and_whether_it_is_touched():
    b, plate = touch()
    plate.touched = True
    again = Circuit.from_dict(b.circuit.to_dict())["F1"]
    assert isinstance(again, P.TouchPlate) and again.touched and again.farads == pytest.approx(110e-12)
