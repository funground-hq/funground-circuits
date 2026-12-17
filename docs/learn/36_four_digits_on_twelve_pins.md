# Lesson 36: Four digits on twelve pins

*25 minutes. You will drive a four-digit seven-segment display, see why only one digit is ever on, and find how fast
you must switch between them so the eye doesn't notice.*

A four-digit display has 32 lights: four digits of eight segments each. It has only twelve pins. The trick is that
the board never lights all four digits at once. It lights digit 1, then digit 2, then 3, then 4, round and round,
faster than the eye can follow. That's called **multiplexing**.

```
python examples/39_four_digit_display.py
```

The display card shows minutes and seconds of the circuit's time. Click the **slow** switch and watch the card's
last line.

![The bench: eight segment resistors, the slow switch, the display card reading 01.13, and the twelve pins](../images/four_digit_display.png)

## Words

| Word | What it means |
|---|---|
| **segment** | One bar of a digit (a to g), or the dot (dp). Each one is an LED. |
| **common cathode** | All eight segments of a digit share their minus end (cathode) on one pin: that digit's pin. Pull it LOW to let that digit light. |
| **common anode** | The other kind: the segments share their plus end. Pull the digit pin HIGH, and a segment pin LOW to light that segment. |
| **multiplexing** | Sharing pins by taking turns: one digit at a time, fast. |
| **refresh rate** (hertz, Hz) | How many times a second each digit comes on again. |
| **flicker** | A light switching slowly enough for the eye to notice. Below about 60 times a second, most people do. |
| **persistence of vision** | The eye averages light over a short time, so a fast-blinking light looks steady and dimmer. |
| **duty** | The share of the time something is on. Four digits in turn: each is on a quarter of the time. |

## The picture

```
          a              segment pins (8): a b c d e f g dp    each joins that segment of ALL FOUR digits
        ─────            digit pins (4):   1 2 3 4             each joins ALL EIGHT segments of ONE digit
     f │  g  │ b
        ─────            pin 2 ─[1.2 kΩ]─ a ──┬───────────┬───────────┬───────────┐
     e │     │ c         pin 3 ─[1.2 kΩ]─ b ──┼──┐        ┼──┐        ┼──┐        ┼──┐   ... c to dp the same
        ─────  ● dp                           ▽  ▽        ▽  ▽        ▽  ▽        ▽  ▽   (each ▽ a segment: an LED)
          d                                   └──┴ pin 10 └──┴ pin 11 └──┴ pin 12 └──┴ pin 13
                                               digit 1     digit 2     digit 3     digit 4
```

A segment lights only when its segment pin is HIGH **and** its digit pin is LOW. So for each digit, in turn:

1. Every digit pin HIGH: all dark.
2. Put the next digit's pattern on the segment pins ("4" is b, c, f and g).
3. That digit's pin LOW: it lights.
4. Wait a few milliseconds, then go on to the next digit.

```
 digit 1 ██░░░░░░██░░░░░░██░░░░░░     each digit on for 4 ms of every 16 ms:
 digit 2 ░░██░░░░░░██░░░░░░██░░░░     62.5 times a second, a quarter of the time
 digit 3 ░░░░██░░░░░░██░░░░░░██░░
 digit 4 ░░░░░░██░░░░░░██░░░░░░██
         0       16      32     48 ms
```

## Writing it

In Arduino code:

```cpp
const byte SEGMENTS[8] = {2, 3, 4, 5, 6, 7, 8, 9};   // a b c d e f g dp
const byte DIGITS[4]   = {10, 11, 12, 13};
const byte FOUR = 0b01100110;                         // b c f g, from a (bit 0) up

for (byte d = 0; d < 4; d++) {
  for (byte k = 0; k < 4; k++) digitalWrite(DIGITS[k], HIGH);       // all dark
  for (byte s = 0; s < 8; s++) digitalWrite(SEGMENTS[s], bitRead(FOUR, s));
  digitalWrite(DIGITS[d], LOW);                                      // this digit on
  delay(4);
}
```

In the simulator, the same, with `uno.advance` as `delay`:

```python
from funground_circuits.display import pattern

display = circuits.FourDigitDisplay(c, pins={"1": "D10", "2": "D11", "3": "D12", "4": "D13"})
for k, ch in enumerate("1234"):
    for n in (10, 11, 12, 13):
        uno.write(n, 1)                          # all dark
    for s, n in SEGMENT_PINS.items():
        uno.write(n, s in pattern(ch))           # pattern("4") == "bcfg"
    uno.write(10 + k, 0)                         # this digit on
    uno.advance(0.004)                           # delay(4)

display.text()             # '1234': what a person reads on it
display.refresh_hertz()    # 62.5
display.flickers()         # False
```

`display.text()` reads what the eye would see. The display adds up each segment's current over the last 200 ms
of the circuit's time, and calls a segment lit if it carried more than a trace (20 µA) on average.

## How fast is fast enough?

| Wait on each digit | Each digit comes on | To the eye |
|---|---|---|
| 2 ms | 125 times a second | steady |
| 4 ms | 62.5 times a second | steady |
| 5 ms | 50 times a second | flickers a little, most of all out of the corner of your eye: the card says so |
| 10 ms | 25 times a second | flickers: the card says so |

Four digits at 4 ms each make one turn every 16 ms. Wait longer and the turn takes longer, so each digit comes back
less often.

**Explain:** a sketch that lights one digit per frame, at 60 frames a second, refreshes each digit how often? (60 ÷ 4
= 15 times a second: it flickers badly. That's why the example lights all four digits inside each frame.)

## One pin carries a whole digit

Each segment's current comes out of its own segment pin, but **all** of a digit's lit segments sink into that digit's
one pin. Show "8." and eight segments pour into one pin. An Uno pin is rated 20 mA, and is likely damaged beyond
40 mA.

| Resistor per segment | One segment | "8." into the digit pin | Pin |
|---|---|---|---|
| 220 Ω | 6.8 mA | 54 mA | over its absolute maximum |
| 470 Ω | 4.4 mA | 35 mA | over its rating |
| 1 kΩ | 2.5 mA | 20.1 mA | just over its rating |
| 1.2 kΩ | 2.2 mA | 17.3 mA | within it |

(Each segment gets a little less than Ohm's law alone says, because the digit pin's own voltage rises as it sinks
more.)

And each digit is on only a quarter of the time, so it looks a quarter as bright as the same segment held on. A big
resistor keeps the pin safe but makes a dim display. The usual way out is a transistor on each digit pin, so the pin
only switches the transistor, which carries the current.

**Explain:** why does the 220 Ω row show 6.8 mA a segment, when 5 V across 220 Ω and a 2 V LED would give about
14 mA? (The digit pin is sinking 54 mA through its own resistance, so it sits at 1.4 V, not 0 V.)

## How true is it?

The segments are LEDs fitted to a typical red one; your display's own forward voltage may differ by a few tenths
of a volt. The 60 times a second for flicker is a rule of thumb: people differ, and see flicker more at the edge of
their view and in a moving glance. The display's glow is its current averaged over 200 ms, an assumed stand-in for
the eye. Writing a pin takes no time here. On a real board each `digitalWrite` takes a few microseconds, so if you
change the segments before switching the old digit off, a faint ghost of the next digit shows on the old one. The
simulator can't show that ghost, so it's worth getting the order right anyway: digits off first, then segments, then
the next digit on.

On a real Uno, this lesson's firmware side isn't ready yet: funground's `fg_link` has no command for driving a
multiplexed display (DEV-28).

## Try

1. Change the wait to 0.006, then 0.008. At what wait does the card first say it flickers?
2. Change the resistors to 220 Ω. Which card turns red, and when?
3. Show "8.8.8.8." and read `uno.result.problems`. Which pin is it about, and why that one?
4. Make it a common-anode display (`common="anode"`). What must change in `show()`?
