# A 16x2 LCD on six pins: RS, E and D4 to D7, in 4-bit mode (FC-S-052, CIR-5).
#
#   python examples/34_lcd.py
#
# The wiring of Arduino's own LiquidCrystal examples: RS on 12, E on 11, D4 to D7 on 5, 4, 3, 2; R/W to GND;
# VO (contrast) on a 10 kilohm knob's wiper. Then the three ways a first LCD most often shows nothing useful.
import funground_circuits as circuits
from funground_circuits import LiquidCrystal


def glass(part):
    """The two lines as a person would read them, framed."""
    top, bottom = part.text()
    return "  +----------------+\n  |%s|\n  |%s|\n  +----------------+" % (top, bottom)


def build(contrast=0.08):
    c = circuits.Circuit("LCD")
    uno = circuits.Uno(c, onboard_led=False)
    c.potentiometer("5V", "vo", "GND", turn=contrast, name="CONTRAST")
    part = c.lcd("D12", "D11", ["D5", "D4", "D3", "D2"], vo="vo", name="LCD1")
    return c, uno, part, LiquidCrystal(uno, 12, 11, 5, 4, 3, 2)


def first_sentence(text, start):
    """The part of an explanation from ``start`` to the end of that sentence."""
    i = text.index(start)
    return text[i:text.index(".", i) + 1]


# 1. It works: begin, print, a number on the second line, and two characters of the LCD's own.
c, uno, part, lcd = build()
lcd.begin(16, 2)
began = c.time
lcd.print("Temp:")
lcd.create_char(0, [0b00000, 0b01010, 0b11111, 0b11111, 0b01110, 0b00100, 0b00000, 0b00000])   # a heart
lcd.set_cursor(6, 0)
lcd.print("21.5")
lcd.write(0xDF)                                  # the ROM's degree sign: ? in text, ° on the bench
lcd.print("C")
lcd.set_cursor(0, 1)
lcd.print("I ")
lcd.write(0)                                     # the heart: shown as ? in text, drawn on the bench
lcd.print(" Arduino")
print("1. Working: begin() took %d ms of the board's time; all of it took %d ms." % (round(1000 * began),
                                                                                    round(1000 * c.time)))
print(glass(part))
print()

# 2. The contrast knob turned the wrong way: VO too near VDD, so the glass shows nothing.
c, uno, part, lcd = build(contrast=0.9)
lcd.begin(16, 2)
lcd.print("hello, world!")
print("2. Contrast knob at 90%:")
print(glass(part))
print("  " + first_sentence(uno.now().explain("LCD1"), "nothing shows"))
print()

# 3. Never started: no begin(), so the controller is in its power-up 1-line mode.
c, uno, part, lcd = build()
uno.advance(0.1)
print("3. No begin(): the first line is a row of dark boxes (the bench draws them); text shows nothing.")
print("  " + first_sentence(uno.now().explain("LCD1"), "Its controller"))
print()

# 4. Too fast: the library waits 100 us after each half and 2 ms after clear(). Without the waits it loses some.
c, uno, part, lcd = build()
lcd.begin(16, 2)
lcd._wait = lambda seconds: None                 # a sketch that sends without waiting
lcd.clear()
lcd.print("too fast")
print("4. No waits after begin(): %d of 9 instructions and characters were lost." % part.controller.ignored)
print(glass(part))
