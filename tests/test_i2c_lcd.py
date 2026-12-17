"""FC-S-038 (CIR-5): a 16x2 I2C display driven by a compiled sketch, and the checks on the bus's wires.

The sketch is ``tests/firmware/arduino/hello_lcd.ino``, compiled with ArduinoCore-avr and its Wire library by
``tools/arduino/build_sketch.sh`` (the ``.hex`` is committed; see the NOTICE beside it). It writes "Hello, world!" and
"funground 1602", and lights pin 13 only if every transmission was answered. The checks' numbers are UM10204's (NXP's
I2C specification): a 1 µs rise time at 100 kHz, 3 mA sunk at 0.4 V, and a rise time of 0.8473 R C.
"""
from __future__ import annotations

from pathlib import Path

import pytest

import funground_circuits as circuits
from funground_circuits import firmware, i2c
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit
from funground_circuits.engines import chosen
from funground_circuits.lcd_font import GLYPHS

repath = pytest.mark.skipif(chosen() == "native", reason="the chip and the display are solved by Repath only")
HELLO = Path(__file__).resolve().parent / "firmware" / "arduino" / "hello_lcd.hex"


def rig(sda="A4", scl="A5", address=0x27, modules=1, pullups=True):
    c = Circuit("display")
    uno = circuits.Uno(c)
    for k in range(modules):                           # more modules: the others at their own addresses
        c.i2c_lcd("5V", "GND", sda, scl, address=address if k == 0 else 0x20 + k, pullups=pullups,
                  name="LCD%d" % (k + 1))
    return c, uno


def kinds(problems):
    return sorted(q.kind for q in problems)


# --- the display from a compiled sketch -------------------------------------------------------------------------------
@repath
def test_the_sketch_writes_two_lines_and_lights_the_backlight():
    c, _ = rig()
    run = firmware.run(c, HELLO.read_text(), 0.3)
    lcd = run.lcd("LCD1")
    assert lcd.lines == ["Hello, world!   ", "funground 1602  "]
    assert lcd.backlight and lcd.initialised and not lcd.overdriven
    assert run.notices == [] and run.fault is None and run.problems == []
    assert run.v("L") > 1.5                            # every transmission answered: the sketch lit pin 13's light


@repath
def test_a_wrong_address_is_not_answered():
    c, _ = rig(address=0x3F)                           # the sketch sends to 0x27
    run = firmware.run(c, HELLO.read_text(), 0.3)
    lcd = run.lcd()
    assert lcd.overdriven and not lcd.initialised and lcd.lines[0] == "█" * 16   # its power-on blocks
    assert run.v("L") < 0.5
    assert kinds(run.problems) == ["i2c_no_answer"]
    assert "0x3F" in str(run.problems[0])


@repath
def test_swapped_wires_are_not_on_the_bus():
    c, _ = rig(sda="A5", scl="A4")
    run = firmware.run(c, HELLO.read_text(), 0.3)
    assert run.lcd().overdriven and run.v("L") < 0.5   # endTransmission returned 2: no answer
    assert kinds(run.problems) == ["i2c_no_answer", "i2c_not_on_bus"]
    assert "swapped" in str(next(q for q in run.problems if q.kind == "i2c_not_on_bus"))


@repath
def test_a_display_on_other_pins_is_not_on_the_bus():
    c, uno = rig(sda="D2", scl="D3")
    found = [q for q in uno.result.problems if q.kind == "i2c_not_on_bus"]
    assert len(found) == 1 and "A4 (SDA) and A5 (SCL)" in str(found[0])
    run = firmware.run(c, HELLO.read_text(), 0.3)
    assert run.lcd().overdriven


@repath
def test_the_bus_is_transaction_level_so_weak_pull_ups_still_work():
    """Repath leaves the wires out: the warning is the only sign (a real short bus often works too)."""
    c, _ = rig(pullups=False)
    run = firmware.run(c, HELLO.read_text(), 0.3)
    assert run.lcd().lines[0].startswith("Hello")
    assert kinds(run.problems) == ["i2c_weak_pullups", "i2c_weak_pullups"]


# --- the checks on the wires --------------------------------------------------------------------------------------
def test_the_spec_numbers():
    assert i2c.rise_seconds(35e3) == pytest.approx(2.97e-6, rel=0.01)         # the chip's own pull-up: 3x the limit
    assert i2c.rise_seconds(4700) == pytest.approx(0.398e-6, rel=0.01)        # a module's: well inside 1 µs
    assert i2c.min_pullup_ohms(5.0) == pytest.approx(1533, rel=0.001)


@repath
@pytest.mark.parametrize("modules, strong", [(1, False), (3, False), (4, True)])
def test_pull_ups_in_parallel(modules, strong):
    """One module: 4.7 kΩ. Three: 1.57 kΩ, still at least 1.53 kΩ. Four: 1.18 kΩ, too strong (3.91 mA to pull LOW)."""
    _, uno = rig(modules=modules)
    found = [q for q in uno.result.problems if q.kind.startswith("i2c")]
    if not strong:
        assert found == []
        return
    assert kinds(found) == ["i2c_strong_pullups", "i2c_strong_pullups"]
    assert {q.part for q in found} == {"A4", "A5"}
    assert "1.18 kΩ" in str(found[0]) and "3.91 mA" in str(found[0]) and "1.53 kΩ" in str(found[0])


@repath
def test_only_the_chip_s_own_pull_ups_is_a_warning_with_the_rise_time():
    _, uno = rig(pullups=False)
    found = uno.result.problems
    assert kinds(found) == ["i2c_weak_pullups", "i2c_weak_pullups"]   # said once a line, not also "floating"
    assert "2.97 µs" in str(found[0]) and "1 µs" in str(found[0]) and "4.7 kΩ" in str(found[0])


@repath
def test_resistors_added_by_hand_count_as_pull_ups():
    c, uno = rig(pullups=False)
    c.resistor("A4", "5V", 4700, name="R1")
    c.resistor("A5", "5V", 4700, name="R2")
    assert [q for q in uno.result.problems if q.kind.startswith("i2c")] == []


# --- the part ---------------------------------------------------------------------------------------------------
@repath
def test_it_draws_its_typical_figure_and_the_idle_bus_sits_at_5_v():
    _, uno = rig()
    r = uno.result.part("LCD1")
    assert r["amps"] == pytest.approx(0.021, rel=1e-3)
    assert r["sda_volts"] == pytest.approx(5.0, abs=0.01) and r["scl_volts"] == pytest.approx(5.0, abs=0.01)


def test_its_record_says_what_is_not_known():
    rec = P.I2cLcd("LCD1").record()
    assert rec.untraced() == []
    assert rec.fidelity == "simplified"
    assert any("backlight current is not known" in str(u) for u in rec.unknowns)
    assert P.KINDS["i2c_lcd"] is P.I2cLcd


@pytest.mark.parametrize("address", [0x00, 0x78, "0x27"])
def test_an_address_outside_the_range_is_refused(address):
    with pytest.raises(ValueError):
        P.I2cLcd("LCD1", address=address)


def test_a_sketch_needs_an_uno():
    c = Circuit("bare")
    c.i2c_lcd("V", "GND", "A4", "A5")
    with pytest.raises(ValueError, match="Uno"):
        firmware.netlist(c, ":00000001FF\n")


# --- the screen as text -----------------------------------------------------------------------------------------
def _state(text, overdriven=False):
    codes = [ord(ch) for ch in text.ljust(32)]
    return {"cells": [list(GLYPHS[k]) for k in codes], "cursor": 17, "blink": None, "backlight": True,
            "overdriven": overdriven}


def test_dots_read_back_as_text():
    s = i2c.screen(_state("Hi there" + " " * 8 + "line two"))
    assert s.lines == ["Hi there        ", "line two        "]
    assert s.cursor == (1, 1) and not s.blink and s.initialised


def test_the_font_s_own_characters():
    state = _state("x")
    state["cells"][0] = list(GLYPHS[0xDF])             # the degree sign
    state["cells"][1] = list(GLYPHS[0x5C])             # A00 has a yen sign where ASCII has a backslash
    state["cells"][2] = list(GLYPHS[0xFF])
    state["cells"][3] = [1, 2, 3, 4, 5, 6, 7, 8]       # a character made by the sketch: not in the font
    assert i2c.screen(state).lines[0].startswith("°¥█□")


def test_a_display_never_initialised_shows_its_first_line_as_blocks():
    s = i2c.screen(_state("", overdriven=True))
    assert s.lines[0] == "█" * 16 and not s.initialised
    assert str(s).splitlines()[1] == "|" + "█" * 16 + "|"


def test_the_font_is_repath_s_own():
    """funground_circuits/lcd_font.py is written from Repath's a00.rs; it must not drift from it."""
    tool = Path(__file__).resolve().parents[1] / "tools" / "repath" / "lcd_font.py"
    source = Path(__file__).resolve().parents[1] / "third_party" / "repath" / "crates" / "repath-core" / "src" / "i2c"
    if not tool.exists() or not source.exists():
        return                                         # outside the repository (Pyodide's copy of the tests)
    import subprocess
    import sys
    assert subprocess.run([sys.executable, str(tool), "--check"], capture_output=True).returncode == 0


# --- the bench draws the screen -----------------------------------------------------------------------------------
BENCH_SKETCH = """
import funground as f
import funground_circuits as circuits
from funground_circuits import firmware

c = circuits.Circuit("display")
uno = circuits.Uno(c)
c.i2c_lcd("5V", "GND", "A4", "A5", name="LCD1")
before = c["LCD1"].shown
run = firmware.run(c, HEX, 0.3)
bench = circuits.Bench(uno)


def setup():
    f.size(960, 600)


def draw():
    bench.update()
    bench.draw()


f.run()
"""


@repath
def test_the_bench_draws_the_screen_from_its_dots():
    import os
    funground = pytest.importorskip("funground")
    from funground import api

    os.environ["FUNGROUND_HEADLESS"] = "1"
    namespace = {"__name__": "__sketch__", "HEX": HELLO.read_text()}
    original = funground.run
    funground.run = lambda **_: api.active_sketch().run_namespace(namespace, fps=1000, max_frames=5)
    try:
        exec(compile(BENCH_SKETCH, "lcd_sketch", "exec"), namespace)
    finally:
        funground.run = original
    assert namespace["before"] is None                 # nothing on it until a sketch has run
    lcd = namespace["c"]["LCD1"]
    assert i2c.screen(lcd.shown).lines[0].startswith("Hello")
    assert namespace["bench"].result.ok
