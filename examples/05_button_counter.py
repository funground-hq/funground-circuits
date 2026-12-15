# A push button from pin 2 to GND, with the Nano's own pull-up. Hold it down on the bench; the code counts presses.
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("Counting presses")
nano = circuits.Nano(c)
c.button("D2", "GND")
nano.mode(2, "input_pullup")                   # pin 2 reads HIGH until the button joins it to GND
bench = circuits.Bench(nano)

count = 0
was_down = False


def setup():
    f.size(960, 600)


def draw():
    global count, was_down
    bench.update()
    down = nano.digital_read(2) == 0           # LOW means pressed
    if down and not was_down:
        count += 1
    was_down = down
    bench.draw()
    f.fill(40)
    f.text_size(28)
    f.text("presses: %d" % count, 40, 470)


f.run()
