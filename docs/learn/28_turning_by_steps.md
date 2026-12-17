# 28. Turning by steps: a 28BYJ-48 and a ULN2003

**The new idea:** a **stepper motor** doesn't just spin. It turns to face whichever of its coils has current. Switch
the coils on in turn and it walks round, one small step at a time. Count the steps, and you know exactly where it
is, without any sensor.

**Open it:** [the example, `31_stepper.py`](../../examples/31_stepper.py) · **Time:** about 25 minutes ·
**You need:** [lesson 26](26_eight_leds_from_three_pins.md) (chips that switch things for the board)

## Words for this lesson

| Word | What it means |
|---|---|
| **coil** | A winding of wire. With current in it, it pulls the rotor (a magnet) towards it. The 28BYJ-48 has four: A, B, C, D. |
| **rotor** | The part that turns, inside the motor. |
| **half step** | The rotor moving from one coil to halfway between it and the next (A → A+B), or on to the next (A+B → B). |
| **gearbox** | Gears that turn the motor's fast, weak turning into a slow, strong one. This one slows it 64 times. |
| **ULN2003** | Seven switches to GND, each turned on by a board pin. A pin can give 20 mA; a coil needs about 85 mA. |
| **missed step** | When the coils change faster than the rotor can follow, it loses its place and the count is wrong. |

## The circuit

```
 Uno D8  ─► IN1 ┐            OUT1 ─── blue   ┐
 Uno D9  ─► IN2 │ ULN2003    OUT2 ─── pink   │ 28BYJ-48
 Uno D10 ─► IN3 │  board     OUT3 ─── yellow │   coils A B C D
 Uno D11 ─► IN4 ┘            OUT4 ─── orange ┘
                       5V ─────────── red (the coils' common wire)
```

```python
c.uln2003("GND", "5V", ["D8", "D9", "D10", "D11"], ["blue", "pink", "yellow", "orange"])
motor = c.stepper("5V", "blue", "pink", "yellow", "orange")
```

A coil is on when its ULN2003 output joins its end to GND. Current then flows from 5V through the red wire, the coil
and the switch.

## Walking round

The rotor faces whichever coils are on. Eight patterns walk it round once inside the motor:

```
 pattern   A   AB   B   BC   C   CD   D   DA   A ...
 rotor     ↑   ↗    →   ↘    ↓   ↙    ←   ↖    ↑      each arrow: one half step (5.625°)
```

Inside the motor, 64 half steps make a turn. The gearbox slows that 64 times, so the **shaft** needs
**4096 half steps** for one turn: 0.088° each.

```python
uno.write(8, 1); uno.write(9, 1); uno.write(10, 0); uno.write(11, 0)   # pattern AB
uno.advance(0.002)                                                     # delay(2): give the rotor time
```

## Too fast

The rotor needs time to get there. Wait at least **2 ms** between steps. Change the coils faster, and they run more
than two half steps ahead of it: it can't tell which way to go, and it loses its place.

```
 2 ms apart:   8 steps asked → 8 half steps turned, missed 0
 no delay:    64 steps asked → moved 1, missed 24
```

## On the bench

![the bench, with the ULN2003's LEDs and the stepper's rotor dial](../images/bench_stepper.png)

The ULN2003 card lights a dot for each output that's on, like the LEDs on the real board. The stepper's dial shows the
rotor inside, which turns 5.625° a half step. The shaft angle is underneath.

## How true is it?

- **Each coil is a resistance** (50 Ω, from its datasheet). Its inductance and torque aren't modelled, and nothing
  loads its shaft.
- **The 2 ms rule is a common safe figure**, not this motor's own limit, which depends on its load and supply.
- **Its gears are really a little less than 64:1**, so a real turn takes a few half steps fewer than 4096.
- **The ULN2003's clamp diodes** (which take a coil's kick when it's switched off) aren't modelled.

## Try this

1. Use only the single-coil patterns (A, B, C, D). How far does each step go now?
2. Count how many half steps turn the shaft a quarter turn. Check with `motor.degrees`.
3. Go backwards through the patterns. Does `position` count down?

## Summary

- A stepper turns to face whichever coils are on. Change them in order to walk it round.
- 4096 half steps turn the 28BYJ-48's shaft once. Count them to know where it is.
- Leave at least 2 ms between steps, or it misses some and the count is wrong.
