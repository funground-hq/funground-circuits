# Checking a program in the simulator

*FC-S-022 (CIR-25). `funground_circuits.checks`. Every number it reports is simulated.*

You say what the board should do, as a list of **checks**. The runner runs your **program** on the simulated Nano or
Uno, in the circuit's own time, step by step. Then it judges every check and names **the first one that failed, and
at what time**.

```
program ──▶ runner: every step (1 ms) ──▶ trace ──▶ each check judges it ──▶ report
              events at their times         levels, duties, currents       PASS / FAIL, first failure + time
```

```python
from funground_circuits import checks

report = checks.run(uno, blink, [
    checks.high("D13", at=0.25),
    checks.toggles("D13", every=0.5),
    checks.lit("L", at=0.25),
], seconds=3)
print(report)
report.passed                        # True or False
report.first_failure.check.name      # "D13 changes every 0.5 s"
report.first_failure.time            # 1.1 (seconds of simulated time)
```

## Programs

There are two shapes. Use the one that reads like your Arduino sketch.

| Shape | Looks like | Arduino |
|---|---|---|
| a generator function, `def blink(board): ... yield 0.5` | each `yield seconds` waits | `delay(500)` |
| a function `loop(board, t)` | called every step; `t` is the time in seconds | `loop()` with `millis()` |

A `yield` counts from when the previous one ended, so a blink keeps time. `yield 0` waits for the next step. A
generator that ends just stops; the board keeps what it was last told.

## Checks

| Check | Passes when |
|---|---|
| `high(pin, at=t)` / `low(pin, at=t)` | the pin is HIGH (LOW) at that moment |
| `high(pin, during=(a, b))` / `low(...)` | it is so at every step from a to b; fails at the first step it is not |
| `toggles(pin, every=s, start=0, until=None)` | it changes level every `s` seconds; the first change may come any time up to `s` |
| `becomes(pin, level, after=t, within=w)` | it reaches the level after `t`, no later than `t + w` |
| `duty(pin, value, at=t, tolerance=0.01)` | it is doing PWM with that duty (`analog_write(pin, v)` is v / 255) |
| `lit(part, at= / during=)` / `dark(...)` | an LED carries at least (less than) 0.5 mA |
| `amps(part, low=, high=, at= / during=)` | a part's current is in the range, in amps |

**A pin's level** is an output's written level. For anything else, it is what `digital_read` would give: HIGH above
3.0 V, LOW below 1.5 V, and *neither* in between. A pin doing PWM has no level; check its `duty`.

**Timing** is checked to within `slack`, two steps (2 ms) by default. Every time in a report is a step's time.

## Events

An event changes the world at a time, before the program's step at that time:

| Event | Does |
|---|---|
| `checks.at(1.0, checks.set_lux("LDR1", 2.0))` | the room goes dark at 1 s |
| `checks.at(0.5, checks.press("SW1"))` | the button is pressed at 0.5 s (`press("SW1", False)` lets go) |
| `checks.at(t, any_function_of_board)` | anything else |

## What a failure says

Each line names the check, the time, and what was seen instead:

```
FAIL  D13 changes every 0.5 s (at 1.100 s): it changed to HIGH 0.600 s after the last change, not 0.5 s (± 0.002 s)
FAIL  D9 becomes HIGH after 1 s within 0.01 s (at 1.012 s): it was still LOW
FAIL  D13 changes every 0.5 s (at 1.002 s): it stayed LOW: the change due at 1.000 s never came
FAIL  D13 is HIGH at 5 s (at 5.000 s): the run ended before then: give run() more seconds
```

The last line of the report names the earliest failure: `First failure: D13 changes every 0.5 s at 1.100 s.`

Mistakes in the checks themselves are caught before the run starts: a part that is not in the circuit (`KeyError`),
a pin the board does not have (*an Uno has no A7*), or a check with neither `at=` nor `during=`.

## How true it is

The program runs in the circuit's time, not the chip's. Each step, the circuit is solved once (capacitors charge
between steps), and the program's reads see that step's answer. Code takes no time, so `analogRead`'s 0.1 ms and the
time `loop()` itself takes are not there. Checks against the real board's timing to better than a step, or about what
the chip does between instructions, need the AVR device (CIR-23), not this.
