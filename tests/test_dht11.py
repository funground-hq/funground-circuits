"""FC-S-046 (CIR-5): a DHT11 temperature and humidity sensor, read by the board as Arduino's DHT libraries do.

The answer's shape is the DHT11 datasheet's: five bytes, humidity's whole and tenths, temperature's whole and tenths,
then a checksum, the low byte of the four added up; its range 20 to 90 % and 0 to 50 °C; 3 to 5.5 V; a second to
settle after power, and a second between readings.
"""
from __future__ import annotations

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit


def sensor(**kw):
    c = Circuit("dht")
    uno = circuits.Uno(c, onboard_led=False)
    c.dht11("5V", "D2", "GND", name="DHT1", **kw)
    uno.advance(1.0)                                   # a second to settle after power
    return c, uno, c["DHT1"]


def test_it_answers_with_five_bytes_and_a_checksum():
    c, uno, dht = sensor(celsius=23.4, humidity=61.7)
    r = uno.dht_read(2)
    assert r == [62, 0, 23, 0, 85] and uno.dht_problem == ""
    assert (r[0] + r[1] + r[2] + r[3]) & 0xFF == r[4]
    assert uno.pin("D2").mode == "input_pullup"                    # the line let go, as a library leaves it


def test_a_read_takes_23_ms_of_circuit_time():
    c, uno, dht = sensor()
    t = c.time
    uno.dht_read(2)
    assert abs(c.time - t - 0.023) < 1e-9


def test_it_needs_a_second_after_power_and_between_readings():
    c = Circuit("dht")
    uno = circuits.Uno(c, onboard_led=False)
    c.dht11("5V", "D2", "GND", name="DHT1")
    assert uno.dht_read(2) is None and "needs 1 s to settle first" in uno.dht_problem
    uno.advance(1.0)
    assert uno.dht_read(2) is not None
    assert uno.dht_read(2) is None and "needs 1 s between readings" in uno.dht_problem
    uno.advance(1.0)
    assert uno.dht_read(2) is not None


def test_it_keeps_to_its_range_and_whole_numbers():
    c, uno, dht = sensor(celsius=-5, humidity=97)
    assert uno.dht_read(2)[:4] == [90, 0, 0, 0]
    dht.celsius, dht.humidity = 62.0, 3.0
    uno.advance(1.0)
    assert uno.dht_read(2)[:4] == [20, 0, 50, 0]


def test_what_stops_it_answering_is_named():
    c, uno, dht = sensor()
    assert uno.dht_read(3) is None and "nothing answers on D3" in uno.dht_problem
    c.resistor("D2", "GND", 100, name="R1")                       # something holds DATA down
    assert uno.dht_read(2) is None and "D2 stays LOW" in uno.dht_problem


def test_too_little_on_its_vcc():
    c = Circuit("dht")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("B", "GND", 2.5, name="BAT1")
    c.dht11("B", "D2", "GND", name="DHT1")
    uno.advance(1.0)
    assert uno.dht_read(2) is None and "needs 3 V" in uno.dht_problem
    assert "too little to work" in uno.now().explain("DHT1")


def test_two_on_one_pin_collide():
    c, uno, dht = sensor()
    c.add(P.HumiditySensor("DHT2", powered_at=-1.0), "5V", "D2", "GND")
    assert uno.dht_read(2) is None and "DHT1 and DHT2" in uno.dht_problem


def test_the_bare_sensor_works_with_the_pins_own_pull_up():
    c, uno, dht = sensor(module=False)
    assert uno.dht_read(2) == [45, 0, 22, 0, 67]
    assert len(dht.resistors()) == 1


def test_its_record_explain_and_document():
    c, uno, dht = sensor()
    assert dht.record().untraced() == []
    assert dht.to_dict() == {"kind": "dht11", "name": "DHT1", "nodes": {"vcc": "5V", "data": "D2", "gnd": "GND"},
                             "params": {"celsius": 22.0, "humidity": 45.0, "module": True, "powered_at": 0.0}}
    assert P.KINDS["dht11"] is P.HumiditySensor
    text = uno.now().explain("DHT1")
    assert "feels 22 °C and 45 % humidity" in text and "draws 100 µA" in text
