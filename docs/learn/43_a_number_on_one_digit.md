# 43. A number on one digit

**The new idea:** a **decoder** turns a number in binary into something people read. A 74HC4511 takes four bits and
lights the seven segments that draw that digit. Put it after a counter, add one AND gate to reset at 10, and three
chips count 0 to 9 with no program at all.

**Open it:** [the example, `46_number_display.py`](../../examples/46_number_display.py) · **Time:** about 25 minutes ·
**You need:** [lesson 42](42_counting_in_binary.md) (a counter), [lesson 36](36_four_digits_on_twelve_pins.md) (a
seven-segment digit)

## Words for this lesson

| Word | What it means |
|---|---|
| **seven-segment digit** | Seven bars, a to g, that draw 0 to 9; and a dot, dp. |
| **common cathode** | Every segment's cathode joined to one pin, which goes to GND. A segment lights when its pin is HIGH. |
| **decoder** | A chip that turns a code (here, a number in binary) into outputs (here, segments). |
| **BCD** (binary-coded decimal) | One decimal digit, 0 to 9, in four bits. 10 to 15 are not digits. |
| **decade counter** | A counter that goes 0 to 9 and starts again. |
| **lamp test** | Lighting every segment at once, to see that none is broken. |

## The segments

```
     a                0    1    2    3    4    5    6    7    8    9
   ─────             _         _    _         _         _    _    _
 f│  g  │b          | |    |   _|   _|  |_|  |_    |_     |  |_|  |_|
   ─────            |_|    |  |_    _|    |   _|  |_|    |  |_|    |
 e│     │c
   ─────  .dp        the 74HC4511's 6 has no top bar, and its 9 no bottom one
     d
```

## The circuit

```
  pin 2 ──► 74HC393 ──Q0..Q3──► 74HC4511 ──a..g──► 1 kΩ each ──► digit ──► GND
  (clock)     │  ▲                (decoder)                      (common cathode)
              │  │ MR
              ▼  │
        Q1 ─► AND ─┘    10 is 1010 in binary: Q3 and Q1 both HIGH. The AND sees that and resets the counter.
        Q3 ─►
```

```
            +----u----+
     D1  1 |         | 16  VCC
     D2  2 |         | 15  f
    L̄T  3 |         | 14  g
    B̄L  4 |74HC4511 | 13  a
     LE  5 |         | 12  b
     D3  6 |         | 11  c
     D0  7 |         | 10  d
    GND  8 |         |  9  e
            +---------+
```

```python
COUNT = ["b0", "b1", "b2", "b3"]
c.counter("5V", "GND", "D2", COUNT, mr="ten", name="U1")
c.gates("74hc08", "5V", "GND", [("b1", "b3", "ten")], name="U2")
c.decoder("5V", "GND", COUNT, {s: "U3 " + s for s in "abcdefg"}, name="U3")
digit = circuits.OneDigitDisplay(c, name="digit", pins={"common": "GND", "dp": "GND"})
```

Each segment gets its own 1 kΩ resistor, as any LED does. LE, B̄L and L̄T are tied for you (LE to GND: let the number
through; B̄L and L̄T to 5V: neither blank nor test).

## What you will see

Thirteen pulses, the counter's count under each:

```
 _           _     _           _           _     _     _     _           _
| |     |    _|    _|   |_|   |_    |_      |   |_|   |_|   | |     |    _|
|_|     |   |_     _|     |    _|   |_|     |   |_|     |   |_|     |   |_
0     1     2     3     4     5     6     7     8     9     0     1     2
```

After 9 the next pulse makes 10, the AND gate sees Q1 and Q3 HIGH, and the counter is back to 0 before anything shows.

```
U3, a 74HC4511, holds 2 (binary 0010) and lights segments abdeg, a 2. It puts out 14.9 mA at VCC.
digit 1a drops 1.94 V and carries 2.97 mA: 15% of its rated current.
```

## Without the AND gate

The counter goes on to 15. The decoder shows nothing for 10 to 15: they aren't digits.

```
                               _           _
                              | |     |    _|
                              |_|     |   |_
11    12    13    14    15    0     1     2
```

## Lamp test

L̄T LOW lights every segment, whatever the number: an `8`. Use it to find a segment that's broken or miswired.

## How true is it?

- **No timing.** Here the count of 10 lasts no time at all before the reset. On a real board it lasts a few
  nanoseconds, far too short to see.
- **Each output is a switch** to 5 V or GND through about 30 Ω. A real 74HC4511 can drive its segments harder than
  other 74HC chips; how much harder is not modelled.
- **What a person reads:** the digit's `text()` reads the 4511's tailless 6 as a `b`, because that's what it looks
  like alone. `digit.number()` knows the 4511's forms.

## Try this

1. Reset at 6 instead of 10 (which two bits are HIGH at 6?). It counts 0 to 5, like the tens of the seconds on a
   clock.
2. Put LE on a pin. Hold it HIGH while the counter goes on: what does the digit show?
3. Add a second counter, decoder and digit for the tens, clocked by the first counter's reset. Count to 99.

## Summary

- A decoder turns four bits into the segments of a digit; 10 to 15 show nothing.
- A counter, a decoder and one AND gate make a decade counter: 0 to 9, with no program.
- L̄T lights every segment (lamp test); B̄L blanks them; LE holds the number.
