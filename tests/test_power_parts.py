"""FC-S-039 (CIR-21, slice 2): the parts a motor or a lamp needs: a 2N2222, a TIP120 Darlington and a 1N4007.

Each test states what the datasheet or the model's own numbers say, and the tolerance it allows. CIR-26's motor
driver builds on these.
"""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit
from funground_circuits.engines import chosen

repath = pytest.mark.skipif(chosen() == "native", reason="transistors are solved by the repath engine only")


def lamp_rig(model="TIP120", lamp_ohms=12.0, base_ohms=1000.0, flyback=True):
    """Pin 9, through ``base_ohms``, switches a 12 V lamp (a resistor) with ``model``; a 1N4007 across the lamp."""
    c = Circuit("lamp")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("12V", "GND", 12, name="B1")
    lamp = c.resistor("12V", "k", lamp_ohms, name="LAMP")
    lamp.rating = P.Rating(max_power=15.0, source="a 12 V, 12 W lamp")
    if flyback:
        c.diode("k", "12V", model="1N4007", name="D1")
    c.resistor("D9", "b", base_ohms, name="RB")
    c.npn("k", "b", "GND", model=model, name="Q1")
    return c, uno


# --- the TIP120 -------------------------------------------------------------------------------------------------
@repath
def test_a_tip120_switches_an_amp_from_a_pin_s_few_milliamps():
    _, uno = lamp_rig()
    uno.write(9, 1)
    r = uno.now()
    q = r.part("Q1")
    assert q["amps"] == pytest.approx((12 - q["volts"]) / 12.0, rel=1e-3)        # the lamp sets the current
    assert q["amps"] > 0.9 and q["base_amps"] < 0.004                          # 3.6 mA from the pin: under 20 mA
    assert 0.5 < q["volts"] < 2.0                                              # the datasheet's most: 2 V at 3 A
    assert 1.0 < q["base_volts"] < 1.5                                         # two base-emitter drops
    assert "switched fully on" in r.explain("Q1") and "into heat" in r.explain("Q1")
    assert r.problems == []                                                    # the 1N4007 is not "reversed"


@repath
def test_a_tip120_with_too_big_a_load_is_over_its_free_air_rating():
    _, uno = lamp_rig(lamp_ohms=4.0)                   # 3 A: 0.77 V across it is 2.2 W, over 2 W without a heatsink
    uno.write(9, 1)
    found = [q for q in uno.now().problems if q.part == "Q1"]
    assert len(found) == 1 and "2 W in free air" in str(found[0])


@repath
def test_d9_low_turns_it_off():
    _, uno = lamp_rig()
    uno.write(9, 0)
    r = uno.now()
    assert abs(r.part("Q1")["amps"]) < 1e-6 and "is off" in r.explain("Q1")


@pytest.mark.skipif(chosen() == "native", reason="the TIP120 is solved by the repath engine only")
def test_the_tip120_agrees_with_ngspice_on_the_same_numbers():
    from funground_circuits import ngspice
    if not ngspice.available():
        return                                         # no ngspice here (as in Pyodide): nothing to compare with
    c = Circuit("darlington")
    c.battery("12V", "GND", 12, name="B1")
    c.battery("5V", "GND", 5, name="B2")
    c.resistor("12V", "k", 12.0)
    c.resistor("5V", "b", 1000.0)
    c.npn("k", "b", "GND", model="TIP120", name="Q1")
    ours, spice = c.solve(), ngspice.operating_point(c)
    for net in ("k", "b"):
        assert ours.v(net) == pytest.approx(spice[net], abs=0.01), net


# --- the 2N2222 -------------------------------------------------------------------------------------------------
@repath
def test_a_2n2222_carries_400_ma_within_its_rating_where_a_2n3904_is_over_its_own():
    for model, over in (("2N2222", False), ("2N3904", True)):
        _, uno = lamp_rig(model=model, lamp_ohms=30.0, base_ohms=220.0)
        uno.write(9, 1)
        r = uno.now()
        assert r.part("Q1")["amps"] == pytest.approx(0.4, rel=0.01)
        assert r.part("Q1")["volts"] < 0.1 and "saturated" in r.explain("Q1")
        assert any(q.kind == "over_rating" and q.part == "Q1" for q in r.problems) == over, model


# --- the 1N4007 -------------------------------------------------------------------------------------------------
def test_a_1n4007_drops_about_a_volt_at_an_amp():
    """Its datasheet: at most 1.1 V at 1 A. The model with its SPICE numbers gives a little less."""
    c = Circuit("rectifier")
    c.battery("p", "GND", 12, name="B1")
    c.resistor("p", "a", 11.2)
    c.diode("a", "GND", model="1N4007", name="D1")
    r = c.solve()
    d = r.part("D1")
    assert d["amps"] == pytest.approx(1.0, rel=0.05)
    assert 0.7 < d["volts"] < 1.1


@repath
def test_a_flyback_diode_the_wrong_way_round_is_reported_by_its_current():
    """Across the lamp but stripe to the transistor: it conducts as soon as the transistor is on, shorting the lamp.
    Not "reversed" (it is forward biased): an over_rating on its current, and the words say to turn it round."""
    c, uno = lamp_rig(flyback=False)
    c.diode("12V", "k", model="1N4007", name="D1")
    uno.write(9, 1)
    r = uno.now()
    assert r.part("D1")["amps"] > 1.0
    assert [q.kind for q in r.problems if q.part == "D1"] == ["over_rating"]
    assert "wrong way round" in r.explain("D1") and "Turn it round" in r.explain("D1")
    uno.write(9, 0)                                    # off, the mistake is hidden: nothing flows anywhere
    assert [q for q in uno.now().problems if q.part == "D1"] == []


def test_a_1n4148_backwards_on_its_own_is_still_reported():
    c = Circuit("backwards")
    c.battery("p", "GND", 9, name="B1")
    c.resistor("p", "a", 1000)
    c.diode("GND", "a", name="D1")                     # cathode to the + side, and nothing across it
    assert [q.kind for q in c.solve().problems] == ["reversed"]


# --- the records and the helpers ---------------------------------------------------------------------------------
@pytest.mark.parametrize("cls", [P.NPN2N2222, P.Darlington, P.Rectifier], ids=lambda c: c.kind)
def test_each_record_is_honest_and_names_its_datasheet(cls):
    rec = cls("X1").record()
    assert rec.untraced() == []
    assert cls("X1").rating.label == "datasheet"
    assert P.KINDS[cls.kind] is cls


def test_what_is_not_modelled_is_said():
    text = " ".join(str(u) for cls in (P.NPN2N2222, P.Darlington, P.Rectifier) for u in cls("X").record().unknowns)
    for words in ("knee current", "heatsink", "reverse recovery", "breaks down backwards"):
        assert words in text, words


def test_models_are_chosen_by_name_and_a_wrong_one_is_refused():
    c = Circuit("models")
    assert type(c.npn("c", "b", "GND", model="tip120")) is P.Darlington
    assert type(c.npn("c", "b", "GND")) is P.NPN
    assert type(c.diode("a", "GND", model="1N4007")) is P.Rectifier
    with pytest.raises(ValueError, match="2N3904, 2N2222, TIP120"):
        c.npn("c", "b", "GND", model="BC547")


def test_they_go_into_and_come_out_of_a_document():
    c = Circuit("doc")
    c.npn("c", "b", "GND", model="TIP120", name="Q1")
    c.npn("c", "b2", "GND", model="2N2222", name="Q2")
    c.diode("c", "GND", model="1N4007", name="D1")
    back = Circuit.from_dict(c.to_dict())
    assert [type(back[n]) for n in ("Q1", "Q2", "D1")] == [P.Darlington, P.NPN2N2222, P.Rectifier]


@pytest.mark.skipif(chosen() != "native", reason="the native engine's refusal")
def test_the_native_engine_refuses_the_transistors_by_name():
    _, uno = lamp_rig()
    with pytest.raises(ValueError, match="tip120 'Q1' is solved by the repath engine only"):
        uno.write(9, 1)
