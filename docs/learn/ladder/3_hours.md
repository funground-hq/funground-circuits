# The night light in 3 hours: predict, run, explain

*Learner ladder, second rung · 3 hours · FC-S-019*

**You will** work out five numbers about the night light on paper, run the circuit, and explain every difference
between your number and the simulated one, using the model's own words.

Every "simulated" number is solved by the circuit's models, not measured on a real board. You need
[the 30-minute rung](30_minutes.md) and lessons [1](../01_your_first_circuit.md) (Ohm's law),
[4](../04_a_night_light.md) (the divider and the light sensor) and [11](../11_measuring.md) (the voltmeter).

## 1. Predict (about 1 hour)

On paper, with lesson 4's values (R1 = 10 kΩ, R2 = 220 Ω, a yellow LED, `DARK = 512`), work out:

| | What | The formula to use |
|---|---|---|
| 1 | A0's voltage at 2 lux | the light sensor: R = 10 kΩ × (lux ÷ 10)^−0.7; then the divider, 5 V × R1 ÷ (R + R1) |
| 2 | what `analog_read("A0")` gives at 2 lux | volts × 1024 ÷ 5 |
| 3 | A0's voltage at 100 lux | as row 1 |
| 4 | the LED's current when it is on | Ohm's law on R2: (5 V − 2 V) ÷ 220 Ω, taking the LED to drop 2 V |
| 5 | the light level below which the LED comes on | A0 is 2.5 V (512) when the sensor equals R1 |

Write your answers in `MINE` at the top of
[`examples/ladder/night_light_predict.py`](../../../examples/ladder/night_light_predict.py).

## 2. Run (about 30 minutes)

```
python examples/ladder/night_light_predict.py
```

For each row it prints your prediction, the textbook formula's, the simulated value and the differences. Check the
simulated ones yourself on the bench: run `examples/04_night_light.py`, set the light sensor to 2 lux, then 100 lux,
and read A0 under the A0 pin and the LED's current in the LED1 row (point at it), or put the voltmeter on A0 ([lesson 11](../11_measuring.md)).

## 3. Explain (about 1 hour 30 minutes)

Each row ends with **why**: the words of the circuit's own model that make the simulated number differ from the
textbook. They are quoted from `result.assumptions()`, never written separately, and the script refuses a reason
that is not in the model. Two of the rows:

```
LED current, LED on
  yours          (not yet predicted)
  textbook       13.6364 mA   ((5 V − 2 V) ÷ 220 Ω)
  simulated      11.7993 mA
  difference     -1.84 mA from the textbook
  why: led: "...fitted so the LED drops its colour's typical forward voltage at 10 mA..."
  why: pin: "...an output is 5 V or 0 V behind 25 ohms..."
```

The textbook took 2 V for the LED and nothing for the pin. The model's yellow LED drops 2.11 V at this current,
and the pin is 25 Ω behind its 5 V: (5 − 2.11) ÷ (220 + 25) = 11.8 mA. **Check it:** point at the LED and its row shows its volts.

```
A0 reads at 2 lux
  yours          (not yet predicted)
  textbook       250.663   (volts × 1024 ÷ 5)
  simulated      250
  difference     -0.663 from the textbook
  why: pin: "...an analogue input reads volts x 1024 / 5, rounded down..."
```

The converter gives whole numbers, so 250.66 becomes 250. The model's converter is perfect; a real one's last
count or two wobbles.

The other three rows are smaller still: a ten-thousandth of a volt, because the pin's input is not quite an open
circuit (`an input leaks 1e8 ohms to GND`), in parallel with R1. Work out how big that should be, and compare.

**You have finished this rung when** you have a table like this one, with your own predictions, and can explain
each difference out loud from its "why":

| | yours | simulated | why, in your words |
|---|---|---|---|
| A0 at 2 lux | | 1.22385 V | |
| A0 reads at 2 lux | | 250 | |
| A0 at 100 lux | | 4.16823 V | |
| LED current | | 11.7993 mA | |
| comes on below | | 10.0015 lux | |

## What the model leaves out (and a real board adds)

- A real converter wobbles by a count or two; this one does not. A real night light can flicker right at 10 lux.
- A real LDR varies: the GL5528's datasheet allows 8 to 20 kΩ at 10 lux, so a real night light's 10 lux could be
  5 lux or 20 lux.
- Real 5 V from USB is 4.75 to 5.25 V. Every number above moves with it.

**Next:** [3 days: a night light that fades, in a case sized from its circuit](3_days.md).
