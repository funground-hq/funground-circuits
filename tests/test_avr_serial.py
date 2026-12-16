"""FC-S-025 (CIR-23 split 2 of the exploration): serial in and out of Repath's simulated ATmega328P, from Python.

These drive the binding directly (``funground_circuits_repath``), with a netlist written here, because nothing in
``funground_circuits`` uses the chip yet: no public Python name changes in this story. Firmware: ``tests/firmware``
(sources, ``build.sh`` and the committed ``.hex``). Design note: ``docs/developer/AVR_Device.md``.
"""

import json
from pathlib import Path

import pytest

import funground_circuits_repath as repath

FIRMWARE = Path(__file__).parent / "firmware"
BAUD = 115_200


def chip_netlist(hex_name, *, monitor=True):
    """An Uno's chip running ``hex_name``, pin 13 (PB5) on an LED's resistor, RX and TX on a serial monitor."""
    pins = {"PB5": {"output": "d13"}, "PD1": {"output": "tx"}}
    devices = [{"type": "mcu", "name": "U1", "firmware": (FIRMWARE / hex_name).read_text(),
                "pins": pins, "wake": "u1_wake"}]
    if monitor:
        pins["PD0"] = {"input": "rx"}
        devices.append({"type": "usb_serial", "name": "MON", "output": "rx"})
    return {
        "components": [{"type": "resistor", "name": "R13", "a": "pin13", "b": "0", "resistance": 1000.0}],
        "devices": devices,
        "bridges": [{"direction": "to_analog", "name": "B13", "net": "d13", "node": "pin13"}],
    }


def started(netlist, step=1e-4):
    sim = repath.Simulation(json.dumps(netlist))
    sim.begin_live(step)
    return sim


def state(sim, name="U1", serial_from=0):
    return json.loads(sim.mcu_state(name, serial_from))


def text(state_):
    return bytes(b["byte"] for b in state_["serial"]).decode("ascii")


def test_the_chip_says_hi_and_mcu_state_reads_it_with_no_voltage_decoding():
    sim = started(chip_netlist("blink_and_echo.hex"))
    sim.advance(0.002)
    s = state(sim)
    assert text(s) == "hi\n"
    assert s["sent"] == 3
    assert s["fault"] is None and s["fault_time"] is None
    assert s["notices"] == []
    # Each byte is 10 bits (start, 8 data, stop) at 16 MHz / (8 * 17) baud, so they leave about 85 us apart.
    times = [b["time"] for b in s["serial"]]
    assert all(t < 0.001 for t in times)
    for a, b in zip(times, times[1:]):
        assert b - a == pytest.approx(10 * 8 * 17 / 16e6, rel=0.02)


def test_the_receiver_reports_its_baud_rate():
    sim = started(chip_netlist("blink_and_echo.hex"))
    sim.advance(0.001)
    assert state(sim)["listening"] == pytest.approx(16e6 / (8 * 17))


def test_serial_from_gives_only_what_has_not_been_seen():
    sim = started(chip_netlist("blink_and_echo.hex"))
    sim.advance(0.002)
    first = state(sim)
    later = state(sim, serial_from=first["sent"])
    assert later["serial"] == [] and later["sent"] == 3
    assert text(state(sim, serial_from=1)) == "i\n"


def test_typed_bytes_come_back_plus_one():
    sim = started(chip_netlist("blink_and_echo.hex"))
    sim.advance(0.002)
    assert sim.send_serial("MON", b"abc", BAUD, sim.live_time())
    sim.advance(0.006)
    s = state(sim, serial_from=3)
    assert text(s) == "bcd"
    assert s["sent"] == 6
    # Typed at 2 ms; the last echo is out within a millisecond (three 87 us frames in, three out, 10 us polling).
    assert 0.002 < s["serial"][0]["time"] < s["serial"][-1]["time"] < 0.003


def test_sending_to_a_monitor_that_is_not_there_says_so():
    sim = started(chip_netlist("blink_and_echo.hex"))
    sim.advance(0.001)
    assert sim.send_serial("NOPE", b"a", BAUD, sim.live_time()) is False
    assert sim.send_serial("U1", b"a", BAUD, sim.live_time()) is False  # a chip is not a serial monitor


def test_mcu_state_of_something_that_is_not_a_chip_is_null():
    sim = started(chip_netlist("blink_and_echo.hex"))
    assert sim.mcu_state("NOPE", 0) == "null"
    assert sim.mcu_state("MON", 0) == "null"


def test_pin_13_still_blinks_into_the_circuit_while_serial_runs():
    sim = repath.Simulation(json.dumps(chip_netlist("blink_and_echo.hex")))
    meta = json.loads(sim.begin_live(1e-5))
    pin13 = meta["unknown_names"].index("v(pin13)")
    times, volts = [], []
    for k in range(1, 11):
        sim.advance(k * 0.001)
        times += sim.time()
        volts += sim.signal(pin13)
    rises = [t for (t0, v0), (t, v) in zip(zip(times, volts), zip(times[1:], volts[1:])) if v0 < 2.5 <= v]
    assert len(rises) >= 2
    periods = [b - a for a, b in zip(rises, rises[1:])]
    # High for 200 polls of 10 us, low for 200 more: 4 ms, plus the loop's own instructions (about 5 %), the same
    # every time. A real chip runs the same instructions in the same cycles.
    for p in periods:
        assert 0.004 < p < 0.0044
        assert p == pytest.approx(periods[0], abs=1e-6)


def test_an_unsimulated_peripheral_is_a_notice_with_its_time():
    sim = started(chip_netlist("thermometer.hex", monitor=False))
    sim.advance(0.001)
    s = state(sim)
    assert [n["peripheral"] for n in s["notices"]] == ["temperature"]
    assert 0 <= s["notices"][0]["time"] < 0.001
    assert s["fault"] is None


def test_the_committed_hex_matches_its_source(tmp_path):
    """Only where avr-gcc is installed: rebuilding from source gives the same bytes as the committed .hex."""
    import shutil
    import subprocess

    if not (shutil.which("avr-gcc") and shutil.which("avr-objcopy")):
        pytest.skip("avr-gcc is not installed (tests/firmware/build.sh says how)")
    for name in ("blink_and_echo", "thermometer"):
        shutil.copy(FIRMWARE / f"{name}.c", tmp_path)
        subprocess.run(["avr-gcc", "-mmcu=atmega328p", "-Os", "-o", f"{name}.elf", f"{name}.c"],
                       cwd=tmp_path, check=True)
        subprocess.run(["avr-objcopy", "-O", "ihex", f"{name}.elf", f"{name}.hex"], cwd=tmp_path, check=True)
        assert (tmp_path / f"{name}.hex").read_text() == (FIRMWARE / f"{name}.hex").read_text(), name
