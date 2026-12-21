# The night light in 3 days: a light that fades, in a case sized from its circuit

*Learner ladder, third rung · 3 days · FC-S-020 · circuits + solids*

**You will** finish the night light so it fades in as the room darkens, list what it is made of and how big each
part is, then make and print a case for it whose holes come from those sizes.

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

It lists the parts to buy and each one's size, from `funground_circuits.bodies`. This small project uses the Nano, the
smaller board (it has the same chip and the same code as the Uno): the Nano (45 × 18 mm), its USB
socket, the light sensor, two resistors and the LED. Three need the case to open over them: the LED (to be seen), the
light sensor (to see the room) and the USB socket (for power). Each size says **nominal**, how far a real part may be
off, and where the number comes from. Where the source gives no height, it says so: **measure yours**. Before day 2,
measure the LED, the light sensor and the Nano with calipers, and write your numbers beside the nominal ones.

**Day 1 is done when** your light fades in the simulation and you have the parts list with your own measurements
beside the nominal sizes.

## Day 2: a case from the parts list

Install the solids library once, then run the case:

```
python -m pip install "funground-circuits[case]"
python examples/ladder/night_light_case.py
```

It prints the **plan** (plain numbers, no 3D yet) and saves three files beside you:

| File | What it is |
|---|---|
| `night_light_coupon.3mf` | a thin test plate: each lid hole at three clearances. Print this first (about ten minutes) |
| `night_light_case.3mf` | the tray and the lid, side by side, ready for your slicer |
| `night_light_case.png` | the picture below |

![The night light's case: closed, with the sensor's and the LED's holes in the lid; the open tray with the USB slot in its end wall; the lid, turned over as it prints](../../images/night_light_case.png)

### Where every number comes from

The plan starts from day 1's parts list and adds two things: the part's **tolerance** (how far a real one may differ
from the nominal size) and a **clearance** (the gap a printed hole needs round a part; printers make holes a little
small). Each side gets both, so the biggest part the source allows still slides in:

```
hole = part + 2 × (tolerance + clearance)

LED      5.0 + 2 × (0.2 + 0.3) = 6.0 mm
sensor   5.0 + 2 × (0.3 + 0.3) = 6.2 mm
USB      8.0 + 2 × (0.5 + 0.3) = 9.6 mm wide, 4.0 + 2 × (0.5 + 0.3) = 5.6 mm tall
```

```
  side view of a hole in the lid

        |<-- hole 6.0 mm -->|
   ─────┘                   └─────   lid
        |0.5|<-- 5.0 -->|0.5|
            ┃  LED body ┃            0.5 = 0.2 tolerance + 0.3 clearance
```

The box is the Nano (45 × 18 mm) with the same room round it, plus a 14 mm bay beside it for the resistors and the
wires. The LED and the sensor sit at **opposite ends** of the lid. Every choice that is not in the circuit is printed
under **Assumptions**: the inside height, how high the Nano stands on its pins, the bay, the lip, and the clearance
itself. Read them; each one is a guess you can replace with a measurement.

### Your measurements win

Day 1 ended with your caliper readings. Put them at the top of `night_light_case.py`:

```python
MEASURED = {"led": 5.1, "light_sensor": 4.8}
```

A measured size replaces the nominal one, and its tolerance becomes the caliper's (0.05 mm), so the hole shrinks to
fit **your** part: the LED hole becomes 5.1 + 2 × (0.05 + 0.3) = 5.8 mm. The plan's lines now say "measured" beside
that part.

**Day 2 is done when** you have printed the coupon, pushed the LED and the sensor into its holes, and set
`CLEARANCE` to the tightest hole each part went into without forcing.

## Day 3: print it, fit it, explain it

Print `night_light_case.3mf`. Wire the night light into the tray: the Nano on its pins, the resistors in the bay, the
LED and the sensor standing on their leads and pushed up into their holes as the lid goes on, the cable through the
slot. Then fill in this table for every hole:

| Hole | Planned (mm) | Fits? tight / right / loose | Why |
|---|---|---|---|
| LED | 6.0 | | |
| Sensor | 6.2 | | |
| USB | 9.6 × 5.6 | | |
| Lid on tray | lip 0.3 each side | | |

Reasons to choose from, and how to tell which one it was:

| It came out | Likely reason | Check |
|---|---|---|
| tight everywhere | your printer's holes are smaller than drawn (common: round holes print as many-sided, and the first layers squash out) | the coupon's loosest hole fits: raise `CLEARANCE` |
| tight on one part only | that part is bigger than nominal | measure it; put it in `MEASURED` |
| loose on one part only | that part is smaller than nominal, or its tolerance was generous | measure it; a measured size takes the tolerance away |
| the LED drops through | its 5.8 mm rim is narrower than a 6.0 mm hole (the plan says so in its assumptions) | bend its leads, or a drop of glue |
| USB slot too low or high | the Nano stands higher or lower on its pins than the plan's 8.5 mm | measure the board's height; it is `NANO_ON_PINS_MM` in `funground_circuits/case.py` |

**Explain:** why are the LED and the sensor at opposite ends of the lid? Look back at the fade on day 1: what would
the LED's own light do to the reading at A0 if it shone on the sensor, and what would the LED do next?

**Day 3 is done when** the case closes with the night light inside, it fades in when you cover the room's light, and
every row of your table has a reason.

## What is simulated and what is not

The light, the readings and the currents are **simulated** by the circuit solver. The case's sizes are **nominal**
(from the parts' published outlines) or **measured** (by you); nothing about the case is simulated. The printed case
is the test: day 3's table is where the plan meets your printer.

For developers: the plan is `funground_circuits.case.plan()`, plain numbers that run anywhere, Play included; the
solids come from `case.make_solids()`, the only code that calls funground-solid.
