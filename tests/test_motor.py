"""FC-S-041 (CIR-26): a DC motor over time, driven from a pin by a TIP120, and its kick when switched off.

The motor is a resistance R, an inductance L and a back-EMF k ω; its speed ω rises with its torque k i against an
inertia J and a friction B ω. So: at rest it takes V / R; free, it settles where k i = B ω, at ω = V k / (k² + R B);
its speed rises with a mechanical time constant of about J R / k². Each test states which of these it checks.
"""
from __future__ import annotations

import math

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit
from funground_circuits.engines import chosen
from funground_circuits.instruments import capture

repath = pytest.mark.skipif(chosen() == "native", reason="the motor is solved by the repath engine only")
M = P.MOTOR


def on_battery(volts=6.0):
    c = Circuit("motor")
    c.battery("v", "GND", volts, name="B1")
    c.motor("v", "GND", name="M1")
    return c


def driven(flyback=True):
    c = Circuit("driven")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("6V", "GND", 6, name="B1")
    c.motor("6V", "k", name="M1")
    if flyback:
        c.diode("k", "6V", model="1N4007", name="D1")
    c.resistor("D9", "b", 1000, name="RB")
    c.npn("k", "b", "GND", model="TIP120", name="Q1")
    return c, uno


# --- the motor on a battery -------------------------------------------------------------------------------------
@repath
def test_running_free_it_settles_where_its_torque_meets_its_friction():
    r = on_battery().solve()                           # steady: the speed it ends at
    m = r.part("M1")
    omega = 6.0 * M["k"] / (M["k"] ** 2 + M["ohms"] * M["friction"])
    assert m["rpm"] == pytest.approx(omega * 60 / (2 * math.pi), rel=1e-4)     # about 10800 rpm, as its record says
    assert m["amps"] == pytest.approx(M["friction"] * omega / M["k"], rel=1e-4)  # about 0.14 A
    assert m["back_emf"] == pytest.approx(6.0 - m["amps"] * M["ohms"], rel=1e-4)


@repath
def test_it_starts_at_its_stall_current_and_speeds_up_with_its_time_constant():
    c = on_battery()
    c.run(2e-3)                                        # 2 ms: five of the winding's own L / R (0.4 ms), barely turning
    assert c["M1"].amps == pytest.approx(6.0 / M["ohms"], rel=0.05)
    final = 6.0 * M["k"] / (M["k"] ** 2 + M["ohms"] * M["friction"])
    tau = M["inertia"] * M["ohms"] / (M["k"] ** 2 + M["ohms"] * M["friction"])   # about 0.1 s
    c.run(tau - 2e-3)
    assert c["M1"].speed == pytest.approx(final * (1 - math.exp(-1)), rel=0.03)  # 63 % of the way at one tau


@repath
def test_held_still_it_takes_its_stall_current():
    c = Circuit("stall")
    c.battery("v", "GND", 6, name="B1")
    c.motor("v", "GND", stalled=True, name="M1")
    r = c.solve()
    assert r.part("M1")["amps"] == pytest.approx(2.4, rel=1e-4) and r.part("M1")["rpm"] == 0
    assert "not turning (held still)" in r.explain("M1") and "every time it starts" in r.explain("M1")


@repath
def test_a_load_slows_it_and_it_draws_more():
    free = on_battery().solve().part("M1")
    c = Circuit("loaded")
    c.battery("v", "GND", 6, name="B1")
    c.motor("v", "GND", load_torque=2e-3, name="M1")
    loaded = c.solve().part("M1")
    amps = (M["friction"] * 6.0 + M["k"] * 2e-3) / (M["k"] ** 2 + M["ohms"] * M["friction"])   # k i = B w + T
    assert loaded["rpm"] < free["rpm"] and loaded["amps"] == pytest.approx(amps, rel=1e-4)


@repath
def test_its_speed_is_carried_from_one_run_to_the_next():
    one, many = on_battery(), on_battery()
    one.run(0.2)
    for _ in range(20):
        many.run(0.01)
    assert many["M1"].speed == pytest.approx(one["M1"].speed, rel=0.005)


def test_the_motor_agrees_with_ngspice_on_the_same_numbers():
    from funground_circuits import ngspice
    if chosen() == "native" or not ngspice.available():
        return                                         # Repath only, and only where ngspice is installed
    c = Circuit("motor and a resistor")
    c.battery("v", "GND", 6, name="B1")
    c.resistor("v", "m", 1.0)
    c.motor("m", "GND", name="M1")
    assert c.solve().v("m") == pytest.approx(ngspice.operating_point(c)["m"], abs=1e-3)


# --- driven from a pin, and switched off -----------------------------------------------------------------------------
@repath
def test_driven_by_a_tip120_it_runs_and_the_driver_survives_its_start():
    c, uno = driven()
    uno.write(9, 1)
    uno.advance(0.001)
    start = uno.now()
    assert start.part("M1")["amps"] > 1.8              # near stall at first: the driver must take it
    assert [q for q in start.problems if q.part == "Q1"] == []   # a TIP120 can (5 A, 1.5 W here)
    uno.advance(1.0)
    r = uno.now()
    assert 9000 < r.part("M1")["rpm"] < 10800 and r.part("M1")["amps"] < 0.2
    assert "back-EMF" in r.explain("M1")
    assert "M1 is a coil, so its current carries on" in r.explain("D1")


@repath
def test_a_2n2222_cannot_take_the_start():
    c = Circuit("small driver")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("6V", "GND", 6, name="B1")
    c.motor("6V", "k", name="M1")
    c.diode("k", "6V", model="1N4007", name="D1")
    c.resistor("D9", "b", 220, name="RB")
    c.npn("k", "b", "GND", model="2N2222", name="Q1")
    uno.write(9, 1)
    uno.advance(0.001)
    assert any(q.kind == "over_rating" and q.part == "Q1" for q in uno.now().problems)   # 2 A on a 600 mA part


@repath
@pytest.mark.parametrize("flyback", [False, True])
def test_switched_off_the_spike_is_the_same_however_the_run_is_cut(flyback):
    """Its first 2 µs are stepped at 10 ns at most, so one advance and a capture every 10 ns find nearly the same."""
    peaks = []
    for fine in (False, True):
        c, uno = driven(flyback)
        uno.write(9, 1)
        uno.advance(1.0)
        uno.write(9, 0)
        if fine:
            _, volts = capture(c, 1.5e-6, ["k"], 10e-9)
            peaks.append(max(volts["k"]))
        else:
            uno.advance(0.001)
            peaks.append(c["Q1"].peak_volts)
    if flyback:
        assert peaks[0] == pytest.approx(6.8, abs=0.2) and peaks[1] == pytest.approx(peaks[0], abs=0.2)
    else:
        assert peaks[0] > 60 * 5 and peaks[1] == pytest.approx(peaks[0], rel=0.1)


@repath
def test_without_a_diode_the_tip120_s_limit_is_named():
    c, uno = driven(flyback=False)
    uno.write(9, 1)
    uno.advance(1.0)
    uno.write(9, 0)
    uno.advance(0.001)
    words = uno.now().explain("Q1")
    assert "when the current in M1 was cut off" in words and "A real TIP120 never gets there: at about 60 V" in words


@repath
def test_the_lesson_s_trace_draws():
    import importlib.util
    from pathlib import Path
    tool = Path(__file__).resolve().parents[1] / "tools" / "lessons" / "motor_trace.py"
    if not tool.exists():
        return                                         # outside the repository (Pyodide's copy of the tests)
    spec = importlib.util.spec_from_file_location("motor_trace", tool)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = module.svg()
    assert text.startswith("<svg") and "breaks down at 60 V" in text and text.count("<polyline") == 3


# --- the part -----------------------------------------------------------------------------------------------------
def test_its_record_is_honest_and_says_its_numbers_are_assumed():
    rec = P.Motor("M1").record()
    assert rec.untraced() == [] and rec.fidelity == "simplified"
    assert all(label in ("typical", "ideal") for _, _, label in rec.shown if label)
    assert "Simplified: a DC motor as a resistance, an inductance and a back-EMF" in str(rec)
    assert P.KINDS["dc_motor"] is P.Motor


def test_it_goes_into_and_comes_out_of_a_document():
    c = Circuit("doc")
    c.motor("v", "GND", load_torque=1e-3, name="M1")
    back = Circuit.from_dict(c.to_dict())
    assert isinstance(back["M1"], P.Motor) and back["M1"].load_torque == 1e-3


@pytest.mark.skipif(chosen() != "native", reason="the native engine's refusal")
def test_the_native_engine_refuses_it_by_name():
    with pytest.raises(ValueError, match="dc_motor 'M1' is solved by the repath engine only"):
        on_battery().solve()
