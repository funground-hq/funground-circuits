"""FC-S-055 (ONEW): DS18B20 temperature sensors on a 1-Wire bus, read as OneWire and DallasTemperature do."""
from __future__ import annotations

import pytest

from funground_circuits import Circuit
from funground_circuits import parts as P
from funground_circuits.board import Nano, Uno


def bus(*celsius, pullup=True, board=Uno):
    c = Circuit()
    b = board(c)
    if pullup:
        c.resistor("5V", "D2", 4700, name="R pull-up")
    probes = [c.ds18b20("5V", "D2", "GND", celsius=t) for t in celsius]
    b.sync()
    return b, probes


# --- the sensor, against its datasheet ------------------------------------------------------------------------------

@pytest.mark.parametrize("celsius, raw", [(125, 0x07D0), (85, 0x0550), (25.0625, 0x0191), (10.125, 0x00A2),
                                          (0.5, 0x0008), (0, 0x0000), (-0.5, 0xFFF8), (-10.125, 0xFF5E),
                                          (-25.0625, 0xFE6F), (-55, 0xFC90)])
def test_its_temperature_bytes_are_its_datasheet_s_table(celsius, raw):
    t = P.TemperatureProbe("T1", converted=celsius)
    pad = t.scratchpad()
    assert pad[0] | pad[1] << 8 == raw


def test_at_power_up_its_scratchpad_is_its_datasheet_s_with_a_good_crc():
    assert P.TemperatureProbe("T1").scratchpad().hex(" ").upper() == "50 05 4B 46 7F FF 0C 10 1C"


def test_its_address_starts_with_its_family_code_and_ends_with_their_crc():
    t = P.TemperatureProbe("T1")
    assert t.address[0] == 0x28 and len(t.address) == 8
    assert P._crc8(t.address[:7]) == t.address[7] and P._crc8(t.address) == 0
    assert P.TemperatureProbe("T2").address != t.address
    assert P.TemperatureProbe("T9", serial=0x0123456789AB).address_text.startswith("28 AB 89 67 45 23 01")


@pytest.mark.parametrize("bits, step, seconds", [(12, 0.0625, 0.75), (11, 0.125, 0.375), (10, 0.25, 0.1875),
                                                 (9, 0.5, 0.09375)])
def test_each_resolution_has_its_step_and_its_conversion_time(bits, step, seconds):
    t = P.TemperatureProbe("T1", celsius=21.37, bits=bits)
    assert t.step == step and t.convert_seconds == seconds
    assert t.measure() == pytest.approx(round(21.37 / step) * step)


def test_it_keeps_to_its_range():
    assert P.TemperatureProbe("T1", celsius=200).measure() == 125
    assert P.TemperatureProbe("T1", celsius=-80).measure() == -55


# --- the bus, as DallasTemperature reads it -------------------------------------------------------------------------

@pytest.mark.parametrize("board", [Uno, Nano])
def test_it_reads_85_until_a_conversion_is_done_and_the_request_waits_for_it(board):
    b, (t,) = bus(21.37, board=board)
    assert b.ds18b20_read(2) == 85.0
    start = b.circuit.time
    assert b.ds18b20_request(2) == 0.75
    assert b.circuit.time - start == pytest.approx(0.75)
    assert b.ds18b20_read(2) == 21.375


def test_without_waiting_a_read_gives_the_last_conversion_until_the_new_one_is_done():
    b, (t,) = bus(30.0)
    b.ds18b20_request(2)
    t.celsius = 18.0
    b.ds18b20_request(2, wait=False)
    assert b.ds18b20_read(2) == 30.0                  # still converting
    b.advance(0.75)
    assert b.ds18b20_read(2) == 18.0


def test_a_read_takes_12_ms_of_the_circuit_s_time():
    b, _ = bus(20.0)
    start = b.circuit.time
    b.ds18b20_read(2)
    assert b.circuit.time - start == pytest.approx(0.012)


def test_many_sensors_share_one_wire_each_read_by_its_place_or_its_address():
    b, probes = bus(5.0, 20.0, 35.0)
    found = b.onewire_search(2)
    assert sorted(found) == sorted(p.address_text for p in probes) and len(set(found)) == 3
    order = sorted(probes, key=lambda p: [(x >> k) & 1 for x in p.address for k in range(8)])
    assert found == [p.address_text for p in order]   # the search's order: lowest bit first, 0 before 1
    b.ds18b20_request(2)
    assert [b.ds18b20_read(2, k) for k in range(3)] == [p.celsius for p in order]
    assert b.ds18b20_read(2, probes[2].address_text) == 35.0
    assert b.ds18b20_read(2, probes[0].address) == 5.0


def test_fewer_bits_coarser_steps_and_faster():
    b, (t,) = bus(21.37)
    assert b.ds18b20_resolution(2, 9) == 1
    start = b.circuit.time
    b.ds18b20_request(2)
    assert b.circuit.time - start == pytest.approx(0.09375)
    assert b.ds18b20_read(2) == 21.5
    with pytest.raises(ValueError, match="9, 10, 11 or 12 bits"):
        b.ds18b20_resolution(2, 8)


# --- what goes wrong, and says why ----------------------------------------------------------------------------------

def test_without_a_pull_up_nothing_answers_and_the_board_s_own_does_not_help():
    b, _ = bus(20.0, pullup=False)
    b.mode(2, "input_pullup")
    assert b.onewire_search(2) == []
    assert "needs a pull-up, 4.7 kilohms" in b.onewire_problem
    assert b.ds18b20_read(2) == P.DEVICE_DISCONNECTED_C == -127.0


def test_a_breakout_board_brings_its_own_pull_up():
    c = Circuit()
    b = Uno(c)
    c.ds18b20("5V", "D2", "GND", celsius=19.0, module=True)
    b.sync()
    b.ds18b20_request(2)
    assert b.ds18b20_read(2) == 19.0


def test_vdd_on_gnd_is_parasite_power_which_is_not_simulated():
    c = Circuit()
    b = Uno(c)
    c.resistor("5V", "D2", 4700)
    c.ds18b20("GND", "D2", "GND")
    b.sync()
    assert b.ds18b20_read(2) == -127.0 and "parasite power, which is not simulated" in b.onewire_problem


def test_it_works_on_3_3_v():
    c = Circuit()
    b = Uno(c)
    c.resistor("3V3", "D2", 4700)
    c.ds18b20("3V3", "D2", "GND", celsius=12.5)
    b.sync()
    b.ds18b20_request(2)
    assert b.ds18b20_read(2) == 12.5


def test_each_mistake_says_what_is_wrong():
    b, _ = bus(20.0)
    assert b.ds18b20_read(2, 3) == -127.0 and b.onewire_problem == "there is no sensor 3 on D2: 1 answers"
    assert b.ds18b20_read(2, "28 00 00 00 00 00 00 00") == -127.0
    assert b.onewire_problem.startswith("no sensor with address 28 00")
    assert b.onewire_search(4) == [] and "no DS18B20's DQ is joined to it" in b.onewire_problem


# --- its record, its sentence and the document ----------------------------------------------------------------------

def test_its_record_traces_every_number():
    _b, (t,) = bus(20.0)
    r = t.record()
    assert r.untraced() == []
    assert P.TemperatureProbe.sources["bits"][0] == "datasheet"
    assert "Parasite power" in " ".join(a.text for a in r.lines)


def test_explain_gives_its_address_and_what_a_conversion_would_give():
    b, (t,) = bus(21.37)
    text = b.now().explain("T1")
    assert t.address_text in text and "would give 21.375 °C" in text and "last converted 85 °C" in text


def test_the_document_keeps_what_it_last_converted_and_its_resolution():
    b, (t,) = bus(21.37)
    b.ds18b20_resolution(2, 10)
    b.ds18b20_request(2)
    again = Circuit.from_dict(b.circuit.to_dict())["T1"]
    assert (again.converted, again.bits, again.address) == (21.25, 10, t.address)
