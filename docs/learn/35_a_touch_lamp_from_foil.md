# Lesson 35: A touch lamp from foil

*20 minutes. You will turn a square of kitchen foil into a touch switch, and see that it is really a capacitor
charging through a resistor.*

You need no button: a square of foil, a wire, and one resistor of 1 MΩ or more. Touch the foil and the board knows.
The trick is timing. The board charges the foil through the resistor and counts how long it takes. Your finger makes
the foil a bigger capacitor, so it takes longer.

```
python examples/38_touch_lamp.py
```

Hold the mouse on the foil, in the diagram or in its row, to touch it. The L light on the board comes on.

## Words

| Word | What it means |
|---|---|
| **capacitance** (farads, F; picofarads, pF) | How much charge something holds for each volt. A pF is a millionth of a millionth of a farad. |
| **stray capacitance** | The capacitance every wire and piece of metal has to the things around it, wanted or not. |
| **body capacitance** | You, too, are a conductor with capacitance to the room: about 100 pF. Touch the foil and that joins it. |
| **time constant** (τ, "tau") | R × C: how quickly a capacitor charges through a resistor (lesson 6). |
| **threshold** | The voltage where a pin's reading changes: above 3.0 V reads HIGH, below 1.5 V reads LOW. |
| **baseline** | The reading with nobody touching. A touch is a reading well above it. |

## The picture

```
 pin 4 ──[ 1 MΩ ]──┬── pin 2            untouched: foil 10 pF       τ = 1 MΩ × 10 pF  = 10 µs
 (send)            │   (receive)        touched:   + body 100 pF    τ = 1 MΩ × 110 pF = 110 µs
                 ▭ foil
                   ┊ 10 pF to the room, + 100 pF with a finger on it
```

Each cycle, as the CapacitiveSensor library does it:

1. Pin 2 empties the foil, then lets go.
2. Pin 4 goes HIGH, and the foil charges through the resistor. The board counts until pin 2 reads HIGH (3.0 V).
3. Pin 2 tops the foil up to 5 V, pin 4 goes LOW, and the board counts until pin 2 reads LOW (1.5 V).

```
 pin 2 volts   untouched                touched
   5 ┤   ╭───╮                   ╭──────────────╮
 3.0 ┤  ╱    │                 ╱                 ╲
 1.5 ┤ ╱     ╰╮              ╱                     ╲
   0 ┼╯       ╰──         ──╯                       ╰──
      21 µs a cycle            233 µs a cycle
```

## Reading it

In Arduino code:

```cpp
#include <CapacitiveSensor.h>
CapacitiveSensor foil(4, 2);                 // 1 MΩ from pin 4 to pin 2; the foil on pin 2
long reading = foil.capacitiveSensorRaw(30); // 30 cycles added up
```

In the simulator, the same, in microseconds:

```python
c.resistor("D4", "D2", 1_000_000)
foil = c.touch_plate("D2")
uno.capacitive_sense(4, 2, samples=30)       # 634 untouched
foil.touched = True
uno.capacitive_sense(4, 2, samples=30)       # 6978 touched: eleven times as much
```

The rise and the fall follow the RC formula. To 3.0 V from 0 takes τ × ln(5 / 2) ≈ 0.92 τ. Down to 1.5 V from 5 V
takes τ × ln(5 / 1.5) ≈ 1.2 τ. A cycle is about 2.1 τ. The simulator doesn't use the formula: it solves the circuit
through each edge, and the formula is how the tests check it.

## Bigger resistor, more sensitive, slower

| Resistor | Untouched | Touched | Time a reading takes, touched |
|---|---|---|---|
| 1 MΩ | 634 | 6978 | 7.3 ms |
| 10 MΩ | 6226 | 68495 | 68.9 ms |

Ten times the resistor gives ten times the reading, near enough, and ten times the wait. With 10 MΩ you can feel a
hand coming close, through a sheet of card, but each reading holds the sketch up for most of a frame.

At 10 MΩ the readings are 2 % short of ten times. The receiving pin itself leaks to ground through about 100 MΩ, and
at 10 MΩ that leak begins to count.

**Explain:** why does the sketch compare with a baseline, not with a fixed number? (Every foil, wire, room and
person is different. The baseline is that foil, in that room, today.)

## How true is it?

The library counts turns of a loop, not microseconds, so a real board's numbers are bigger or smaller than these by
a factor that depends on the chip and the library. Compare readings with each other, never with these. A real body
isn't joined to the board's GND but to the room and the earth, and only part of it reaches through a cover on the
foil. Real readings jump about with mains hum and noise; the simulated ones don't. The 10 pF and 100 pF are typical
numbers, not measurements of yours. Measure untouched and touched on the bench, and set your threshold between them.

On a real Uno, this lesson's firmware side isn't ready yet: funground's `fg_link` has no command for touch sensing
(DEV-28).

## Try

1. Take the resistor out. What does `capacitive_sense` give, and what does `touch_problem` say?
2. Make the foil bigger (`foil.plate_farads = 30e-12`). Does a touch still stand out against the baseline?
3. Read with `samples=1`. How much quicker is it? What would you lose on a real board, where readings are noisy?
