# Circuits lesson 8: Board lessons without a board

*Circuits · 20 minutes*

**You will** run funground's board lessons, unchanged, against a simulated Uno, and see what the simulated board
can and cannot do.

**Open it:** [the example, `08_board_lesson_simulated.py`](../../examples/08_board_lesson_simulated.py)

**Before you start:** you need funground's board lessons. They are in the funground repository, in
`examples/lessons/board`, with the lesson pages in `docs/lessons/board`
([on GitHub](https://github.com/funground-hq/funground/tree/main/docs/lessons/board)). You do not need to have done
them with a real board.

## Run it

1. Copy `08_board_lesson_simulated.py` into funground's `examples/lessons/board` folder, beside `board.py`. The
   lesson's helper, `board.py`, must be in the same folder so that `import board` finds it.
2. In that folder, run:

   ```
   python 08_board_lesson_simulated.py
   ```

You should see board lesson 4's window: a coloured circle and the words `knob 614`.

## What you see, and why 614

This is funground's board lesson 4, "Make a knob from a pencil line". On a real board you would draw a strip with a
pencil and slide a wire along it. Here, the pencil strip is a simulated potentiometer, turned 60 % of the way:

```python
bench_circuit = circuits.Circuit("lesson 4 on a simulated Uno")
bench_circuit.potentiometer("5V", "A0", "GND", turn=0.6)
circuits.plug_in(circuits.Uno(bench_circuit))
```

60 % of 5 V is 3.0 V, and 3.0 × 1024 ÷ 5 = 614.4, so A0 reads **614**, as in lesson 3. The colour is
`f.hsb(knob / 4, …)`, and 614 ÷ 4 = 153.5: a green-blue on the colour wheel.

## How it works: line_link

funground's board lessons do not control the board's pins themselves. The board runs a small program, called
**firmware**, named **line_link**. The sketch and the board talk in **lines of plain text**, one command per line,
over the USB cable. That plain-text language is the line_link **protocol**.

| The sketch sends | The board does | The board replies |
|---|---|---|
| `HELLO` | nothing | `UNO line_link 1` |
| `LED 1` / `LED 0` | the L light on pin 13, on or off | `OK LED 1` / `OK LED 0` |
| `READ A0` (A0 to A5) | measures the pin | `A0 614` (0 to 1023) |
| `READ 7` (2 to 12) | reads the pin, with its pull-up on | `PIN 7 1` |
| anything else | nothing | `ERR` and the line, e.g. `ERR BLINK` |

And by itself, without being asked: when it starts, `READY uno line_link 1`; and whenever pin 2 is joined to GND
or let go, `WIRE 1` or `WIRE 0`.

All the replies above come from the simulated board, which answers the same way as the real firmware.

## How it works: `plug_in`

On a real computer, `board.py` opens the cable with **pyserial**, a Python package imported as `serial`.
`circuits.plug_in(uno)` puts a stand-in `serial` module in its place. Its "cable" leads to the simulated Uno,
which answers in line_link. So `board.connect("COM4")` finds a board, and `board.read("A0")` gets a number the solver
worked out. Not a line of the lesson changes. That is why the four new lines come **before** `import board`.

```
   the lesson sketch ─▶ board.py ─▶ "serial" ─▶ LineLink ─▶ Uno ─▶ the circuit, solved
                        (unchanged)  (plug_in)   (line_link)
```

## Change it

The other lessons work the same way. Build the circuit the lesson expects, `plug_in`, then run the lesson's own code.

1. **The light (board lesson 2).** The board's own L light is already part of every simulated Uno. To light one
   of your own as well, add `bench_circuit.resistor("D13", "x", 330)` and
   `bench_circuit.led("x", "GND", color="green", name="mine")`.
   After a click sends `LED 1`, "mine" carries 7.92 mA, and pin D13 gives just that. L takes nothing from the pin, because on an Uno a buffer drives it (see lesson 12).
2. **The wire (board lesson 3).** Add `bench_circuit.switch("D2", "GND", name="wire")`. Set
   `bench_circuit["wire"].closed = True` from your code (say, while a key is held) and the board sends `WIRE 1`;
   the lesson's circle turns green.
3. **Turn the knob.** Change `turn=0.6` to `turn=0.25`. The window should show `knob 255`.

## What the simulated board can and cannot do

The simulated Uno is a model of the Arduino Uno (the ATmega328P chip), and its pins behave like a real one's on
the outside: outputs sag under load, inputs have thresholds, pull-ups, a 10-bit ADC. But it is not a real board.

| | Simulated Uno | Real Uno or Nano |
|---|---|---|
| Runs line_link's commands | yes, written again in Python | yes, the C++ firmware |
| Runs any other Arduino program | no | yes |
| Analogue pins | A0 to A5, in Python and through line_link | Uno A0 to A5; Nano A0 to A7 |
| Pin outputs | 5 V or 0 V behind 25 Ω | close to that, but curved, and varies by chip |
| PWM (`analogWrite`, dimming) | `uno.analog_write` in Python (lesson 10); not through line_link | yes |
| Timing | the circuit's clock; no baud rate, no 2-second restart | real time, a USB cable at 115200 baud |
| Button bounce, noise | none | yes; line_link waits 20 ms for a wire to settle |
| Damage | warns, never breaks | a pin pushed too hard can die |
| Current from the 5V pin | not limited, but warned about past 500 mA | limited by USB's 500 mA fuse and the regulator |

That last row matters: a wire from the simulated board's 5V to GND gives an `over_rating` problem (83 A through
a supply rated for 500 mA), but the simulated fuse never blows and the numbers carry on. Do not try it on a real
board.

## When nothing happens

- **`ModuleNotFoundError: No module named 'board'`.** The example is not beside funground's `board.py`.
- **The number follows the mouse.** `board.py` falls back to the mouse when it finds no board. `plug_in` must run
  before `import board`.
- **The number never changes.** That is right: nobody turns a simulated knob unless your code changes
  `bench_circuit["POT1"].turn`. Try `bench_circuit["POT1"].turn = f.mouse_x / f.width` at the top of `draw()`.

## Your turn

Do board lesson 4's "Your turn" on the simulated board: add a switch from D2 to GND, close it while the Space key is
held, and fill the circle only while `board.wire` is `True`.

## Next

**[Circuits lesson 9: How true is it? →](09_how_true_is_it.md)**
