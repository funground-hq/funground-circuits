"""FC-S-048 (CIR-5): an L293D motor driver.

Its behaviour is the L293D datasheet's function table: with EN HIGH each output follows its input (HIGH to VCC2, LOW
to GND); with EN LOW both outputs of the pair let go. Its typical drops at 0.6 A are 1.4 V (HIGH) and 1.2 V (LOW); its
inputs are HIGH above 2.3 V and LOW below 1.5 V; it is rated 600 mA from each output, 1.2 A peak.
"""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit
from funground_circuits.engines import chosen

EN, IN1, IN2 = 9, 7, 8


def driver(ohms=20.0, vm=9.0):
    c = Circuit("l293d")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("VM", "GND", vm, name="BAT1")
    c.motor_driver("5V", "VM", "GND", "D9", "D7", "D8", "m1", "m2", name="U1")
    c.resistor("m1", "m2", ohms, name="MOTOR")
    return c, uno, c["U1"]


def across(uno):
    return uno.volts("m1") - uno.volts("m2")


def drive(uno, en, a1, a2):
    uno.write(EN, en)
    uno.write(IN1, a1)
    uno.write(IN2, a2)


def test_its_function_table():
    c, uno, u = driver()
    drive(uno, 1, 1, 0)
    assert u.outputs()[:2] == ["H", "L"] and across(uno) > 7
    drive(uno, 1, 0, 1)
    assert u.outputs()[:2] == ["L", "H"] and across(uno) < -7
    drive(uno, 1, 1, 1)
    assert u.outputs()[:2] == ["H", "H"] and abs(across(uno)) < 1e-6
    drive(uno, 0, 1, 0)
    assert u.outputs()[:2] == ["-", "-"] and abs(across(uno)) < 1e-6
    assert "coasts" in uno.now().explain("U1")


def test_it_drops_its_datasheet_volts_at_0_6_amps():
    c, uno, u = driver(ohms=(9.0 - 2.6) / 0.6)                     # a load that draws 0.6 A through both drops
    drive(uno, 1, 1, 0)
    r = P.report(u, uno.now().solution)
    assert abs(r["y1_amps"] - 0.6) < 1e-6 and abs(r["y2_amps"] + 0.6) < 1e-6
    assert abs(uno.volts("VM") - uno.volts("m1") - 1.4) < 1e-6 and abs(uno.volts("m2") - 1.2) < 1e-6


def test_analog_write_on_the_enable_sets_the_share():
    c, uno, u = driver()
    drive(uno, 1, 1, 0)
    full = across(uno)
    uno.analog_write(EN, 64)
    assert abs(across(uno) - full * 64 / 255) < 1e-6
    assert "switched on 25% of the time by PWM on EN12" in uno.now().explain("U1")
    uno.write(EN, 1)                                               # plain HIGH again: no longer following PWM
    assert abs(across(uno) - full) < 1e-6


def test_too_much_current_is_flagged():
    c, uno, u = driver(ohms=5.0)
    drive(uno, 1, 1, 0)
    r = uno.now()
    assert P.report(u, r.solution)["amps"] > 0.6
    assert any(q.kind == "over_rating" and q.part == "U1" and "600 mA" in str(q) for q in r.problems)


def test_without_a_motor_supply_it_drives_nothing():
    c = Circuit("l293d")
    uno = circuits.Uno(c, onboard_led=False)
    c.motor_driver("5V", "VM", "GND", "D9", "D7", "D8", "m1", "m2", name="U1")
    c.resistor("m1", "m2", 20, name="MOTOR")
    c.resistor("VM", "GND", 1e6, name="R1")                         # VCC2 left on nothing but a leak
    drive(uno, 1, 1, 0)
    assert c["U1"].outputs() == ["-"] * 4 and "needs 4.5 V on both VCC1 and VCC2" in uno.now().explain("U1")


def test_let_go_outputs_and_unused_pair_are_not_problems():
    c, uno, u = driver()
    drive(uno, 0, 0, 0)
    assert not [q for q in uno.now().problems if q.kind in ("floating", "open")]


def test_a_floating_input_is_a_problem():
    c = Circuit("l293d")
    circuits.Uno(c, onboard_led=False)
    c.battery("VM", "GND", 9, name="BAT1")
    c.motor_driver("5V", "VM", "GND", "nowhere", "D7", "D8", "m1", "m2", name="U1")
    assert any(q.kind == "floating" and q.part == "nowhere" for q in c.solve().problems)


def test_its_record_and_document():
    c, uno, u = driver()
    assert u.record().untraced() == []
    d = u.to_dict()
    assert d["kind"] == "l293d" and d["nodes"]["en34"] == "GND" and d["nodes"]["y3"] == "U1.Y3"
    assert P.KINDS["l293d"] is P.MotorDriver


@pytest.mark.skipif(chosen() == "native", reason="a limit of the repath engine's start")
@pytest.mark.xfail(strict=True, reason="known limit: its let-go outputs are 1/GMIN resistors, and with a capacitor in "
                                       "the outputs' loop Repath cannot start the circuit (singular); found by #45")
def test_a_capacitor_in_its_outputs_loop_can_be_started():
    c, uno, u = driver()
    c.capacitor("m1", "m2", 100e-6, name="C1")                      # across the motor, to quiet it
    drive(uno, 1, 1, 0)
    assert uno.now().ok
