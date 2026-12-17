"""FC-S-028 (CIR-12): each capacitor's time constant, τ = R × C, as a line in Result.assumptions().

R is the resistance the capacitor sees with every source held still. The decisive test runs the circuit: after one τ
computed this way, the capacitor is 63.2 % of the way there, also where R is not just the resistor in front of it.
"""
import math

import pytest

import funground_circuits as circuits

PIN = 25.0                                                   # an output pin's resistance (board.PIN_MODEL)
LEAK = 1e8                                                   # an input pin's leak to GND (board.PIN_MODEL)


def parallel(*ohms):
    return 1 / sum(1 / r for r in ohms)


def by_name(result):
    return {tc.capacitor: tc for tc in result.time_constants()}


def test_a_battery_resistor_and_capacitor_is_r_times_c():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "v", 10_000)
    c.capacitor("v", "GND", 100e-6)
    tc = by_name(c.solve())["C1"]
    assert tc.ohms == pytest.approx(10_000, rel=1e-6)        # the battery's own resistance is a fraction of an ohm
    assert tc.seconds == pytest.approx(1.0, rel=1e-4)
    assert tc.left_out == ()


def test_a_pin_counts_its_own_25_ohms():
    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.resistor("D9", "A0", 1000)
    c.capacitor("A0", "GND", 10e-6)
    nano.write(9, True)
    # A0 is an input too: its 100 MΩ leak to GND is in parallel (it moves R by 0.001 %)
    assert by_name(c.solve())["C1"].ohms == pytest.approx(parallel(1000 + PIN, LEAK), rel=1e-6)


def test_a_divider_charges_the_capacitor_through_both_resistors_in_parallel():
    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.resistor("D9", "A0", 10_000)
    c.resistor("A0", "GND", 10_000)
    c.capacitor("A0", "GND", 100e-6)
    nano.write(9, True)
    expected = parallel(10_000 + PIN, 10_000, LEAK)            # about 5006 Ω, so τ ≈ 0.5 s, not 1 s
    assert by_name(c.solve())["C1"].ohms == pytest.approx(expected, rel=1e-4)


def test_after_one_computed_tau_the_divider_s_capacitor_is_63_percent_there():
    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.resistor("D9", "A0", 10_000)
    c.resistor("A0", "GND", 10_000)
    c.capacitor("A0", "GND", 100e-6)
    nano.write(9, True)
    tau = by_name(c.solve())["C1"].seconds
    final = 5.0 * 10_000 / (10_000 + 10_000 + PIN)
    r = c.run(tau)
    assert r.v("A0") == pytest.approx(final * (1 - math.exp(-1)), rel=0.01)


def test_a_capacitor_between_two_nets_sees_the_path_between_them():
    c = circuits.Circuit()
    c.battery("p", "GND", 9)
    c.resistor("p", "a", 1000)
    c.capacitor("a", "b", 1e-6)
    c.resistor("b", "GND", 2000)
    assert by_name(c.solve())["C1"].ohms == pytest.approx(3000, rel=1e-6)


def test_nothing_to_charge_through_is_said_plainly():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "GND", 1000)
    c.capacitor("x", "y", 1e-6)
    tc = by_name(c.solve())["C1"]
    assert tc.ohms == float("inf") and tc.seconds == float("inf")
    assert any("C1: nothing charges it" in line for line in c.solve().assumptions())


def test_an_led_on_the_way_is_named_as_left_out():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "v", 1000)
    c.capacitor("v", "GND", 10e-6)
    c.led("v", "GND")
    tc = by_name(c.solve())["C1"]
    assert tc.left_out == ("LED1",)
    line = [a for a in c.solve().assumptions() if a.startswith("time constant, C1")][0]
    assert "LED1 is left out, so it is rough" in line


def test_the_assumption_line_reads_well():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "v", 10_000)
    c.capacitor("v", "GND", 100e-6)
    lines = [a for a in c.solve().assumptions() if a.startswith("time constant")]
    assert lines == ["time constant, C1: τ = R × C = 10 kΩ × 100 µF = 1 s. It gets 63 % of the way to where it is "
                     "going in one τ and 99 % in five. R is what C1 sees with every source held still (an output pin "
                     "as its 25 Ω); it holds while no switch, light or pin changes"]


def test_one_line_per_capacitor():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "a", 1000)
    c.capacitor("a", "GND", 1e-6)
    c.resistor("a", "b", 1000)
    c.capacitor("b", "GND", 1e-6)
    assert [tc.capacitor for tc in c.solve().time_constants()] == ["C1", "C2"]
