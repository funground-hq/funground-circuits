# 26. Eight LEDs from three pins

**The new idea:** a **shift register** turns a few pins into many outputs. You send it bits one at a time on one
wire, tick a clock for each, then tell it to show them all at once. A 74HC595 gives you eight outputs for three pins.
Chain two, and you get sixteen for the same three.

**Open it:** [the example, `29_shift_register.py`](../../examples/29_shift_register.py) · **Time:** about 25 minutes ·
**You need:** [lesson 2](02_an_led_on_a_pin.md) (an LED and its resistor)

## Words for this lesson

| Word | What it means |
|---|---|
| **bit** | One 0 or 1. Eight bits make a byte, a number from 0 to 255. |
| **binary** | Writing a number in bits: `10110001` is 128 + 32 + 16 + 1 = 177. |
| **clock** | A pin whose **rise** (LOW to HIGH) tells the chip "act now". Only the moment it rises matters. |
| **shift register** | Eight places in a row. At each clock rise, every bit moves one place along, and a new one comes in at the start. |
| **latch** | Copy what's in the shift register to the outputs, all at once. Until then the outputs don't change. |
| **MSB / LSB first** | Most significant bit (bit 7) first, or least significant bit (bit 0) first. |

## The chip's pins

```
            +----u----+
      Q1  1 |         | 16  VCC   ── 5V
      Q2  2 |         | 15  Q0
      Q3  3 |         | 14  SER    ── data, pin 11
      Q4  4 | 74HC595 | 13  OE     ── GND (outputs on)
      Q5  5 |         | 12  RCLK   ── latch, pin 8
      Q6  6 |         | 11  SRCLK  ── clock, pin 12
      Q7  7 |         | 10  SRCLR  ── 5V (don't clear)
     GND  8 |         |  9  Q7S    ── to a second chip's SER
            +---------+
```

```python
chip = c.shift_register("5V", "GND", "D11", "D12", "D8", ["q0", "q1", "q2", "q3", "q4", "q5", "q6", "q7"])
```

OE and SRCLR are tied for you (OE to GND, SRCLR to 5V) unless you give them.

## How a byte gets in

```
 send 1 0 1 1 0 0 0 1 (MSB first)      shift register         outputs Q7..Q0
 SER=1, clock rise                     . . . . . . . 1        (unchanged)
 SER=0, clock rise                     . . . . . . 1 0        (unchanged)
 ...                                   ...
 SER=1, clock rise (8th)               1 0 1 1 0 0 0 1        (unchanged)
 latch rise                            1 0 1 1 0 0 0 1   →    1 0 1 1 0 0 0 1   all at once
```

That's what Arduino's `shiftOut` does, and so does the board's:

```python
uno.shift_out(11, 12, 0b10110001)   # data pin, clock pin, value: 8 writes of data, each with a clock rise
uno.write(8, 1)                     # latch: the LEDs change now
uno.write(8, 0)
```

## On the bench

![the bench, with the 74HC595's outputs shown as dots and its LEDs lit](../images/bench_shift_register.png)

The chip's card shows a dot for each output, Q7 on the left, and what's waiting in its shift register.

## Too much at once

Each output can drive an LED, but the chip has a limit for **all of them together**: 70 mA through its VCC pin (its
datasheet's absolute maximum). Eight LEDs with 220 Ω resistors draw about 12 mA each:

```
8 × 12 mA ≈ 96 mA  >  70 mA   →  the bench flags U1 "over rating"
8 × 3 mA  ≈ 24 mA  <  70 mA   →  fine (1 kΩ resistors, as in the example)
```

## How true is it?

- **Its logic, at each solve.** It sees a clock rise when one answer finds the pin HIGH after another found it LOW,
  as when a program writes the pin. How fast it can be clocked is not modelled.
- **At power-up it holds a pattern of bits.** A real one holds anything, so programs clear or send a byte first.
- **Each output is a switch** to 5 V or to GND through about 30 Ω.
- **Only the total is checked** (70 mA). A single output's own limit (35 mA) isn't.

## Try this

1. Send with `"LSBFIRST"`. Which way round do the LEDs come out?
2. Change the resistors to 220 Ω and light all eight. What does `uno.now().problems` say?
3. Wire OE to pin 9 (`oe="D9"`) and write it HIGH. What happens to the LEDs?
4. Chain a second chip: its SER to the first's Q7S (`q7s="chain"`). Send two bytes, then latch once.

## Summary

- Data in on SER, a clock rise for each bit, then a latch rise to show all eight.
- The outputs don't change while you shift: only when you latch.
- Watch the total current: 70 mA for the whole chip.
