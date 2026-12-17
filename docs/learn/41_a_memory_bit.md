# 41. A memory bit

**The new idea:** wire two gates' outputs back into each other's inputs, and they **hold** what they were last told,
after the push that told them has gone. That is one bit of memory. A **flip-flop** is the tidy version: it takes a
new bit only at the moment its clock rises.

**Open it:** [the example, `44_memory_bit.py`](../../examples/44_memory_bit.py) · **Time:** about 25 minutes ·
**You need:** [lesson 40](40_logic_gates.md) (gates and truth tables)

## Words for this lesson

| Word | What it means |
|---|---|
| **feedback** | An output wired back to an input, so what a gate does depends on what it did. |
| **latch** | Two gates in feedback that hold a bit. SET makes it 1, RESET makes it 0, and with neither it keeps what it has. |
| **Q and Q̄** ("Q bar") | A latch's or flip-flop's output and its opposite. A bar over a name means "the opposite" or "active when LOW". |
| **active LOW** | An input that acts when it is LOW. S̄ and R̄ here: pressing the button pulls them LOW. |
| **race** | Two gates both changing because of each other. Which finishes first decides where they end up. |
| **clock** | A signal whose **edge** says "now". A rising edge is LOW going to HIGH. |
| **D flip-flop** | One bit of memory with a data input D and a clock: at each clock rise it takes D, and holds it until the next. |

## Part 1: a latch from two NAND gates

```
     5V                                          5V
      │                                           │
    10 kΩ        ┌──────────┐                   10 kΩ
      │          │  NAND 1  ├──┬── Q ── 1 kΩ ── LED ── GND
  S̄ ──┼──────────┤          │  │
      │       ┌──┤          │  │
   [SET]      │  └──────────┘  │
      │       │                │
     GND      │  ┌──────────┐  │
              └──┤  NAND 2  │◄─┘
  R̄ ─────────────┤          ├──── Q̄ (back into NAND 1)
   [RESET]       └──────────┘
```

NAND 1 takes S̄ and Q̄; NAND 2 takes R̄ and Q. A NAND's output is LOW only when both its inputs are HIGH, so:

| S̄ (SET) | R̄ (RESET) | Q | Q̄ | |
|---|---|---|---|---|
| LOW (pressed) | HIGH | 1 | 0 | set |
| HIGH | LOW (pressed) | 0 | 1 | reset |
| HIGH | HIGH | as it was | as it was | **holds**: each gate keeps the other where it is |
| LOW | LOW | 1 | 1 | not a bit at all: Q and Q̄ should differ |

```python
c.gates("74hc00", "5V", "GND", [("S", "QN", "Q"), ("R", "Q", "QN")], name="U1")
```

## What you will see

```
at power-up (whatever it was):   Q 0  Q-bar 1  LED off
SET held:                        Q 1  Q-bar 0  LED on
SET let go (it remembers):       Q 1  Q-bar 0  LED on
RESET held:                      Q 0  Q-bar 1  LED off
RESET let go (it remembers):     Q 0  Q-bar 1  LED off
both held (not a bit at all):    Q 1  Q-bar 1  LED on
both let go at once:             Q 0  Q-bar 1  LED off
```

**Let go of both at once, and it is a race.** With both outputs HIGH and both buttons released, each NAND now sees two
HIGHs and wants to go LOW. Whichever gets there first wins, and holds the other HIGH. In a real chip one gate is a
little faster than the other, set when it was made; you cannot tell which from the datasheet. The simulator fixes the
faster one from the chip's name, so it lands the same way each run. A real pair may land either way, which is why
circuits never let both inputs go together.

## Part 2: a D flip-flop (74HC74)

A latch changes the moment S̄ or R̄ does. Often you want a bit to change only at an exact moment, for many bits together.
A **D flip-flop** looks at D only when its clock rises:

```
  clock  ___|‾‾‾|___|‾‾‾|___|‾‾‾|___       ↑ = a rise: the only moment D is looked at
            ↑       ↑       ↑
  D      ‾‾‾‾‾‾|_______________|‾‾‾‾‾
  Q      ??‾‾‾‾‾‾‾‾‾|_______________|‾‾  (Q takes D at each ↑, and holds it between)
```

```
            +----u----+
    1R̄D  1 |         | 14  VCC
     1D  2 |         | 13  2R̄D
    1CP  3 |         | 12  2D
    1S̄D  4 | 74HC74  | 11  2CP
     1Q  5 |         | 10  2S̄D
     1Q̄  6 |         |  9  2Q
    GND  7 |         |  8  2Q̄
            +---------+
```

```python
c.flip_flops("5V", "GND", [dict(d="D3", cp="D2", q="Q")], name="U2")    # D on pin 3, the clock on pin 2
```

The example writes the pins and prints:

```
D 0, clock rises:        Q 0   (it took D)
D goes to 1, no rise:    Q 0   (D can do anything between rises)
clock falls:             Q 0   (only the rise counts)
clock rises:             Q 1   (now it takes the 1)
D goes to 0, no rise:    Q 1   (it holds the 1)
```

S̄D and R̄D still work at once, without the clock: the helper ties them to 5 V (off) unless you give them a net.

## A flip-flop that flips

Wire the second flip-flop's Q̄ back into its own D. At each rise it takes the opposite of what it holds, so it flips:

```
  rises:   1 2 3 4 5 6 7 8
  Q:       1 0 1 0 1 0 1 0      one full flip (0 to 1 and back) for every two rises
```

It halves the clock. Chain four of these and you count to 15 in binary: the [next lesson](42_counting_in_binary.md).

## How true is it?

- **No timing.** A real flip-flop needs D steady for a few nanoseconds before and after the rise (its **setup and
  hold times**); a program writing pins is far slower, so that never comes up here.
- **The race is settled by the faster gate**, fixed by the chip's name. Real ones differ from chip to chip.
- **Set and reset let go together**: Q stays HIGH here. A real 74HC74 may land either way; its record says so.
- **Buttons never bounce here.** A real one makes and breaks contact a few times as it is pressed. A latch doesn't
  mind, but a clock input would see several rises.

## Try this

1. Swap which gate's output drives the LED. Does SET still light it?
2. Put a flip-flop's clock on a button (with a pull-down). Press it: does Q take D?
3. Chain the two flip-flops: the first's Q̄ into its own D, and the first's Q̄ also into the second's clock. What do
   the two Qs do over eight rises?

## Summary

- Feedback makes memory: two NANDs hold a bit after SET or RESET is let go.
- Both inputs at once is not a bit; let them go together, and it is a race.
- A D flip-flop takes D only at the clock's rise. Q̄ into D makes it flip at each rise: the start of a counter.
