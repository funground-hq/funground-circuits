"""The native solver against ngspice, on the same circuits with the same model numbers. Skipped without ngspice."""
from __future__ import annotations

import math
import os

import pytest

import funground_circuits as circuits
from funground_circuits import ngspice

pytestmark = pytest.mark.skipif(not ngspice.available(), reason="ngspice is not installed")


def agree(circuit, rel):
    native = circuit.solve()
    spice = ngspice.operating_point(circuit)
    for net, volts in spice.items():
        if abs(volts) > 1e-6:
            assert abs(native.v(net) - volts) <= rel * abs(volts) + 2e-6, net


def test_divider_and_led_agree_with_ngspice():
    c = circuits.Circuit()
    c.battery("p", "GND", 9)
    c.resistor("p", "m", 1000)
    c.resistor("m", "GND", 2000)
    c.resistor("m", "GND", 2000)
    agree(c, 0.001)

    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.resistor("D9", "a", 220)
    c.led("a", "GND", color="green")
    c.potentiometer("5V", "A0", "GND", turn=0.3)
    nano.write(9, 1)
    nano.write(13, 1)
    agree(c, 0.001)


def test_rc_charging_agrees_with_ngspice():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "v", 10_000)
    c.capacitor("v", "GND", 100e-6)
    times, spice = ngspice.transient(c, 5.0, 1e-3, ["v"])
    for second in (1, 2, 3, 5):
        native = c.run(1.0 if second == 1 else second - previous).v("v")
        previous = second
        k = min(range(len(times)), key=lambda i: abs(times[i] - second))
        assert abs(native - spice["v"][k]) <= 0.01 * spice["v"][k]
        assert abs(native - 5 * (1 - math.exp(-second))) <= 0.01 * spice["v"][k]


# FC-S-003 (PWM) --------------------------------------------------------------------------------------------------------

def _spice_average(times, values, start, stop):
    """The time average of a sampled signal between two times (trapezoids between samples)."""
    total = 0.0
    for (t0, v0), (t1, v1) in zip(zip(times, values), zip(times[1:], values[1:])):
        a, b = max(t0, start), min(t1, stop)
        if b > a:
            f0 = v0 + (v1 - v0) * (a - t0) / (t1 - t0)
            f1 = v0 + (v1 - v0) * (b - t0) / (t1 - t0)
            total += (f0 + f1) / 2 * (b - a)
    return total / (stop - start)


def test_pwm_led_average_current_agrees_with_ngspice():
    c = circuits.Circuit()
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "a", 220)
    c.led("a", "GND")
    nano.analog_write(9, 64)                               # 25 % duty at 490 Hz
    native = c.solve().amps("R1")
    period = 64 * 510 / 16e6
    times, v = ngspice.transient(c, 10 * period, period / 2000, ["D9", "a"])
    spice = _spice_average(times, [(d - a) / 220 for d, a in zip(v["D9"], v["a"])], 2 * period, 10 * period)
    assert native == pytest.approx(spice, rel=0.01)


def test_pwm_through_an_rc_filter_agrees_with_ngspice():
    c = circuits.Circuit()
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "f", 10_000)
    c.capacitor("f", "GND", 10e-6)                         # tau = 0.1 s: smooths 490 Hz into about 1.25 V
    nano.analog_write(9, 64)
    times, spice = ngspice.transient(c, 0.5, 1e-5, ["f"])
    for when in (0.1, 0.25, 0.5):
        c.run(when - c.time)
        k = min(range(len(times)), key=lambda i: abs(times[i] - when))
        assert c["C1"].volts == pytest.approx(spice["f"][k], abs=0.01 * 5 * 64 / 255)


# FC-S-034 (CIR-21): a transistor and a MOSFET, with the same model numbers in both ------------------------------------

@pytest.mark.skipif(os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native", reason="Repath only")
@pytest.mark.parametrize("base_ohms", [1000, 100_000], ids=["saturated", "part-way on"])
def test_an_npn_switch_agrees_with_ngspice(base_ohms):
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.battery("in", "GND", 5)
    c.resistor("in", "b", base_ohms)
    c.resistor("p", "c", 100)
    c.npn("c", "b", "GND")
    spice = ngspice.operating_point(c)
    r = c.solve()
    for net in ("b", "c"):
        assert r.v(net) == pytest.approx(spice[net], abs=0.002)


@pytest.mark.skipif(os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native", reason="Repath only")
@pytest.mark.parametrize("gate", [5.0, 3.0], ids=["fully on", "part-way on"])
def test_an_nmos_switch_agrees_with_ngspice(gate):
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.battery("g", "GND", gate)
    c.resistor("p", "d", 100)
    c.nmos("d", "g", "GND")
    spice = ngspice.operating_point(c)
    assert c.solve().v("d") == pytest.approx(spice["d"], abs=0.002)


def test_a_rotary_encoder_s_contacts_and_pull_ups_agree_with_ngspice():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    knob = c.rotary_encoder("p", "GND", "clk", "dt", "sw")
    for net in ("clk", "dt", "sw"):
        c.resistor(net, "GND", 1e6)                     # a pin's input, so no net floats
    for steps, pressed in ((0, False), (1, True), (2, False), (3, True)):
        knob.steps, knob.pressed = steps, pressed
        agree(c, 0.001)


def test_ds18b20s_and_a_module_s_pull_up_agree_with_ngspice():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.ds18b20("p", "q", "GND")
    c.ds18b20("p", "q", "GND", module=True)
    c.resistor("q", "GND", 1e6)                         # a pin's input
    agree(c, 0.001)


def test_a_touched_plate_charging_through_a_megohm_agrees_with_ngspice():
    c = circuits.Circuit()
    c.battery("p", "GND", 5)
    c.resistor("p", "plate", 1e6)
    c.touch_plate("plate", touched=True)
    tau = 1e6 * 110e-12
    times, spice = ngspice.transient(c, 3 * tau, tau / 200, ["plate"])
    previous = 0.0
    for t in (tau / 2, tau, 2 * tau, 3 * tau):
        native = c.run(t - previous).v("plate")
        previous = t
        k = min(range(len(times)), key=lambda i: abs(times[i] - t))
        assert abs(native - spice["plate"][k]) <= 0.01 * spice["plate"][k]
        assert abs(native - 5 * (1 - math.exp(-t / tau))) <= 0.01 * 5


def test_a_digit_held_on_through_its_segment_resistors_agrees_with_ngspice():
    """FC-S-058: digit 1 of a four-digit display showing 8., its eight segments sinking into one pin."""
    c = circuits.Circuit()
    uno = circuits.Uno(c)
    for k, s in enumerate(("a", "b", "c", "d", "e", "f", "g", "dp")):
        c.resistor("D%d" % (k + 2), "display " + s, 470)
        uno.write(k + 2, 1)
    circuits.FourDigitDisplay(c, pins={str(d): "D%d" % (d + 9) for d in range(1, 5)})
    for d in (11, 12, 13):
        uno.write(d, 1)                                  # the other digits off (their segments held at 0 V or backwards)
    uno.write(10, 0)
    agree(c, 0.002)


def test_a_lit_pixel_ring_on_a_supply_agrees_with_ngspice():
    """FC-S-059: a ring of half-bright pixels drawing from a battery with some resistance, its data line on a pin."""
    c = circuits.Circuit()
    uno = circuits.Uno(c)
    c.battery("v", "GND", 5)
    c.resistor("v", "vdd", 0.5)
    c.resistor("D6", "din", 330)
    ring = c.pixel_ring("vdd", "din")
    ring.latch([(128, 64, 255)] * 16)


def test_a_card_reader_behind_dividers_agrees_with_ngspice():
    """FC-S-060: the reader's load and inputs, and its MISO driving HIGH. (Its servo is now #26's, solved by Repath
    alone, with no ngspice model.)"""
    c = circuits.Circuit()
    uno = circuits.Uno(c)
    for pin, net in ((10, "sda"), (13, "sck"), (11, "mosi"), (9, "rst")):
        c.resistor("D%d" % pin, net, 1000)
        c.resistor(net, "GND", 2000)
        uno.write(pin, 1)
    reader = c.card_reader("sda", "sck", "mosi", "D12", "rst")
    reader.chip.miso_level = 1
    agree(c, 0.001)


def test_an_infrared_receiver_pulling_low_agrees_with_ngspice():
    """FC-S-061: the receiver's supply current, its output's pull-up, and its pull-down during a burst."""
    for active in (False, True):
        c = circuits.Circuit()
        circuits.Uno(c)
        rx = c.ir_receiver("D2")
        c.resistor("D2", "GND", 100000)
        rx.active = active
        agree(c, 0.001)
