# The Repath engine: how funground-circuits runs on Repath

Story FC-S-011 (the Repath gate), FC sprint 02. Decision FC-D-017 (the maintainer, 16 Dec 2026): "B Repath via gate story".
Evidence: spike FC-02 (Lekhagar, `funground-circuits/spikes/02_reuse/RESULTS.md`). Status: **adopted** (FC-D-018, the
maintainer, 16 Dec, after the gate: 7 of 8 bars passed): Repath is the default engine (FC-S-012). The native solver
is the spike's, kept as a reference: `FUNGROUND_CIRCUITS_ENGINE=native`.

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
| Reuse | little: the point of FC-D-017 is lost | the whole engine |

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
| Diode, LED | `diode` with `is`, `n`, `rs = n·Vt`, `cj0 = 0`, `tt = 0`, 300.15 K | our model has a straight line past about 1 A; Repath's is exponential all the way (see Limits) |
| Capacitor | `capacitor`, `initial_voltage` = its voltage now; in a steady state, 1e12 Ω | Repath holds it there at the start of a live run |
| Pin, output | `voltage_source` 5 V or 0 V, and 25 Ω | |
| Pin, PWM | a `pulse` source 0 to 5 V, 1 ns edges, `width` = duty × period − 1 ns, `delay` = −(time now mod period) | the negative delay keeps the edges where the native pin has them: at whole periods of the circuit's own time |
| Pin, input | 100 MΩ to GND | |
| Pin, input with pull-up | 5 V behind 35 kΩ | |
| NPN | `bjt`, `polarity: npn`, `is`, `bf`, `br`, `vaf`, 300.15 K | its currents are Repath's terminal currents `Q1` (collector) and `Q1:b` |
| N-channel MOSFET | `mosfet`, `channel: n`, `vto`, `kp`, `lambda = 0`, W = L = 1 | its current is Repath's `M1` (the drain) |
| Regulator | five parts, `U1~ref`, `~amp`, `~rb`, `~q`, `~iq` (`_regulator`) | see below |
| Piezo | `capacitor`, as a capacitor | |
| Servo | `supply_current` `~draw` (its state's amps) from plus to gnd, and a 10 kΩ `resistor` `~signal` to gnd | its current is `~draw`'s |
| HC-SR04 | a 15 mA `supply_current` `~iq`, a 10 kΩ `resistor` `~trig`, and an `op_amp` `~amp` following a `voltage_source` `~level` (5 V while its echo is HIGH, else 0), powered from vcc | its echo state is `Part.state()`, in the circuit's signature, so a change starts a new run |
| TMP36 | `voltage_source` `~line` at its output volts, an `op_amp` `~amp` following it, powered from vs, and a 50 µA `supply_current` `~iq` | into vs: `~iq` + `~amp:vp` (the amplifier's supply current); out of out: minus `~amp` |

**A regulator** is made of Repath's own parts, on three nets of its own (`U1~ref`, `U1~drive`, `U1~base`): a
`voltage_source` `U1~ref` at `volts` above gnd; an `op_amp` `U1~amp` (gain 1e5, no offset, no bias current, 1 Ω out)
with + at the reference, − at `out`, powered from `in` and gnd, whose output stops `dropout − 0.8 V` short of `in`; a
100 Ω `resistor` `U1~rb` to the base of a `bjt` `U1~q` (β = 100; collector at `in`, emitter at `out`); and a
`supply_current` `U1~iq` of `quiescent` from `in` to gnd. The op-amp's output current is drawn from its positive
supply, so the current into `in` is `I(U1~q) + I(U1~rb) + I(U1~iq)`, which the tests check equals the battery's. The
0.8 V is the pass transistor's base-emitter drop and the base resistor's, so the input-to-output dropout is close to
`dropout` (1.8 V at 5 mA, 2 V near 1 A).

Nets keep their names. GND, `0` and `gnd` are Repath's ground too. A part this table does not list raises
`ValueError` rather than being guessed. A number Repath refuses (a negative or infinite resistance) is a `SolveError`,
so the learner sees a Problem, not a traceback; the native engine solves those, so the two differ there.

## The live run

`RepathEngine` keeps one live simulation per circuit. It holds the `Circuit` signature it was built from: the same
one FC-S-005 uses to notice a change (every part's name, nets and parameters).

- **Nothing changed:** `run(seconds)` is one `advance` to the new time, and `now()` answers with the run's last
  sample (a board reads every frame; rebuilding there restarted the run every frame: FC-S-011 review). A capacitor whose
  voltage a sketch has set counts as a change. A new `step` only raises or lowers the run's ceiling.
- **Anything changed** (a pin written, a knob turned, a part added): a new netlist, with each capacitor at its
  present voltage, and a new live run from the present. Repath starts it at its operating point with the capacitors
  held, which is what the native solver's first small step does. The run begins with a 0.1 µs ceiling, raised at
  once: Repath's first step is a fiftieth of the ceiling, by backward Euler, and from a 1/60 s ceiling that was 4.5 %
  low on a 1 ms RC (FC-S-011 review). From 2 ns it grows by its error control, and costs no measurable time.
- **`run(seconds, step)`:** `step` becomes Repath's largest step, so a given step still limits how coarse the answer
  can be.
- **The answer returned:** the last sample becomes a `Solution`. Each capacitor's voltage and current are copied back
  into the part, so the bench and `to_dict()` see them.

**With a switching pin (PWM)**, Repath simulates the switching itself and stops at every edge. The `Solution`
returned is the average over the run: each pair of samples is a trapezoid, weighted by its length. That is the same
rule the native engine uses, so `parts.report` averages each part's volts, amps and watts piece by piece, and the
peak current is checked against ratings as before.

**`solve()` with a switching pin and no capacitor** keeps the exact average over on/off states (FC-S-003). The states
are walked as now, and each one is a Repath operating point.

## Currents

`parts.report` works out most currents from the voltages and the part's own model, for both engines: V/R for a
resistor, (V − v)/R for a pin. The rest come from Repath, through `Solution.part_amps(name)` (`None` from the native
engine, which works them out as before):

- **A voltage source's current** (a pin, a battery): Repath's branch unknown, `i(name)`, with SPICE's sign turned round.
- **A diode's current:** Repath's element current. Our diode formula on Repath's voltages breaks Kirchhoff's current
  law by the difference between the two models.
- **A capacitor's current:** by Kirchhoff's current law at one of its ends, from the other parts there. Repath's own
  element current for a capacitor is the mean over the step just taken, not the current at the sample: 9 % off the
  resistor in series with it (FC-S-011 review). Only when both ends also have another capacitor (or ground) on them is
  Repath's mean used. In a steady state a capacitor carries nothing, as in the native engine. A transistor's,
  a MOSFET's or a regulator's supply current at that end counts too: Repath gives each terminal's current into the
  part (`Q1`, `Q1:b`, `Q1:e`). An op-amp's output or supply at that end does not: its current there is not measured,
  so the other end, or Repath's mean, is used.
- **A transistor's, a MOSFET's and a regulator's currents:** Repath's terminal currents, carried as `element` (one
  terminal) or `sum` (a regulator's: the currents of its inner parts added up).

## Where Repath runs

| Where | How | Built by |
|---|---|---|
| Desktop CPython (Windows, macOS, Linux) | the wheel `funground-circuits-repath` (working name, FC-D-014): PyO3, abi3, one wheel per system | CI, with maturin |
| Play (Pyodide) | Repath's WebAssembly (`repath-wasm`), loaded by the page and handed to Python as a JS module | CI, with wasm-bindgen |

Both expose the same calls: `Simulation(json)`, `operatingPoint`, `beginLive`, `advance`, `signal`, `current`,
`liveTime`; and, for a simulated chip (FC-S-025), `sendSerial` and `mcuState` (in Python, `send_serial` and
`mcu_state`; see [AVR device](AVR_Device.md)). `funground_circuits/repath_engine.py` talks to that one shape, so the engine code is the same in both
places.

The binding comes from Repath vendored at `748c75f` under `third_party/repath/` (FC-D-012). The toolchain is pinned in
`rust-toolchain.toml` (FC-D-013). funground-circuits itself stays pure Python: the Repath engine is there only when
the wheel is installed, or when Play provides the WebAssembly.

## Repath models ported to Python

Some of Repath's device models live inside its simulated chip, where a board this package simulates in Python cannot
reach them. Where one is wanted, it is ported, keeping its behaviour, names, numbers and tests, with Repath's MIT
licence named at the top of the file:

| Python | From Repath | Kept in step by |
|---|---|---|
| `funground_circuits/hd44780.py` (FC-S-052) | `crates/repath-core/src/i2c/hd44780.rs` | its tests, ported into `tests/test_lcd.py` |
| `funground_circuits/a00.py` (FC-S-052) | `crates/repath-core/src/i2c/a00.rs` | generated by `tools/repath/make_a00.py`; `--check` and a test fail if it differs |

When the vendored Repath moves, run `python tools/repath/make_a00.py` and compare `hd44780.rs` with its port.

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
  tolerances; step counts do not, so the two step-count tests are native-only. Its tolerances are fixed (reltol
  1e-3): one 1/60 s frame into a 10 ms RC is 11.8 mV off the exact curve at 5 V, the native engine's 5.1 mV.
- **A logic chip's let-go output is a 1/GMIN resistor** (FC-S-048). With a capacitor in an L293D's output loop,
  Repath finds the start singular and the circuit is not solved; a strict xfail in `tests/test_motor_driver.py`
  records it (found by the integration check, #45). A let-go output with a real leak is the likely fix.
- **A change rebuilds the live run.** Writing a pin costs a netlist compile and an operating point, not a cheap
  `retune`. This is measured in G-4; `retune` is the optimisation if it is needed.
- **A diode gets a series resistance** of n·Vt, a few hundredths of an ohm. Without it, a diode straight across an
  ideal battery is singular in Repath (the native solver's diode has its own limit). It moves no reading the tests
  can see.
- **With a coil, a pin's change takes 250 ns** (`COIL_EDGE`, FC-S-040). A change rebuilds the run, and a new run
  starts from a consistent state: with the switch already off, a coil's carried current (`initial_current`) has
  nowhere to go and the start does not converge. So the pin's source is a ramp from its old volts to its new over
  250 ns (about a 2N2222's storage and fall time), and the switch-off happens inside the run. The engine also keeps
  every sample of such a run (not just the last), so each voltage-rated part's peak is seen (`peak_volts`).
- **With a coil, a run's first 2 µs are stepped at 10 ns at most** (`COIL_WINDOW`, `COIL_STEP`, FC-S-041). A
  switch-off's spike lasts well under a microsecond; with Repath's own step choice one `advance()` found 362 V where a
  10 ns capture of the same moment found 853 V. Inside the window the step is held to a twenty-fifth of the pin's
  250 ns edge, then goes back to the run's usual step. Now the two agree within a few per cent (874 V and 853 V; the
  capture's samples fall either side of the top).
- **A relay's contacts are Repath's latched switches** (`_relay`, FC-S-042), reading its coil's current times its
  resistance. Repath keeps a latched switch's state inside a run but starts each new run from the model's `closed`,
  so after each run the engine replays the pull-in and drop-out over every step the run took (`Relay.throws`) and keeps
  the answer in `part.energised`, for the next run's `closed`. Repath's switch reports its current from the unlatched
  curve, which is wrong between the two thresholds, so the relay's report works out its contact current from the
  voltage across the closed contact instead.
- **A motor is built from Repath's parts** (`_motor`): an inductor, a resistor, a 0 V source to sense its current,
  a vcvs for the back-EMF from its speed net, a cccs for its torque into that net, a capacitor for its inertia and a
  resistor for its friction. A load torque is a plain `current_source` (Repath's `supply_current` follows tanh(v /
  0.5 V), a chip's draw, and is no good as a constant torque).
- **PWM edges take 1 ns.** Repath skips the edges of a pulse whose rise or fall is zero, so the engine gives each edge
  1 ns and shortens the width by 1 ns, keeping the duty exact.
- **While pins switch, a step is at most a fiftieth of the period**, so the average has 50 samples a period at least.
- **PWM into a capacitor is 6 % off in a small current.** Repath does not stop at the pulse's edges, so a step that
  straddles one carries truncation error (it scales with h²). In the RC filter test, R1's average current comes out
  6.35 % high; the capacitor's voltage is 0.78 mV off (ngspice at the same step: 1.21 mV). The native solver stops at
  every edge and passes. The test is `xfail(strict=True)` under Repath (gate bar G-1, FC sprint 02's review).
- **A PWM frame is slow on both engines**, and not because of the solving: Repath's `advance` is about 5 % of it; the
  rest is averaging every part's report, sample by sample, in Python. Averaging by columns is the follow-up.
