"""Compare a real Arduino Uno with the simulated one: the simulator's side of CIR-23 split 3 (story FC-S-027).

The real board runs ``tests/firmware/arduino/blink_read.hex`` (the same bytes the simulator runs). Someone measures it
with a logic analyser, a multimeter and the serial monitor, and writes what they saw into a results file shaped like
``tests/firmware/arduino/real_uno_results.template.json``. This script runs the simulator **at the voltages they
measured** and says, quantity by quantity, whether the two agree within the stated tolerance::

    python tools/arduino/real_uno.py my_results.json
    python tools/arduino/real_uno.py my_results.json --pin13 pin13.csv --pin9 pin9.csv   # times from the analyser

Test plan, tolerances and their sources: ``docs/developer/Real_Uno_Timing.md``. Not part of ``funground_circuits``:
nothing here is public API.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HEX = ROOT / "tests" / "firmware" / "arduino" / "blink_read.hex"

RESONATOR = 0.005          # an Uno R3's ATmega328P runs from a 16 MHz ceramic resonator: ±0.5 % (see the test plan)
ANALYSER_SECONDS = 1e-7    # a 24 MHz logic analyser resolves edges to about 42 ns; allow 0.1 µs
ADC_COUNTS = 3             # the datasheet's ±2 LSB absolute accuracy, plus 1 for the meter's reading of the volts


@dataclass
class Row:
    """One quantity: what the real board did, what the simulator did, and whether they agree."""

    name: str
    unit: str
    real: float | None
    simulated: float
    allowed: float
    source: str

    @property
    def status(self) -> str:
        if self.real is None:
            return "pending"
        return "agrees" if abs(self.real - self.simulated) <= self.allowed else "DIFFERS"


# --- the simulator's side ------------------------------------------------------------------------------------------

def _simulation(vcc: float, a0_volts: float, firmware: str):
    import funground_circuits_repath as repath

    netlist = {
        "components": [
            {"type": "voltage_source", "name": "V5", "plus": "vcc", "minus": "0",
             "waveform": {"type": "dc", "value": vcc}},
            {"type": "voltage_source", "name": "VA0", "plus": "a0", "minus": "0",
             "waveform": {"type": "dc", "value": a0_volts}},
            {"type": "resistor", "name": "R13", "a": "pin13", "b": "0", "resistance": 1000.0},
            {"type": "resistor", "name": "R9", "a": "pin9", "b": "0", "resistance": 1000.0},
        ],
        "devices": [{
            "type": "mcu", "name": "U1", "firmware": firmware, "wake": "u1_wake", "avcc": "vcc", "aref": "vcc",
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


def simulate(vcc: float = 5.0, a0_volts: tuple[float, ...] = (2.5,), firmware: str | None = None) -> dict:
    """What the simulated Uno does at these voltages: ``{"readings": [...], "pin13": edges, "pin9": edges}``.

    ``readings`` holds the first ``analogRead`` the sketch prints at each A0 voltage. The edges are pin 13's and pin
    9's, as (seconds, rising), from one run at the first voltage."""
    firmware = firmware if firmware is not None else HEX.read_text()
    readings = []
    for volts in a0_volts:
        sim, _ = _simulation(vcc, volts, firmware)
        sim.advance(0.25)
        state = json.loads(sim.mcu_state("U1", 0))
        words = bytes(b["byte"] for b in state["serial"]).decode("ascii").split()
        readings.append(int(words[1]))
    sim, names = _simulation(vcc, a0_volts[0] if a0_volts else 2.5, firmware)
    traces = {node: ([], []) for node in ("pin13", "pin9")}
    for k in range(1, 66):
        sim.advance(k * 0.01)
        times = sim.time()
        for node, (ts, vs) in traces.items():
            ts += times
            vs += sim.signal(names.index(f"v({node})"))
    return {"readings": readings,
            **{node: _edges(ts, vs, vcc / 2) for node, (ts, vs) in traces.items()}}


def _edges(times, volts, threshold):
    return [(t, v >= threshold) for v0, t, v in zip(volts, times[1:], volts[1:]) if (v0 < threshold) != (v < threshold)]


# --- what the analyser saw -----------------------------------------------------------------------------------------

def edges_from_csv(path: str | Path, channel: str | None = None) -> list[tuple[float, bool]]:
    """Edges from a logic analyser's CSV: a header row, then rows whose first column is the time in seconds and whose
    other columns are 0 or 1. Lines starting ``;`` or ``#`` (sigrok's comments) are skipped. ``channel`` names the
    column; by default the second. Every change of level is an edge, as (seconds, rising)."""
    with open(path, newline="") as f:
        rows = [row for row in csv.reader(f) if row and not row[0].lstrip().startswith((";", "#"))]
    header, body = rows[0], rows[1:]
    column = header.index(channel) if channel is not None else 1
    found, last = [], None
    for row in body:
        t, level = float(row[0]), row[column].strip() not in ("0", "")
        if last is not None and level != last:
            found.append((t, level))
        last = level
    return found


def timing(edges: list[tuple[float, bool]], skip_before: float = 0.0) -> dict:
    """Median high time, low time and period, in seconds, of a square wave's edges after ``skip_before``."""
    edges = [(t, rising) for t, rising in edges if t >= skip_before]
    ups = [t for t, rising in edges if rising]
    downs = [t for t, rising in edges if not rising]
    high = []
    for u in ups:
        later = [d for d in downs if d > u]
        if later:
            high.append(later[0] - u)
    low = []
    for d in downs:
        later = [u for u in ups if u > d]
        if later:
            low.append(later[0] - d)
    periods = [b - a for a, b in zip(ups, ups[1:])]
    if not (high and low and periods):
        raise ValueError(f"need at least two full cycles of edges after {skip_before} s; got {len(edges)} edges")
    return {"high": statistics.median(high), "low": statistics.median(low), "period": statistics.median(periods)}


# --- the comparison ------------------------------------------------------------------------------------------------

def compare(results: dict, simulated: dict | None = None) -> list[Row]:
    """Rows comparing a results file (shaped like the template) with the simulator run at its measured voltages."""
    vcc = results.get("vcc_volts") or 5.0
    a0 = [e for e in results.get("a0", []) if _a0_volts(e) is not None]
    volts = tuple(_a0_volts(e) for e in a0) or (2.5,)
    sim = simulated if simulated is not None else simulate(vcc, volts)
    s13, s9 = timing(sim["pin13"], 0.05), timing(sim["pin9"], 0.05)
    ms, us = 1e3, 1e6
    rows = []
    for entry, simulated_reading in zip(a0, sim["readings"]):
        measured = "" if entry.get("volts") is not None else " (nominal)"
        rows.append(Row(f"analogRead(A0) at {_a0_volts(entry):.3f} V{measured}", "counts", entry.get("reading"),
                        simulated_reading, ADC_COUNTS, "datasheet ±2 LSB, +1 for the meter"))
    p13, p9 = results.get("pin13") or {}, results.get("pin9") or {}
    for key, label in (("high", "on"), ("low", "off")):
        rows.append(Row(f"pin 13 {label}", "ms", p13.get(f"{label}_ms"), s13[key] * ms,
                        (s13[key] * RESONATOR + ANALYSER_SECONDS) * ms, "resonator ±0.5 %"))
    rows.append(Row("pin 9 period", "µs", p9.get("period_us"), s9["period"] * us,
                    (s9["period"] * RESONATOR + ANALYSER_SECONDS) * us, "resonator ±0.5 %"))
    rows.append(Row("pin 9 high", "µs", p9.get("high_us"), s9["high"] * us,
                    (s9["high"] * RESONATOR + ANALYSER_SECONDS) * us, "resonator ±0.5 %"))
    real_duty = (p9["high_us"] / p9["period_us"]) if p9.get("high_us") and p9.get("period_us") else None
    rows.append(Row("pin 9 duty (high / period)", "", real_duty, s9["high"] / s9["period"],
                    2 * ANALYSER_SECONDS / s9["period"], "a ratio: the resonator cancels out"))
    return rows


def _a0_volts(entry: dict) -> float | None:
    """The voltage to simulate A0 at: the one measured, or else the divider's nominal one."""
    return entry["volts"] if entry.get("volts") is not None else entry.get("nominal_volts")


def resonator_error(rows: list[Row]) -> float | None:
    """How fast the real board's clock runs against 16 MHz, from pin 9's period: +0.002 is 0.2 % fast."""
    for row in rows:
        if row.name == "pin 9 period" and row.real:
            return row.simulated / row.real - 1
    return None


def report(rows: list[Row]) -> str:
    lines = [f"{'quantity':38} {'real':>12} {'simulated':>12} {'allowed ±':>10}  result",
             "-" * 86]
    for row in rows:
        real = "pending" if row.real is None else f"{row.real:.4f}"
        lines.append(f"{row.name:38} {real:>12} {row.simulated:>12.4f} {row.allowed:>10.4f}  {row.status}"
                     f"{'' if not row.unit else ' (' + row.unit + ')'}")
    error = resonator_error(rows)
    if error is not None:
        lines.append(f"\nThis board's clock runs {abs(error) * 100:.2f} % {'fast' if error > 0 else 'slow'} "
                     f"against 16 MHz (from pin 9's period).")
    counts = {s: sum(r.status == s for r in rows) for s in ("agrees", "DIFFERS", "pending")}
    lines.append(f"\n{counts['agrees']} agree, {counts['DIFFERS']} differ, {counts['pending']} pending.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("results", help="a results file shaped like real_uno_results.template.json")
    parser.add_argument("--pin13", help="logic analyser CSV with pin 13; fills pin13.on_ms and off_ms")
    parser.add_argument("--pin9", help="logic analyser CSV with pin 9; fills pin9.period_us and high_us")
    parser.add_argument("--channel", help="the CSV column to read (default: the second)")
    args = parser.parse_args(argv)
    results = json.loads(Path(args.results).read_text())
    if args.pin13:
        t = timing(edges_from_csv(args.pin13, args.channel), 0.05)
        results["pin13"] = {"on_ms": t["high"] * 1e3, "off_ms": t["low"] * 1e3}
    if args.pin9:
        t = timing(edges_from_csv(args.pin9, args.channel))
        results["pin9"] = {"period_us": t["period"] * 1e6, "high_us": t["high"] * 1e6}
    rows = compare(results)
    print(report(rows))
    return 1 if any(r.status == "DIFFERS" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
