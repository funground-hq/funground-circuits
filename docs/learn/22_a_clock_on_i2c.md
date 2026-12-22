# 22. A clock on I2C

**The new idea:** some parts are small computers of their own. You do not read their voltage. You **talk** to them
over a two-wire bus called I2C, and they answer with numbers kept in their **registers**.

**Open it:** [the example, `25_clock.py`](../../examples/25_clock.py) · **Time:** about 25 minutes ·
**You need:** [lesson 5](05_buttons_and_pull_ups.md) (pull-ups)

## Words for this lesson

| Word | What it means |
|---|---|
| **I2C** ("I squared C") | A bus: two wires shared by many parts. **SDA** carries the data, **SCL** the clock. On an Uno or a Nano, SDA is A4 and SCL is A5. |
| **address** | Each part on the bus has a number it answers to. The DS3231 clock's is 0x68. |
| **0x68** | A number written in **hexadecimal** (base 16): 0x68 is 6 × 16 + 8 = 104. Programmers write addresses and registers this way. |
| **register** | One numbered byte inside the part. The clock keeps its seconds in register 0, minutes in 1, and so on. |
| **byte** | A number from 0 to 255: eight bits. |
| **BCD** | Binary-coded decimal: each decimal digit in four bits. 59 seconds is stored as 0x59, which as a plain number is 89. |
| **ACK / NACK** | A part answers "got it" (ACK) after each byte. If nothing answers at an address, that is a NACK. |
| **pull-up** | A resistor that holds a line HIGH. I2C parts can only pull a line LOW, so the bus needs pull-ups. The clock's module has its own 4.7 kΩ ones. |

## The circuit: four wires

```
 DS3231 module      Uno
   VCC  ───────────  5V
   GND  ───────────  GND
   SDA  ───────────  A4
   SCL  ───────────  A5
```

```python
c.clock_module("5V", "GND", "A4", "A5", time="2026-12-31 23:59:55")
```

## Talking to it

The board has two calls. They mean the same as fg_link's `I2C W` and `I2C R`, and as Arduino's `Wire` library:

```python
uno.i2c_write(0x68, [0, 0x30, 0x15])         # from register 0: seconds = 0x30, minutes = 0x15
uno.i2c_read(0x68, 7, register=0)            # seven bytes, registers 0 to 6
```

A write's first byte is **the register to start at**, and the rest go into that register and the ones after it. A
read with `register=` writes that register number first, then reads from there.

Run the example. The raw bytes come first:

```
raw registers 0 to 6: ['0x55', '0x59', '0x23', '0x01', '0x31', '0x12', '0x26']
```

Read them as BCD: 55 seconds, 59 minutes, 23 hours, day 1, the 31st, month 12, year 26. In hexadecimal, each digit
you see is the decimal digit, which is the point of BCD. To turn one into a number:

```python
def from_bcd(b):
    return (b >> 4) * 10 + (b & 0x0F)        # the top four bits are the tens, the bottom four the units
```

Then the time moves on with the circuit's own clock, and over midnight into a new year:

```
now:             Thu 2026-12-31 23:59:55
10 s later:      Fri 2027-01-01 00:00:05
```

Register 3, the **day of the week**, counts 1 to 7 and moves on at midnight. Which number means Monday is up to your
program: the chip does not know.

## When nothing answers

`i2c_read` gives `None` and `uno.i2c_problem` says why, in words:

| What is wrong | What the board says |
|---|---|
| a wrong address | `nothing answers at address 0x57 (a NACK)` |
| SDA and SCL swapped | `RTC1 is at address 0x68, but its SDA is on A5 and its SCL on A4: they must go to A4 and A5` |
| something pulling SDA down | `SDA (A4) sits at 0.80 V when the bus is idle: an I2C line must rest HIGH through a pull-up, ...` |
| the module not powered | the same, and then: `RTC1 is not powered ..., and its pull-ups, tied to its VCC, drag the line down` |

The last one is worth remembering. An unpowered module does not just stay quiet: its pull-ups go to its own dead
VCC, so they drag the shared lines down for every other part on the bus too.

## How true is it?

`c["RTC1"].record()` lists what is left out:

- **Its time is exact.** It keeps the circuit's own time. A real DS3231 drifts by up to 2 ppm, about a minute a year.
- **Its temperature** (registers 17 and 18) is whatever you set as `c["RTC1"].celsius`. A real one measures itself
  to within 3 degrees.
- **Its alarms** keep what you write, but never go off.
- **The bus** is simulated register by register, not bit by bit, so there is no timing and nothing to see on a
  scope. What is checked is what makes a real bus fail: the address, the wires on A4 and A5, the lines resting HIGH,
  and the module being powered.
- The memory chip on the same module is not there.

## Try this

1. Set the clock to 23:59:58 on the 28th of February 2027, advance 3 seconds, and read the date. Then try 2028.
2. Put the clock in 12-hour mode: write `0x40 | 0x20 | 0x09` to register 2 (12-hour, PM, 9). Read it back and work
   out what each bit means.
3. Swap SDA and SCL in the circuit and read the problem.

## Summary

- An I2C part answers at its own address, and you read and write numbered registers.
- The DS3231 keeps the time in BCD: each hexadecimal digit you see is the decimal digit.
- The bus needs its lines on A4 and A5, resting HIGH through pull-ups, and every part on it powered.
