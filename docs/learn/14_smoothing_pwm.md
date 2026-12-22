# Lesson 14: Smoothing PWM into a steady voltage

**The new idea:** a resistor and a capacitor together (an *RC filter*) turn a fast on-off signal into its average,
and the time constant τ = R × C says how smooth and how slow that is.

Example: `examples/15_smoothing_pwm.py`. Time: about 20 minutes. Before this: lessons 6 (capacitors) and 10 (PWM).

## What PWM gives you, and what you sometimes want

In lesson 10, `analog_write(9, 128)` made pin 9 switch between 0 V and 5 V about 490 times a second, on for 128/255
of each period. An LED's brightness looks like the *average*, about 2.5 V. But a voltmeter, a motor driver, or
another board's analogue input may want a voltage that *is* 2.5 V, not one that only averages it.

```
 pin 9 ──┐  ┌──┐  ┌──┐  ┌──      R 10 kΩ                        out
         │  │  │  │  │  │    ──/\/\/\──┬───────────  ~2.5 V, wobbling by about 25 mV
         └──┘  └──┘  └──┘              │
                                     C ═══ 10 µF
                                       │
                                      GND
```

![The bench for lesson 14 at 0.65 s of circuit time. A diagram shows the knob into A0 on the Uno's left, and on its right R1 (10 kΩ) from D9 to out and C1 (10 µF) from out to GND, with 2.49 V at out. The voltmeter row reads 2.49 V average on out, and the knob's slider is at 50 %. The chart under the diagram has a grid of 100 ms divisions, labelled 5 V top and 100 ms per division; the orange trace of out climbs from near 0 V and levels off near 2.5 V within about three divisions.](../images/smoothing_pwm.png)

## Why it works

The capacitor fills through R while the pin is at 5 V and empties through R while it is at 0 V. It cannot change
voltage quickly (lesson 6), so it settles where the filling and the emptying balance: the average.

How fast it can change is the **time constant**, τ = R × C. Here τ = 10 000 Ω × 0.000 01 F = **0.1 s**. One PWM
period is 2 ms, a fiftieth of τ, so in one period the capacitor moves only a little: that little is the *ripple*.

| Pick | Ripple (wobble) | Follows a change in about 5 τ |
|---|---|---|
| R = 10 kΩ, C = 1 µF (τ = 10 ms) | about 250 mV | 0.05 s |
| R = 10 kΩ, C = 10 µF (τ = 0.1 s) | about 25 mV | 0.5 s |
| R = 10 kΩ, C = 100 µF (τ = 1 s) | about 2.5 mV | 5 s |

Smoother means slower: that is the trade every filter makes.

## Try it

1. Run `python examples/15_smoothing_pwm.py`. The scope shows `out` with a grid of **100 ms per division**: ten
   divisions, one second across, written at the bottom right as `100 ms/div`.
2. Drag the knob. `out` glides to its new voltage. Count divisions: it is about 63 % of the way there after one
   (one τ) and nearly all the way after five.
3. In a Python prompt, build the same circuit and `print(c.solve().assumptions())`. One line says
   `time constant, C1: τ = R × C = 10 kΩ × 10 µF = 100 ms`. The solver worked out what R the capacitor *sees*. Here
   that is the resistor plus the pin's own 25 Ω, so 10.0 kΩ.
4. Change the capacitor to `100e-6` and run again. The line now says 1 s, the trace is smoother, and the glide takes
   ten divisions per τ.

## When R is not just the resistor

Put a second 10 kΩ resistor from `out` to GND, and read the τ line again. It halves: the capacitor now empties
through both resistors at once (in parallel, about 5 kΩ). The voltage it heads for halves too, because it is now a
divider. The solver finds this R for you, holding every source still; the line says so.

## Words

| Word | Meaning |
|---|---|
| RC filter | A resistor feeding a capacitor: it lets slow changes through and smooths fast ones. |
| time constant, τ (tau) | R × C, in seconds: how long the capacitor takes to get 63 % of the way to a new voltage. |
| ripple | How much the smoothed voltage still wobbles, peak to peak. |
| time base | A scope's setting: how much time one division of its grid is. "100 ms/div" × 10 divisions = 1 s across. |
