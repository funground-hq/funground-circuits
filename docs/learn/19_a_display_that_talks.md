# Circuits lesson 19: A display that talks

*Circuits · 20 minutes*

**You will** run a real, compiled Arduino sketch on a simulated Uno and watch it write two lines on a 16×2 display.
Then you will make the three wiring mistakes that leave a real display blank, and read what the simulator says
about each one.

**Open it:** [the example, `21_hello_lcd.py`](../../examples/21_hello_lcd.py)

```
python examples/21_hello_lcd.py
```

## Words first

| Word | What it means |
|---|---|
| **I2C** | A way for a board to talk to many parts over two wires. Each part has its own **address**, a number such as `0x27`. |
| **SDA, SCL** | The two wires. SDA carries the data; SCL carries the clock that says when each bit is ready. On an Uno they are **A4** (SDA) and **A5** (SCL). |
| **Backpack** | The small board on the back of the display. It turns I2C messages into the display's own signals, so 4 wires do the work of 16. |
| **Pull-up** | A resistor from a wire to 5 V. In I2C no part ever drives a wire HIGH: each can only pull it LOW, and the pull-up lets it rise again. |
| **Compiled sketch** | Your `.ino` file turned into the chip's own instructions (a `.hex` file), as the Arduino IDE does before uploading. |

## The circuit

```
   Uno                    display (with its backpack)
   5V  ───────────────── VCC
   GND ───────────────── GND
   A4  ───────────────── SDA     4.7 kΩ to VCC inside the backpack
   A5  ───────────────── SCL     4.7 kΩ to VCC inside the backpack
```

```python
from funground_circuits import firmware

c = circuits.Circuit("hello")
circuits.Uno(c)
c.i2c_lcd("5V", "GND", "A4", "A5", address=0x27)    # vcc, gnd, sda, scl
run = firmware.run(c, sketch_hex, 0.3)               # 0.3 s of the chip's time
print(run.lcd())
```

```
+----------------+
|Hello, world!   |
|funground 1602  |
+----------------+
```

This is not Python pretending to be a board. The sketch, `hello_lcd.ino`, is an ordinary Arduino sketch, compiled for
an Uno. Repath runs the chip's instructions one by one; when the sketch's `Wire` library sends a message, Repath's
display receives it and lights its dots. funground reads the dots back as letters. The sketch also lights pin 13's
**L** light if the display answered every message, which is how you know, on a real board, that the wiring is right.

## Three ways to get a blank display

**1. The wrong address.** Backpacks come at `0x27` or `0x3F` (and a few others). If the sketch sends to one and the
backpack is at the other, nothing answers:

```
|████████████████|
|                |
 ! At 0.050 s the sketch sent to an I2C address that nothing on the bus answered (LCD1 at 0x3F). ...
```

The row of blocks is what a real display shows when it has power but has never been told anything: it is the first
sign the messages are not getting through.

**2. SDA and SCL swapped.** The same blocks, and the simulator names the reason: *they are swapped. On an Uno SDA is A4
and SCL is A5.*

**3. Too many pull-ups.** Every backpack has its own pull-ups. Four displays on one bus put four 4.7 kΩ resistors side
by side, 1.18 kΩ together. To pull a wire LOW, a part must then sink (5 V − 0.4 V) ÷ 1.18 kΩ = 3.91 mA, more than the
3 mA the I2C standard asks it to manage. The simulator warns; take the pull-ups off all but one module.

The opposite mistake, **no pull-ups at all**, gets a warning too: the chip's own 35 kΩ pull-ups make each wire rise
in about 3 µs, three times the 1 µs the standard allows. It often works on short wires, which is why it is a warning
and not an error.

## How true is it?

- **The messages** are simulated whole: an address, the answer, the bytes. The voltages on SDA and SCL are not, so
  the screen still fills with too many pull-ups. That is why those are checked separately, from the resistors.
- **The display** follows the real controller's commands (an HD44780) and its real font. There is no contrast knob:
  on a real one, a knob turned the wrong way shows nothing at all, the most common first-day problem.
- **The current** it draws, 21 mA, is a typical figure for such a module, not a measured one. Backlights differ.

## Try it

- Change `address=0x27` to `0x3F` and run again. What does the L light do?
- Put a 4.7 kΩ resistor from A4 to 5V and another from A5 to 5V, and give the display `pullups=False`. Does the
  warning go away?
