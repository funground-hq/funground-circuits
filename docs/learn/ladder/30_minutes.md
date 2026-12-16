# The night light in 30 minutes

*Learner ladder, first rung · 30 minutes · FC-S-018*

**You will** get a night light working, change **one** number, and say what it did, with the numbers to show it.

Every number on this page is **simulated**: solved by the circuit's models, not measured on a real board.
[Lesson 9](../09_how_true_is_it.md) says how close that is.

## 1. Make it work (10 minutes)

```
python examples/04_night_light.py
```

Drag the slider on the **LDR1** card all the way left (dark). The yellow LED lights. Drag it right (bright), and past
about 10 lux it goes out. That is the whole gadget: the light sensor makes a voltage on A0, the code reads it, and
if the reading is below 512 the code switches D9 on. [Lesson 4](../04_a_night_light.md) explains each part.

## 2. Change one number (10 minutes)

Open [`examples/ladder/night_light_spark.py`](../../../examples/ladder/night_light_spark.py). Near the top is
`YOURS`, the night light's four numbers. It comes with one already changed, the LED's resistor, from 220 Ω to
1000 Ω. Run it:

```
python examples/ladder/night_light_spark.py
```

```
Simulated, with 2 lux on the light sensor:
                              lesson 4         yours
  A0 reads                         250           250
  so the LED is                     on            on
  LED current                  11.8 mA        2.9 mA
  it comes on               < 10.0 lux    < 10.0 lux
You changed led_ohms: 220 Ω → 1,000 Ω.
Less current through the LED: it glows dimmer (the model takes brightness to follow current).
```

Now put `led_ohms` back to 220 and change a different number. Run it after each change.

| Change | What you will see (simulated) | Why |
|---|---|---|
| `dark` 512 → 300 | it comes on below 2.8 lux, not 10.0 | the code waits for a lower reading: darker |
| `fixed_ohms` 10,000 → 4,700 | A0 reads 135, not 250; it comes on below 29.4 lux | a smaller bottom half of the divider pulls A0 down |
| `color` yellow → blue | 8.2 mA, not 11.8 mA | a blue LED drops 2.99 V, a yellow one 2.11 V, leaving less for the resistor |
| `led_ohms` 220 → 100 | 22.8 mA, and two warnings | more than the 20 mA the LED and the pin are rated for |

Change two numbers at once and the script says so: you would not know which one did what.

## 3. Show it (10 minutes)

Pick one change and explain it to someone, in three sentences, with its numbers:

> "I changed the LED's resistor from 220 Ω to 1 kΩ. The current fell from 11.8 mA to 2.9 mA, so the LED is dimmer.
> It still comes on below 10 lux, because the resistor is not part of the measuring half."

**You have finished this rung when** you can say which number you changed, what it changed (with the two numbers),
and why, in your own words.

## What the model leaves out

- **Brightness** is taken as proportional to current, for one LED. A blue LED and a yellow one at the same current
  do not look equally bright; the script does not compare them.
- **The light sensor** answers at once and does not warm up. A real one takes tens of milliseconds.
- The solver's own list is printed by `result.assumptions()`; the next rung uses it.

**Next:** [3 hours: predict, measure, explain](3_hours.md).
