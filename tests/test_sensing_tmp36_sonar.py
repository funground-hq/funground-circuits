"""CIR-16 on #27: the TMP36's and the HC-SR04's range, noise and response, as their datasheets give them (the
arithmetic is funground_circuits.sensing, shared with the LDR's part on main)."""
from __future__ import annotations

import math
import os

import pytest

import funground_circuits as circuits
from funground_circuits import Circuit
from funground_circuits import parts as P

repath = pytest.mark.skipif(os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native",
                            reason="the TMP36 and the HC-SR04 are solved by the repath engine only")


# --- the TMP36 ---------------------------------------------------------------------------------------------------------

def thermometer(celsius=25.0, **kw):
    c = Circuit()
    uno = circuits.Uno(c, onboard_led=False)
    t = c.tmp36("5V", "A0", "GND", celsius=celsius, name="TEMP1", **kw)
    return c, uno, t


def test_its_range_is_its_datasheet_s_and_it_stops_at_the_ends():
    t = P.TMP36("T")
    assert (t.FIGURES["low"].value, t.FIGURES["high"].value) == (-40.0, 125.0)
    for celsius, volts in ((25, 0.75), (-40, 0.1), (-60, 0.1), (125, 1.75), (150, 1.75)):
        t.celsius = celsius
        assert t.out_volts == pytest.approx(volts)


def test_its_error_reads_off_as_its_datasheet_allows():
    t = P.TMP36("T", celsius=25.0, error_celsius=-1.5)
    assert t.out_volts == pytest.approx(0.735) and t.FIGURES["accuracy"].value == 2.0


@repath
def test_by_default_it_reads_the_air_at_once():
    c, uno, t = thermometer(25.0)
    assert c.solve().v("A0") == pytest.approx(0.75, abs=1e-3) and t.state() is None
    assert "error_celsius" not in t.params()


@repath
def test_responding_it_follows_the_air_with_its_time_constant():
    c, uno, t = thermometer(20.0, respond=True)
    c.solve()
    t.celsius = 30.0
    uno.advance(60.0)
    c.solve()
    assert t.out_volts == pytest.approx(0.5 + 0.01 * (30 - 10 * math.exp(-1)), rel=1e-6)
    uno.advance(1200.0)
    c.solve()
    assert t.out_volts == pytest.approx(0.8)


@repath
def test_noisy_its_output_wanders_by_its_stated_figure():
    c, uno, t = thermometer(25.0, noise=True, seed=2)
    volts = []
    for _ in range(300):
        uno.advance(0.01)
        volts.append(c.solve().v("A0"))
    mean = sum(volts) / len(volts)
    rms = math.sqrt(sum((v - mean) ** 2 for v in volts) / len(volts))
    assert mean == pytest.approx(0.75, abs=2e-4) and rms == pytest.approx(0.5e-3, rel=0.2)


@repath
def test_it_explains_what_it_reads_when_that_is_not_the_air():
    c, uno, t = thermometer(25.0, error_celsius=1.5)
    assert "is at 25 °C and reads 26.5 °C" in c.solve().explain("TEMP1")


def test_its_records_trace_every_number():
    assert P.TMP36("T").record().untraced() == []
    assert P.Ultrasonic("U").record().untraced() == []


# --- the HC-SR04 -------------------------------------------------------------------------------------------------------

def sonar(distance_cm=100.0, **kw):
    c = Circuit()
    uno = circuits.Uno(c, onboard_led=False)
    us = c.ultrasonic("5V", "D9", "D10", "GND", distance_cm=distance_cm, name="US1", **kw)
    return c, uno, us


def ping(uno):
    uno.write(9, 1)
    uno.advance(10e-6)
    uno.write(9, 0)
    return uno.pulse_in(10)


@repath
@pytest.mark.parametrize("cm, answers", [(1.0, False), (2.0, True), (400.0, True), (450.0, False)])
def test_its_range_is_2_to_400_cm_and_past_it_no_echo_comes_back(cm, answers):
    c, uno, us = sonar(cm)
    width = ping(uno)
    assert (width == round(2 * cm / 100 / 343 * 1e6)) if answers else width == 0 or width == 38000


@repath
def test_noisy_each_measurement_wanders_by_3_mm():
    c, uno, us = sonar(50.0, noise=True, seed=4)
    cms = [ping(uno) * 1e-6 * 343 / 2 * 100 for _ in range(200)]
    mean = sum(cms) / len(cms)
    rms = math.sqrt(sum((x - mean) ** 2 for x in cms) / len(cms))
    assert mean == pytest.approx(50.0, abs=0.1) and rms == pytest.approx(0.3, rel=0.2)


@repath
def test_responding_its_burst_comes_before_the_echo():
    took = []
    for respond in (False, True):
        c, uno, us = sonar(100.0, respond=respond)
        uno.write(9, 1)
        uno.advance(10e-6)
        uno.write(9, 0)
        before = c.time
        width = uno.pulse_in(10)
        took.append(c.time - before)
        assert width == 5831
    assert took[1] - took[0] == pytest.approx(200e-6, abs=1e-9)        # eight cycles of 40 kHz


def test_its_figures_are_labelled():
    for part in (P.TMP36("T"), P.Ultrasonic("U")):
        assert {f.label for f in part.FIGURES.values()} <= {"datasheet", "typical"}
    assert P.Ultrasonic.FIGURES["burst"].value == pytest.approx(200e-6)


@repath
def test_noisy_sensors_go_into_a_document_and_come_back():
    c, uno, t = thermometer(21.0, error_celsius=0.5, respond=True, noise=True, seed=3)
    c.ultrasonic("5V", "D9", "D10", "GND", distance_cm=30.0, noise=True, respond=True, seed=8, name="US1")
    back = Circuit.from_dict(c.to_dict())
    assert (back["TEMP1"].error_celsius, back["TEMP1"].respond, back["TEMP1"].seed) == (0.5, True, 3)
    assert (back["US1"].noise, back["US1"].respond, back["US1"].seed) == (True, True, 8)
