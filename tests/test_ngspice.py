"""The native solver against ngspice, on the same circuits with the same model numbers. Skipped without ngspice."""
from __future__ import annotations

import math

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
