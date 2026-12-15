# funground's board lesson 4 (a knob on A0), with a simulated Nano instead of a real one.
# Only the four lines marked "simulated" are new; the rest is the lesson as it is. Put this file beside the lesson's
# board.py (examples/lessons/board in funground) so that `import board` finds it.
import funground as f
import funground_circuits as circuits                          # simulated

bench_circuit = circuits.Circuit("lesson 4 on a simulated Nano")  # simulated
bench_circuit.potentiometer("5V", "A0", "GND", turn=0.6)         # simulated
circuits.plug_in(circuits.Nano(bench_circuit))                   # simulated: `import serial` now finds this Nano

import board  # noqa: E402


def setup():
    f.size(640, 480)
    board.connect("COM4")


def draw():
    board.listen()
    knob = board.read("A0")
    f.background("black")
    f.fill(f.hsb(knob / 4, 80, 95))
    f.circle(320, 240, 20 + knob / 3)
    f.fill("white")
    f.text_size(24)
    f.text("knob " + str(knob), 20, 20)


f.run()
