# Backends: which engine solves the circuit, and how another would plug in

## The boundary

```python
class Backend:
    name: str
    @staticmethod
    def available() -> bool: ...
    def operating_point(self, circuit) -> dict[str, float]: ...                  # net -> volts
    def transient(self, circuit, stop, step, nets) -> tuple[list, dict]: ...      # times, {net: [volts]}
```

A backend is given the circuit document and nothing else; it returns plain numbers. No backend type appears in
parts, the board or the bench. `circuits.backend("native")` and `circuits.backend("ngspice")` return the two that
exist.

## Why the native solver is the one that runs (spike FC-01, 15 Dec 2026)

Three ways were built and measured against the same eight reference circuits and six bars (the bars were written
before any run):

| | Native (this package) | ngspice 42 (desktop) | ngspice in WebAssembly (eecircuit-engine 1.9.0) |
|---|---|---|---|
| Correct (R1–R8) | yes | yes; the reference | agrees with native within 24 µV on the LED circuit |
| LED-on-a-pin solve | 0.047 ms (CPython), 0.088 ms (Pyodide) | a process per call | 0.81 ms per run, 407 ms to start |
| Runs in Play | yes, nothing to download | no | yes, as JavaScript |
| A pin changed between time steps | yes | through a callback API (`ngSpice_Init_Sync`), C only | no: one batch analysis per call |
| Size for Play | 55 KB of Python | — | 5.7 MB gzipped |
| Licence | LGPL-2.1-only (ours) | BSD with LGPL parts | MIT wrapper around ngspice's mixed licences |

The native solver was the only one to pass every bar but one: a 23-net frame takes 4.1 to 5.6 ms in Pyodide against a
4 ms bar (desktop: 2.6 ms). ngspice stays as the oracle in `tests/test_ngspice.py`.

Other engines looked at, on paper: **Repath** (MIT, Rust compiled to WebAssembly, a mixed-signal engine with an
ATmega328P inside; the closest in features but four months old, not packaged, no Python binding), **@spice-ts/core**
(MIT, pure TypeScript SPICE; young), **CircuitJS1**, **SimulIDE**, **Qucs-S**, **Xyce**, **PySpice**, **ahkab**
(copyleft or unmaintained), **lcapy** (linear only).

## The ngspice adapter

`funground_circuits/ngspice.py` writes the circuit as a SPICE netlist with **the same model numbers** (a pin becomes a
voltage source and a resistor; an LED a `D` element with its own `.model IS= N=`; a capacitor gets `IC=` and the
transient runs with `uic`), runs `ngspice -b`, and reads `print all` or `wrdata` output. Nets are renamed `n1`, `n2`, …
for SPICE and mapped back.

```text
* led on a pin
V1 x1 0 DC 5          ← pin D9, HIGH
R1 x1 n3 25           ← its 25 Ω
R2 n3 n4 220
D3 n4 0 dm3
.model dm3 D(IS=1.6e-19 N=2 RS=0)
.options gmin=1e-12
.control
op
print all
.endc
```

## Adding a backend

1. Write a class with the four members above in `backends.py`, importing its engine lazily (so `import
   funground_circuits` never needs it).
2. Translate every part kind; raise `ValueError` for one it cannot represent rather than guess.
3. Add it to `BACKENDS`.
4. Add a test like `tests/test_ngspice.py` that compares it with the native solver on the reference circuits, skipped
   where the engine is missing.

To make a backend drive the **board** (not only answer questions), it must also let a pin change between time
steps: that is the property the WebAssembly ngspice lacked. Repath's `beginLive` / `advance` / `retune` API has it.
