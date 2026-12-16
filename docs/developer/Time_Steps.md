# Time steps (design note, FC-S-005)

How `Circuit.run(seconds)` moves a circuit with capacitors through time: what a step is, how long each one is, and
why. Story FC-S-005 (a time step from the circuit); decision FC-D-009 (how the time step is chosen). Tests:
`tests/test_circuits.py` (the FC-S-005 block) and `tests/test_ngspice.py` (R7, the RC charge against ngspice).

## The problem

A capacitor remembers: its voltage now depends on its past. The solver answers one instant at a time, so time is
cut into steps, and over each step the capacitor is replaced by a stand-in that the ordinary solver can handle (a
**companion model**: a conductance plus a current source).

The first system used **backward Euler** steps of a fixed 1 ms. That is safe but slow: a frame of 1/60 s took 17
solves even when nothing was moving, and spike FC-01's 23-net frame took 4.1–5.6 ms in Pyodide against a 4 ms bar.
It is also only first-order accurate, so a circuit faster than a few milliseconds would drift.

## The design

```mermaid
flowchart TD
    A[run seconds] --> B{anything changed since the last run?}
    B -- yes --> C[start afresh: forget the history, capacitor currents to 0]
    C --> D[one tiny backward Euler step, 0.1 µs]
    D --> E[guess the next step: a tenth of the shortest time constant]
    B -- no --> F[keep the last step length and history]
    E --> G[trapezoidal step h]
    F --> G
    G --> H{error estimate over the allowance?}
    H -- too big --> I[shrink h, try again] --> G
    H -- fine --> J[accept: time moves on, history keeps the last 3 points]
    J --> K[next h from the estimate: up to 4 times longer]
    K --> L{reached the end of the run?}
    L -- no --> G
    L -- yes --> M[Result]
```

### Trapezoidal steps

Over a step of h seconds, a capacitor's current is taken as the average of the old and new currents:

```
    i_new = 2C/h × (v_new − v_old) − i_old
          = g × v_new − held,     g = 2C/h,  held = g × v_old + i_old
```

So it is a conductance `g` with a current source `held` beside it: one more stamp, solved as before
(`Capacitor.companion` in `parts.py`). The capacitor remembers its voltage **and** its current between steps.
Trapezoidal steps are second-order: halving h cuts the error by four, not two. Backward Euler
(`i = C/h × (v_new − v_old)`) is still there, for the first step after a change and for `Circuit.now()`.

### Why backward Euler first after a change

When something changes (a pin goes HIGH, a switch flips, a part is added), the capacitor's current jumps. The
trapezoidal rule averages the old current with the new one, so right after a jump it is wrong, and over the next
steps it swings above and below the true curve (**ringing**). One tiny backward Euler step (0.1 µs) gives a current
that belongs to the new circuit; trapezoidal steps follow from there. `test_a_switch_flipped_between_runs_does_not_ring`
checks that a discharge only ever falls.

"Something changed" means `Circuit._signature()` differs from the last run's: the revision (parts added or removed),
and every part's name, nets and `params()`. A knob dragged, a pin written, a switch clicked: all are in `params()`.

### How long each step is

**After a change** the next step is a tenth of the shortest **time constant** (τ, how long a capacitor takes to
cover 63 % of the way). τ is estimated per capacitor without knowing the circuit's shape: how far it still has to go
(to the steady state, one extra solve with capacitors open) over how fast it is moving now (from the tiny step). A
capacitor that has nowhere to go does not count. A tenth of τ errs by about 0.01 % a step.

**After that** each step is sized by an **error estimate**. The error of one trapezoidal step is about
h³/12 × v‴ (the third derivative of the voltage). The last four points of each capacitor's voltage give its third
divided difference, about v‴/6, so the error is about h³ × |dd3| / 2. It is allowed to be 0.1 % of the voltage plus
0.1 mV (`REL_TOL`, `ABS_TOL` in `circuit.py`). Over the allowance, the step is thrown away and tried again shorter
(at most 4 times shorter at once); under it, the next step grows by (allowance / error)^⅓ × 0.9, at most 4 times.
Until four points exist, a step may only double.

**Runs join up.** The history and the step length are kept between runs while nothing changes, so a bench frame of
1/60 s on a settled circuit is a single step. A step cut short by the end of a run does not shrink the next one.

`run(seconds, step=h)` still takes equal steps of h, for tests that want them.

## Measured (16 Dec 2026)

| | Before (1 ms backward Euler) | After |
|---|---|---|
| Spike FC-01's 23-net frame, settled, CPython 3.13 | 2.7–3.3 ms (17 solves) | 0.46 ms (1 solve) |
| The same in Pyodide 314.0.8 (Node 22) | 4.1–5.6 ms | 0.99–1.0 ms |
| A frame in which a pin is written, CPython | not measured | 2.0 ms (the write's own solve, then 4 solves) |
| The same in Pyodide | not measured | 4.0–4.3 ms |
| RC with τ = 10 µs, worst error over 5 τ | (1 ms steps cannot follow it) | 0.04 % of 5 V, 42 steps |
| RC with τ = 1 s, worst error over 5 τ | about 0.1 % | 0.05 % of 5 V, 42 steps |

Measured with spike FC-01's script (`lekhagar funground-circuits/spikes/01_backend/work/bench.py`, frame now
`run(1 / 60)`, plus a frame that flips pin 9 first), median of 50, on a 4-core 2.1 GHz Xeon.

In a frame where a pin is written, most of the time is the write's own solve (`Nano.write` solves at once, FC-D-004),
whose Newton's method needs 5 to 13 tries when an LED turns on from cold. That frame is just over 4 ms in Pyodide.
A later story can start that solve from the last answer with the LED already on.

## Rejected

- **Keep 1 ms backward Euler.** Fails the Pyodide frame bar and cannot follow a fast RC.
- **step = min(1 ms, smallest RC / 20)** (the follow-on plan's first wording). A step capped at 1 ms cannot make a
  16.7 ms frame cheaper, and "the smallest RC" needs each capacitor's resistance, which depends on LEDs whose
  resistance changes with their current.
- **Step doubling** (each step taken once whole and once in two halves, compared). Three solves a step instead of one.
- **Gear or BDF2** (other second-order methods that do not ring). Need more history and a variable-step formula;
  trapezoidal with a backward Euler start is what SPICE does by default.

## Limits

- The error estimate watches capacitor voltages only. With no capacitor, `run()` is one steady-state solve.
- A part that switches by itself (a PWM pin, FC-S-003) gives the run its next edge; a step never crosses one, and each
  edge is a change like any other ([PWM.md](PWM.md)).
- Steps never go below 1 ns (`MIN_STEP`) or above 1 s (`MAX_STEP`). At the floor a step is accepted whatever its
  error estimate says, so a far-too-fast RC (τ well under 1 ns) cannot stall a run (`test_a_far_too_fast_rc_does_not_hang`).
- When a step is far longer than a capacitor's τ, trapezoidal steps can leave a tiny offset that flips sign each
  step instead of dying away (found by review: −48 µV where +5 µV is right, on a 1 nF debounce capacitor). It stays
  under `ABS_TOL` (0.1 mV), below anything the bench shows.
- `run(0)` or a negative time is `now()`: nothing is stepped or remembered.
