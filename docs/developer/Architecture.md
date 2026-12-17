# Architecture

How funground-circuits is built, and why. For people who change it, embed it, or review it. Learners start at
[docs/learn](../learn/README.md).

## 1. The one rule

> **Every number a learner sees comes from solving the circuit.** An LED glows because the solver found a current
> through it, not because a picture says "LED on". A pin reads 512 because the solver found 2.5 V there.

Everything else follows from that: the circuit is a document independent of any picture; the solving is a separate
layer behind a small interface (an *engine*); the board's pins are electrical parts; the bench only draws and reads
the mouse. The engine is **Repath** (FC-D-018, FC-ADR-002); the project's own first solver, the spike's, stays beside
it as a reference.

## 2. The layers

```mermaid
flowchart TB
    subgraph learner["A learner's sketch (Python, desktop or Play)"]
        S["setup() / draw()<br/>nano.write(9, 1) · nano.analog_read('A0')<br/>or funground's board.py lessons, unchanged"]
    end
    subgraph pkg["funground_circuits"]
        B["bench.py — Bench<br/>cards, meters, glow, controls, scope<br/>(the only module that imports funground)"]
        N["board.py — Nano, Pin, LineLink<br/>pins as parts · line_link over a fake serial port"]
        C["circuit.py — Circuit, Result, Problem<br/>the document · run() and solve() · diagnostics · explain()"]
        P["parts.py — Resistor, LED, Capacitor, ...<br/>terminals, parameters, ratings, fidelity, stamp()"]
        E["engines.py — which engine solves<br/>repath (default) · native (the spike's reference)"]
        R["repath_engine.py — parts → Repath's netlist<br/>a live run · answers as Solutions"]
        X["solver.py — MNA + Newton + trapezoidal steps<br/>the spike's own solver, pure Python"]
        K["backends.py — native · ngspice<br/>operating_point() · transient()"]
        SC["scope.py — Scope"]
        I["instruments.py — Flow, Voltmeter<br/>current direction · ratings not known"]
    end
    RP[("Repath (MIT, vendored)<br/>wheel on a computer · WebAssembly in Play")]
    NG[("ngspice<br/>desktop, tests only")]
    S --> B
    S --> N
    B --> N
    B --> SC
    B --> I
    C --> I
    N --> C
    C --> P
    C --> E
    E --> R
    E --> X
    R --> RP
    K --> C
    K -.-> NG
```

| Module | Knows about | Never knows about |
|---|---|---|
| `parts.py` | its own equations, ratings, assumptions | nets of other parts, drawing, time stepping |
| `engines.py` | which engine a circuit gets (`FUNGROUND_CIRCUITS_ENGINE`) | how any of them solves |
| `repath_engine.py` | turning parts into Repath's netlist, Repath's live run, its answers as `Solution`s | words, drawing, problems |
| `solver.py` | building and solving `A x = b` (the native reference) | what a part *is*, words, drawing |
| `circuit.py` | parts, nets, the document, problems, explanations | funground, pins, line_link |
| `board.py` | the Nano's and the Uno's pins, the Uno's L buffer and header list, and the text protocol | funground, drawing |
| `fg_link.py` | fg_link 2's lines on the simulated Uno: the firmware's rules and words, its loop in the circuit's time, the transcript | solving, drawing |
| `checks.py` | running a program in the circuit's time and judging checks on what it saw | drawing, how a part is solved |
| `uno_picture.py` | the Uno seen from above as SVG text, its pins where the R3 has them, leads to the parts | funground, solving |
| `breadboard.py` | where each part's legs sit on a breadboard (a layout beside the document, keyed by part name), the rule that a strip may not join nets the circuit keeps apart, and the layout as SVG ([Breadboard.md](../reference/Breadboard.md)) | funground, solving; it never changes the circuit |
| `scope.py` | `(time, volts)` histories | drawing |
| `instruments.py` | reading a solved answer: current direction, a voltmeter's leads, whether a rating is known ([Instruments.md](Instruments.md)) | drawing, solving |
| `faults.py` | find-the-fault cases: broken circuits, a meters-only probe, answers checked for a quoted reading, a log | drawing |
| `power.py` | how long a battery lasts at a result's draw, as honest sentences | drawing, solving |
| `records.py`, `_honest.py` | each part's record: its values, their sources, what is not known, as funground's honest model ([Part_Records.md](Part_Records.md)) | drawing, solving |
| `domain.py` | a circuit as a domain of the shared clock: `advance_to(t)`, `publish()` ([Simulation_Clock.md](Simulation_Clock.md)) | funground, the clock itself |
| `bench.py` | funground's drawing calls and the mouse | how anything is solved |
| `backends.py`, `ngspice.py` | the document and an external engine | drawing, the board's protocol |
| `bodies.py` | a part's nominal outside size, where the number comes from, whether a case must open over it; whole boards (`BOARDS`: an Uno, a 16×2 LCD) with their mounting holes, each number labelled official drawing, datasheet or typical | solving, 3D |
| `case.py` | a case planned from the parts list as plain numbers (`plan`), and turned into solids (`make_solids`); boards on printed standoffs (`board_parts`, `standoff`, `screw`, `on_standoffs`) and their overlaps (`clashes`, `mistakes`); a case for an Uno with an LCD in its lid (`board_case_plan`, plain numbers; `make_board_case`) | solving, drawing |

**The import rule:** only `bench.py` imports funground (and `records.py`, for funground's honest model, only when a
record is asked for and only if funground is installed), and only `case._solid()` imports funground-solid, inside
the function, for every solid maker in `case.py` (the optional `case` extra; `tests/test_case.py` checks both); and
`funground_circuits.Bench` is loaded lazily
(`__getattr__` in `__init__.py`). `import funground_circuits` itself needs nothing; making a `Circuit` needs Repath:
on a computer the `funground-circuits-repath` wheel (`rust/`), in Play Repath's WebAssembly (333 KB gzipped) beside
the package's own source (about 80 KB). Without Repath, `Circuit()` fails at once and says how to get it, or to choose
the native reference; it never falls back by itself (FC-S-012).

## 3. The circuit document

A **net** is a name. Every terminal given the same name is joined; `"GND"` (or `"0"`) is the reference, 0 V. There
are no wire objects: a wire is two terminals sharing a name. This keeps the document independent of layout, so a
breadboard view and a schematic view could both edit it without either being the "real" one.

```text
battery B1: plus → "p", minus → "GND"
resistor R1: a → "p", b → "m"            p ──R1── m ──R2── GND
resistor R2: a → "m", b → "GND"          │                  │
                                         └──────B1──────────┘
```

Saved as JSON (`Circuit.to_dict()`, schema `funground-circuits/1`); the board is saved as the board plus its pin
states, not as its internal parts. Full format: [Circuit_Document.md](../reference/Circuit_Document.md).

## 4. How the solver works

Circuits are solved by Repath: [Repath_Engine.md](Repath_Engine.md) says how the parts become its netlist, how its
live run is kept from frame to frame, and where it is limited. This section describes the **native** solver, the
spike's, which stays as the reference (`FUNGROUND_CIRCUITS_ENGINE=native`) and is the clearest picture of what any
circuit simulator does: Repath works the same way, with its own steps.

### 4.1 Modified Nodal Analysis (MNA), with a worked example

Unknowns: the voltage at every net except GND, plus the current through every voltage source (its *branch*).
Equations: Kirchhoff's current law at every net (the currents leaving a net add up to zero), plus one equation per
source fixing its voltage. Each part adds its share to the matrix: this is *stamping*.

For the divider above (5 V, R1 = R2 = 10 kΩ; G = 1/10 kΩ = 0.1 mS):

```text
             V_p      V_m      I_B          right side
net p   [   +G       −G        +1    ]  [V_p]   [ 0 ]
net m   [   −G       +2G        0    ]  [V_m] = [ 0 ]
B1      [   +1        0         0    ]  [I_B]   [ 5 ]

→ V_p = 5 V,  V_m = 2.5 V,  I_B = −0.25 mA  (the source pushes 0.25 mA out of its plus end)
```

| Part | What it stamps |
|---|---|
| resistor, closed switch, knob halves, light sensor | a conductance G = 1/R between its two nets |
| open switch, every junction, a bare input pin, and every net to GND | a 1e-12 S leak (GMIN), so no net is ever cut off from the equations |
| voltage source (battery, the board's 5V and 3V3) | a branch row: V(plus) − V(minus) − R_internal × I = V |
| an output pin, a pull-up | a Norton source: conductance 1/R to GND plus a current V/R pushed in (no extra unknown) |
| diode, LED | the tangent of its curve at the last guess: a conductance plus a current source (§ 4.2) |
| capacitor, in time | a conductance C/h plus a current that remembers its last voltage (§ 4.3) |

Solving is Gaussian elimination with partial pivoting on a dense matrix (`gauss_solve`), skipping zero entries.
Circuits here have tens of nets, where a dense matrix is simpler and fast enough; a sparse solver would be the next
step only for hundreds.

### 4.2 Curved parts: Newton's method, with SPICE's safeguards

An LED follows Shockley's law, I = Is (e^(V / n·Vt) − 1): a tiny change in voltage makes a huge change in current. So:

1. Start from the last answer (or zero).
2. Replace each diode's curve by its tangent at the current guess; solve the now-straight system.
3. Repeat until no unknown moves by more than 1 µV + 0.01 % (and no limiting happened, see below).

Two safeguards from SPICE make this reliable:

- **Junction limiting (`pnjlim`):** a diode's voltage may not jump by more than a few n·Vt in one step above its
  critical voltage. Without it the exponential overflows. The answer is not accepted as settled while limiting is
  still active (spike FC-01 found the hard way that otherwise Newton "settles" on a held-back value).
- **Source stepping:** if Newton does not settle in 150 tries, every source is ramped from 10 % to 100 % and each
  answer seeds the next.

### 4.3 Time: capacitors and their steps

Over a step of h seconds, a capacitor becomes a conductance plus a current source (a **companion model**): one more
stamp, and the system is solved as before. Steps are **trapezoidal** (i = 2C/h × (V_now − V_before) − I_before,
second-order accurate), with one tiny **backward Euler** step after anything changes so a jump does not ring. Each
step's length comes from an error estimate: short while things move fast, a whole frame once they settle. The design
note is [Time_Steps.md](Time_Steps.md) (FC-S-005, FC-D-009). An RC of 10 µs and one of 1 s both stay within 0.05 % of
the exact curve; `test_r7_*` holds R7 to 1 % against ngspice.

### 4.4 Who owns time (co-simulation)

```mermaid
sequenceDiagram
    participant Sketch as draw() (each frame)
    participant Bench
    participant Nano
    participant Circuit
    Sketch->>Nano: write(9, 1)          — the pin becomes a 5 V source behind 25 Ω; solved now
    Sketch->>Bench: update()
    Bench->>Nano: advance(f.delta_time, at most 0.1 s)
    Nano->>Circuit: run(dt)  — steps sized from the circuit (one, once settled)
    Circuit-->>Nano: Result (voltages, currents, problems)
    Sketch->>Nano: analog_read("A0")    — solved again for this instant, then 0..1023
    Nano-->>Sketch: 512
```

- **The circuit owns its clock** (`Circuit.time`). A frame moves it on by the frame's real duration, in steps the
  circuit chooses (Time_Steps.md), so accuracy never depends on the frame rate (tested: 60 frames a second against 13).
  A long gap (a dragged window) is capped at 0.1 s a frame.
- **Code acts between steps.** `write`, `mode` and a turned knob take effect immediately; any read solves the circuit
  again for that instant (capacitors keep their charge: a 1 ns step holds them), so a read never returns a stale value.
- **line_link's clock** (`LineLink`) is the wall clock by default (`time.monotonic`), or any function passed as
  `clock=`: tests use a hand-moved clock for exact, repeatable runs.

### 4.5 Speed (measured)

| | Desktop CPython 3.13 | Play's Pyodide 314 (in Node 22) |
|---|---|---|
| LED on a pin (one nonlinear solve) | 0.047 ms (spike) · 0.052 ms (now) | 0.088 ms (spike) · 0.075–0.095 ms (now) |
| One 60 fps frame, 23 nets, one capacitor, two LEDs, settled | 2.6 ms (spike, 17 steps of 1 ms) · 0.46 ms (FC-S-005, 1 step) | 4.1 to 5.6 ms (spike) · 1.0 ms (FC-S-005) |
| The same frame with pin 9 written first | 2.0 ms (FC-S-005) | 4.0 to 4.3 ms (FC-S-005) |

"Now" is after two robustness fixes made once 500 random circuits were thrown at it: a 1e-12 S leak from every net to
GND (so a part joined to nothing still solves, and is reported as floating) and a per-row test for a zero pivot. They
cost about 20 % on the desktop. Measured on a 4-core 2.1 GHz Xeon; Pyodide 314.0.8 in Node 22.

The frame cost grows with steps × nets³. FC-S-005 (a time step from the circuit) cut a settled frame to one step;
a frame where a pin changes is now mostly the write's own solve (an LED turning on from cold takes Newton 5 to 13
tries), the next thing to make cheaper.

## 5. Diagnostics and explanations

`Result.problems` holds `Problem(kind, part, message)`, kinds kept separate from words so a UI can colour or filter:

| Kind | Found by | Means |
|---|---|---|
| `no_ground` | wiring, before solving | nothing is joined to GND |
| `short` | wiring, before solving | an ideal source's ends are joined by wire or a closed switch |
| `open` | wiring | a terminal touches nothing else (a loose end) |
| `floating` | wiring: no DC path to GND | a net's voltage is not set by the circuit (a bare input pin) |
| `reversed` | the solution | a diode or LED with more than 1 V across it backwards |
| `over_rating` | the solution and the part's `Rating` | current or power above a limit; the message cites the computed value, the limit and its source |
| `over_voltage` | the solution, `part.peak_volts` (the highest in a run with a coil) and `Rating.max_volts` | a part past the voltage it breaks down at; for a spike, the model's number and why a real part stops at its rating (FC-S-040) |
| `singular`, `no_convergence` | the solver | the equations have no single answer, or Newton did not settle |
| `logic_not_settling` | `Circuit._logic`, after solving | a logic chip's outputs changed on each of `LOGIC_ROUNDS` (10) solves in a row: an output wired back to an input; the answer is where it stopped |

A limit that is not known is `None` and nothing is said about it: no invented limits. `Result.explain(name)` builds
its sentence only from the solved numbers and the part's parameters; `Result.assumptions()` lists every
simplification in play.

## 6. The simulated Nano

A pin is a part with one terminal whose other side is the chip (tied to GND and 5 V):

| Mode | Electrically | Source of the numbers |
|---|---|---|
| `output`, level 1 / 0 | 5 V / 0 V behind 25 Ω | ATmega328P datasheet, typical output curves, as a straight line |
| `input` | 100 MΩ to GND | leakage, simplified |
| `input_pullup` | 35 kΩ to 5 V | datasheet: 20 to 50 kΩ |
| reading digital | 1 at or above 3.0 V, 0 at or below 1.5 V, in between the last reading | V_IH = 0.6 Vcc, V_IL = 0.3 Vcc |
| reading analogue | int(V × 1024 / 5), 0 to 1023 | the 10-bit converter, 5 V reference |
| ratings | 20 mA recommended, 40 mA absolute maximum per pin | datasheet |

**PWM.** `nano.analog_write` makes a pin switch by itself (HIGH for value/255 of each 2 ms or 1 ms period). With no
capacitor the answer is the exact average of one solve per on-off combination; with capacitors `run()` steps through
every edge. Readings are averages, peaks are checked against ratings. Design note: [PWM.md](PWM.md) (FC-S-003).

The board also adds its 5V and 3V3 pins (sources behind 0.05 Ω and 0.2 Ω) and, unless `onboard_led=False`, the
**L** light on D13 through 1 kΩ (assumed).

**line_link.** funground's board lessons talk to a real Uno running a fixed firmware, `line_link`, in text lines
over serial. `LineLink` answers the same lines from the solved circuit, and `plug_in(nano)` puts a `serial` module in
`sys.modules` whose `Serial()` returns it, so the lessons' `board.py` and the lesson sketches run unchanged (tested in
`tests/test_lesson_sketches.py`). Protocol table: [Nano_and_line_link.md](../reference/Nano_and_line_link.md).

## 7. The bench

`Bench(nano_or_circuit, scope=[nets])`. Each frame: `update()` reads the mouse (click a switch, hold a button, drag
a knob's or a light sensor's slider), moves time on, samples the scope; `draw()` draws a card per part (symbol,
value, V, I, P; LEDs glow in proportion to their current, capped at the rated current), the scope, the explanation of
the part under the mouse, and every problem. Cards with a problem get a red (damage) or amber (wiring) border.
Space pauses the circuit's time. It uses only public funground calls, so it runs wherever funground runs.

## 8. Backends

`backends.py` is the boundary any engine must meet: `operating_point(circuit) -> {net: volts}` and
`transient(circuit, stop, step, nets) -> (times, {net: [volts]})`; ngspice behind it checks the answers in the tests
([Backends.md](Backends.md)). Separate from that, the **engine** (`engines.py`) is what a `Circuit` solves with:
Repath by default ([Repath_Engine.md](Repath_Engine.md)), or the native reference. The whole suite runs on either.

## 9. What is deliberately not here (yet)

| Not here | Why | Next step |
|---|---|---|
| Inductors, transistors, motors, op-amps | each needs a learning project that needs it; Repath has the models | wired in against a concrete lesson (FC-S-009) |
| A live breadboard pane, and schematic drawing | the breadboard is drawn as SVG from a layout beside the document (FC-S-004 slice 1, `breadboard.py`); the bench shows cards | the breadboard in `Bench` (FC-S-004b); a schematic view module |
| Running Arduino C (`.ino`) | funground's learners write Python. Repath already has a cycle-exact ATmega328P that runs through our binding today ([AVR device](AVR_Device.md), FC-S-024) | serial in and out from Python (proposed FC-S-025), then a firmware board class |
| I2C (an LCD, sensors) | 6 of the catalogue's 55 projects. Repath's chip already has a transaction-level I2C bus and a 16×2 LCD backpack ([I2C](I2C.md), FC-S-037) | an `i2c_lcd` part, filled by a compiled sketch through the provisional `firmware.run`, with the bus's pull-ups checked on the analogue side (FC-S-038) |
| `from funground import circuits` | a public name in funground's core is a decision for its maintainer | a stub as for `funground.ml` |
