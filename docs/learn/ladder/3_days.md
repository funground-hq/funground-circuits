# The night light in 3 days: a light that fades, in a case sized from its circuit

*Learner ladder, third rung · 3 days · FC-S-020 · circuits + solids*

**You will** finish the night light so it fades in as the room darkens, list what it is made of and how big each
part is, and (days 2 and 3) make a case for it whose holes come from those sizes.

Every number from the circuit is **simulated**. Every size is **nominal**: a typical part of that kind, from the
outline named beside it, not the part in your hand.

## Day 1: the light, and what it is made of

### Fade instead of snap

The 30-minute night light snaps on below 10 lux. Real ones fade. Run:

```
python examples/ladder/night_light_fade.py
```

Drag the light sensor's slider from bright to dark. Above the line (A0 reads 512 or more) the LED is off; below it,
`fade_level` turns "how far below the line" into a PWM level for `analog_write` ([lesson 10](../10_dimming_with_pwm.md)):

```python
def fade_level(reading, dark=512):
    if reading >= dark:
        return 0
    return min(255, round((dark - reading) * 255 / dark))
```

| Light | A0 reads | `analog_write(9, …)` | LED's average current (simulated) |
|---|---|---|---|
| 300 lux (a desk) | 937 | 0 | 0 mA |
| 10 lux | 511 | 0 | 0 mA |
| 5 lux | 390 | 61 | 2.8 mA |
| 2 lux | 250 | 130 | 6.0 mA |
| 0.5 lux | 112 | 199 | 9.2 mA |
| 0 lux (black) | 10 | 250 | 11.6 mA |

**Explain:** why is the current at 0 lux a little less than the 11.8 mA of the 30-minute rung? (Hint: what is
`fade_level` at A0 = 10, and what share of each period is the pin on?)

### What it is made of

```
python examples/ladder/night_light_parts.py
```

It lists the parts to buy and each one's size, from `funground_circuits.bodies`: the Nano (45 × 18 mm), its USB
socket, the light sensor, two resistors and the LED. Three need the case to open over them: the LED (to be seen), the
light sensor (to see the room) and the USB socket (for power). Each size says **nominal**, how far a real part may be
off, and where the number comes from. Where the source gives no height, it says so: **measure yours**. Before day 2,
measure the LED, the light sensor and the Nano with calipers, and write your numbers beside the nominal ones.

**Day 1 is done when** your light fades in the simulation and you have the parts list with your own measurements
beside the nominal sizes.

## Days 2 and 3: the case (coming)

Day 2 makes the case with funground-solid from the parts list: a box around the Nano, a window over the light sensor,
a hole for the LED and a slot for USB, each sized from the part plus a clearance the case states as an assumption.
Day 3 prints it, checks the fit, and explains every hole that came out tight or loose. These wait for funground-solid
to be released (funground #37); this page will gain them then.
