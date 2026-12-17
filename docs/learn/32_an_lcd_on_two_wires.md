# Lesson 32: An LCD on two wires

*20 minutes. You will drive a 16×2 LCD over I2C, share the bus with a clock, and find a module's address when the
seller didn't say.*

A 16×2 LCD needs six of the board's pins (lesson 31). An **I2C backpack** is a small board soldered to the LCD's back
that needs only two: SDA and SCL, the same two wires as the clock in lesson 22. On it is a **PCF8574**, a chip with
eight pins that your board sets by sending it one byte. Each bit of the byte is one of the LCD's pins:

```
 byte sent to the PCF8574:   bit  7    6    5    4    3          2   1    0
 LCD pin it sets:                 D7   D6   D5   D4   backlight  E   R/W  RS
```

So a half byte for the LCD takes three bytes to the backpack: the data, the data with E HIGH, and the data with E
LOW again. The LCD takes the half as E falls, exactly as with six wires. The library does all of that for you.

```
python examples/35_lcd_i2c_clock.py
```

## Words

| Word | What it means |
|---|---|
| **backpack** | A small board on the LCD's back that turns two I2C wires into the LCD's own pins. |
| **PCF8574** | The chip on the backpack: eight pins, set or read with one byte over I2C. A "port expander". |
| **address** | The number a device on the bus answers to. A PCF8574 backpack is usually 0x27; one with a PCF8574A is 0x3F. |
| **NACK** | "Not acknowledged": nothing answered that address. |
| **scanner** | A sketch that tries every address and lists those that answer. |
| **trimmer** | The small blue knob on the backpack: the LCD's contrast. |

## The wiring

```
 backpack pin:  GND   VCC   SDA   SCL
                 │     │     │     │
 Uno:           GND    5V    A4    A5         the DS3231 clock goes on the same four wires
```

```python
c.clock_module("5V", "GND", "A4", "A5", time="2026-12-17 09:30:00", name="RTC")
c.lcd_backpack("5V", "GND", "A4", "A5", name="LCD1")            # at 0x27
from funground_circuits.liquid_crystal_i2c import LiquidCrystal_I2C
lcd = LiquidCrystal_I2C(uno, 0x27, 16, 2)
lcd.init()
lcd.print("Clock on I2C")
```

## Find the address first

Sellers often don't say whether a backpack is 0x27 or 0x3F. The I2C scanner tries all 127 addresses:

```
1. I2C scanner: found 0x27, 0x68
```

0x68 is the clock, so 0x27 is the LCD. With the wrong one, nothing answers:

```
2. LiquidCrystal_I2C(0x3F): acknowledged False: nothing answers at address 0x3F (a NACK)
```

## A clock on the LCD

The example reads the clock's seconds, minutes and hours (registers 0, 1, 2, in BCD as in lesson 22) and writes them
on line 2 once a second:

```
  +----------------+
  |Clock on I2C    |
  |09:30:04        |
  +----------------+
```

BCD stores each decimal digit in four bits, so printing the bytes in hex (`%02x`) shows the time's digits directly.

**Explain:** `init()` takes 1065 ms of the board's time. Six wires took 62 ms in lesson 31. Where does the extra second
come from? (The library holds the pins LOW for a whole second before it starts; I2C itself only adds 90 µs a byte.)

## How true is it?

- The LCD's controller is the same port of Repath's HD44780 model as in lesson 31: the same instructions, the same
  times, and what is sent while it is busy is lost.
- Each byte on the bus is counted as 90 µs, the time of 9 clock pulses at 100 kHz. Bytes sent in one long transfer
  are timed one after another, so sending a clear and a character in one go loses the character, as on a real one.
- The bus is byte by byte, not bit by bit: there's no signal on SDA and SCL to look at on the scope.
- The backpack's pull-ups (4.7 kΩ), its draw (1.5 mA) and the backlight (20 mA) are typical values, assumed.
- Some backpacks wire the PCF8574 to the LCD in another order. This is the common one.

## Try this

- Make the backpack 0x3F (`address=0x3F`) and run the scanner. Then fix the sketch.
- Turn the backlight off with `lcd.no_backlight()` and watch the current drop on the bench.
- Set `contrast=0.5` on `c.lcd_backpack`. What does the explanation tell you to do?
- Show the clock's temperature (registers 17 and 18) on line 1, with `lcd.write(0xDF)` for the degree sign.

![The bench: an LCD on an I2C backpack showing the time from a DS3231 on the same bus](../images/bench_lcd_backpack.png)

**Done when** you can find a module's address with a scanner, and show the time from the clock on the LCD.

## Summary

- An I2C backpack drives the LCD's pins from one byte: four data bits, E, R/W, RS and the backlight.
- Several devices share SDA and SCL. Each answers only to its own address.
- Nothing on the LCD? Scan for the address, then check the trimmer.
