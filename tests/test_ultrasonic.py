"""FC-S-036 (CIR-5): the HC-SR04 ultrasonic distance sensor, timed with pulse_in (PULSE: 3 projects in the catalogue)."""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit
from funground_circuits.engines import chosen

repath = pytest.mark.skipif(chosen() == "native", reason="the HC-SR04 is solved by the repath engine only")


def rig(distance_cm=100.0, vcc="5V"):
    c = Circuit("distance")
    uno = circuits.Uno(c, onboard_led=False)
    c.ultrasonic(vcc, "D9", "D10", "GND", distance_cm=distance_cm, name="US1")
    return c, uno


def ping(uno, width=10e-6):
    """As an Arduino sketch does it: trig HIGH for ``width``, then LOW, then time the echo."""
    uno.write(9, 1)
    uno.advance(width)
    uno.write(9, 0)
    return uno.pulse_in(10)


@repath
@pytest.mark.parametrize("cm", [2, 17.15, 100, 400])
def test_the_echo_lasts_58_us_a_centimetre(cm):
    c, uno = rig(cm)
    start = c.time
    micros = ping(uno)
    assert micros == round(2 * cm / 100 / 343 * 1e6)
    assert micros / 58 == pytest.approx(cm, rel=0.01)           # Arduino's usual cm = duration / 58
    assert c.time - start == pytest.approx(10e-6 + micros * 1e-6, abs=1e-6)   # the circuit's time moved with it


@repath
@pytest.mark.parametrize("cm", [None, 1, 500])
def test_nothing_in_range_gives_a_38_ms_echo(cm):
    c, uno = rig(cm)
    assert ping(uno) == 38000
    assert "nothing in its range" in uno.now().explain("US1")


@repath
def test_no_trigger_or_a_short_one_gets_no_echo():
    c, uno = rig()
    start = c.time
    assert uno.pulse_in(10, timeout=0.5) == 0                    # nothing was sent: it waits out the timeout
    assert c.time - start == pytest.approx(0.5)
    assert ping(uno, width=0) == 0                               # HIGH then LOW at once: under 10 µs
    assert ping(uno, width=5e-6) == 0
    assert ping(uno, width=10e-6) == 5831


@repath
def test_each_trigger_is_answered_once():
    c, uno = rig()
    assert ping(uno) == 5831
    assert uno.pulse_in(10, timeout=0.1) == 0


@repath
def test_a_sensor_on_3v3_does_not_answer():
    c, uno = rig(vcc="3V3")
    assert ping(uno) == 0


@repath
def test_an_echo_longer_than_the_timeout_is_0():
    c, uno = rig(None)
    uno.write(9, 1)
    uno.advance(10e-6)
    uno.write(9, 0)
    assert uno.pulse_in(10, timeout=0.02) == 0


@repath
def test_its_echo_is_driven_from_its_supply_and_read_by_the_pin():
    c, uno = rig()
    us = c["US1"]
    us.echoing = True
    r = uno.now()
    assert r.part("US1")["echo_volts"] == pytest.approx(5.0, abs=0.05)
    assert uno.digital_read(10) == 1
    us.echoing = False
    assert uno.now().part("US1")["amps"] == pytest.approx(0.015, rel=0.01)
    assert uno.digital_read(10) == 0


@repath
def test_pulse_in_times_high_pulses_only():
    c, uno = rig()
    with pytest.raises(ValueError, match="level=1"):
        uno.pulse_in(10, level=0)


@repath
def test_it_goes_into_and_comes_out_of_a_document():
    c = Circuit()
    c.ultrasonic("p", "t", "e", "GND", distance_cm=None, name="US1")
    back = Circuit.from_dict(c.to_dict())
    assert back["US1"].nodes == ("p", "t", "e", "GND") and back["US1"].distance_cm is None
    assert P.KINDS["hcsr04"] is P.Ultrasonic
