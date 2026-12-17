# 27. Both ways, and how fast: an L293D

**The new idea:** a motor needs far more current than a pin can give, and to turn it the other way you have to send
the current through it backwards. A **motor driver** does both. The board only tells it which way and when, and
the driver switches the motor's own supply.

**Open it:** [the example, `30_motor_driver.py`](../../examples/30_motor_driver.py) · **Time:** about 25 minutes ·
**You need:** [lesson 10](10_dimming_with_pwm.md) (PWM)

## Words for this lesson

| Word | What it means |
|---|---|
| **half-bridge** | One output that can be joined either to the supply (HIGH) or to GND (LOW). The L293D has four. |
| **H-bridge** | Two half-bridges with the motor between them. One HIGH and the other LOW sends current one way; swap them and it goes the other way. |
| **enable (EN)** | A pin that switches a pair of outputs on. LOW lets both go: nothing drives the motor. |
| **brake / coast** | Both outputs the same (both LOW): the motor's ends are joined and it stops quickly (brake). Enable LOW: its ends are free and it runs down (coast). |
| **VCC1 / VCC2** | The chip's two supplies. VCC1 (pin 16) is its logic's 5 V. VCC2 (pin 8) is the motor's supply, often a battery. |
| **voltage drop** | What the chip itself uses up: the motor gets less than VCC2. |

## The circuit

```
            +----u----+
  EN12 ── 1 |         | 16 VCC1 ── 5V
    1A ── 2 |         | 15 4A
    1Y ── 3 |  L293D  | 14 4Y
   GND ── 4 |         | 13 GND
   GND ── 5 |         | 12 GND
    2Y ── 6 |         | 11 3Y
    2A ── 7 |         | 10 3A
  VCC2 ── 8 |         |  9 EN34
            +---------+

 Uno D9 ─► EN12   D7 ─► 1A   D8 ─► 2A      1Y ──[ motor ]── 2Y      9 V battery ─► VCC2
```

```python
c.battery("VM", "GND", 9)
c.motor_driver("5V", "VM", "GND", "D9", "D7", "D8", "m1", "m2")   # VCC1, VCC2, GND, EN12, 1A, 2A, 1Y, 2Y
```

The example's "motor" is a stand-in: a 20 Ω power resistor, plus a green LED and a red LED across it, one facing
each way. Whichever lights shows the direction. (The bench warns that the dark LED is reverse biased. That's right:
it's the light for the other direction.)

## Its function table

| EN12 | 1A | 2A | 1Y | 2Y | The motor |
|---|---|---|---|---|---|
| HIGH | HIGH | LOW | VCC2 | GND | turns forward |
| HIGH | LOW | HIGH | GND | VCC2 | turns backward |
| HIGH | same | same | same | same | brakes |
| LOW | any | any | let go | let go | coasts |

```python
uno.write(9, 1); uno.write(7, 1); uno.write(8, 0)    # forward
uno.write(7, 0); uno.write(8, 1)                     # backward
```

## Speed: PWM on the enable

`analogWrite` on EN12 switches the outputs on for a share of the time. The motor gets that share of the voltage:

```
 EN at 64/255  ▮▯▯▯▮▯▯▯▮▯▯▯   1.85 V   (a quarter)
 EN at 128/255 ▮▮▯▯▮▮▯▯▮▮▯▯   3.70 V   (a half)
 EN at 255/255 ▮▮▮▮▮▮▮▮▮▮▮▮   7.38 V   (all of it)
```

## Where did 9 V go?

Forward, the motor gets 7.38 V, not 9 V. The L293D's switches aren't perfect. Its datasheet says that at 0.6 A it
drops about **1.4 V** on the HIGH side and **1.2 V** on the LOW side: 2.6 V gone. Plan for it: a 6 V motor wants
about 9 V on VCC2.

![the bench, with the L293D driving the stand-in motor at 75 %](../images/bench_motor_driver.png)

## Too much current

Each output is rated **600 mA** (1.2 A peak). A real motor starting up, or stalled, draws much more than when
running. Change the motor to 5 Ω and the bench flags U1.

## How true is it?

- **Its logic, at each solve.** An input is HIGH above 2.3 V and LOW below 1.5 V. PWM on an input is followed
  exactly, piece by piece.
- **Each output is a resistance**, chosen to drop the datasheet's 1.4 V and 1.2 V at 0.6 A. A real one drops
  nearly that much at small currents too, so with a light load this one loses too little.
- **Not modelled:** its clamp diodes (the "D" in L293D, which take a motor's kick when it's switched off), how hot
  it gets, and timing.
- **The motor is a stand-in** here: a resistor has no speed and no kick.
- **A known limit:** a capacitor in the outputs' loop (one across a motor, to quiet it) cannot be started yet:
  the circuit is not solved, and the problem says Repath could not start it.

## Try this

1. Set both inputs HIGH with EN HIGH. Which LEDs light? Why is that called braking?
2. Disconnect the battery from VCC2 (put a 1 MΩ leak there instead). What does `explain("U1")` say?
3. Make the motor 5 Ω. What is flagged, and why?

## Summary

- Two inputs set the direction; the enable switches the pair on; PWM on the enable sets the speed.
- The motor's current comes from VCC2, not from the board.
- The chip drops about 2.6 V, and each output is good for 600 mA.
