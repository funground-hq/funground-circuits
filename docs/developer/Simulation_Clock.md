# Circuits on the shared simulation clock

*FC-S-017. The contract is ADR-P2, "One simulation clock" (lekhagar `core-contracts`, 0b1c8c1). funground core
writes the clock; circuits gives it a domain, and the bench a way to be driven by it.*

## The problem it solves

Until now the bench moved the circuit on by each frame's own time. A capacitor's voltage after 2 s then depended on
the frame rate: measured on this repository, 30 and 144 frames a second differ by 26 µV for an RC circuit and 0.2 mV
for PWM into a capacitor, on either engine. Small, but a servo turning a physics joint, or a learning loop, needs
every domain on **one** clock, and two runs that agree.

## The rule

**The frame decides how many steps run; it never decides how long a step is.**

```
 frame (any rate, jittery)             the clock (fixed h = 1/60 s)               the circuit
 ─────────────────────────             ─────────────────────────────              ────────────────────────────
  tick(frame_dt) ──────────────►  acc += frame_dt (capped at 8 h)
                                  while acc ≥ h:                  advance_to(n·h) ──►  Repath (or native) runs
                                      n += 1; step ────────────────────────────────►   to exactly t = n·h
                                                                  publish()  ◄──────  {"R1.amps": …, "net.a.volts": …}
```

- `t = n × h`, from the step count, never summed: the circuit's `time` is set to it after each step.
- Inside a step Repath still takes its own steps and stops at every PWM edge; only where it **lands** is fixed.
- A long frame runs at most 8 steps; the rest is dropped and counted, not queued.
- Paused: nothing moves. `step()` moves one step, paused or not.

## The pieces

| Piece | Where | Whose |
|---|---|---|
| `CircuitDomain(nano_or_circuit, on_step=None)`: `advance_to(t)`, `publish()`, `result`, `t` | `funground_circuits/domain.py` | circuits |
| `Bench(..., clock=clock)`: adds its circuit to the clock; `update()` hands the frame's time to `clock.tick`; `step()`; Space calls `clock.pause()` / `clock.resume()`; the scope samples every step (`on_step`) | `funground_circuits/bench.py` | circuits |
| `Clock(step=1/60)`: `add`, `tick`, `pause`, `resume`, `step`, `run` (`run` ignores `paused`: headless runs never stop for a pause); `link` later | `funground.core_contracts.clock` in funground core, internal, not on `f` (ADR-P2 § 8, C1) | **core: funground #40, not merged** |
| `FakeClock`: ADR-P2 §§ 2–3 only, for circuits' tests | `tests/clock_fake.py` | circuits, until core's lands |

### What `publish()` gives

One float per quantity, in SI units, overwritten each step:

| Name | Unit | Example |
|---|---|---|
| `time` | s | `0.5` |
| `<part>.volts`, `<part>.amps`, `<part>.watts` | V, A, W | `"R1.amps": 0.00049` |
| `net.<net>.volts` | V, from GND | `"net.A0.volts": 2.31` |

A part publishes only the quantities it has. A circuit that cannot be solved (no ground, a short) publishes only
`time`: a stale value is never passed on as a fresh one.

## Without a clock

`Bench(nano)` with no `clock` behaves exactly as before: each frame moves the circuit on by its own time, capped at
0.1 s. No learner-facing name changes (ADR-P2 decision C2).

## Tests

`tests/test_clock_domain.py`, on both engines and in Pyodide:

- the circuit lands on `n × h` exactly and never goes back;
- `publish()` is SI, one value per quantity, and empty but for `time` when nothing can be solved;
- **the same values at step 120 (t = 2 s) at 30, 60 and 144 frames a second and with two jittery frame sequences, to
  1e-9**, for an RC circuit and for a Nano's PWM into a capacitor;
- a 1 s frame runs 8 steps and drops `1 − 8h`; 60 frames of 1/60 s are 60 steps; paused, nothing moves, and `step()`
  still does;
- the bench with a clock: a 1/20 s frame is 3 steps and 3 scope samples; `bench.step()` is one more.

## Still to do (needs core's clock)

- The bench's default becomes core's clock, and `tests/clock_fake.py` goes.
- ADR-P2's servo test with physics: a servo part that ramps its target at its rated speed, links in SI
  (`angle_target` in rad, `shaft_speed` in rad/s, `shaft_torque` in N·m), and the supply sagging under load.
