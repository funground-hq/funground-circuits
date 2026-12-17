# Words on an OLED: an SSD1306 128x64 display driven over I2C (FC-S-045, CIR-5).
#
#   python examples/27_oled.py
#
# Turn it on, clear its memory, and write words and a bar into it, a byte at a time, as a display library does. The
# board's own I2C calls have the same meaning as fg_link's I2C W, so a program on the real board sends the same bytes.
import funground_circuits as circuits

ADDRESS = 0x3C
COMMANDS, DATA = 0x00, 0x40                     # the control byte that starts every write

# A tiny font, five pixels wide and seven tall: '#' is lit.
FONT = {
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "=": [".....", ".....", "#####", ".....", "#####", ".....", "....."],
    " ": ["....."] * 7,
    "0": [".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
    "6": ["..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."],
}


def columns(ch):
    """A character as six bytes, one a column, bit 0 at the top: the shape the SSD1306's memory wants (and a gap)."""
    rows = FONT[ch]
    return [sum(1 << y for y in range(7) if rows[y][x] == "#") for x in range(5)] + [0]


def send(board, control, data):
    for i in range(0, len(data), 16):               # Arduino's Wire sends at most 32 bytes at a time: keep under it
        board.i2c_write(ADDRESS, [control] + list(data[i:i + 16]))


def at(board, page, column, last_column=127):
    """Where the next bytes go: horizontal addressing, from ``column`` on ``page``."""
    send(board, COMMANDS, [0x21, column, last_column, 0x22, page, 7])


def write(board, page, column, words):
    at(board, page, column)
    send(board, DATA, [b for ch in words for b in columns(ch)])


c = circuits.Circuit("OLED")
uno = circuits.Uno(c, onboard_led=False)
oled = c.oled("5V", "GND", "A4", "A5", name="OLED1")             # SDA to A4, SCL to A5
c.potentiometer("5V", "A0", "GND", name="POT1")

print("as it starts, it is dark:", oled.dark)
send(uno, COMMANDS, [0xAE,                     # display off while setting it up
                     0x20, 0x00,               # horizontal addressing: along a page, then down to the next
                     0xA1, 0xC8,               # mirror both ways, so column 0 is at the left and page 0 at the top
                     0x8D, 0x14,               # charge pump on: the panel's high voltage
                     0xAF])                    # display on
print("on, not cleared: %d pixels of noise lit" % sum(map(sum, oled.pixels())))
at(uno, 0, 0)
send(uno, DATA, [0] * 1024)                     # clear: 8 pages of 128 bytes
write(uno, 0, 0, "HELLO")
reading = uno.analog_read("A0")
write(uno, 2, 0, "A0 = %d" % reading)
at(uno, 4, 0)
send(uno, DATA, [0x7E] * (reading * 128 // 1024))   # a bar, six pixels tall, as long as the reading
print()
print("\n".join(oled.picture()[:40]))
print()
print(uno.now().explain("OLED1").split(" No rating")[0])
