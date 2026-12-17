"""FC-S-063: a push button whose contact bounces, a counter that miscounts it, and an RC with a 74HC14 Schmitt-trigger
inverter that counts it right. Every test runs on the chosen engine."""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit


def board():
    c = Circuit("debounce")
    return c, circuits.Uno(c, onboard_led=False)


def bouncy(seed=0):
    c, uno = board()
    c.resistor("5V", "N", 10000, name="R1")
    c.button("N", "GND", name="BTN", bounce_ms=5, seed=seed)
    return c, uno


def levels(c, uno, ms=6.0, every_ms=0.1):
    out = []
    for _ in range(int(round(ms / every_ms))):
        uno.advance(every_ms / 1000.0)
        out.append(int(uno.now().v("N") > 2.5))
    return out


def test_a_switch_does_not_bounce_unless_asked_and_its_document_is_unchanged():
    c, _ = board()
    s = c.button("a", "GND", name="B")
    assert s.params() == {"closed": False, "momentary": True} and "never bounces" in s.assumptions
    s.closed = True
    assert s.conducting and not s.bouncing


def test_a_press_touches_at_once_then_bounces_and_settles_closed():
    c, uno = bouncy()
    c["BTN"].closed = True
    assert c.solve().v("N") < 0.01                       # no time yet: the contact has just touched
    seen = levels(c, uno)
    changes = sum(1 for a, b in zip(seen, seen[1:]) if a != b)
    assert changes >= 2 and seen[-1] == 0               # it broke and made again, and ended closed
    assert not c["BTN"].bouncing and c["BTN"].contact
    c["BTN"].closed = False
    seen = levels(c, uno)
    assert seen[-1] == 1 and not c["BTN"].contact        # let go: it bounces too, and ends open


def test_the_same_seed_bounces_the_same_way_and_another_seed_differs():
    runs = []
    for seed in (0, 0, 7):
        c, uno = bouncy(seed)
        c["BTN"].closed = True
        runs.append(levels(c, uno))
    assert runs[0] == runs[1] and runs[0] != runs[2]


def test_the_explanation_says_it_is_still_bouncing():
    c, uno = bouncy()
    c["BTN"].closed = True
    uno.advance(1e-5)
    said = uno.now().explain("BTN")
    assert "still bouncing" in said and "pressed" in said


def counted(debounced, presses=5):
    c, uno = bouncy()
    clock = "N"
    if debounced:
        c.resistor("N", "C", 10000, name="R2")
        c.capacitor("C", "GND", 1e-6, name="C1")
        c.schmitt("5V", "GND", [("C", "X"), ("X", "CLK")], name="U2")
        clock = "CLK"
    c.counter("5V", "GND", clock, [], mr="D3", second=("U1.1Q3", [], "D3"), name="U1")
    uno.write(3, 1)
    uno.advance(0.1)
    uno.write(3, 0)
    for _ in range(presses):
        c["BTN"].closed = True
        uno.advance(0.05)
        c["BTN"].closed = False
        uno.advance(0.05)
    return c["U1"].count(2) * 16 + c["U1"].count(1)


def test_a_counter_on_a_bouncing_button_counts_too_many():
    assert counted(debounced=False) == 44


def test_an_rc_and_a_74hc14_count_each_press_once():
    assert counted(debounced=True) == 5


def test_a_schmitt_input_keeps_its_level_between_its_two_thresholds():
    c = Circuit()
    c.battery("5V", "GND", 5.0)
    src = c.battery("in", "GND", 0.0, name="VIN")
    c.schmitt("5V", "GND", [("in", "y")], name="U1")
    outs = []
    for v in (0.0, 2.0, 2.6, 2.7, 2.0, 1.6, 1.5, 0.0):
        src.volts = v
        c.revision += 1
        c.solve()
        outs.append(c["U1"].bit("1y"))
    #         0 V  2.0 2.6 2.7  2.0 1.6 1.5 0 V: HIGH above 2.65 V, LOW below 1.55 V, kept in between
    assert outs == [1, 1, 1, 0, 0, 0, 1, 1]
    assert "goes HIGH above 2.65 V and LOW below 1.55 V" in c.solve().explain("U1")


def test_the_74hc14_and_a_bouncing_button_go_through_the_document_with_traced_records():
    c, _ = bouncy(seed=3)
    c.schmitt("5V", "GND", [("N", "y")], name="U1")
    again = Circuit.from_dict(c.to_dict())
    assert again["BTN"].bounce_ms == 5 and again["BTN"].seed == 3 and again["U1"].kind == "74hc14"
    for name in ("BTN", "U1"):
        assert c[name].record().untraced() == []
    assert "bounces its own way" in str(c["BTN"].record().unknowns)


def test_a_74hc14_has_six_inverters():
    c, _ = board()
    with pytest.raises(ValueError, match="six inverters"):
        c.schmitt("5V", "GND", [("a", "b")] * 7)
    assert isinstance(c.schmitt("5V", "GND", [], name="U9"), P.SchmittInverter)
