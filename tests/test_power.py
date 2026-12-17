"""CIR-13: power and safety. How long a battery lasts, with what that assumes; a short across a real battery and too
much current are flagged; a part with no rating says so. Every sentence is honest (ADR-014), every number traced."""
from __future__ import annotations

import pytest

from funground_circuits import Circuit, Uno, records
from funground_circuits import parts as P
from funground_circuits.power import USABLE, _shown


def untraced(life):
    check = records.honest().untraced
    return [check(line) for line in (life.explanation,) + life.assumptions if check(line)]


def led_on(volts=9.0, ohms=470.0, **battery):
    c = Circuit()
    c.battery("plus", "GND", volts=volts, **battery)
    c.resistor("plus", "a", ohms=ohms)
    c.led("a", "GND")
    return c


# --- capacity --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("volts, mah", [(1.5, 2500), (3, 2500), (4.5, 2500), (6, 2500), (9, 550)])
def test_a_common_battery_has_a_typical_capacity(volts, mah):
    assert P.VoltageSource("B1", volts=volts).capacity_mah == mah


def test_any_other_voltage_has_none_until_it_is_given():
    b = P.VoltageSource("B1", volts=12)
    assert b.capacity_mah is None
    b.mah = 2000
    assert b.capacity_mah == 2000


def test_a_supply_has_no_capacity():
    assert Uno().circuit["5V supply"].capacity_mah is None


def test_capacity_is_saved_only_when_given():
    c = led_on()
    assert "mah" not in c.to_dict()["parts"][0]["params"]
    c["B1"].mah = 600
    again = Circuit.from_dict(c.to_dict())
    assert again["B1"].mah == 600


def test_the_record_shows_the_capacity_and_where_it_came_from():
    shown = {v.name: (v.value, v.unit, said, label) for v, said, label in led_on()["B1"].record().shown}
    assert shown["capacity"] == (550, "mAh", "a 9 V (PP3) alkaline battery, at a low steady draw", "typical")
    shown = {v.name: (said, label) for v, said, label in led_on(mah=600)["B1"].record().shown}
    assert shown["capacity"] == ("set in this circuit", None)


def test_the_record_says_when_the_capacity_is_not_known():
    record = led_on(volts=12)["B1"].record()
    assert any("capacity is not known" in line.text for line in record.unknowns)
    assert record.untraced() == []


# --- battery life ----------------------------------------------------------------------------------------------------

def test_hours_are_capacity_times_the_usable_share_over_the_draw():
    result = led_on().solve()
    life = result.battery_life()
    amps = result.amps("B1")
    assert life.hours == pytest.approx(550 * USABLE / (amps * 1000))
    assert life.explanation.kind == "result" and untraced(life) == []
    shown = "%g %s" % _shown(abs(amps), "A")                       # about 14.85 mA: 14.8 or 14.9 by the engine's last digit
    assert shown in ("14.8 mA", "14.9 mA")
    assert str(life).startswith("B1 gives %s. At that draw, 80 %% of its 550 mAh lasts about 29.6 hours." % shown)


def test_every_assumption_is_said_and_labelled():
    result = led_on().solve()
    life = result.battery_life()
    shown = "%g %s" % _shown(abs(result.amps("B1")), "A")         # 14.8 or 14.9 mA: it sits on the rounding edge
    assert [(a.label, a.text) for a in life.assumptions] == [
        ("simplified", "it gives %s all the time" % shown),
        ("simplified", "80 % of its capacity is usable before its voltage falls too far"),
        ("simplified", "it loses no charge by itself, sitting unused"),
        ("typical", "its capacity is 550 mAh: a 9 V (PP3) alkaline battery, at a low steady draw")]


def test_a_long_life_is_given_in_days():
    life = led_on(ohms=2200).solve().battery_life()
    assert life.hours > 48 and "days" in life.explanation.text and untraced(life) == []


def test_a_capacity_that_is_given_is_not_called_typical():
    life = led_on(mah=600).solve().battery_life()
    assert [a.label for a in life.assumptions] == ["simplified", "simplified", "simplified"]
    assert "600 mAh" in life.explanation.text


def test_an_unknown_capacity_is_said_to_be_unknown():
    life = led_on(volts=12).solve().battery_life()
    assert life.hours is None and life.explanation.kind == "unknown"
    assert "capacity is not known" in life.explanation.text and untraced(life) == []


def test_a_battery_nothing_draws_from_is_not_run_down():
    c = Circuit()
    c.battery("plus", "GND", volts=9)
    c.resistor("plus", "a", ohms=470)
    c.switch("a", "GND")
    life = c.solve().battery_life()
    assert life.hours is None and "does not run it down" in life.explanation.text


def test_a_switching_pin_s_average_draw_is_said_to_be_an_average():
    c = Circuit()
    c.battery("plus", "GND", volts=9)
    uno = Uno(c)
    c.resistor("D9", "a", ohms=220)
    c.led("a", "GND")
    c.resistor("plus", "GND", ohms=1000)
    pin = uno.pin("D9")
    pin.mode, pin.duty = "output", 0.25
    life = c.solve().battery_life("B1")
    assert life.assumptions[0].text.endswith("all the time (the average: a pin is switching)")
    assert untraced(life) == []


def test_which_battery_must_be_said_when_there_are_two():
    c = led_on()
    c.battery("x", "GND", volts=1.5)
    c.resistor("x", "GND", ohms=100)
    with pytest.raises(ValueError, match="2 batteries"):
        c.solve().battery_life()
    assert c.solve().battery_life("B2").mah == 2500
    with pytest.raises(ValueError, match="R1 is not a battery"):
        c.solve().battery_life("R1")


# --- safety ----------------------------------------------------------------------------------------------------------

def test_a_wire_across_a_real_battery_is_a_short_with_its_current():
    c = Circuit()
    c.battery("plus", "GND", volts=9, ohms=1.5)
    c.switch("plus", "GND", closed=True)
    result = c.solve()
    shorts = [str(q) for q in result.problems if q.kind == "short"]
    assert result.ok and shorts == ["B1 is shorted: its two ends are joined by wire or a closed switch, so only its "
                                    "own 1.5 Ω limits the current, 5.96 A. A real battery would get hot, and its "
                                    "voltage would fall."]


def test_a_wire_across_an_ideal_battery_is_still_not_solved():
    c = Circuit()
    c.battery("plus", "GND", volts=9)
    c.switch("plus", "GND", closed=True)
    result = c.solve()
    assert not result.ok and [q.kind for q in result.problems] == ["short"]


def test_too_much_current_is_flagged_and_a_battery_with_no_rating_says_so():
    result = led_on(volts=3, ohms=22).solve()
    assert [(q.kind, q.part) for q in result.problems] == [("over_rating", "LED1")]
    assert "No rating is known for B1" in result.explain("B1")
