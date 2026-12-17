# Lesson 33: A knob that turns forever

*20 minutes. You will read a rotary encoder, tell which way it turns, and see why a fast turn needs interrupts.*

A **potentiometer** (lesson 3) stops at each end, and its reading says where the knob is. A **rotary encoder** turns
round and round with no end, and it clicks as it goes. It doesn't say where the knob is, only that it moved and which
way. Your program keeps the count. That makes it the knob for menus, volume and anything that should never hit a stop.

```
python examples/36_rotary_encoder.py
```

Click the right end of the encoder's card to turn it a click on, the left end to turn it back. Hold the middle of
the card to press the knob in: the count goes back to 0.

## Words

| Word | What it means |
|---|---|
| **rotary encoder** | A knob with two switches inside, A and B, that open and close in turn as it rotates. |
| **click** (detent) | Where the knob rests between turns. You feel it. Here each click is four changes of A and B. |
| **quadrature** | Two signals a quarter of a cycle apart, so their order tells the direction. "Quad" means four. |
| **CLK, DT, SW** | The module's pins: CLK is switch A, DT is switch B, SW is the push switch under the knob. |
| **pull-up** | A resistor to 5 V that holds a pin HIGH while nothing pulls it LOW (lesson 5). |
| **interrupt** | The chip watches a pin and runs a small function the moment it changes (lesson 29). |

## The picture

```
            one click clockwise
 CLK (A)  ‾‾‾‾|________|‾‾‾‾‾‾‾‾       A closes first ...
 DT  (B)  ‾‾‾‾‾‾‾‾|________|‾‾‾‾       ... then B

            one click anticlockwise
 CLK (A)  ‾‾‾‾‾‾‾‾|________|‾‾‾‾       B closes first ...
 DT  (B)  ‾‾‾‾|________|‾‾‾‾‾‾‾‾       ... then A
             1   2   3   4             four changes a click
```

The switches close to GND, so a closed switch reads **LOW**. Between clicks both are open and both read HIGH. Turning
clockwise, CLK goes LOW before DT. Turning the other way, DT goes first. Which one changes first is the whole trick.

## Reading it

The module has 10 kΩ pull-ups on CLK and DT, but on most modules the one for SW is left off. Give SW the board's own
pull-up, or it reads LOW whether you press it or not:

```python
uno.mode(4, "input_pullup")
```

In Arduino code the Encoder library counts every change on interrupts, and only pins 2 and 3 have them:

```cpp
#include <Encoder.h>
Encoder knob(2, 3);
long count = knob.read();        // 4 a click
```

In the simulator:

```python
knob = c.rotary_encoder("5V", "GND", "D2", "D3", "D4")
uno.track_encoder(2, 3)          # CLK on 2, DT on 3
knob.turn(3)                     # three clicks clockwise; a turn takes time: 50 ms a click
uno.advance(0.2)
uno.encoder_read(2)              # 12: four changes a click
```

Swap the pins (`track_encoder(3, 2)`) and it counts the other way. On a real board, swapping the wires does the same.

## Polling, and what it gets wrong

Instead of interrupts, a loop can read both pins and work out each change itself. That works while the loop looks
more often than the pins change. Here the knob turns ten clicks in 0.1 s, a change every 2.5 ms:

```
polling every 1 ms: +40 changes (+10 clicks), 0 it could not tell; interrupts: +40
polling every 2 ms: +40 changes (+10 clicks), 0 it could not tell; interrupts: +40
polling every 4 ms: +10 changes (+2 clicks), 15 it could not tell; interrupts: +40
polling every 6 ms: -6 changes (-1 clicks), 11 it could not tell; interrupts: +40
```

At 4 ms the loop often finds **both** pins changed since it last looked, so it can't tell which way the knob went. At
6 ms it is worse: skipping changes, it sees them in the wrong order, and it counts **backwards**. That is aliasing
(lesson 29) again. The interrupts count all forty.

**Explain:** a knob turned quickly by hand does a click in about 10 ms. How often must a loop look to follow it?
(Each change is 2.5 ms apart, so the loop must look at least that often.)

## How true is it?

A real encoder's switches **bounce**: for a moment at each change they open and close a few times. The simulated one
never does. On a real board, code that counts every edge can count bounces too; a small capacitor on each pin, or
code that ignores changes that come too soon, cures it. Encoders also differ: some have 15 or 30 clicks a turn, or two
changes a click instead of four. Check yours. The card's record (`knob.record()`) lists what the model assumes.

On a real Uno, this lesson's firmware side isn't ready yet: funground's `fg_link` has no command for an encoder
(DEV-28).

## Try

1. Turn the knob five clicks back. What does `encoder_read` say? What does `knob.clicks` say?
2. Leave SW without `input_pullup`. Press the knob, then let go. What does pin 4 read each time, and why?
3. Make `knob.turn(10, seconds=0.02)` and poll every 2 ms. How many clicks does your loop count?
