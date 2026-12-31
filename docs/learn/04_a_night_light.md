# Circuits lesson 4: A night light

*Circuits · 20 minutes*

**You will** build a light that switches itself on in the dark: a light sensor makes a voltage, the code measures
it, and the code switches an LED.

**Open it:** [the example, `04_night_light.py`](../../examples/04_night_light.py)

## Run it

```
python examples/04_night_light.py
```

Drag the slider in the **LDR1** row, at the right of the window. Left is dark, right is bright.

## What you see

![The bench titled "Night light". A diagram has the Uno in the middle. On its left, a light sensor (30.9 kΩ) and a 10 kΩ resistor run from 5V to GND, joined to A0 at 1.22 V, which reads 250. On its right, a 220 Ω resistor and a glowing yellow LED run from D9 to GND. The LDR1 row has a slider at 2 lux; the LED1 row says 11.8 mA. The chart shows A0 under a dashed line marked "limit 512", shaded and labelled "LED1 on". Below: "A0 reads 250: dark, so the light is on".](../images/night_light.png)

In the picture there are only 2 **lux** on the sensor (lux measures how much light falls on something: about 1 in a
dark room, 300 at a desk, 10,000 in daylight). A0 reads 250, the code decides it is dark, and the yellow LED is on.
Slide towards the light and, past about 10 lux, the LED goes out.

## The circuit

There are two separate halves, and the code joins them.

```
   the measuring half                       the light half

   5V ──[ LDR1 ]── A0 ──/\/\/\── GND        D9 ──/\/\/\── a ──▶|── GND
        light          R1 10 kΩ                  R2 220 Ω      LED1 (yellow)
        sensor
```

```python
c.light_sensor("5V", "A0", lux=300)
c.resistor("A0", "GND", 10_000)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="yellow")
```

## How it works: the light sensor

A **light sensor**, here an **LDR** (light-dependent resistor), is a resistor whose resistance falls as light
rises. This one is modelled on a common type, the GL5528. These numbers come from the solver:

| Light on it | LDR resistance | A0 voltage | A0 reads |
|---|---|---|---|
| 0 lux (black) | 1 MΩ | 0.05 V | 10 |
| 1 lux | 50.1 kΩ | 0.83 V | 170 |
| 2 lux | 30.9 kΩ | 1.22 V | 250 |
| 10 lux | 10 kΩ | 2.5 V | 511 |
| 100 lux | 2.0 kΩ | 4.17 V | 853 |
| 300 lux (a desk) | 925 Ω | 4.58 V | 937 |
| 10,000 lux (daylight) | 100 Ω | 4.95 V | 1013 |

The curve is steep in the dark and flat in bright light. Ten times more light gives about one fifth of the
resistance.

## How it works: the divider

A resistance cannot be measured by A0 directly; only a voltage can. So the LDR and R1 make a **voltage divider**,
like the knob in lesson 3. Now the "knob" is turned by light:

```
                    R1
   A0 = 5 V × ───────────────
               LDR  +  R1
```

At 2 lux the LDR is 30.9 kΩ, so A0 = 5 × 10 ÷ (30.9 + 10) = 1.22 V. The solver says 1.22 V too, and the ADC turns
that into 1.22 × 1024 ÷ 5 = 250.

## How it works: choosing DARK

```python
DARK = 512    # about 10 lux: the sensor is 10 kilohms, so A0 is half of 5 V
```

Why 512? When the LDR is 10 kΩ, the same as R1, the two halves of the divider are equal, and A0 is half of 5 V:
2.5 V, which is 512 on the converter. The table says the LDR is 10 kΩ at 10 lux. So `DARK = 512` means "darker than
about 10 lux". The solver agrees: searching for where the reading crosses 512 lands on 10.0 lux.

## How it works: circuit → code → circuit

```python
def draw():
    light = uno.analog_read("A0")             # circuit → code: measure a voltage
    uno.write(9, 1 if light < DARK else 0)    # code → circuit: drive a pin
```

```
   light on the sensor ─▶ A0 voltage ─▶ the number 250 ─▶ if 250 < 512 ─▶ D9 HIGH ─▶ LED lit
        (circuit)          (circuit)        (ADC)            (your code)     (circuit)   (circuit)
```

This loop is the heart of every gadget with a microcontroller: measure, decide, act. The decision is just an `if`.
The solver does the rest: with D9 HIGH, the yellow LED carries 11.8 mA.

## Change it

1. **Move the line.** Set `DARK = 300`. Now the light waits until about 2.8 lux. Set `DARK = 700` and it comes on
   below about 30 lux.
2. **Swap the halves.** Put the LDR at the bottom: `c.resistor("5V", "A0", 10_000)` and
   `c.light_sensor("A0", "GND", lux=300)`. Now more light means a *lower* reading. What must change in the `if`?
3. **Watch the scope.** The orange line is A0, the blue one is the LED's anode `a`. The dashed line is `DARK`, and
   the shading shows when the LED is on. Slide slowly past 10 lux and see the blue line jump the moment the orange one
   crosses the dashed line.

## When nothing happens

- **The LED is always on.** Check the `if`: `light < DARK` means "dark". With the halves swapped, it must be `>`.
- **The LED is never on.** Slide the light all the way left. At 300 lux it is too bright.
- **It would flicker at the edge.** In the simulation the reading is perfectly steady. A real sensor's reading
  wobbles by a few counts, so right at 10 lux a real night light can flick on and off. See "Your turn".

## Your turn

Stop the flicker with two thresholds: switch on below 480, and switch off only above 540. In between, leave the LED
as it was. Hint: keep the LED's state in a variable with `global`, like `was_down` in the next lesson.

## Next

**[Circuits lesson 5: Buttons and pull-ups →](05_buttons_and_pull_ups.md)**
