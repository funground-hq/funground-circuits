# The Repath engine: how funground-circuits can run on Repath instead of its own solver

Story S-457 (the Repath gate), FC sprint 02. Decision D-221 (the maintainer, 16 Dec 2026): "B Repath via gate story".
Evidence: spike FC-02 (Lekhagar, `funground-circuits/spikes/02_reuse/RESULTS.md`). Status: **on a branch, behind a
switch**. The native solver stays the default until the gate's bars (G-1 to G-8) pass and the maintainer adopts it.

## In one picture

```
 learner's sketch / bench / board lessons
              │  Circuit.solve() · now() · run(seconds)        ← unchanged public calls
              ▼
        Circuit (checks: short, no GND)                        ← ours, before any engine
              │
     ┌────────┴──────────────┐   FUNGROUND_CIRCUITS_ENGINE = native | repath
     ▼                       ▼
 NativeEngine            RepathEngine
 (solver.py: MNA,        parts ──► Repath JSON netlist ──► Repath (Rust)
  our time steps,                                            desktop: wheel funground-circuits-repath
  PWM averaging)                                             Play:    Repath's WebAssembly, through Pyodide's JS bridge
     │                       │  answers ──► Solution objects (volts per net; amps where Repath measures them)
     └────────┬──────────────┘
              ▼
        Result (explanations, ratings, floating/open nets, assumptions)  ← ours, after any engine
```

**Jargon used here:**

| Term | Meaning |
|---|---|
| Engine | the code that turns parts into volts and amps |
| Netlist | a list of parts and the nets (connection points) each end joins |
| Live run | a simulation kept open and carried forward a piece at a time (`advance`), so code can change a pin between frames |
| `Solution` | this package's answer for one moment: every net's voltage (and, from Repath, the currents it measured) |

## The seam: per run, not per solve

Two places could hold the switch:

| | Per solve: Repath solves each of our time steps | Per run: Repath owns time |
|---|---|---|
| What Repath does | Newton on a netlist we build for every step (our trapezoidal companion as a resistor and a current source) | its own steps, error control, PWM edges and live run |
| What we still own | stepping, error estimates, PWM edges | nothing of the solving |
| Cost | a netlist built and compiled for every step | one netlist per change; a frame is one `advance` |
| Reuse | little: the point of D-221 is lost | the whole engine |

**Chosen: per run.** `Circuit` keeps its checks before solving and its `Result` after. What sits between moves into
an engine object with three calls, the same three the public API has:

```python
class Engine:
    def steady(self, circuit) -> Solution        # solve(): the steady state (PWM: the average over a period)
    def instant(self, circuit) -> Solution       # now(): this moment, capacitors holding their charge
    def run(self, circuit, seconds, step) -> Solution   # run(): time moves on
```

`NativeEngine` is today's code moved out of `Circuit`, unchanged. Two tests count the native solver's own steps, so
they are native-only (marked before any run, in the gate's bars).

## Parts to Repath's netlist

Every part keeps its own model numbers. Repath is given exactly them, as the spike did.

| Part | Repath | Notes |
|---|---|---|
| Resistor, light sensor | `resistor` | the sensor's ohms from its lux |
| Potentiometer | two `resistor`s, a→wiper and wiper→b | the same 1 µΩ-per-ohm floor |
| Switch, button | `resistor`, 0.01 Ω closed, 1e12 Ω open | the open leak is our GMIN |
| Battery, the board's supplies | `voltage_source`, plus a series `resistor` when it has ohms | an ideal one with a short across is stopped by our check first |
| Diode, LED | `diode` with `is`, `n`, `rs = 0`, `cj0 = 0`, `tt = 0`, 300.15 K | our model has a straight line past about 1 A; Repath's is exponential all the way (see Limits) |
| Capacitor | `capacitor`, `initial_voltage` = its voltage now | Repath holds it there at the start of a live run |
| Pin, output | `voltage_source` 5 V or 0 V, and 25 Ω | |
| Pin, PWM | a `pulse` source 0 to 5 V, `width` = duty × period, `delay` = −(time now mod period) | the negative delay keeps the edges where the native pin has them: at whole periods of the circuit's own time |
| Pin, input | 100 MΩ to GND | |
| Pin, input with pull-up | 5 V behind 35 kΩ | |

Nets keep their names. GND, `0` and `gnd` are Repath's ground too. A part this table does not list raises
`ValueError` rather than being guessed.

## The live run

`RepathEngine` keeps one live simulation per circuit. It holds the `Circuit` signature it was built from: the same
one S-451 uses to notice a change (every part's name, nets and parameters).

- **Nothing changed:** `run(seconds)` is one `advance` to the new time.
- **Anything changed** (a pin written, a knob turned, a part added): a new netlist, with each capacitor at its
  present voltage, and a new live run from the present. Repath starts it at its operating point with the capacitors
  held, which is what the native solver's first small step does.
- **`run(seconds, step)`:** `step` becomes Repath's largest step, so a given step still limits how coarse the answer
  can be.
- **The answer returned:** the last sample becomes a `Solution`. Each capacitor's voltage and current are copied back
  into the part, so the bench and `to_dict()` see them.

**With a switching pin (PWM)**, Repath simulates the switching itself and stops at every edge. The `Solution`
returned is the average over the run: each pair of samples is a trapezoid, weighted by its length. That is the same
rule the native engine uses, so `parts.report` averages each part's volts, amps and watts piece by piece, and the
peak current is checked against ratings as before.

**`solve()` with a switching pin and no capacitor** keeps the exact average over on/off states (S-449). The states
are walked as now, and each one is a Repath operating point.

## Currents

`parts.report` works out most currents from the voltages and the part's own model, for both engines: V/R for a
resistor, the diode law for an LED, (V − v)/R for a pin. Two cannot be had that way, so they come from Repath's
measurements:

- **A voltage source's current:** Repath's branch unknown, `i(name)`.
- **A capacitor's current:** Repath's element current. `Solution.part_amps(name)` gives it; it is `None` from the
  native engine, which works it out from its companion model as before.

## Where Repath runs

| Where | How | Built by |
|---|---|---|
| Desktop CPython (Windows, macOS, Linux) | the wheel `funground-circuits-repath` (working name, FC-D-014): PyO3, abi3, one wheel per system | CI, with maturin |
| Play (Pyodide) | Repath's WebAssembly (`repath-wasm`), loaded by the page and handed to Python as a JS module | CI, with wasm-bindgen |

Both expose the same calls: `Simulation(json)`, `operatingPoint`, `beginLive`, `advance`, `signal`, `current`,
`liveTime`. `funground_circuits/repath_engine.py` talks to that one shape, so the engine code is the same in both
places.

The binding comes from Repath vendored at `748c75f` under `third_party/repath/` (FC-D-012). The toolchain is pinned in
`rust-toolchain.toml` (FC-D-013). funground-circuits itself stays pure Python: the Repath engine is there only when
the wheel is installed, or when Play provides the WebAssembly.

## What stays ours, whichever engine runs

- the checks before solving (a short across an ideal source, no GND);
- open and floating nets, named (Repath solves them silently through its GMIN);
- ratings, over-rating and reversed-part warnings, explanations, `table()` and `assumptions()`;
- the Nano and line_link, the bench, the lessons, the circuit document.

## Limits

- **Above about 1 A in a diode**, the two engines part: the native diode is a straight line past its knee, Repath's is
  exponential. The circuits learners build (a pin, a resistor, an LED) stay far below this. The no-resistor case
  (R5) reaches about 115 mA and agrees.
- **Time steps** are Repath's: its error control, not the native one's (FC-D-009). Answers agree within the tests'
  tolerances; step counts do not, so the two step-count tests are native-only.
- **A change rebuilds the live run.** Writing a pin costs a netlist compile and an operating point, not a cheap
  `retune`. This is measured in G-4; `retune` is the optimisation if it is needed.
- **A diode gets a series resistance** of n·Vt, a few hundredths of an ohm. Without it, a diode straight across an
  ideal battery is singular in Repath (the native solver's diode has its own limit). It moves no reading the tests
  can see.
- **PWM edges take 1 ns.** Repath skips the edges of a pulse whose rise or fall is zero, so the engine gives each edge
  1 ns and shortens the width by 1 ns, keeping the duty exact.
- **While pins switch, a step is at most a fiftieth of the period**, so the average has 50 samples a period at least.
- **PWM into a capacitor is 6 % off in a small current.** Repath does not stop at the pulse's edges, so a step that
  straddles one carries truncation error (it scales with h²). In the RC filter test, R1's average current comes out
  6.35 % high; the capacitor's voltage is 0.78 mV off (ngspice at the same step: 1.21 mV). The native solver stops at
  every edge and passes. The test is `xfail(strict=True)` under Repath (gate bar G-1, FC sprint 02's review).
- **A PWM frame is slow on both engines**, and not because of the solving: Repath's `advance` is about 5 % of it; the
  rest is averaging every part's report, sample by sample, in Python. Averaging by columns is the follow-up.
