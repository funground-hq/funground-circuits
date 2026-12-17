"""CIR-16 on #37: the DHT11's range, error, noise and response, as its datasheet gives them (the arithmetic is
funground_circuits.sensing, shared with the LDR's part on main and the TMP36's and HC-SR04's on #27)."""
from __future__ import annotations

import math

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit


def sensor(**kw):
    c = Circuit("dht")
    uno = circuits.Uno(c, onboard_led=False)
    c.dht11("5V", "D2", "GND", name="DHT1", **kw)
    uno.advance(1.0)                                   # a second to settle after power
    return c, uno, c["DHT1"]


def spread(xs):
    mean = sum(xs) / len(xs)
    return mean, math.sqrt(sum((x - mean) ** 2 for x in xs) / len(xs))


def test_its_figures_are_its_datasheet_s_or_labelled_typical():
    f = P.HumiditySensor.FIGURES
    assert (f["celsius_low"].value, f["celsius_high"].value) == (0.0, 50.0)
    assert (f["humidity_low"].value, f["humidity_high"].value) == (20.0, 90.0)
    assert (f["celsius_accuracy"].value, f["humidity_accuracy"].value) == (2.0, 5.0)
    assert f["humidity_time_constant"].label == "datasheet" and f["celsius_time_constant"].label == "typical"
    assert {x.label for x in f.values()} <= {"datasheet", "typical"}


def test_by_default_it_reads_exactly_and_its_document_is_unchanged():
    c, uno, dht = sensor(celsius=23.4, humidity=61.7)
    assert uno.dht_read(2) == [62, 0, 23, 0, 85]
    assert set(dht.params()) == {"celsius", "humidity", "module", "powered_at"}


def test_its_error_reads_off_and_still_stops_at_its_ends():
    c, uno, dht = sensor(celsius=23.0, humidity=60.0, error_celsius=-1.6, error_humidity=4.0)
    assert uno.dht_read(2)[:4] == [64, 0, 21, 0]
    dht.celsius, dht.humidity = 1.0, 88.0
    uno.advance(1.0)
    assert uno.dht_read(2)[:4] == [90, 0, 0, 0]


def test_responding_it_follows_a_change_with_its_time_constants():
    c, uno, dht = sensor(celsius=20.0, humidity=40.0, respond=True)
    assert uno.dht_read(2)[:4] == [40, 0, 20, 0]
    dht.celsius, dht.humidity = 30.0, 80.0
    t = c.time
    uno.advance(10.0)
    r = uno.dht_read(2)
    gone = c.time - t                                  # the read's own 23 ms included
    assert r[0] == round(80 - 40 * math.exp(-gone / 10.0)) == 65
    assert r[2] == round(30 - 10 * math.exp(-gone / 15.0)) == 25
    uno.advance(300.0)
    assert uno.dht_read(2)[:4] == [80, 0, 30, 0]


def test_noisy_each_reading_wanders_by_its_stated_figures():
    c, uno, dht = sensor(celsius=22.0, humidity=45.0, noise=True, seed=5)
    hs, cs = [], []
    for _ in range(400):
        r = uno.dht_read(2)
        hs.append(r[0])
        cs.append(r[2])
        assert (r[0] + r[2]) & 0xFF == r[4]
        uno.advance(1.0)
    h_mean, h_rms = spread(hs)
    c_mean, c_rms = spread(cs)
    assert abs(h_mean - 45.0) < 0.2 and 0.8 < h_rms < 1.3          # 1 % rms, then rounded to whole numbers
    assert abs(c_mean - 22.0) < 0.1 and 0.45 < c_rms < 0.7         # 0.5 °C rms, then rounded


def test_the_same_seed_gives_the_same_readings():
    runs = []
    for _ in range(2):
        c, uno, dht = sensor(noise=True, seed=9)
        out = []
        for _ in range(20):
            out.append(uno.dht_read(2)[:3])
            uno.advance(1.0)
        runs.append(out)
    assert runs[0] == runs[1] and len({tuple(r) for r in runs[0]}) > 1


def test_its_record_traces_every_number():
    assert P.HumiditySensor("D").record().untraced() == []


def test_it_goes_into_a_document_and_comes_back():
    c, uno, dht = sensor(error_celsius=1.0, error_humidity=-3.0, respond=True, noise=True, seed=4)
    back = Circuit.from_dict(c.to_dict())["DHT1"]
    assert (back.error_celsius, back.error_humidity, back.respond, back.noise, back.seed) == (1.0, -3.0, True, True, 4)
