"""FC-S-026 (CIR-23 split 2): a compiled Arduino sketch runs on Repath's simulated ATmega328P with the circuit attached.

The sketch is ``tests/firmware/arduino/blink_read.ino``, an ordinary Uno sketch, compiled with ArduinoCore-avr by
``tools/arduino/build_sketch.sh`` (the ``.hex`` is committed; see the NOTICE beside it). Each test states what a real
Uno must do, from the ATmega328P datasheet or the Arduino core's source, and the tolerance it allows. Comparing with a
real board on a bench is split 3, the maintainer's.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import funground_circuits_repath as repath

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "tests" / "firmware" / "arduino"
VCC = 5.0


def uno(a0_low_ohms=10_000.0):
    """The sketch on an Uno's chip: A0 on a divider (10 kΩ from 5 V, ``a0_low_ohms`` to ground), pin 13 and pin 9
    each into 1 kΩ, TX on its own net. AVcc and AREF on 5 V, as an Uno's are (the core's ``DEFAULT`` reference)."""
    netlist = {
        "components": [
            {"type": "voltage_source", "name": "V5", "plus": "vcc", "minus": "0",
             "waveform": {"type": "dc", "value": VCC}},
            {"type": "resistor", "name": "RA", "a": "vcc", "b": "a0", "resistance": 10_000.0},
            {"type": "resistor", "name": "RB", "a": "a0", "b": "0", "resistance": a0_low_ohms},
            {"type": "resistor", "name": "R13", "a": "pin13", "b": "0", "resistance": 1000.0},
            {"type": "resistor", "name": "R9", "a": "pin9", "b": "0", "resistance": 1000.0},
        ],
        "devices": [{
            "type": "mcu", "name": "U1", "firmware": (SKETCH / "blink_read.hex").read_text(), "wake": "u1_wake",
            "avcc": "vcc", "aref": "vcc",
            "pins": {"PB5": {"output": "d13"}, "PB1": {"output": "d9"}, "PD1": {"output": "tx"},
                     "PC0": {"analog": "a0"}},
        }],
        "bridges": [
            {"direction": "to_analog", "name": "B13", "net": "d13", "node": "pin13"},
            {"direction": "to_analog", "name": "B9", "net": "d9", "node": "pin9"},
        ],
    }
    sim = repath.Simulation(json.dumps(netlist))
    names = json.loads(sim.begin_live(1e-3))["unknown_names"]
    return sim, names


def printed(sim):
    state = json.loads(sim.mcu_state("U1", 0))
    assert state["fault"] is None and state["notices"] == []
    return bytes(b["byte"] for b in state["serial"]).decode("ascii").split()


def run_and_trace(sim, names, node, seconds):
    index = names.index(f"v({node})")
    times, volts = [], []
    steps = round(seconds / 0.01)
    for k in range(1, steps + 1):
        sim.advance(k * 0.01)
        times += sim.time()
        volts += sim.signal(index)
    return times, volts


def edges(times, volts):
    """(time, rising) at every crossing of half the supply."""
    return [(t, v >= VCC / 2) for (v0, (t, v)) in zip(volts, zip(times[1:], volts[1:])) if (v0 < VCC / 2) != (v < VCC / 2)]


def test_the_sketch_starts_and_prints_ready():
    sim, _ = uno()
    sim.advance(0.01)
    assert printed(sim) == ["ready"]


@pytest.mark.parametrize("low_ohms", [3333.0, 10_000.0, 30_000.0, 1e9])
def test_analog_read_is_the_datasheet_s_reading_within_its_accuracy(low_ohms):
    # ATmega328P datasheet, ADC: reading = Vin * 1024 / Vref, at most 1023; absolute accuracy ±2 LSB.
    sim, _ = uno(low_ohms)
    sim.advance(0.45)  # two passes of loop(), each printing one reading
    words = printed(sim)
    assert words[0] == "ready" and len(words) == 3
    vin = VCC * low_ohms / (10_000.0 + low_ohms)
    ideal = min(1023.0, vin * 1024 / VCC)
    for reading in map(int, words[1:]):
        assert abs(reading - ideal) <= 2, (reading, ideal)


def test_pin_13_blinks_100_ms_on_and_100_ms_off():
    # delay(100) waits at least 100 ms by micros(). Off is longer by the loop's analogRead (13 ADC clocks of 8 us,
    # about 0.1 ms) and its Serial.println, which only fills a buffer: allow 0.5 ms.
    sim, names = uno()
    times, volts = run_and_trace(sim, names, "pin13", 0.65)
    ups = [t for t, rising in edges(times, volts) if rising]
    downs = [t for t, rising in edges(times, volts) if not rising]
    assert len(ups) >= 3 and len(downs) >= 3
    for up, down in zip(ups, downs):
        assert 0.100 <= down - up <= 0.1001
    for down, up in zip(downs, ups[1:]):
        assert 0.100 <= up - down <= 0.1005


def test_analog_write_on_pin_9_is_490_hz_at_128_of_255():
    # The core runs timer 1 phase-correct, 8 bits, clock / 64: 16 MHz / 64 / 510 = 490.196 Hz, a 2040 us period.
    # analogWrite(9, 128) is high 128 / 255 of it: 1024 us. Cycle-exact, so to the solver's own time resolution.
    sim, names = uno()
    times, volts = run_and_trace(sim, names, "pin9", 0.12)
    found = [(t, rising) for t, rising in edges(times, volts) if t > 0.1]
    ups = [t for t, rising in found if rising]
    downs = [t for t, rising in found if not rising and t > ups[0]]
    assert len(ups) >= 3
    for a, b in zip(ups, ups[1:]):
        assert b - a == pytest.approx(16e6 ** -1 * 64 * 510, abs=1e-7)
    for up, down in zip(ups, downs):
        assert down - up == pytest.approx(64 * 510 / 16e6 * 128 / 255, abs=1e-7)


def test_one_simulated_second_is_quick():
    import time

    sim, _ = uno()
    start = time.perf_counter()
    for k in range(1, 101):
        sim.advance(k * 0.01)
    assert time.perf_counter() - start < 5.0  # measured 0.2 s; a generous ceiling for slow CI machines


@pytest.mark.parametrize("sketch", ["blink_read", "hello_lcd"])      # hello_lcd also links Wire (FC-S-038)
def test_the_committed_hex_is_what_the_build_script_makes(tmp_path, sketch):
    """Only where avr-gcc and git are installed and GitHub is reachable (the script fetches the pinned core once)."""
    if not all(shutil.which(tool) for tool in ("avr-gcc", "avr-g++", "avr-objcopy", "git")):
        pytest.skip("avr-gcc or git is not installed (tools/arduino/build_sketch.sh says how)")
    out = tmp_path / f"{sketch}.hex"
    build = subprocess.run([str(ROOT / "tools" / "arduino" / "build_sketch.sh"), str(SKETCH / f"{sketch}.ino"),
                            str(out)], capture_output=True, text=True)
    if build.returncode != 0 and "fetch" in build.stderr:
        pytest.skip(f"could not fetch ArduinoCore-avr: {build.stderr.strip()[:200]}")
    assert build.returncode == 0, build.stderr
    assert out.read_text() == (SKETCH / f"{sketch}.hex").read_text()
