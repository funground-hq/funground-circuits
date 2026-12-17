"""The reference circuits R1 to R8 of spike FC-01 (lekhagar funground-circuits/spikes/01_backend), each against the
number worked out by hand. The tolerances are the spike's bars, written before the solver was."""
from __future__ import annotations

import json
import math

import pytest

import funground_circuits as circuits
from funground_circuits import engines

# These count the native solver's own time steps (docs/developer/Time_Steps.md). Under another engine there are none to
# count; FC-S-011's gate bar G-1 names exactly these two, set before any run.
native_only = pytest.mark.skipif(engines.chosen() != "native",
                                 reason="counts the native solver's own steps")


def close(value, expected, rel):
    return abs(value - expected) <= rel * abs(expected)


def led_on_pin(resistor=220, reversed_led=False, open_wire=False):
    c = circuits.Circuit("led on a pin")
    nano = circuits.Nano(c, onboard_led=False)
    if resistor:
        c.resistor("D9", "a", resistor)
    else:
        c.add(circuits.Resistor("wire", ohms=1e-3), "D9", "a")
    led_anode = "b" if open_wire else "a"
    if reversed_led:
        c.led("GND", led_anode)
    else:
        c.led(led_anode, "GND")
    nano.write(9, 1)
    return c, nano, nano.result


def kcl_ok(result, circuit, amps=1e-9):
    """Kirchhoff's current law: the currents into every net add up to (almost) nothing."""
    total = {}
    for p in circuit.parts:
        r = p.report(result.solution)
        if not r:
            continue
        if len(p.nodes) == 2:
            a, b = p.nodes
            i = r["amps"]
            if isinstance(p, circuits.VoltageSource):       # reported as leaving its plus end
                total[a] = total.get(a, 0) + i
                total[b] = total.get(b, 0) - i
            else:
                total[a] = total.get(a, 0) - i
                total[b] = total.get(b, 0) + i
    return all(abs(v) < amps for n, v in total.items() if n != "GND")


def test_r1_ohms_law():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "GND", 220)
    r = c.solve()
    assert r.ok and close(r.amps("R1"), 5 / 220, 0.001)        # 22.727 mA


def test_r2_dividers_and_kcl():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "m", 10_000)
    c.resistor("m", "GND", 10_000)
    r = c.solve()
    assert close(r.v("m"), 2.5, 0.001) and kcl_ok(r, c)

    c = circuits.Circuit()
    c.battery("p", "GND", 9)
    c.resistor("p", "m", 1000)
    c.resistor("m", "GND", 2000)
    c.resistor("m", "GND", 2000)
    r = c.solve()
    assert close(r.v("m"), 4.5, 0.001) and kcl_ok(r, c)


def test_r3_led_on_a_pin_takes_its_current_from_the_model():
    c, nano, r = led_on_pin()
    first_order = (5.0 - 2.0) / (220 + 25)                     # 12.2 mA
    assert close(r.amps("LED1"), first_order, 0.10)
    assert 1.9 < r.part("LED1")["volts"] < 2.1
    assert not r.problems
    nano.write(9, 0)                                            # LOW: the drive goes, the current falls
    assert abs(nano.result.amps("LED1")) < 1e-9


def test_r3_a_bigger_resistor_means_less_current():
    _, _, small = led_on_pin(220)
    _, _, big = led_on_pin(1000)
    assert big.amps("LED1") < small.amps("LED1") / 3


def test_r4_reversed_led_passes_almost_nothing():
    _, _, r = led_on_pin(reversed_led=True)
    assert abs(r.amps("LED1")) < 1e-6
    assert any(p.kind == "reversed" and p.part == "LED1" for p in r.problems)


def test_r5_no_resistor_converges_and_warns_with_the_numbers():
    _, _, r = led_on_pin(resistor=None)
    assert r.ok
    amps = r.amps("LED1")
    assert amps > 0.030
    warning = [p for p in r.problems if p.kind == "over_rating" and p.part == "LED1"]
    assert warning and "20 mA" in str(warning[0]) and "%.3g mA" % (amps * 1000) in str(warning[0])
    assert any(p.kind == "over_rating" and p.part == "pin D9" for p in r.problems)


def test_r6_an_open_wire_carries_nothing_and_is_named():
    _, _, r = led_on_pin(open_wire=True)
    assert abs(r.amps("LED1")) < 1e-9 and abs(r.amps("R1")) < 1e-9
    assert {p.kind for p in r.problems} >= {"open"}


def test_r7_capacitor_charges_with_its_time_constant():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "v", 10_000)
    c.capacitor("v", "GND", 100e-6)                             # tau = 1 s
    r = c.run(1.0)
    assert close(r.v("v"), 5 * (1 - math.exp(-1)), 0.01)        # 3.161 V
    r = c.run(4.0)
    assert close(r.v("v"), 5 * (1 - math.exp(-5)), 0.01)


def test_r7_the_frame_rate_does_not_change_the_answer():
    def charge(frames):
        c = circuits.Circuit()
        c.battery("p", "GND", 5)
        c.resistor("p", "v", 10_000)
        c.capacitor("v", "GND", 100e-6)
        for _ in range(frames):
            r = c.run(1.0 / frames)
        return r.v("v")
    assert abs(charge(60) - charge(13)) < 0.005


def test_r8_potentiometer_into_the_converter():
    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.potentiometer("5V", "A0", "GND", ohms=10_000, turn=0.25)
    assert nano.analog_read("A0") in (255, 256)
    c["POT1"].turn = 0.75                                       # turn the knob: the next reading sees it
    assert nano.analog_read("A0") in (767, 768)


def test_a_short_across_an_ideal_battery_is_reported_not_solved():
    c = circuits.Circuit()
    c.battery("p", "GND", 9)
    c.switch("p", "GND", closed=True)
    r = c.solve()
    assert not r.ok and r.problems[0].kind == "short"


def test_no_ground_is_reported():
    c = circuits.Circuit()
    c.battery("p", "n", 9)
    c.resistor("p", "n", 100)
    r = c.solve()
    assert not r.ok and r.problems[0].kind == "no_ground"


def test_the_document_round_trips_and_solves_the_same():
    c, nano, r = led_on_pin()
    c.capacitor("a", "GND", 1e-6)
    text = json.dumps(c.to_dict())
    again = circuits.Circuit.from_dict(json.loads(text))
    assert json.dumps(again.to_dict()) == text
    assert again.board is not None and again["pin D9"].level == 1
    assert again.solve().v("a") == pytest.approx(c.solve().v("a"), abs=1e-6)   # Newton stops within 1 µV


def test_explanations_use_the_computed_numbers():
    _, _, r = led_on_pin()
    text = r.explain("R1")
    amps = r.amps("R1")
    assert "%.3g mA" % (amps * 1000) in text and "220 Ω" in text
    assert any("led" in line for line in r.assumptions())


def test_the_table_lists_every_part_with_its_numbers():
    _, _, r = led_on_pin()
    text = r.table()
    assert "R1" in text and "LED1" in text and "pin D9" in text and "12.2 mA" in text


def test_supply_warns_past_its_rating():
    from funground_circuits.board import Nano
    c = circuits.Circuit()
    Nano(c)
    c.switch("5V", "GND", closed=True)
    kinds = [(p.kind, p.part) for p in c.solve().problems]
    assert ("over_rating", "5V supply") in kinds


def test_island_is_floating_not_an_error():
    c = circuits.Circuit()
    c.battery("a", "GND", 5)
    c.resistor("a", "GND", 1000)
    c.resistor("x", "y", 100)
    r = c.solve()
    assert "floating" in {p.kind for p in r.problems}
    assert "singular" not in {p.kind for p in r.problems}
    assert r.v("x") == pytest.approx(0, abs=1e-9)


def test_led_forward_volts_is_refitted_when_changed():
    c = circuits.Circuit()
    c.battery("a", "GND", 5)
    c.resistor("a", "b", 220)
    led = c.led("b", "GND", forward_volts=2.0)
    first = c.solve().v("b")
    led.forward_volts = 3.0
    assert c.solve().v("b") > first + 0.9


def test_now_does_not_move_time():
    c = circuits.Circuit()
    c.battery("a", "GND", 5)
    c.resistor("a", "b", 1000)
    c.capacitor("b", "GND", 1e-3)
    c.run(0.5)
    t, vb = c.time, c.last.v("b")
    assert c.now().v("b") == pytest.approx(vb, abs=1e-4)
    assert c.time == t


def test_board_result_is_fresh_after_adding_a_part():
    from funground_circuits.board import Nano
    c = circuits.Circuit()
    n = Nano(c)
    c.potentiometer("5V", "A0", "GND", turn=0.5)
    assert n.result.v("A0") == pytest.approx(2.5, abs=0.01)


# FC-S-005 (a time step from the circuit): trapezoidal steps sized by an error estimate --------------------------------

def _rc(ohms, farads):
    c = circuits.Circuit()
    c.battery("a", "GND", 5)
    c.resistor("a", "v", ohms)
    c.capacitor("v", "GND", farads)
    return c


@pytest.mark.parametrize("ohms, farads", [(1000, 10e-9), (10_000, 100e-6)])
def test_rc_follows_the_exact_curve_at_any_time_scale(ohms, farads):
    tau, c, t = ohms * farads, _rc(ohms, farads), 0.0
    for _ in range(40):                                   # five time constants, read every eighth of one
        t += tau / 8
        assert c.run(tau / 8).v("v") == pytest.approx(5 * (1 - math.exp(-t / tau)), abs=0.05)   # 1 % of 5 V


@native_only
def test_a_settled_circuit_takes_one_step_a_frame():
    c = _rc(10_000, 100e-6)
    c.run(10.0)                                           # ten time constants: settled
    before = c._stepping["steps"]
    for _ in range(60):
        c.run(1 / 60)
    assert c._stepping["steps"] - before <= 61


def test_a_switch_flipped_between_runs_does_not_ring():
    c = circuits.Circuit()
    c.battery("a", "GND", 5)
    c.switch("a", "s", closed=True)
    c.resistor("s", "v", 1000)
    c.capacitor("v", "GND", 1e-6)
    c.run(0.01)                                           # charged to 5 V
    c["S1"].closed = False
    c.resistor("v", "GND", 1000)                          # now it empties through 1 kΩ
    readings = [c.run(1e-4).v("v") for _ in range(50)]
    assert all(b <= a + 1e-9 for a, b in zip(readings, readings[1:]))   # only ever falls: no trapezoidal ringing
    assert readings[-1] == pytest.approx(5 * math.exp(-5e-3 / 1e-3), abs=0.05)


@native_only
def test_a_given_step_is_kept():
    c = _rc(1000, 1e-6)
    c.run(1e-3, step=1e-4)
    assert c._stepping["steps"] == 10


def test_a_run_of_no_time_changes_nothing():
    c = _rc(1000, 1e-6)
    c.run(1e-3)
    v = c["C1"].volts
    assert c.run(0, step=1e-4).v("v") == pytest.approx(v, abs=1e-5)   # now(): a 1 ns step moves it by µV
    assert c.run(-1.0).v("v") == pytest.approx(v, abs=1e-5)
    c.run(1e-3)                                           # and the next run still works
    assert c["C1"].volts > v


def test_a_far_too_fast_rc_does_not_hang():
    c = circuits.Circuit()                                # tau = 0.1 ps: every step is far longer than it
    c.battery("a", "GND", 5)
    c.resistor("a", "v", 1)
    c.capacitor("v", "GND", 0.1e-12)
    for _ in range(3):
        c.run(1e-9)
    assert c["C1"].volts == pytest.approx(5, abs=0.01)


# --- FC-S-011's independent review: four things the suite did not catch, under either engine --------------------------
def _battery_rc(ohms, farads):
    c = circuits.Circuit()
    c.battery("p", "GND", 9, name="B")
    c.resistor("p", "a", ohms, name="R")
    c.capacitor("a", "GND", farads, name="C")
    return c


def test_a_short_first_run_follows_the_curve():
    # A run's first step is short, whatever the run's length: one 0.1 ms backward Euler step was 4.5 % low.
    c = _battery_rc(1000, 1e-6)
    assert close(c.run(1e-4).v("a"), 9 * (1 - math.exp(-0.1)), 0.002)


def test_a_capacitor_carries_what_its_resistor_does():
    # In series, the same current at every moment (Kirchhoff): a step's mean current for C was 9 % off R's.
    c = _battery_rc(10e3, 10e-6)
    for _ in range(4):
        r = c.run(1 / 60)
        assert close(r.amps("C"), r.amps("R"), 1e-6)
        assert close(c["C"].amps, r.amps("R"), 1e-6)


def test_reading_between_frames_changes_nothing():
    # A board reads (now()) every frame; that must not restart, or perturb, the circuit's run.
    plain, read = _battery_rc(10e3, 10e-6), _battery_rc(10e3, 10e-6)
    for _ in range(5):
        a = plain.run(1 / 60).v("a")
        b = read.run(1 / 60).v("a")
        read.now()
        assert b == pytest.approx(a, abs=1e-9)


def test_a_settled_capacitor_carries_nothing():
    r = _battery_rc(1000, 1e-6).solve()
    assert r.amps("C") == 0.0


def test_a_negative_resistance_is_an_answer_not_an_exception():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "a", -100)
    c.resistor("a", "GND", 100)
    c.solve()                                             # a Result, with problems, whichever engine solves it


# --- FC-S-012: Repath is the default engine; the native solver is the spike's reference (FC-D-018) ----------------
def test_repath_is_the_default_and_native_is_asked_for(monkeypatch):
    monkeypatch.delenv(engines.ENVIRONMENT_VARIABLE, raising=False)
    assert engines.chosen() == "repath"
    monkeypatch.setenv(engines.ENVIRONMENT_VARIABLE, "native")
    assert circuits.Circuit().engine.name == "native"


def test_without_repath_a_circuit_says_so_and_never_falls_back(monkeypatch):
    from funground_circuits import repath_engine

    def missing():
        raise ValueError("Repath is not installed here")
    monkeypatch.setattr(repath_engine, "binding", missing)
    monkeypatch.delenv(engines.ENVIRONMENT_VARIABLE, raising=False)
    with pytest.raises(ValueError, match="FUNGROUND_CIRCUITS_ENGINE=native"):
        circuits.Circuit()


def test_a_repath_wheel_that_cannot_load_says_why_not_that_it_is_missing(monkeypatch):
    import builtins
    import sys
    from funground_circuits import repath_engine
    real = builtins.__import__

    def broken(name, *args, **kwargs):
        if name == "funground_circuits_repath":
            raise ImportError("libfoo.so: cannot open shared object file", name="libfoo")
        return real(name, *args, **kwargs)
    monkeypatch.setattr(repath_engine, "_reached", None)
    monkeypatch.delitem(sys.modules, "funground_circuits_repath", raising=False)
    monkeypatch.setattr(builtins, "__import__", broken)
    with pytest.raises(ValueError, match="installed but could not be loaded: libfoo.so"):
        repath_engine.binding()


def test_the_model_a_learner_is_told_is_the_one_that_solved(monkeypatch):
    # The parts' words describe Repath's diode; the native reference's diode is straight beyond 1 A (FC-S-012).
    from funground_circuits import repath_engine
    try:
        repath_engine.binding()
        both = (("native", "straight beyond 1 A"), ("repath", "hundredths of an ohm"))
    except ValueError:                                    # a run on the native reference alone (Pyodide without Repath)
        both = (("native", "straight beyond 1 A"),)
    for name, says in both:
        monkeypatch.setenv(engines.ENVIRONMENT_VARIABLE, name)
        c = circuits.Circuit()
        c.battery("p", "GND", 5)
        c.resistor("p", "a", 220)
        c.led("a", "GND")
        line = next(a for a in c.solve().assumptions() if a.startswith("led"))
        assert says in line
