# A ring of sixteen WS2812B colour pixels (FC-S-059): DIN from pin 6 through 330 ohms, VDD on the Uno's 5V, GND on
# GND. A knob on A0 sets the brightness; a switch from pin 2 to ground turns every pixel full white.
#
# Each frame the sketch sets sixteen colours in a buffer and sends them with show(), as the Adafruit_NeoPixel library
# does: 24 bits a pixel at 1.25 µs a bit, then 50 µs LOW to latch them. The ring's card shows the colours and the
# current it draws. Full white at full brightness asks for nearly 1 A, twice what a USB port's 500 mA fuse allows:
# the 5V supply's card turns red.
#
# On a real board this sketch's firmware side is not there yet: fg_link has no command for driving WS2812B pixels
# (DEV-28).
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("A ring of colour pixels")
uno = circuits.Uno(c)
c.resistor("D6", "din", 330, name="R data")
ring = c.pixel_ring("5V", "din", count=16, name="ring")
c.potentiometer("5V", "A0", "GND", turn=0.5, name="brightness")
c.switch("D2", "GND", name="white")
uno.mode(2, "input_pullup")
strip = uno.neopixel(6, 16)
bench = circuits.Bench(uno, columns=4)
turn = 0


def setup():
    f.size(1100, 640)


def draw():
    global turn
    bench.update()
    strip.set_brightness(uno.analog_read("A0") // 4)        # 0 to 1023 -> 0 to 255
    if uno.digital_read(2) == 0:
        strip.fill(strip.color(255, 255, 255))
    else:
        for n in range(16):                                 # a rainbow round the ring, turning
            strip.set_pixel_color(n, strip.color_hsv(turn + n * 65536 // 16))
    strip.show()
    turn = (turn + 512) % 65536
    bench.draw()
    f.fill(40)
    f.text_size(16)
    amps = strip.current()
    f.text("brightness %d · ring draws %d mA · frame %.0f µs" % (strip.brightness, round(amps * 1000),
                                                               strip.last_show_seconds * 1e6), 16, 620)


f.run()
