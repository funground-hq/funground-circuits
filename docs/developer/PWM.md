# PWM (design note, FC-S-003)

How a pin that switches by itself (Arduino's `analogWrite`) is solved. Story FC-S-003 (PWM); decisions FC-D-007 (why
the first system left it out) and FC-D-010 (the call's name and range, the maintainer's). Tests: `tests/test_board.py`
(the FC-S-003 block: the exact average, the pins, the peak warning, saving) and `tests/test_ngspice.py` (the LED's
average current and an RC filter, against ngspice's transient with a PULSE source).

## The problem

A PWM pin is HIGH for `duty × period` at the start of every period and LOW for the rest, hundreds of times a second
(490.196 Hz on pins 3, 9, 10 and 11; 976.5625 Hz on 5 and 6: 16 MHz divided by 64 and then by 510 or 256). A bench
frame is 1/60 s, so a frame holds 8 to 16 periods.

The easy model, a steady voltage of `duty × 5 V`, is wrong for anything that curves. A green LED behind 220 Ω carries
11.40 mA at 5 V; at 25 % duty its average is 25 % of that, 2.85 mA, but a steady 1.25 V gives it nothing at all
(below its turn-on voltage). FC-D-007 kept PWM out of the first system for that reason.

## The design

```mermaid
flowchart LR
    W["nano.analog_write(9, 64)"] --> P["Pin: duty 64/255, 490.196 Hz"]
    P --> Q{does anything in the circuit remember the past?}
    Q -- "no capacitor" --> A["solve() / now(): one solve per on-off combination in a period, weighted by how long it lasts"]
    Q -- "capacitors" --> R["run(): steps stop at every edge; each step solved with the pin as it is in its middle"]
    A --> S["AveragedSolution: pieces with weights"]
    R --> S
    S --> M["Result: every part's volts, amps, watts averaged piece by piece; peak checked against ratings"]
```

### The pin

`Pin` gains `duty` (None for a steady pin) and `hertz`, kept in `params()` so the circuit document saves them and a
change restarts the time steps (Time_Steps.md). `high_at(t)` and `next_edge(t)` answer "is it on at time t" and
"when does it next switch". While solving, the circuit sets `pin.forced` to the state wanted; the solver re-stamps a
switching pin every time, like a diode or a capacitor, instead of caching it with the fixed parts. Each `Solution`
records the state it was solved with (`switched`), so a pin's report for that piece uses the right side.

### No capacitor: exact averages

With nothing that remembers, each moment depends only on which pins are on. `Circuit._averaged()` finds the distinct
on-off combinations and how much of the time each holds, and solves each once. One pin: two solves. Pins at the same
frequency share a timer and start each period together, so their combinations come from one period's edges (20 %
and 40 % give "both on" 20 %, "one on" 20 %, "both off" 60 %). Pins on different timers (976.5625 and 490.196 Hz,
a ratio of 255 : 128) drift past each other, so they are taken as independent and their weights multiply. For one
pin, or pins on one timer, the result is exact, not an approximation: `test_pwm_average_is_the_duty_times_the_on_current`
checks it to 1 part in a million.

### Capacitors: step through the edges

With a capacitor, the past matters, so `run()` follows the switching: a step never crosses an edge, and each step
is solved with each pin as it is in the step's middle. An edge is a change like any other (Time_Steps.md): one tiny
backward Euler step, then a step guessed from the time constant, then trapezoidal steps until the next edge. The
run's Result is the time average of all its steps, as a meter shows it: each step counts as the mean of its start
and end (a trapezoid), the 0.1 µs step after an edge by its end alone. (The first version weighted each step by its
end only; steps can be half a period long, so a review found the averages biased, a capacitor's average current far
from 0 in a settled ripple. `test_pwm_run_average_with_a_capacitor_matches_fine_equal_steps` holds it.) `Capacitor.volts` and the board's
reads (`now()`) give the value at the instant.

### What the learner sees

Every reading is an average while a pin switches, and the bench says so ("avg" after each value, "output · PWM 60 %"
on the pin's card). Ratings are for the current at any moment, so `Result._diagnose` checks each part's largest
current over the pieces against its absolute maximum: a pin at 67 mA while on but 17 mA on average is warned about.

### The name (FC-D-010, pending)

`nano.analog_write(pin, value)` with 0–255 on pins 3, 5, 6, 9, 10 and 11, as Arduino's `analogWrite`: 0 is plain
LOW and 255 plain HIGH (Arduino does the same), any other pin is a `ValueError` naming the PWM pins, and
`nano.write` stops PWM (as `digitalWrite` does). This is a public name, so it waits on the maintainer: the branch is
not merged before the answer.

## Measured (16 Dec 2026)

| | Native | ngspice 42 | Difference |
|---|---|---|---|
| Red LED behind 220 Ω, pin 9 at 64/255, average current | 3.06268 mA | 3.06275 mA (transient, 8 whole periods, 2000 points a period) | 0.002 % |
| 10 kΩ and 10 µF on pin 9 at 64/255, capacitor at 0.1 s / 0.25 s / 0.5 s | 0.7876 / 1.1540 / 1.2443 V | 0.7876 / 1.1539 / 1.2443 V | under 0.04 mV |
| That RC filter, one 1/60 s frame on CPython 3.13 | 1.7 ms (about 34 steps, two edges a period) | | |

## Rejected

- **A steady `duty × 5 V`.** Wrong for every curved part (the LED above: 0 mA instead of 2.85 mA).
- **Always stepping through edges, even with no capacitor.** Exact, but 16 or more solves a frame for what two
  solves give exactly.
- **A PWM command in line_link.** funground's `line_link` firmware has none; adding one changes funground's board
  lessons and firmware, a funground story, not this one. PWM is in the Python API only.

## Limits

- Edges are instant (a real pin takes nanoseconds); ngspice is given 1 ns-ish edges to match.
- The peak check is against the absolute maximum only; a peak between the recommended 20 mA and the 40 mA maximum is
  not warned about, as the recommended figure is about steady current.
- With capacitors, cost grows with the switching rate: about two steps an edge.
- `analogWrite` on a real Nano uses phase-correct PWM on some timers (pins 3, 9, 10, 11), so its pulses are centred
  rather than at the start of each period. Averages are the same; the instant shape of an RC filter's ripple
  differs slightly.
