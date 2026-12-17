# 44. A button that bounces

**The new idea:** when you press a button, its metal contacts don't just close. They hit, spring apart, and hit
again, a few times in a few milliseconds: the button **bounces**. You never see it, but a counter does, and counts
every bounce. A resistor and a capacitor slow the change down, and a **Schmitt trigger** turns the slow change into one
clean edge.

**Open it:** [the example, `47_debounce.py`](../../examples/47_debounce.py) · **Time:** about 20 minutes ·
**You need:** [lesson 42](42_counting_in_binary.md) (a counter), [lesson 6](06_capacitors_take_time.md) (an RC takes
time)

## Words for this lesson

| Word | What it means |
|---|---|
| **contact bounce** | A switch's contacts making and breaking several times as they close or open, before they settle. Usually over in a few milliseconds. |
| **debounce** | Making one press give one clean change, with a circuit or with a program. |
| **RC** | A resistor and a capacitor. The capacitor's voltage can't jump: it changes over about R × C seconds (the **time constant**, τ). |
| **threshold** | The voltage at which an input changes its mind between LOW and HIGH. |
| **Schmitt trigger** | An input with two thresholds: it goes HIGH only above the upper one, LOW only below the lower one. |
| **hysteresis** | The gap between those two thresholds. A voltage wobbling inside the gap doesn't change the output. |
| **74HC14** | Six inverters (NOT gates), each with a Schmitt-trigger input. |

## Part 1: what a bounce looks like

The button joins N to GND, with a 10 kΩ pull-up, so N is HIGH until it is pressed. The example samples N every
0.1 ms after a press, and after letting go:

```
N after a press, every 0.1 ms (‾ HIGH, _ LOW):
  __‾‾‾‾‾‾‾‾‾‾‾‾‾‾____‾_______________‾‾‾‾‾‾‾‾________________
     └── the contact sprang open ──┘ ...and again ...then stays closed
N after letting go:
  ‾‾‾‾______‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾_______‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾
```

Every `‾` to `_` is a fall, and a 74HC393 counts falls. With the button straight on its clock:

```
five presses, the button straight on the counter: it counted 44
```

A press and a release each bounce, and every bounce that closes the contact again is one more fall.

```python
c.button("N", "GND", name="BTN", bounce_ms=5)    # bounce_ms: how long its contact bounces after each change
```

`bounce_ms=0`, the default, is a perfect button: every other lesson's button never bounces. The bounce pattern is fixed
by the button's name and `seed`, so the example gives 44 every time. A real button bounces differently every time.

## Part 2: the fix

```
  5V ── 10 kΩ (R1) ──┬── N ── 10 kΩ (R2) ──┬── C ──►|o── X ──►|o── CLK ── counter
                     │                     │      74HC14    74HC14
                  [BTN]                  1 µF   (clean)   (the right way up)
                     │                     │
                    GND                   GND
```

1. **The RC slows it down.** Pressed, the capacitor empties through R2: τ = R2 × C1 = 10 kΩ × 1 µF = 10 ms. A bounce
   opens the switch for well under a millisecond, too short for C to climb back much. So C falls smoothly, past the
   bounces.
2. **The Schmitt trigger makes one edge.** C passes through the middle slowly. An input with one threshold, with a
   little noise on a slow voltage, could cross it several times. The 74HC14's input goes LOW only below 1.55 V and HIGH
   only above 2.65 V (at 5 V). Once it has gone LOW, C would have to climb all the way back past 2.65 V to change it
   again.
3. **The second inverter** turns it back the right way up, so the counter still counts the press.

```
C after a press, every 1 ms (‾ above 2.65 V, _ below 1.55 V, - in between):
  ‾‾‾‾‾‾‾‾------__________________________
         │     └── below 1.55 V: X goes HIGH, CLK falls, the counter counts one
         └──────── in the gap: nothing changes
five presses through the RC and the 74HC14: it counted 5
```

```python
c.resistor("N", "C", 10000, name="R2")
c.capacitor("C", "GND", 1e-6, name="C1")
c.schmitt("5V", "GND", [("C", "X"), ("X", "CLK")], name="U2")    # (input, output) for each inverter used
```

The fix costs time: the count comes about 14 ms after the press. A person can't tell.

## Or in a program

On a board, a program can debounce instead: when the pin changes, wait (say 20 ms) and read it again, and only count
it if it's still changed. Arduino's `Bounce2` library does this. The circuit way needs no pin and no program, and is
what the counter chips here need.

## How true is it?

- **The bounce is made up.** Each change makes 2 to 6 breaks at random times within `bounce_ms`, the same each run.
  Real buttons differ, and get worse as they wear; most stop within a few milliseconds, but some take far longer.
- **The thresholds are typical:** 0.53 and 0.31 of VCC, from a 74HC14 datasheet's typical figures at 4.5 V. Real
  chips sit anywhere between the datasheet's least and most.
- **Here, an ordinary 74HC input has a gap too.** This simulator lets every 74HC input keep its level between 0.3 and
  0.7 of VCC, so an RC into a plain gate would count right here as well. A real plain gate has one threshold, and a
  slow edge with any noise crosses it many times. A real one may also draw extra current while its input sits in the
  middle. That is why debounce circuits use a 74HC14.
- **No noise.** The simulated wires pick up nothing, so the danger of a slow edge is only told here, not shown.

## Try this

1. Make C1 0.1 µF (τ = 1 ms). Is that long enough to ride over a 5 ms bounce? What does the counter say?
2. Make the bounce longer (`bounce_ms=20`). Does the 10 ms RC still work?
3. Take R2 away (C straight on N). What does the button do to the capacitor when it's pressed? Why is R2 there?

## Summary

- A button bounces for a few milliseconds; a counter counts every bounce.
- An RC slows the change down; a Schmitt trigger's two thresholds turn it into one clean edge.
- 74HC14: six Schmitt-trigger inverters. Two in a row give a clean signal the right way up.
