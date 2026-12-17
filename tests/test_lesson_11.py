"""Lesson 11 (Measuring, docs/learn/11_measuring.md) passes: every reading the lesson tells the learner to expect is
what the circuit gives. CIR-9. Plain Python, no funground: it also runs in Pyodide (tools/pyodide/run_tests.mjs), the
Python that runs in a browser. The drawn bench is checked by the recorded desktop run (tools/lesson11_run.py)."""
from __future__ import annotations

import math

import pytest

import funground_circuits as circuits
from funground_circuits.instruments import Voltmeter
from funground_circuits.scope import Scope


def lesson(ohms=10_000):
    """The circuit of examples/06_capacitor_scope.py: pin 9 through R1 to A0, 100 µF from A0 to GND."""
    c = circuits.Circuit("Charging a capacitor")
    nano = circuits.Nano(c)
    c.resistor("D9", "A0", ohms)
    c.capacitor("A0", "GND", 100e-6)
    return c, nano


def at(c, nano, t, scope=None, frame=1 / 60):
    """Run the example's program up to circuit time ``t``: D9 HIGH for two seconds, then LOW for two, and so on. With
    a scope, in frames of ``frame`` seconds, sampling after each, as the bench does."""
    result = c.last
    while c.time < t - 1e-12:
        level = int(c.time // 2) % 2 == 0
        nano.write(9, level)
        edge = (math.floor(c.time / 2 + 1e-9) + 1) * 2
        end = min(t, edge, c.time + frame) if scope else min(t, edge)
        result = c.run(end - c.time)
        if scope:
            scope.sample(result)
    return result


def test_the_time_constant_is_one_second():
    c, _ = lesson()
    assert c["R1"].ohms * c["C1"].farads == pytest.approx(1.0)


def test_r1_s_arrow_turns_round_when_d9_goes_low():
    c, nano = lesson()
    high = at(c, nano, 1.0).flow("R1")
    assert (high.source, high.to) == ("D9", "A0")
    low = at(c, nano, 2.5).flow("R1")
    assert (low.source, low.to) == ("A0", "D9")
    assert str(low) == "The current flows through R1 from A0 to D9."
    assert low.amps == pytest.approx(262e-6, rel=0.01)            # "262 µA flows back from A0 to D9"


def test_the_pin_s_current_flows_into_the_board_after_d9_goes_low():
    c, nano = lesson()
    assert at(c, nano, 1.0).amps("pin D9") > 0                     # out of the board
    assert at(c, nano, 2.5).amps("pin D9") < 0                     # into it


def test_the_voltmeter_across_r1_falls_as_the_capacitor_fills():
    c, nano = lesson()
    meter = Voltmeter("D9", "A0")
    readings = {t: meter.read(at(c, nano, t)) for t in (0.5, 1.0, 2.0)}
    # The lesson's numbers are Repath's, to two places. Both engines are within 1 % of them: at 2 s the exact answer is
    # 4.995 V x e^-2 = 0.676 V, Repath gives 0.679 V and the native spike solver 0.674 V.
    assert readings[0.5] == pytest.approx(3.03, rel=0.01)
    assert readings[1.0] == pytest.approx(1.84, rel=0.01)
    assert readings[2.0] == pytest.approx(0.68, rel=0.01)
    assert readings[1.0] / 10_000 == pytest.approx(184e-6, rel=0.01)  # Ohm's law: 184 µA


def test_the_screenshot_s_voltmeter_reads_minus_2_25_volts_at_2_65_seconds():
    c, nano = lesson()
    assert Voltmeter("D9", "A0").read(at(c, nano, 2.65)) == pytest.approx(-2.25, abs=0.005)


def test_a0_reaches_63_percent_one_time_constant_after_the_start():
    c, nano = lesson()
    result = at(c, nano, 1.0)
    assert result.v("A0") == pytest.approx(3.16, abs=0.005)        # "The solver says 3.16 V after 1 s"
    assert result.v("D9") == pytest.approx(4.995, abs=0.0005)      # "the 4.995 V that pin D9 gives here"
    assert result.v("A0") / result.v("D9") == pytest.approx(1 - math.exp(-1), abs=0.005)


def test_with_4700_ohms_the_time_constant_is_0_47_seconds():
    c, nano = lesson(ohms=4700)
    result = at(c, nano, 0.47)
    assert result.v("A0") / result.v("D9") == pytest.approx(1 - math.exp(-1), abs=0.005)


def test_the_scope_cursor_shows_a_reading_the_circuit_really_had():
    c, nano = lesson()
    scope = Scope(["D9", "A0"], 8)
    at(c, nano, 1.5, scope)
    marker = scope.at("A0", 1 / 60)                                # the first reading: where A0 starts to rise
    cursor = scope.at("A0", marker[0] + 1.0)                       # one time constant later
    assert marker[1] == pytest.approx(0.0, abs=0.1)
    assert cursor[0] <= marker[0] + 1.0                            # never a reading from after the cursor
    assert cursor[1] == pytest.approx(3.16, abs=0.03)              # step 4: "Read A0's voltage there", within a
                                                                   # frame's worth (a 60th of a second) of the answer


def test_a_lead_on_a_floating_net_reads_nothing():
    c, nano = lesson()
    c.capacitor("loose", "GND", 1e-6, name="C2")        # a net only a capacitor touches: nothing sets its voltage
    result = at(c, nano, 0.5)
    meter = Voltmeter("loose", "GND")
    assert meter.read(result) is None and meter.floating(result) == ["loose"]


def test_the_capacitor_says_no_rating_is_known():
    c, nano = lesson()
    result = at(c, nano, 0.5)
    assert result.explain("C1").endswith("No rating is known for C1, so nothing here will warn you if it is pushed "
                                         "too far; check its datasheet.")
    assert "No rating is known for" in result.table().splitlines()[-1]


def test_your_turn_a_low_pin_sits_near_ground():
    c, nano = lesson()
    result = at(c, nano, 2.1)
    assert abs(Voltmeter("D9", "GND").read(result)) < 0.1
    assert (result.flow("R1").source, result.flow("R1").to) == ("A0", "D9")
