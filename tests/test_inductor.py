"""FC-S-040 (CIR-12 slice): an inductor over time, the spike when it is switched off, and the diode that clamps it.

The numbers: a coil of L henries behind R ohms from V volts carries V/R in the end, and (V/R)(1 - e^(-t R/L)) on the
way (its time constant L/R). Switched off, its current must go somewhere: through a flyback diode, the coil's own
current flows on and dies away; with nothing, the model's voltage climbs as far as the coil's energy pushes it, and
the over_voltage check reports it against the switch's datasheet rating.
"""
from __future__ import annotations

import math

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit
from funground_circuits.engines import chosen

repath = pytest.mark.skipif(chosen() == "native", reason="coils are solved by the repath engine only")


def rl(henries=10e-3, ohms=10.0, volts=12.0):
    c = Circuit("rl")
    c.battery("v", "GND", volts, name="B1")
    c.inductor("v", "m", henries, name="L1")
    c.resistor("m", "GND", ohms, name="R1")
    return c


def relay(flyback):
    """A relay's coil (10 mH, 24 Ω) on 12 V, switched by a 2N2222 from pin 9; a 1N4007 across it if ``flyback``."""
    c = Circuit("relay")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("12V", "GND", 12, name="B1")
    c.inductor("12V", "m", 10e-3, name="L1")
    c.resistor("m", "k", 24, name="RW")                # the coil's own wire
    if flyback:
        c.diode("k", "12V", model="1N4007", name="D1")
    c.resistor("D9", "b", 1000, name="RB")
    c.npn("k", "b", "GND", model="2N2222", name="Q1")
    return c, uno


# --- over time ---------------------------------------------------------------------------------------------------
@repath
def test_steady_a_coil_is_a_wire():
    r = rl().solve()
    assert r.part("L1")["amps"] == pytest.approx(1.2, rel=1e-6)
    assert abs(r.part("L1")["volts"]) < 1e-6


@repath
@pytest.mark.parametrize("t", [0.2e-3, 1e-3, 3e-3])
def test_the_current_rises_with_its_time_constant(t):
    c = rl()
    c.run(t)
    assert c["L1"].amps == pytest.approx(1.2 * (1 - math.exp(-t / 1e-3)), rel=0.005)


@repath
def test_its_current_is_carried_from_one_run_to_the_next():
    one, two = rl(), rl()
    one.run(1e-3)
    for _ in range(4):
        two.run(0.25e-3)
    assert two["L1"].amps == pytest.approx(one["L1"].amps, rel=0.002)


# --- switched off -------------------------------------------------------------------------------------------------
@repath
def test_without_a_diode_the_spike_is_reported_with_the_model_s_number_and_the_real_limit():
    c, uno = relay(flyback=False)
    uno.write(9, 1)
    uno.advance(0.01)
    assert c["L1"].amps == pytest.approx(0.49, rel=0.02)          # 12 V over 24 Ω, less the transistor's 0.1 V
    uno.write(9, 0)
    uno.advance(0.01)
    r = uno.now()
    assert c["Q1"].peak_volts > 1000                               # the simplified model's spike: kilovolts
    found = [q for q in r.problems if q.part == "Q1"]
    assert [q.kind for q in found] == ["over_voltage"]
    words = r.explain("Q1")
    assert "kV across it" in words and "simplified model" in words
    assert "A real 2N2222 never gets there: at about 40 V it breaks down" in words
    assert "this is why the diode is there" in words


@repath
def test_with_a_flyback_diode_the_spike_is_clamped_and_the_current_dies_away_through_it():
    c, uno = relay(flyback=True)
    uno.write(9, 1)
    uno.advance(0.01)
    uno.write(9, 0)
    uno.advance(20e-6)                                             # just after: the coil's current is in the diode
    r = uno.now()
    assert r.part("D1")["amps"] == pytest.approx(c["L1"].amps, rel=0.01) and c["L1"].amps > 0.4
    assert c["Q1"].peak_volts < 12 + 1.0                           # the supply plus one diode drop
    uno.advance(0.01)
    r = uno.now()
    assert abs(c["L1"].amps) < 1e-3                                # gone, through the coil's own 24 Ω
    assert [q for q in r.problems if q.kind == "over_voltage"] == []


@repath
def test_the_peak_is_forgotten_once_the_circuit_changes():
    c, uno = relay(flyback=False)
    uno.write(9, 1)
    uno.advance(0.01)
    uno.write(9, 0)
    uno.advance(0.001)
    assert c["Q1"].peak_volts > 1000
    uno.write(9, 1)                                                # a new run: switched on again
    uno.advance(0.001)
    assert c["Q1"].peak_volts < 13.0                               # from the 12 V it was off at, down: no spike
    assert [q for q in uno.now().problems if q.kind == "over_voltage"] == []


# --- a steady over-voltage, and the ratings -----------------------------------------------------------------------
def test_a_steady_voltage_past_a_diode_s_breakdown_is_reported():
    c = Circuit("backwards")
    c.battery("p", "GND", 150, name="B1")
    c.resistor("p", "a", 10000)
    c.diode("GND", "a", name="D1")                                 # a 1N4148 holds off 100 V
    found = {q.kind for q in c.solve().problems if q.part == "D1"}
    assert found == {"reversed", "over_voltage"}


@pytest.mark.parametrize("cls, volts", [(P.NPN, 40), (P.NPN2N2222, 40), (P.Darlington, 60), (P.NMOS, 60),
                                        (P.Diode, 100), (P.Rectifier, 1000)], ids=lambda x: getattr(x, "kind", x))
def test_each_switch_and_diode_says_what_it_breaks_down_at(cls, volts):
    part = cls("X1")
    assert part.rating.max_volts == volts
    assert "breaks down beyond %d V" % volts in str(part.record()) or "breaks down beyond %g kV" % (volts / 1000) in str(
        part.record())


def test_its_record_says_what_is_not_modelled():
    rec = P.Inductor("L1").record()
    assert rec.untraced() == [] and rec.fidelity == "simplified"
    assert any("winding resistance" in str(u) for u in rec.unknowns)
    assert P.KINDS["inductor"] is P.Inductor


def test_it_goes_into_and_comes_out_of_a_document():
    c = rl()
    back = Circuit.from_dict(c.to_dict())
    assert back["L1"].henries == 10e-3 and isinstance(back["L1"], P.Inductor)


@pytest.mark.skipif(chosen() != "native", reason="the native engine's refusal")
def test_the_native_engine_refuses_it_by_name():
    with pytest.raises(ValueError, match="inductor 'L1' is solved by the repath engine only"):
        rl().solve()


# --- without a coil, nothing changes (FC-S-040 review) ----------------------------------------------------------------
@repath
def test_without_a_coil_a_pin_still_changes_at_once_and_no_peak_is_kept():
    """The 250 ns ramp and the peak-keeping are for circuits with a coil only: the same circuit without one gets the
    pin's new level as a steady source, keeps only each run's last sample, and keeps no peak."""
    from funground_circuits import repath_engine as R

    c = Circuit("no coil")
    uno = circuits.Uno(c, onboard_led=False)
    c.resistor("D9", "b", 1000)
    c.npn("k", "b", "GND", model="2N2222", name="Q1")
    c.resistor("5V", "k", 100)
    c.capacitor("k", "GND", 1e-6)                      # something that remembers, so runs are live
    uno.write(9, 1)
    uno.advance(0.01)
    c["pin D9"].level = 0
    net, _ = R.netlist(c, capacitors_held=True, pins_switch=False)
    pin = next(x for x in net["components"] if x["name"] == "pin D9")
    assert pin["waveform"] == {"type": "dc", "value": 0.0}     # at once, as before FC-S-040
    uno.write(9, 0)
    uno.advance(0.01)
    assert c["Q1"].peak_volts is None
    assert not any(isinstance(p, P.Inductor) for p in c.parts)


@repath
def test_with_a_coil_the_pin_ramps_over_250_ns():
    from funground_circuits import repath_engine as R

    c, uno = relay(flyback=True)
    uno.write(9, 1)
    uno.advance(0.001)
    c["pin D9"].level = 0                              # as write() does, before the board builds its next run
    net, _ = R.netlist(c, capacitors_held=True, pins_switch=False)
    pin = next(x for x in net["components"] if x["name"] == "pin D9")
    assert pin["waveform"] == {"type": "pwl", "points": [[0.0, 5.0], [250e-9, 0.0]]}
    assert "pin edges ramp over 250 ns when a coil is present" in str(P.Inductor("L1").record())
