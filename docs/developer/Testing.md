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

## Tests in Pyodide (Play's Python)

The package is pure Python, and funground's Play runs it in Pyodide in the browser, so the tests also run there:
the same sources, in the same Python, under Node. A pass on CPython does not promise a pass in Pyodide.

```sh
cd tools/pyodide
npm ci --ignore-scripts
npm test
```

It takes a few seconds and prints one line per failure and a summary such as `25 passed, 0 failed, 0 skipped`. The
exit code is 1 if anything fails or if no test ran. In CI it is the `pyodide` job, on pull requests after the Windows job.

Pyodide has no pytest, so `tools/pyodide/run_tests.mjs` installs a small stand-in. It covers what the tests use:
`pytest.approx` for numbers, `pytest.raises` as a context manager, `mark.skipif` and `mark.parametrize`. It does not
cover fixtures (a test that asks for one is reported as a failure), `approx` on lists, or any plugin. It runs only
`test_circuits.py` and `test_board.py`, because the other files need ngspice, funground or a funground checkout, which
Pyodide does not have. If a new test in those two files needs more of pytest, extend the stand-in in the same change.

The Pyodide version is pinned exactly in `tools/pyodide/package.json` (314.0.8) and in its lock file. It must match the
version Play loads: when Play moves, move this pin with it.

## Pictures for the docs

```sh
FUNGROUND_HEADLESS=1 .venv/bin/python tools/screenshot.py examples/04_night_light.py docs/images/night_light.png 150 \
    "bench.frame_seconds = 1/60; c['LDR1'].lux = 2"
```

runs a sketch with no window, applies the setup code (the bench's clock fixed at 60 frames a second, a part changed)
and saves the last frame.

## CI

One job on every push that changes code, tests or examples (Windows, the maintainer's system; ngspice and the lesson
test skip there); a Linux job with ngspice and funground, and a Pyodide job, on pull requests to `main`. Path filters, timeouts and
cancel-in-progress as in all funground-hq repositories.
