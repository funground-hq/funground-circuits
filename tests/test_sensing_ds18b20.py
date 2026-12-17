"""CIR-16 on #49: the DS18B20's range, error, noise and response, as its datasheet gives them (the arithmetic is
funground_circuits.sensing, shared with the LDR's part on main, the TMP36's and HC-SR04's on #27 and the DHT11's on
#37). Its delay, the conversion time, was already its datasheet's (FC-S-055)."""
from __future__ import annotations

import math

from funground_circuits import Circuit
from funground_circuits import parts as P
from funground_circuits.board import Uno


def probe(**kw):
    c = Circuit()
    b = Uno(c)
    c.resistor("5V", "D2", 4700, name="R pull-up")
    t = c.ds18b20("5V", "D2", "GND", name="T1", **kw)
    b.sync()
    return c, b, t


def read(b):
    b.ds18b20_request("D2")
    return b.ds18b20_read("D2", 0)


def test_its_figures_are_its_datasheet_s_or_labelled_typical():
    f = P.TemperatureProbe.FIGURES
    assert (f["low"].value, f["high"].value, f["accuracy"].value, f["power_on"].value) == (-55.0, 125.0, 0.5, 85.0)
    assert (f["convert_12"].value, f["convert_9"].value) == (0.75, 0.09375)
    assert {x.label for x in f.values()} <= {"datasheet", "typical"}
    assert f["noise"].label == f["time_constant"].label == "typical"


def test_by_default_it_reads_exactly_and_its_document_is_unchanged():
    c, b, t = probe(celsius=21.3)
    assert read(b) == 21.3125
    assert "error_celsius" not in t.params()


def test_its_error_reads_off_and_its_range_still_holds():
    c, b, t = probe(celsius=21.3, error_celsius=0.4)
    assert read(b) == 21.6875
    t.celsius = 124.9
    assert read(b) == 125.0
    t.celsius = -80.0
    assert read(b) == -55.0


def test_before_its_first_conversion_it_still_reads_85():
    c, b, t = probe(celsius=20.0, error_celsius=1.0, noise=True, respond=True)
    assert b.ds18b20_read("D2", 0) == 85.0


def test_responding_it_follows_the_air_with_its_time_constant():
    c, b, t = probe(celsius=20.0, respond=True)
    assert read(b) == 20.0
    t.celsius = 30.0
    start = c.time
    b.advance(60.0)
    gone = c.time - start                              # the request is at this moment
    want = 30 - 10 * math.exp(-gone / 60.0)
    assert abs(read(b) - want) <= 0.0625 / 2 + 1e-9
    b.advance(1200.0)
    assert read(b) == 30.0


def test_noisy_each_conversion_wanders_by_its_stated_figure():
    c, b, t = probe(celsius=22.0, noise=True, seed=6)
    xs = [read(b) for _ in range(300)]
    mean = sum(xs) / len(xs)
    rms = math.sqrt(sum((x - mean) ** 2 for x in xs) / len(xs))
    assert abs(mean - 22.0) < 0.01 and 0.025 < rms < 0.06           # 0.03 °C rms, then rounded to 0.0625 °C
    assert all(abs(x / 0.0625 - round(x / 0.0625)) < 1e-9 for x in xs)


def test_its_record_traces_every_number():
    assert P.TemperatureProbe("T").record().untraced() == []


def test_it_goes_into_a_document_and_comes_back():
    c, b, t = probe(error_celsius=-0.3, respond=True, noise=True, seed=2)
    back = Circuit.from_dict(c.to_dict())["T1"]
    assert (back.error_celsius, back.respond, back.noise, back.seed) == (-0.3, True, True, 2)
