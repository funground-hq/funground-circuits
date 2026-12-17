"""FC-S-049 (CIR-5): a 28BYJ-48 stepper motor through a ULN2003.

From their datasheets: the ULN2003's output turns on above 2.4 V at its input and takes up to 500 mA; the 28BYJ-48 has
50 ohms a phase and 64 half steps a turn inside, geared down 64 times. Its half-step order is A, AB, B, BC, C, CD, D, DA.
"""
from __future__ import annotations

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit

PINS = (8, 9, 10, 11)
HALF = [(1, 0, 0, 0), (1, 1, 0, 0), (0, 1, 0, 0), (0, 1, 1, 0), (0, 0, 1, 0), (0, 0, 1, 1), (0, 0, 0, 1), (1, 0, 0, 1)]


def kit():
    c = Circuit("stepper")
    uno = circuits.Uno(c, onboard_led=False)
    c.uln2003("GND", "5V", ["D8", "D9", "D10", "D11"], ["a", "b", "cc", "d"], name="U1")
    c.stepper("5V", "a", "b", "cc", "d", name="M1")
    return c, uno, c["U1"], c["M1"]


def coils(uno, pattern):
    for pin, v in zip(PINS, pattern):
        uno.write(pin, v)


def test_a_high_input_joins_its_output_to_gnd():
    c, uno, u, m = kit()
    coils(uno, (1, 0, 0, 0))
    assert u.on()[:4] == [True, False, False, False]
    assert uno.volts("a") < 1.0 and abs(uno.volts("b") - 5.0) < 0.01          # b: pulled up by its coil only
    assert 0.08 < P.report(u, uno.now().solution)["out1_amps"] < 0.09           # 5 V over 50 ohms and its drop


def test_half_steps_turn_it_one_way_and_back():
    c, uno, u, m = kit()
    for k in range(9):
        coils(uno, HALF[k % 8])
        uno.advance(0.002)
    assert m.position == 8 and m.missed == 0
    for k in range(8, -1, -1):
        coils(uno, HALF[k % 8])
        uno.advance(0.002)
    assert m.position == 0 and m.missed == 0


def test_full_steps_are_two_half_steps_each():
    c, uno, u, m = kit()
    for k in range(0, 9, 2):                          # A, B, C, D, A: one coil at a time
        coils(uno, HALF[k % 8])
        uno.advance(0.002)
    assert m.position == 8


def test_a_turn_of_its_shaft_is_4096_half_steps():
    c, uno, u, m = kit()
    m.position = 4096
    assert abs(m.degrees - 360.0) < 1e-9


def test_stepping_too_fast_loses_its_place():
    c, uno, u, m = kit()
    coils(uno, HALF[0])
    uno.advance(0.002)
    for k in range(1, 9):                             # no time between steps
        coils(uno, HALF[k % 8])
    assert m.missed > 0 and m.position < 8
    assert "missed" in uno.now().explain("M1") and "2 ms between steps" in uno.now().explain("M1")


def test_a_step_that_comes_too_soon_waits_for_the_rotor():
    c, uno, u, m = kit()
    coils(uno, HALF[0])
    uno.advance(0.002)
    coils(uno, HALF[1])
    coils(uno, HALF[2])                               # two half steps ahead, before 2 ms: it waits
    assert m.position == 1 and m.missed == 0
    uno.advance(0.002)
    assert m.position == 2


def test_no_coil_on_holds_nothing():
    c, uno, u, m = kit()
    coils(uno, (0, 0, 0, 0))
    assert "holds nothing" in uno.now().explain("M1")


def test_records_and_documents():
    c, uno, u, m = kit()
    assert u.record().untraced() == [] and m.record().untraced() == []
    assert u.to_dict()["nodes"]["in5"] == "GND" and u.to_dict()["nodes"]["out5"] == "U1.OUT5"
    assert m.to_dict()["nodes"] == {"common": "5V", "a": "a", "b": "b", "c": "cc", "d": "d"}
    assert P.KINDS["uln2003"] is P.DarlingtonArray and P.KINDS["28byj48"] is P.Stepper
    assert not [q for q in uno.now().problems if q.part in ("U1", "M1")]
