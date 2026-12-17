"""CIR-6: every part has a record: its values, where each came from, how true its model is, and what is not known.
Made of funground's honest model (ADR-014), with every number traced."""
from __future__ import annotations

import dataclasses
import subprocess
import sys

import pytest

from funground_circuits import Circuit, FourDigitDisplay, records
from funground_circuits import _honest as copy
from funground_circuits import parts as P
from funground_circuits.board import Buffer, Nano, Pin, Supply, Uno

ALL_KINDS = list(P.KINDS.values()) + [Pin, Supply, Buffer]


def everything():
    """One circuit with a part of every kind, and both boards with a pin of each sort in use."""
    c = Circuit()
    c.battery("V+", "GND", 9)
    c.resistor("V+", "a", 220)
    c.led("a", "GND", color="green")
    c.capacitor("a", "GND", 1e-6)
    c.light_sensor("V+", "b")
    c.line_sensor("V+", "GND", "b")
    c.potentiometer("V+", "w", "GND")
    c.switch("b", "GND")
    c.diode("w", "GND")
    c.npn("V+", "q", "GND")
    c.npn("V+", "q", "GND", model="2N2222")
    c.npn("V+", "q", "GND", model="TIP120")
    c.diode("w", "GND", model="1N4007")
    c.inductor("V+", "q", 10e-3)
    c.motor("V+", "q")
    c.relay("V+", "q", "w", "x", "y")
    c.soil_probe("V+", "w")
    c.motion_sensor("V+", "w", "GND")
    c.sound_sensor("V+", "x", "GND")
    c.nmos("V+", "g", "GND")
    c.regulator("V+", "GND", "out")
    c.piezo("a", "GND")
    c.servo("V+", "GND", "w")
    c.tmp36("V+", "t", "GND")
    c.ultrasonic("V+", "t", "e", "GND")


    c.clock_module("V+", "GND", "w", "b")
    c.mpu6050("V+", "GND", "w", "b")
    c.oled("V+", "GND", "w", "b")


    c.lcd_backpack("V+", "GND", "w", "b")


    c.dht11("V+", "b", "GND")


    c.slot_sensor("V+", "GND", "b")


    c.shift_register("V+", "GND", "w", "b", "a", ["a"])
    c.motor_driver("V+", "V+", "GND", "w", "b", "a", "a", "b")


    c.uln2003("GND", "V+", ["w"], ["a"])
    c.stepper("V+", "a", "b", "w", "GND")


    c.lcd("w", "b", ["a", "a", "a", "a"], vdd="V+", backlight=None)


    c.i2c_lcd("V+", "GND", "sd", "sc")
    c.rotary_encoder("V+", "GND", "e1", "e2", "e3")
    c.ds18b20("V+", "q", "GND")
    c.touch_plate("b")
    FourDigitDisplay(c)
    c.gates("74hc00", "V+", "GND", [("w", "b", "a")])
    c.flip_flops("V+", "GND", [dict(d="w", cp="b", q="a")])
    c.counter("V+", "GND", "w", ["a"])
    c.decoder("V+", "GND", ["w", "b", "a", "a"], ["a"])
    c.schmitt("V+", "GND", [("w", "a")])
    c.button("b", "GND", bounce_ms=5)
    c.pixel_ring("V+", "w")
    c.card_reader("s1", "s2", "s3", "s4", "s5", vcc="V+")
    c.ir_receiver("i1", vcc="V+")
    uno, nano = Uno(), Nano()
    for board in (uno, nano):
        pwm = board.pin("D9")
        pwm.mode, pwm.duty = "output", 0.25
        board.pin("D2").mode = "input_pullup"
        board.pin("A0")
    return c.records() + uno.circuit.records(board=True) + nano.circuit.records(board=True)


# --- honest: every number traced, every word from the closed lists ----------------------------------------------------

def test_every_number_in_every_record_is_one_of_its_values():
    found = everything()
    assert {r.kind for r in found} == {cls.kind for cls in ALL_KINDS}             # every kind of part is here
    assert [(r.name, r.untraced()) for r in found if r.untraced()] == []


def test_lines_use_the_honest_model_s_words():
    h = records.honest()
    for r in everything():
        assert all(isinstance(line, h.Assumption) and line.about == "model" for line in r.lines)
        assert all(isinstance(line, h.Explanation) and line.kind == "unknown" for line in r.unknowns)
        assert all(line.subject == r.name for line in r.lines + r.unknowns)
        assert r.fidelity in h.LABELS


@pytest.mark.parametrize("cls", ALL_KINDS, ids=lambda c: c.kind)
def test_every_kind_describes_each_of_its_parameters(cls):
    part = Uno().pin("D9") if cls is Pin else None
    params = (part or _example(cls)).params()
    assert set(params) <= set(cls.units), "add units for %s" % sorted(set(params) - set(cls.units))
    assert set(cls.sources) <= set(cls.units)


@pytest.mark.parametrize("cls", ALL_KINDS, ids=lambda c: c.kind)
def test_every_kind_says_what_it_does_not_know(cls):
    assert cls.unknowns, "%s says nothing is unknown about the real part" % cls.kind
    assert all(records.honest().numbers_in(text) == [] for text in cls.unknowns)


def _example(cls):
    if cls is Supply:
        return Nano().circuit["5V supply"]
    if cls is Buffer:
        return Uno().circuit["L buffer"]
    return cls("X1")


# --- where a value came from ------------------------------------------------------------------------------------------

def test_a_value_the_circuit_sets_says_so_and_is_no_assumption():
    c = Circuit()
    c.resistor("a", "b", 220)
    r = c["R1"].record()
    (v, said, label), = r.shown
    assert (v.value, v.unit, v.si, said, label) == (220, "Ω", 220.0, "set in this circuit", None)
    assert [line.label for line in r.lines] == ["typical"]                      # only the rating is assumed


def test_a_default_left_alone_is_an_assumption_with_its_source_and_label():
    c = Circuit()
    c.potentiometer("a", "w", "b")
    r = c["POT1"].record()
    assert [(line.label, line.text) for line in r.lines[:2]] == [
        ("typical", "end-to-end resistance is 10 kΩ: a common 10 kΩ knob"),
        ("ideal", "turn, from end b to end a is 0.5: funground's default: half way")]
    c["POT1"].ohms = 4700
    assert [said for _, said, _ in c["POT1"].record().shown] == ["set in this circuit",
                                                                "funground's default: half way"]


def test_an_led_s_forward_voltage_comes_from_its_colour_unless_it_is_set():
    c = Circuit()
    c.led("a", "b", color="blue")
    c.led("a", "b", color="blue", forward_volts=3.2)
    first, second = (c[n].record() for n in ("LED1", "LED2"))
    assert first.shown[1][1:] == ("a typical 5 mm LED of its colour", "typical")
    assert first.shown[1][0].value == 3.0
    assert second.shown[1][1:] == ("set in this circuit", None)


def test_a_board_s_own_parts_say_the_board_set_them():
    uno = Uno()
    said = {v.name: s for v, s, _ in uno.circuit["L resistor"].record().shown}
    assert said == {"resistance": "set by the board or its program"}


def test_ratings_carry_their_label_and_source():
    c = Circuit()
    c.light_sensor("a", "b")
    rating = c["LDR1"].record().lines[-1]
    assert (rating.label, rating.text) == ("datasheet", "rated at most 0.1 W (GL5528 datasheet (100 mW))")
    assert [v.name for v in rating.values] == ["rating.max_power"]


def test_a_part_with_no_rating_says_it_is_not_known():
    c = Circuit()
    c.capacitor("a", "b", 1e-6)
    texts = [line.text for line in c["C1"].record().unknowns]
    assert texts[0].startswith("No rating is known for it")


def test_numbers_are_shown_with_a_prefix_and_kept_in_si():
    c = Circuit()
    c.capacitor("a", "b", 4.7e-7)
    v = c["C1"].record().values[0]
    assert (v.value, v.unit, v.si) == (470, "nF", 4.7e-7)


# --- printing ---------------------------------------------------------------------------------------------------------

def test_the_card_prints_each_part_and_leaves_the_board_out_unless_asked():
    uno = Uno()
    uno.circuit.resistor("D9", "x", 220)
    card = uno.circuit.card()
    assert card.startswith("R1 (resistor, ideal)\n  resistance: 220 Ω, set in this circuit")
    assert "5V supply" not in card and "5V supply" in uno.circuit.card(board=True)
    assert "? Its tolerance is not known" in card


def test_a_record_changes_nothing_in_the_document():
    c = Circuit()
    c.resistor("a", "b", 220)
    before = c.to_dict()
    c.card()
    assert c.to_dict() == before


# --- funground's module, or the copy ----------------------------------------------------------------------------------

def test_the_copy_has_funground_s_names_and_fields():
    core = pytest.importorskip("funground.core_contracts.honest")
    for name in ("Value", "Assumption", "Explanation"):
        assert ([(f.name, f.default) for f in dataclasses.fields(getattr(copy, name))]
                == [(f.name, f.default) for f in dataclasses.fields(getattr(core, name))]), name
    for name in ("LABELS", "ABOUTS", "KINDS"):
        assert getattr(copy, name) == getattr(core, name)
    assert records.honest() is core                                             # funground's own is used


def test_building_and_solving_import_no_funground():
    code = ("import sys\nfrom funground_circuits import Circuit\nc = Circuit()\nc.battery('V', 'GND', 5)\n"
            "c.resistor('V', 'GND', 100)\nc.solve()\nprint('funground' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "False"
