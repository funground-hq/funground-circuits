"""FC-S-034 (CIR-21): a transistor, a MOSFET and a regulator, solved by Repath, each with a fidelity and a record.

Every number here is Repath's (the native engine refuses these parts by name), checked against what the parts'
datasheets lead one to expect, and Kirchhoff's current law at the battery.
"""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit
from funground_circuits.engines import NativeEngine, chosen

repath = pytest.mark.skipif(chosen() == "native", reason="these parts are solved by the repath engine only")


def five_leds(switch, base_ohms=1000, write=1):
    """Five red LEDs, each behind 150 ohms, from an Uno's 5V; ``switch`` ("pin", "npn" or "nmos") lets D9 turn
    them on."""
    c = Circuit("five LEDs on " + switch)
    uno = circuits.Uno(c)
    for k in range(1, 6):
        c.resistor("D9" if switch == "pin" else "5V", "a%d" % k, 150, name="R%d" % k)
        c.led("a%d" % k, "GND" if switch == "pin" else "k", name="LED%d" % k)
    if switch == "npn":
        c.resistor("D9", "b", base_ohms, name="RB")
        c.npn("k", "b", "GND", name="Q1")
    elif switch == "nmos":
        c.nmos("k", "D9", "GND", name="M1")
        c.resistor("D9", "GND", 10000, name="RG")
    uno.write(9, write)
    return c, c.solve()


# --- the lesson's three circuits ----------------------------------------------------------------------------------------

@repath
def test_five_leds_straight_from_a_pin_overload_it():
    c, r = five_leds("pin")
    assert r.part("pin D9")["amps"] == pytest.approx(0.0545, rel=0.02)
    assert any(q.kind == "over_rating" and q.part == "pin D9" for q in r.problems)


@repath
@pytest.mark.parametrize("switch", ["npn", "nmos"])
def test_a_switch_lets_the_pin_light_five_leds(switch):
    c, r = five_leds(switch)
    assert r.ok and not [q for q in r.problems if q.kind == "over_rating"]
    leds = [r.part("LED%d" % k)["amps"] for k in range(1, 6)]
    assert all(0.017 < i < 0.020 for i in leds)                     # each near its 20 mA, none past it
    sw = r.part("Q1" if switch == "npn" else "M1")
    assert sw["amps"] == pytest.approx(sum(leds), rel=1e-6)        # all five go through the switch
    assert sw["volts"] < 0.2                                       # fully on: almost nothing across it
    pin = r.part("pin D9")["amps"]
    assert pin < 0.005 if switch == "npn" else pin < 0.001          # the pin gives a few mA, or nearly none


@repath
@pytest.mark.parametrize("switch", ["npn", "nmos"])
def test_d9_low_turns_the_leds_off(switch):
    c, r = five_leds(switch, write=0)
    assert all(abs(r.part("LED%d" % k)["amps"]) < 1e-9 for k in range(1, 6))
    assert "is off" in r.explain("Q1" if switch == "npn" else "M1")


@repath
def test_a_transistor_is_switched_fully_on_by_enough_base_current():
    c, r = five_leds("npn")
    q = r.part("Q1")
    assert q["base_amps"] == pytest.approx((4.9 - 0.785) / 1000, rel=0.02)
    assert q["base_volts"] == pytest.approx(0.785, abs=0.02)        # a silicon junction's 0.6 to 0.8 V
    assert q["watts"] == pytest.approx(q["volts"] * q["amps"] + q["base_volts"] * q["base_amps"])
    assert "fully on (saturated)" in r.explain("Q1")


@repath
def test_too_little_base_current_leaves_it_part_way_on():
    """100 kOhm lets 42 uA into the base: about beta (416) times that, 17 mA, flows, not the 95 mA the LEDs want."""
    c, r = five_leds("npn", base_ohms=100_000)
    q = r.part("Q1")
    assert 0.010 < q["amps"] < 0.030 and q["volts"] > 1.0
    assert q["amps"] / q["base_amps"] == pytest.approx(416.4, rel=0.15)
    assert "part-way on" in r.explain("Q1")


@repath
def test_a_mosfet_is_about_1_7_ohms_with_5_v_on_its_gate():
    c = Circuit()
    c.battery("V", "GND", 5)
    c.resistor("V", "d", 100)
    c.nmos("d", "V", "GND", name="M1")
    r = c.solve()
    m = r.part("M1")
    assert m["volts"] / m["amps"] == pytest.approx(1.75, rel=0.05)
    assert m["gate_volts"] == pytest.approx(5.0)


@repath
def test_below_its_threshold_a_mosfet_is_off():
    c = Circuit()
    c.battery("V", "GND", 5)
    c.battery("G", "GND", 1.5, name="BG")
    c.resistor("V", "d", 100)
    c.nmos("d", "G", "GND", name="M1")
    assert abs(c.solve().part("M1")["amps"]) < 1e-9


def test_a_gate_joined_to_nothing_is_reported():
    c = Circuit()
    c.battery("V", "GND", 5)
    c.resistor("V", "d", 100)
    c.nmos("d", "g", "GND", name="M1")
    assert "g" in c.floating_nets()                               # the gate is insulated: it joins nothing to GND
    if chosen() != "native":
        gate = [q for q in c.solve().problems if q.kind == "open" and q.part == "M1"]
        assert gate and "turns on or off by itself" in str(gate[0])


# --- the regulator ------------------------------------------------------------------------------------------------------

def regulated(volts_in, load_ohms):
    c = Circuit()
    c.battery("V", "GND", volts_in, name="B1")
    c.regulator("V", "GND", "out", name="U1")
    c.resistor("out", "GND", load_ohms, name="RL")
    return c.solve()


@repath
@pytest.mark.parametrize("volts_in, load_ohms", [(9, 1000), (9, 50), (12, 10), (7.5, 1000)])
def test_a_regulator_holds_5_v(volts_in, load_ohms):
    r = regulated(volts_in, load_ohms)
    u = r.part("U1")
    assert u["volts"] == pytest.approx(5.0, abs=0.01)
    assert u["amps"] == pytest.approx(5.0 / load_ohms, rel=0.01)
    assert u["in_amps"] == pytest.approx(u["amps"] + 0.005, rel=0.01)   # what it passes, and its own 5 mA
    assert u["in_amps"] == pytest.approx(r.part("B1")["amps"], rel=1e-6)   # all of the battery's current
    assert u["watts"] == pytest.approx(volts_in * u["in_amps"] - u["volts"] * u["amps"])
    assert not [q for q in r.problems if q.kind == "dropout"]


@repath
def test_below_its_dropout_the_output_sags_and_is_reported():
    r = regulated(6, 1000)
    assert 4.0 < r.part("U1")["volts"] < 4.5
    (q,) = [q for q in r.problems if q.kind == "dropout"]
    assert q.part == "U1" and "dropout" in str(q)


@repath
def test_a_regulator_making_too_much_heat_is_warned_about():
    r = regulated(12, 10)                          # 7 V across it at 0.5 A: 3.5 W, a TO-220 without a heatsink: 1.5 W
    assert r.part("U1")["watts"] == pytest.approx(7 * 0.5 + 12 * 0.005, rel=0.02)
    assert any(q.kind == "over_rating" and q.part == "U1" and "heat" in str(q) for q in r.problems)


@repath
def test_a_regulator_from_a_9_v_battery_feeds_a_transistor_switch():
    """The parts together: 9 V in, 5 V out, an NPN switching an LED from it."""
    c = Circuit()
    c.battery("V", "GND", 9, name="B1")
    c.regulator("V", "GND", "5", name="U1")
    c.battery("CTRL", "GND", 5, name="B2")
    c.resistor("CTRL", "b", 4700)
    c.resistor("5", "a", 150)
    c.led("a", "c")
    c.npn("c", "b", "GND", name="Q1")
    r = c.solve()
    assert r.part("U1")["volts"] == pytest.approx(5.0, abs=0.01)
    assert r.part("LED1")["amps"] == pytest.approx(0.019, rel=0.05)


@repath
def test_a_capacitor_on_a_regulator_s_output_charges_through_it():
    """A capacitor's current is read from the parts at its end (the plan): the pass transistor's emitter is one."""
    c = Circuit()
    c.battery("V", "GND", 9)
    c.regulator("V", "GND", "out", name="U1")
    c.resistor("out", "GND", 1000)
    c.capacitor("out", "GND", 10e-6, name="C1")
    r = c.run(0.05)
    assert r.part("U1")["volts"] == pytest.approx(5.0, abs=0.01)
    assert abs(r.part("C1")["amps"]) < 1e-4


@repath
def test_a_capacitor_at_a_transistor_s_collector_reads_its_current_by_kcl():
    from funground_circuits.repath_engine import netlist
    c = Circuit()
    c.battery("V", "GND", 5)
    c.resistor("V", "c", 1000)
    c.capacitor("c", "GND", 1e-6, name="C1")
    c.resistor("V", "b", 100_000)
    c.npn("c", "b", "GND", name="Q1")
    _, carriers = netlist(c, capacitors_held=True, pins_switch=False)
    how, plan = carriers["C1"]
    assert how == "kcl" and ("el", "Q1", 1.0) in plan[2]
    first = c.run(1e-4).part("C1")["amps"]
    c.run(0.05)
    assert abs(c.now().part("C1")["amps"]) < abs(first)          # charged: almost nothing flows into it


# --- the document, flows, the native engine's refusal ---------------------------------------------------------------

def test_the_parts_go_into_and_come_out_of_a_document():
    c = Circuit()
    c.npn("c", "b", "e", name="Q1")
    c.nmos("d", "g", "s", name="M1")
    c.regulator("i", "GND", "o", volts=3.3, name="U1")
    back = Circuit.from_dict(c.to_dict())
    assert [(p.kind, p.nodes) for p in back.parts] == [("npn", ("c", "b", "e")), ("nmos", ("d", "g", "s")),
                                                      ("regulator", ("i", "GND", "o"))]
    assert back["U1"].volts == 3.3


def test_each_part_says_how_true_it_is():
    assert (P.NPN.fidelity, P.NMOS.fidelity, P.Regulator.fidelity) == ("typical", "simplified", "simplified")
    assert P.NPN("Q").rating.label == "datasheet" and P.NMOS("M").rating.label == "datasheet"


@repath
def test_current_flows_collector_to_emitter_drain_to_source_and_in_to_out():
    c, r = five_leds("npn")
    assert (r.flow("Q1").source, r.flow("Q1").to) == ("k", "GND")
    c, r = five_leds("nmos")
    assert (r.flow("M1").source, r.flow("M1").to) == ("k", "GND")
    r = regulated(9, 100)
    assert (r.flow("U1").source, r.flow("U1").to) == ("V", "out")


@pytest.mark.parametrize("add", [lambda c: c.npn("V", "b", "GND", name="Q1"),
                                 lambda c: c.nmos("V", "V", "GND", name="Q1"),
                                 lambda c: c.regulator("V", "GND", "o", name="Q1")], ids=["npn", "nmos", "regulator"])
def test_the_native_engine_refuses_them_by_name(add):
    c = Circuit()
    c.engine = NativeEngine()
    c.battery("V", "GND", 5)
    c.resistor("V", "b", 1000)
    add(c)
    with pytest.raises(ValueError, match="'Q1' is solved by the repath engine only"):
        c.solve()


# --- the bench draws them --------------------------------------------------------------------------------------------
BENCH_SKETCH = '''
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("active parts")
uno = circuits.Uno(c)
c.battery("9V", "GND", 9, name="B1")
c.regulator("9V", "GND", "5", name="U1")
c.resistor("5", "a", 150)
c.led("a", "k")
c.resistor("D9", "b", 1000)
c.npn("k", "b", "GND", name="Q1")
c.resistor("5", "a2", 150)
c.led("a2", "k2")
c.nmos("k2", "D10", "GND", name="M1")
uno.write(9, 1)
uno.write(10, 1)
bench = circuits.Bench(uno)


def setup():
    f.size(960, 600)


def draw():
    bench.update()
    bench.draw()


f.run()
'''


@repath
def test_the_bench_draws_a_transistor_a_mosfet_and_a_regulator():
    import os
    funground = pytest.importorskip("funground")
    from funground import api

    os.environ["FUNGROUND_HEADLESS"] = "1"
    namespace = {"__name__": "__sketch__"}
    original = funground.run
    funground.run = lambda **_: api.active_sketch().run_namespace(namespace, fps=1000, max_frames=5)
    try:
        exec(compile(BENCH_SKETCH, "active_parts_sketch", "exec"), namespace)
    finally:
        funground.run = original
    bench = namespace["bench"]
    assert bench.result.ok
    lines = {p.name: bench._readings(p) for p in bench.circuit.parts if p.name in ("Q1", "M1", "U1")}
    assert lines["Q1"][0] == "NPN 2N3904" and lines["M1"][0] == "MOSFET 2N7000" and lines["U1"][0] == "5 V regulator"
