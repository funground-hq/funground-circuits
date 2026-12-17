# 42. Counting in binary

**The new idea:** a **counter** is flip-flops in a row, each flipping when the one before it goes from 1 back to 0.
Four of them count from 0 to 15 in binary, and start again. A 74HC393 has two such counters in one chip.

**Open it:** [the example, `45_counter.py`](../../examples/45_counter.py) · **Time:** about 20 minutes ·
**You need:** [lesson 41](41_a_memory_bit.md) (a flip-flop that flips)

## Words for this lesson

| Word | What it means |
|---|---|
| **binary** | Numbers in bits. Each place is worth twice the one to its right: 8, 4, 2, 1. `1011` is 8 + 2 + 1 = 11. |
| **bit 0, the 1s** | The rightmost bit, the one that changes at every count. Q0 on the chip. |
| **falling edge** | A signal going from HIGH to LOW. The 74HC393 counts these. CP̄ ("CP bar") says so: its clock acts on the fall. |
| **ripple counter** | Each bit's fall clocks the next bit, so a change ripples along. |
| **reset** | Back to 0. The 74HC393's MR (master reset) does it while it is HIGH. |
| **overflow** | Counting past the biggest number the bits can hold, and starting again at 0. Four bits hold 0 to 15. |

## How it counts

```
 count  Q3 Q2 Q1 Q0                    Q0 flips at every fall of the clock;
   0     0  0  0  0                    Q1 flips each time Q0 falls (1 → 0);
   1     0  0  0  1                    Q2 each time Q1 falls; Q3 each time Q2 falls.
   2     0  0  1  0
   3     0  0  1  1                    clock  ‾|_|‾|_|‾|_|‾|_|‾|_|‾|_|‾|_|‾|_
   4     0  1  0  0                    Q0     __|‾‾‾|___|‾‾‾|___|‾‾‾|___|‾‾‾
   …                                   Q1     ______|‾‾‾‾‾‾‾|_______|‾‾‾‾‾‾‾
  15     1  1  1  1                    Q2     ______________|‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾
  16 →   0  0  0  0  (overflow)
```

## The circuit

```
            +----u----+
    1CP̄  1 |         | 14  VCC   ── 5V
    1MR  2 |         | 13  2CP̄   ── 1Q3 (to chain)
    1Q0  3 |         | 12  2MR
    1Q1  4 | 74HC393 | 11  2Q0
    1Q2  5 |         | 10  2Q1
    1Q3  6 |         |  9  2Q2
    GND  7 |         |  8  2Q3
            +---------+
```

Pin 2 of the board is the clock, pin 3 the reset; Q0 to Q3 each light an LED through 1 kΩ.

```python
c.counter("5V", "GND", "D2", ["q0", "q1", "q2", "q3"], mr="D3",
          second=("q3", ["h0", "h1", "h2", "h3"], "D3"), name="U1")
```

## What you will see

The LEDs, Q3 on the left (`#` lit):

```
after reset:   ....  count 0
pin 2 rises:   ....  count 0 (a rise does nothing)
pin 2 falls:   ...#  count 1
pulse  2:      ..#.  count  2
pulse  3:      ..##  count  3
...
pulse 15:      ####  count 15
pulse 16:      ....  count  0  (16 is 0 again: four bits hold 0 to 15)
```

## Two counters, eight bits

The second counter's clock is the first's Q3. Q3 falls each time the first counter goes from 15 back to 0, so the
second counts how many times the first has gone round: it is the **16s**. Together, eight bits count to 255:

```
200 pulses on two counters: second 1100, first 1000, together 11001000 = 200
                                                          12 × 16 + 8 = 200
```

## How true is it?

- **No ripple.** In a real ripple counter the bits change one after another, a few nanoseconds apart, so for a
  moment going from 7 (`0111`) to 8 (`1000`) it shows 6, 4 and 0 on the way. Here they change together. The next
  lesson's decoder would show those moments as flashes far too short to see.
- **At power-up it holds some count.** A real one holds anything: reset it first, as the example does.
- **No bounce.** On a real button, one press may count as several.

## Try this

1. Count 255 pulses, then one more. What do both counters show?
2. Wire MR to Q2 (`mr="q2"`) instead of pin 3. How far does it count now, and why?
3. Clock it from a button with a pull-up: pressing it is a fall. On a real board, why might one press count twice?

## Summary

- A counter is flip-flops in a row; each bit flips when the one before falls from 1 to 0.
- Four bits count 0 to 15, then overflow to 0. MR HIGH holds it at 0.
- Chain the first's Q3 to the second's clock for eight bits: 0 to 255.
