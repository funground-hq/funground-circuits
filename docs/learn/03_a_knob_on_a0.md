# Circuits lesson 3: A knob on A0

*Circuits · 15 minutes*

**You will** turn a knob on the bench and watch the Uno turn a voltage into a number from 0 to 1023.

**Open it:** [the example, `03_knob_colour.py`](../../examples/03_knob_colour.py)

## Run it

```
python examples/03_knob_colour.py
```

The **POT1** row, at the right of the window, has a slider. Drag its blue dot from side to side.

## What you see

![The bench titled "A knob on A0". A diagram shows POT1, a 10 kΩ knob, between 5V and GND of the Uno, with its middle wire going to A0, marked 3.6 V and "reads 737". The POT1 row has a slider at 72 %. The chart shows a flat orange line, "A0: POT1 737". Below, the words "A0 reads 737" sit beside a large purple circle.](../images/knob.png)

As you slide, the scope's line moves up and down, the numbers change, and the circle changes size
and colour. The scope draws A0 as the number your code reads, from 0 to 1023. The picture shows the knob turned 72 % of the way: A0 is at 3.6 V and reads 737.

## The circuit

A **potentiometer** (or "pot") is a knob. Inside is a strip of resistance with a third end, the **wiper**, that
slides along it as you turn.

```
   5V ───┐
         █  upper part (gets shorter as you turn up)
         █
         █◀──── wiper ──── A0
         █
         █  lower part
   GND ──┘
```

```python
c.potentiometer("5V", "A0", "GND", ohms=10_000, turn=0.3)
```

Its three ends go to `"5V"`, `"A0"` and `"GND"`, in that order. `turn=0.3` means the wiper starts 30 % of the way up
from the GND end.

## How it works: a voltage divider

The two parts of the strip, above and below the wiper, are in series between 5 V and GND. Two resistances in series
like this make a **voltage divider**: the voltage where they meet is a fraction of the whole.

```
                   lower part
   V at wiper = 5 V × ───────────
                   whole strip
```

With `turn=0.3`, the lower part is 30 % of the strip, so the wiper is at 30 % of 5 V, which is **1.5 V**. Point at
POT1 and the solver agrees:

```
POT1 is turned 30% of the way; its wiper sits at 1.5 V.
```

A current goes down the whole strip all the time: 5 V ÷ 10 kΩ = 0.5 mA. You can see "500 µA" in the POT1 row
(500 µA, microamps, is 0.5 mA).

## How it works: from volts to a number

Pin **A0** is an **analogue input**: a measuring pin. Inside the Uno's chip is an **ADC** (analogue-to-digital
converter). It turns a voltage from 0 to 5 V into a whole number from 0 to 1023:

```
   reading = whole part of ( volts × 1024 ÷ 5 ),  never more than 1023
```

`uno.analog_read("A0")` gives you that number, just as `analogRead(A0)` does on a real board.

| Knob turned | Wiper voltage | A0 reads |
|---|---|---|
| 0 % | 0 V | 0 |
| 10 % | 0.5 V | 102 |
| 25 % | 1.25 V | 255 |
| 30 % | 1.5 V | 307 |
| 50 % | 2.5 V | 511 |
| 72 % | 3.6 V | 737 |
| 100 % | 5 V | 1023 |

Check one by hand: 1.5 × 1024 ÷ 5 = 307.2, and the whole part is 307.

Look closely at 50 %: 2.5 × 1024 ÷ 5 is exactly 512, but the table says 511. An input pin is not perfect. It leaks
a tiny current to GND (the model uses 100 million ohms), which pulls A0 a hair under 2.5 V. Real boards wobble by a
count or two as well.

The sketch then uses the number for colour: `knob / 1023 * 360` goes round the colour wheel. 737 gives about 259,
which is purple.

## Change it

1. **Swap the ends.** Change the line to `c.potentiometer("GND", "A0", "5V", ohms=10_000, turn=0.3)`. Now turning
   up makes the number go **down**. At 30 % it reads 716.
2. **A smaller knob.** Change `ohms=10_000` to `ohms=1000`. The readings stay the same (307 at 30 %), because a
   divider only cares about the fraction. But 5 mA now goes down the strip, ten times as much.
3. **3.3 V at the top.** Change `"5V"` to `"3V3"`, the board's other supply. At 30 % it reads 202, and turned all
   the way it only reaches 675. The ADC still measures against 5 V.
4. **Load it.** Add `c.resistor("A0", "GND", 10_000)`. At 30 % it reads 253, not 307. The extra resistor is in
   **parallel** with the lower part (side by side, between the same two nets), which makes that part smaller.

## When nothing happens

- **The number does not change.** Drag the blue dot on the slider itself, in the POT1 row.
- **The number is stuck at 0.** Check the ends: the middle one must be `"A0"`, and the other two `"5V"` and `"GND"`.
- **It reads 1023 all the time.** The wiper may be on `"5V"`. The order is end, wiper, end.

## Your turn

Make the circle move across the canvas with the knob, instead of growing. Hint: `f.map_range(knob, 0, 1023, 40, 600)`
gives an x from 40 to 600.

## Next

**[Circuits lesson 4: A night light →](04_a_night_light.md)**
