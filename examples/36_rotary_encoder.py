# A rotary encoder module on an Uno (FC-S-054): CLK on pin 2, DT on pin 3, SW on pin 4. Click the left or right end of
# its card to turn it a click back or on; hold the rest of the card to press the knob. The board counts every change
# as the Encoder library does on interrupts (4 a click); pressing the knob sets the count back to 0.
#
# On a real board this sketch's firmware side is not there yet: fg_link has no command for an encoder (DEV-28).
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("A knob that turns forever")
uno = circuits.Uno(c)
knob = c.rotary_encoder("5V", "GND", "D2", "D3", "D4")
uno.sync()
uno.mode(4, "input_pullup")                    # the module has no pull-up on SW: the board's own holds it HIGH
uno.track_encoder(2, 3)
bench = circuits.Bench(uno)


def setup():
    f.size(960, 600)


def draw():
    bench.update()
    if uno.digital_read(4) == 0:               # LOW: the knob is pressed in
        uno.encoder_write(2, 0)
    clicks = int(uno.encoder_read(2) / 4)
    bench.draw()
    f.fill(40)
    f.text_size(28)
    f.text("clicks: %+d" % clicks, 40, 470)


f.run()
