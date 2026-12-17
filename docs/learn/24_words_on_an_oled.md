# 24. Words on an OLED

**The new idea:** a small screen is a block of **memory**. Each pixel is one bit. You write bytes into the memory
over I2C, and the screen shows them. Words, numbers and bars are just patterns of bits that your program works out.

**Open it:** [the example, `27_oled.py`](../../examples/27_oled.py) · **Time:** about 30 minutes ·
**You need:** [lesson 22](22_a_clock_on_i2c.md) (I2C, addresses, hexadecimal)

## Words for this lesson

| Word | What it means |
|---|---|
| **OLED** | A screen whose pixels make their own light (organic LEDs), so it needs no backlight: dark pixels are black. |
| **SSD1306** | The chip on the back of the common 0.96 inch, 128 by 64 pixel OLED module. Your program talks to it. |
| **command** | A byte that changes a setting: turn on, which way to fill memory, where to write next. |
| **control byte** | The first byte of every write. **0x00**: commands follow. **0x40**: picture bytes follow. |
| **page** | A strip of the screen 8 pixels tall and 128 wide. The screen is 8 pages, top to bottom. |
| **charge pump** | A circuit in the chip that makes the panel's high voltage from the module's few volts. It starts off. |
| **addressing mode** | Where the next picture byte goes after each one: along the page, or down the column. |
| **framebuffer** | A copy of the screen's memory in your program. Libraries draw there, then send all of it. |

## The circuit

The same four wires as the clock and the motion sensor: VCC to 5V, GND, SDA to A4, SCL to A5. Its address is
**0x3C**, so it can share the bus with both of them.

```python
oled = c.oled("5V", "GND", "A4", "A5")       # a 0.96 inch module, at address 0x3C
print("\n".join(oled.picture()))             # what it shows now: '#' is lit
```

## How its memory maps to the screen

One picture byte is **eight pixels in a column**, bit 0 at the top. 128 bytes side by side make a page. Eight pages
make the screen.

```
            column 0   column 1   ...   column 127
           +----------+----------+-----+----------+
  page 0   |  byte    |  byte    |     |  byte    |   rows 0 to 7    (bit 0 = row 0, bit 7 = row 7)
  page 1   |  byte    |  byte    |     |  byte    |   rows 8 to 15
   ...     |          |          |     |          |
  page 7   |  byte    |  byte    |     |  byte    |   rows 56 to 63
           +----------+----------+-----+----------+
                     8 pages x 128 bytes = 1024 bytes = 8192 pixels
```

So the byte `0b10000001` at column 5 of page 1 lights two pixels: (5, 8) and (5, 15).

## Step 1: wake it up

It starts **dark**, for two reasons. Its display is off, and its charge pump is off. Both must be on:

```python
uno.i2c_write(0x3C, [0x00,          # commands follow
                     0x8D, 0x14,    # charge pump on (0x8D is the command, 0x14 its setting)
                     0xA1, 0xC8,    # mirror left-right and top-bottom (see below)
                     0xAF])         # display on
```

Forget the charge pump, and the screen stays black even though everything "worked". `explain` tells you which one is
missing.

## Step 2: clear it

Its memory starts full of **noise**: whatever was there at power-up. Turn it on without clearing, and you see a
speckle of random pixels. So the next thing every program does is write 1024 zeros:

```python
uno.i2c_write(0x3C, [0x00, 0x20, 0x00])        # horizontal addressing: along a page, then on to the next
for _ in range(64):
    uno.i2c_write(0x3C, [0x40] + [0] * 16)     # picture bytes, 16 at a time
```

Why 16 at a time? Arduino's `Wire` library sends at most 32 bytes in one go. Libraries send the screen in pieces.

## Step 3: draw a letter

A letter is a few columns of bits. Here is **H**, five columns wide:

```
  column:  0 1 2 3 4         byte for each column (bit 0 at the top)
  row 0    # . . . #
  row 1    # . . . #         column 0: 0b1111111 = 0x7F
  row 2    # . . . #         column 1: 0b0001000 = 0x08
  row 3    # # # # #         column 2: 0x08
  row 4    # . . . #         column 3: 0x08
  row 5    # . . . #         column 4: 0x7F
  row 6    # . . . #
```

Set where to write (column and page), then send the bytes:

```python
uno.i2c_write(0x3C, [0x00, 0x21, 0, 127, 0x22, 0, 7])    # columns 0 to 127, pages 0 to 7
uno.i2c_write(0x3C, [0x40, 0x7F, 0x08, 0x08, 0x08, 0x7F]) # H
```

The example keeps a tiny font as pictures made of `#` and `.`, and turns each letter into its column bytes.

## On the bench

![the bench, with the OLED showing HELLO, the pot's reading and a bar](../images/bench_oled.png)

The card draws the screen pixel for pixel. Turn the pot and run the example again: the bar follows the reading.

## Mirroring: why it can be upside down

The chip does not know which way round the glass is glued on. On most modules, without commands **0xA1** and **0xC8**
your picture comes out rotated half a turn. Every library sends both. Leave one out, and the picture is mirrored;
`explain` says which.

## How true is it?

`oled.record()` lists what is modelled and what is not:

- **Modelled:** display on and off, charge pump, the three addressing modes, column and page windows, invert
  (0xA6, 0xA7), all pixels on (0xA5), the two mirrorings, its status byte, and noise in its memory at power-up.
- **Kept but not shown:** contrast, start line, offset, scrolling and the other settings. The chip remembers them;
  the screen here does not change.
- **Not modelled:** brightness, timing, and how its draw rises with more pixels lit (it is a fixed 10 mA here).
  Real OLEDs also **burn in**: pixels lit for months fade. This one never does.

## Try this

1. Send `0xA7`. What happens to every pixel? Then `0xA6`.
2. Leave out `0xC8`. Where does HELLO go?
3. Switch to page addressing (`0x20, 0x02`), pick page 3 with `0xB3`, and write 130 bytes. Where do the last two go?
4. Put a DS3231 on the bus too (lesson 22), and show the time.

## Summary

- Every write starts with a control byte: 0x00 for commands, 0x40 for picture bytes.
- It starts dark: charge pump on (0x8D, 0x14) and display on (0xAF). Then clear its memory.
- A picture byte is 8 pixels down a column; 8 pages of 128 bytes fill the screen.
