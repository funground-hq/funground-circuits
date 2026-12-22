# Circuits lesson 6: Capacitors take time

*Circuits · 20 minutes*

**You will** watch a capacitor fill and empty on the scope, and work out how long it takes.

**Open it:** [the example, `06_capacitor_scope.py`](../../examples/06_capacitor_scope.py)

## Run it

```
python examples/06_capacitor_scope.py
```

Wait about ten seconds and watch the scope.

## What you see

![The bench titled "Charging a capacitor", at circuit time 7.00 s. A diagram shows R1 (10 kΩ) from D9 to A0 and C1 (100 µF) from A0 to GND, with 1.65 V at A0, which reads 337. A voltmeter's + and − marks sit at D9 and A0. The list shows the voltmeter at −1.65 V and R1 with −165 µA. The chart shows D9 in orange as a square wave, shaded while it is high, and A0 in blue as a curve that rises slowly while D9 is high and falls slowly while it is low.](../images/capacitor.png)

Pin D9 (orange) jumps between 0 V and 5 V every two seconds. A0 (blue) does not jump. It **curves**: fast at
first, then slower and slower. In the picture, at 7.00 s, D9 has been LOW for about a second and A0 has fallen to
1.65 V.

## The circuit

```
   D9 ───/\/\/\/\──── A0 ────┬──── (A0 measures here)
          R1 10 kΩ           │
                            ═╪═  C1 100 µF
                             │
                            GND
```

```python
c.resistor("D9", "A0", 10_000)
c.capacitor("A0", "GND", 100e-6)
```

## How it works: what a capacitor is

A **capacitor** stores electricity. Think of a bucket filled through a thin pipe. The pipe is the resistor: it
limits how fast water can flow. When the bucket is empty, water rushes in. As it fills, the water inside pushes
back, so the flow slows down. It never quite stops; it just gets closer and closer to full.

A capacitor's size is measured in **farads** (F). One farad is huge, so small ones are measured in **microfarads**
(µF): millionths of a farad. 100 µF is written `100e-6` in Python: 100 × 0.000001.

## How it works: the time constant

How fast it fills depends on both parts. Multiply them:

```
   τ = R × C = 10,000 Ω × 0.0001 F = 1 second
```

τ (the Greek letter "tau") is the **time constant**. After one τ, the capacitor has charged about **63 %** of the
way. Each further τ, it covers 63 % of what is left. Here is the solver's A0, with D9 HIGH from the start:

| Time | τs | A0 | % of 5 V | By the formula 1 − e^(−t/τ) |
|---|---|---|---|---|
| 1 s | 1 | 3.16 V | 63.2 % | 63.2 % |
| 2 s | 2 | 4.32 V | 86.5 % | 86.5 % |
| 3 s | 3 | 4.75 V | 95.1 % | 95.0 % |
| 4 s | 4 | 4.91 V | 98.2 % | 98.2 % |
| 5 s | 5 | 4.97 V | 99.3 % | 99.3 % |

(The last column is the textbook answer. The solver works in small steps of time and picks each step's length so
it stays within 0.1 % of the true curve. The pin's own 25 Ω adds a little to R.)

Emptying works the same way in reverse. In the example, D9 goes HIGH for two seconds (to 4.32 V), then LOW. After
one more second, A0 has fallen to 1.59 V, roughly 37 % of where it started. The picture's 1.65 V is from a later
cycle. By then the capacitor never quite empties between charges, so at 6 s it started from 4.39 V. And the sketch
only looks at the clock once a frame, so the pin went LOW one frame (1/60 s) after 6 s: by 7 s it has emptied for a
little less than a second. 4.39 V × e^(−59/60) is about 1.65 V.

While it empties, the current flows **backwards**, out of the capacitor and into pin D9. The dots turn round, and
that is why R1's row shows −165 µA. Ohm's law checks it: 1.65 V ÷ 10,000 Ω = 165 µA. Even pin D9, LOW, sits at 4.11 mV, not 0: 165 µA through
its 25 Ω inside.

## How it works: the circuit's own clock

```python
uno.write(9, int(c.time // 2) % 2 == 0)  # the circuit's own clock, not the frame count
```

In lesson 2 the LED blinked by **frames**. Here the pin switches by `c.time`, the **circuit's own time** in seconds.

Each frame, `bench.update()` moves the circuit on by the time the last frame took (`f.delta_time`), in steps the
solver chooses. So circuit time keeps pace with real time. If your computer is slow and draws fewer frames, `c.time` still
counts true seconds (up to a tenth of a second per frame), and the curve keeps its shape. And when you press
**Space**, the circuit's time stops and the curve freezes, while the window keeps drawing.

`c.time // 2` is how many whole two-second blocks have passed. `% 2 == 0` is `True` in blocks 0, 2, 4… so D9 is
HIGH for two seconds, then LOW for two.

## Change it

1. **A smaller resistor.** Change `10_000` to `1000`. Now τ is about 0.1 s. After 0.1 s, A0 is already at 3.11 V,
   and the blue line looks almost square.
2. **A smaller capacitor.** Put the resistor back and change `100e-6` to `10e-6`. τ is again about 0.1 s: R × C is
   what counts, not either one alone.
3. **Give it time to fill.** Change `// 2` to `// 5`, and `scope_seconds=8` to `scope_seconds=20`. Five τs is enough
   to reach 99.3 %: the curve flattens out at the top.

## When nothing happens

- **A0 jumps straight up, like D9.** Check that the capacitor is between `"A0"` and `"GND"`, and that R1 is in
  between D9 and A0.
- **The curve stops.** The circuit is paused. Press **Space**.
- **`c.solve()` gives 5 V at once.** `solve()` answers "what happens after a very long time", with every capacitor
  full. To see time pass, the bench uses `run()` (and `uno.advance()`) instead.

## Your turn

Make an LED fade in slowly when pin 9 goes HIGH. Try R1 = 220 Ω, a big capacitor of 4700 µF (`4700e-6`), and a red
LED with its own 100 Ω resistor from A0 to GND. The solver says the LED carries 82.7 µA after 0.5 s, 6.16 mA after
1 s and 8.57 mA after 2 s. Why does it barely glow if you keep R1 at 10 kΩ? (Hint: Ohm's law, and how much current
10 kΩ lets through from 5 V.)

## Next

**[Circuits lesson 7: When things go wrong →](07_when_things_go_wrong.md)**
