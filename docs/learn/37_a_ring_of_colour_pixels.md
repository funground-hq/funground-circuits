# Lesson 37: A ring of colour pixels

*25 minutes. You will light a ring of sixteen colour pixels from one pin, see how a whole frame of colours travels
down a single wire, and find out why a full-white ring is too much for a USB port.*

A WS2812B pixel (Adafruit sells them as "NeoPixels") is three tiny LEDs, red, green and blue, with a chip beside
them. The chip listens on its data input (DIN), keeps the first colour it hears, and passes everything after it on to
the next pixel. So one pin can set any number of pixels, each to any of 16 million colours.

```
python examples/40_pixel_ring.py
```

Turn the **brightness** knob, then click the **white** switch. Watch the ring's current and the notes on the right.

![The bench: the data resistor, the ring of rainbow pixels drawing 238 mA, the brightness knob and the white switch](../images/pixel_ring.png)

## Words

| Word | What it means |
|---|---|
| **pixel** | One dot of colour: a red, a green and a blue LED, and a chip that sets how bright each is (0 to 255). |
| **DIN, DOUT** | Data in, data out. Pin to the first pixel's DIN; each pixel's DOUT to the next one's DIN. On a ring that's all done for you. |
| **bit** | A single 0 or 1. Each colour is 8 bits (0 to 255); a pixel takes 24. |
| **GRB** | The order the colours travel in: green, then red, then blue. Not RGB! The library sorts that out. |
| **frame** | One full set of colours for every pixel, sent in one go by `show()`. |
| **latch** | When the data line rests LOW for 50 µs, every pixel switches to the colour it just took, all at once. |
| **brightness** | The library's 0-to-255 dimmer: it scales each colour as you set it. |
| **power budget** | How much current your supply can give. A USB port gives 500 mA, and the board itself uses some of that. |

## The picture

```
            330 Ω                  ┌────── one frame: 16 pixels × 24 bits ──────┐  rest LOW 50 µs
 pin 6 ───[█████]─── DIN ─▶ ●──▶ ●──▶ ●──▶ ... ──▶ ●       ▕GRB│GRB│GRB│ ... │GRB▏▁▁▁▁▁▁▁▁ → latch!
 5V ─────────────── VDD     pixel 0  1    2         15     each bit 1.25 µs: 30 µs a pixel
 GND ────────────── GND     (each keeps its 24 bits, passes the rest on)
```

The first pixel keeps the first 24 bits and passes the rest on. The second keeps the next 24, and so on round the
ring. When the line goes quiet, they all latch together.

## Writing it

In Arduino code, with the Adafruit_NeoPixel library:

```cpp
#include <Adafruit_NeoPixel.h>
Adafruit_NeoPixel strip(16, 6);                  // 16 pixels on pin 6

strip.begin();
strip.setBrightness(64);
strip.setPixelColor(0, strip.Color(255, 0, 0));  // pixel 0 red
strip.fill(strip.Color(0, 0, 255), 1, 15);       // the rest blue
strip.show();                                    // send the frame and latch it
```

In the simulator, the same:

```python
c.resistor("D6", "din", 330)
ring = c.pixel_ring("5V", "din", count=16)
strip = uno.neopixel(6, 16)

strip.set_brightness(64)
strip.set_pixel_color(0, strip.color(255, 0, 0))
strip.fill(strip.color(0, 0, 255), 1, 15)
strip.show()                     # True: the ring took it
strip.frame[:3]                  # b'\x00@\x00': pixel 0 is green 0, red 64, blue 0 (GRB, scaled to 64)
ring.pixels[0]                   # (64, 0, 0)
strip.last_show_seconds          # 0.00053: 16 × 30 µs, and 50 µs to latch
strip.current()                  # the ring's current from 5V, in amps
```

`show()` takes the board's time as it would on a real one. It also checks first that the ring is on that pin, that
its VDD is at least 3.5 V, and that a HIGH reaches DIN at 0.7 of VDD or more. If anything is wrong, nothing is
latched and `strip.problem` says why.

## How long a frame takes

| Pixels | One frame | The most frames a second |
|---|---|---|
| 12 | 410 µs | about 2400 |
| 16 | 530 µs | about 1900 |
| 24 | 770 µs | about 1300 |
| 60 (a metre of strip) | 1.85 ms | about 540 |
| 144 | 4.37 ms | about 230 |

A ring is quick. A long strip isn't: 144 pixels take over 4 ms a frame. And while `show()` sends a frame, a real
Arduino turns its interrupts off, because the timing must be exact. Its `millis()` clock can miss ticks, and serial
bytes arriving then can be lost.

## The power budget

Each colour of each pixel draws up to about 20 mA at full brightness: 60 mA for a pixel at full white.

| Sixteen pixels | Brightness 255 | Brightness 128 | Brightness 64 |
|---|---|---|---|
| full white | 960 mA ✗ | 480 mA | 240 mA |
| a rainbow round the ring | 478 mA | 240 mA | 120 mA |
| all red | 320 mA | 160 mA | 80 mA |

A USB port gives 500 mA (the Uno has a 500 mA fuse on it), and the board itself needs some. Full white at full
brightness asks for nearly twice that: the 5V supply turns red on the bench. On a real board the voltage sags, the
colours go wrong, and the board may reset. For a bright ring, give it its own 5 V supply, with its GND joined to the
board's.

**Explain:** why can the rainbow run at full brightness, but not full white? (A rainbow pixel has one or two of its
three colours on; white has all three.)

## How true is it?

Whole frames only: no single bit's waveform is solved. Real pixels hold their current steady as the supply sags; the
simulator's pixels draw a little less as it falls. The 20 mA a colour is a typical rule, not a measurement; real
pixels vary, and their chips draw a little even when dark (here a dark ring draws nothing). The eye doesn't see 0 to
255 as even steps: 64 looks much more than a quarter as bright as 255. The bench draws pixels on a rough eye curve,
but the currents use the true numbers. Some rings take colours in another order (RGB, or with a fourth, white LED),
and newer WS2812B parts need the line LOW for 280 µs, not 50, to latch. Check the one you have.

The usual advice for real pixels: a resistor of about 330 Ω in the data line, and a large capacitor (1000 µF) across
the ring's supply. The simulator has no fast edges or surges, so it shows no harm without them. Fit them anyway.

On a real Uno, this lesson's firmware side isn't ready yet: funground's `fg_link` has no command for driving WS2812B
pixels (DEV-28).

## Try

1. Make every pixel full white at brightness 128. Is it within the USB port's 500 mA? How much room is left for the
   board?
2. Put the ring's VDD on 3V3 instead of 5V. What does `strip.problem` say?
3. Make a strip of 8 on a ring of 16 (`uno.neopixel(6, 8)`). What happens to pixels 8 to 15 when you `show()`?
4. Chase one red pixel round the ring, one step a frame. How many frames a second could a 144-pixel strip manage?
