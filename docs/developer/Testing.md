# Testing

## Run them

```sh
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"            # Windows: .venv\Scripts\python
.venv/bin/python -m pytest -q
```

Optional layers switch on by themselves when their tool is there:

| Layer | Needs | Turns on |
|---|---|---|
| The reference circuits, board, document | nothing | always |
| Against ngspice | the `ngspice` program on the PATH (`apt install ngspice`) | `tests/test_ngspice.py` |
| The bench examples | funground (`pip install -e ".[bench]"`) | `tests/test_examples.py` |
| funground's board lessons, unchanged | funground, and `FUNGROUND_EXAMPLES` set to a funground checkout's `examples/lessons/board` | `tests/test_lesson_sketches.py` |

## What each file holds

| File | Checks |
|---|---|
| `test_circuits.py` | R1–R8, the reference circuits: Ohm's law, two dividers with Kirchhoff's current law at every net, an LED on a pin, the LED reversed, no resistor (the warning cites the numbers), an open wire, a capacitor's time constant (and that the frame rate does not change it), a knob into the converter; a short and a missing ground reported; the document's round trip; explanations made from the numbers |
| `test_ngspice.py` | the same circuits in ngspice with the same models: within 0.1 % (DC), 1 % (over time) |
| `test_board.py` | line_link as the firmware speaks it; `LED 1` lights an LED on D13; `WIRE 1` sent by itself; a capacitor on A0 charging in the board's own time; `plug_in` |
| `test_lesson_sketches.py` | funground's `04_knob.py`, `02_light.py`, `03_wire.py` run unchanged on a simulated Nano and see solved values |
| `test_examples.py` | every example runs and its bench solves |
| `test_random_circuits.py` | 500 random wirings of batteries, resistors, LEDs, diodes, switches, capacitors, knobs and light sensors: each solves (and obeys Kirchhoff's current law) or reports why; none raises |

**Tolerances are not loosened to pass.** Each comes from the spike's bars (written before the solver) or from a
stated cause (Newton's 1 µV stopping rule).

## In Play's Python (Pyodide)

The package is pure Python, so it must also pass in Pyodide. Spike FC-01 ran the 19 tests that need neither ngspice
nor funground inside Pyodide 314.0.8 in Node, with a ten-line stand-in for pytest (lekhagar
`funground-circuits/spikes/01_backend/work/in_pyodide.mjs`). It is not yet in CI.

## Pictures for the docs

```sh
FUNGROUND_HEADLESS=1 .venv/bin/python tools/screenshot.py examples/04_night_light.py docs/images/night_light.png 150 \
    "bench.frame_seconds = 1/60; c['LDR1'].lux = 2"
```

runs a sketch with no window, applies the setup code (the bench's clock fixed at 60 frames a second, a part changed)
and saves the last frame.

## CI

One job on every push that changes code, tests or examples (Windows, the maintainer's system; ngspice and the lesson
test skip there); a Linux job with ngspice and funground on pull requests to `main`. Path filters, timeouts and
cancel-in-progress as in all funground-hq repositories.
