"""FC-S-027 (CIR-23 split 3): the simulator's side of the real-Uno comparison, ``tools/arduino/real_uno.py``.

The real board's run is pending (it needs the hardware). These check the harness itself: a board that does exactly
what the simulator does agrees; one whose resonator is 0.3 % slow still agrees and is reported as slow; a wrong reading
or a wrong time is caught; a logic analyser's CSV is read into the same numbers.
"""

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "tests" / "firmware" / "arduino" / "real_uno_results.template.json"

_spec = importlib.util.spec_from_file_location("real_uno", ROOT / "tools" / "arduino" / "real_uno.py")
real_uno = importlib.util.module_from_spec(_spec)
sys.modules["real_uno"] = real_uno                       # dataclasses look their module up
_spec.loader.exec_module(real_uno)


@pytest.fixture(scope="module")
def simulated():
    template = json.loads(TEMPLATE.read_text())
    volts = tuple(e["nominal_volts"] for e in template["a0"])
    return real_uno.simulate(5.0, volts)


def results_like(simulated, time_factor=1.0, reading_offset=0):
    """A results file a real board would give if it did exactly what the simulator does, its clock slowed by
    ``time_factor`` and its readings moved by ``reading_offset``."""
    results = json.loads(TEMPLATE.read_text())
    results["vcc_volts"] = 5.0
    for entry, reading in zip(results["a0"], simulated["readings"]):
        entry["volts"] = entry["nominal_volts"]
        entry["reading"] = reading + reading_offset
    p13, p9 = real_uno.timing(simulated["pin13"], 0.05), real_uno.timing(simulated["pin9"], 0.05)
    results["pin13"] = {"on_ms": p13["high"] * 1e3 * time_factor, "off_ms": p13["low"] * 1e3 * time_factor}
    results["pin9"] = {"period_us": p9["period"] * 1e6 * time_factor, "high_us": p9["high"] * 1e6 * time_factor}
    return results


def statuses(rows):
    return {row.name: row.status for row in rows}


def test_the_template_is_all_pending(simulated):
    rows = real_uno.compare(json.loads(TEMPLATE.read_text()), simulated)
    assert set(statuses(rows).values()) == {"pending"}
    assert len(rows) == 9
    assert "0 agree, 0 differ, 9 pending." in real_uno.report(rows)


def test_the_simulated_numbers_are_the_uno_s(simulated):
    assert simulated["readings"] == [254, 512, 768, 1023]
    p9 = real_uno.timing(simulated["pin9"], 0.05)
    assert p9["period"] == pytest.approx(2040e-6, abs=1e-9)
    assert p9["high"] == pytest.approx(1024e-6, abs=1e-9)


def test_a_board_that_does_what_the_simulator_does_agrees(simulated):
    rows = real_uno.compare(results_like(simulated), simulated)
    assert set(statuses(rows).values()) == {"agrees"}
    assert real_uno.resonator_error(rows) == pytest.approx(0.0, abs=1e-12)


def test_a_resonator_0_3_percent_slow_still_agrees_and_is_named(simulated):
    rows = real_uno.compare(results_like(simulated, time_factor=1.003), simulated)
    assert set(statuses(rows).values()) == {"agrees"}
    assert real_uno.resonator_error(rows) == pytest.approx(-0.003, rel=0.01)
    assert "runs 0.30 % slow" in real_uno.report(rows)


def test_a_clock_1_percent_off_differs_on_every_time_but_not_the_duty(simulated):
    s = statuses(real_uno.compare(results_like(simulated, time_factor=1.01), simulated))
    assert s["pin 13 on"] == s["pin 13 off"] == s["pin 9 period"] == s["pin 9 high"] == "DIFFERS"
    assert s["pin 9 duty (high / period)"] == "agrees"           # a ratio: any clock error cancels out


def test_readings_4_counts_off_differ_and_2_off_agree(simulated):
    off4 = statuses(real_uno.compare(results_like(simulated, reading_offset=4), simulated))
    off2 = statuses(real_uno.compare(results_like(simulated, reading_offset=-2), simulated))
    adc = [name for name in off4 if name.startswith("analogRead")]
    assert {off4[n] for n in adc} == {"DIFFERS"}
    assert {off2[n] for n in adc} == {"agrees"}


def test_a_wrong_duty_differs(simulated):
    results = results_like(simulated)
    results["pin9"]["high_us"] *= 1.05
    assert statuses(real_uno.compare(results, simulated))["pin 9 duty (high / period)"] == "DIFFERS"


def test_a_logic_analyser_csv_gives_the_same_timing(simulated, tmp_path):
    # A sigrok-style export: comment lines, a header, then time and levels. Rows only where something changes.
    path = tmp_path / "pins.csv"
    pin9 = {t: rising for t, rising in simulated["pin9"]}
    lines = ["; sigrok-cli export", "; samplerate 24 MHz", "Time [s],D9,D13"]
    level9 = 0
    for t in sorted(pin9):
        level9 = int(pin9[t])
        lines.append(f"{t:.9f},{level9},0")
    path.write_text("\n".join(lines) + "\n")
    edges = real_uno.edges_from_csv(path, "D9")
    expected = real_uno.timing(simulated["pin9"], 0.05)
    got = real_uno.timing(edges, 0.05)
    for key in ("period", "high", "low"):
        assert got[key] == pytest.approx(expected[key], abs=1e-9)


def test_the_command_line_exits_1_when_something_differs(simulated, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(real_uno, "simulate", lambda *a, **k: copy.deepcopy(simulated))
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    good.write_text(json.dumps(results_like(simulated)))
    bad.write_text(json.dumps(results_like(simulated, reading_offset=10)))
    assert real_uno.main([str(good)]) == 0
    assert real_uno.main([str(bad)]) == 1
    assert "DIFFERS" in capsys.readouterr().out
