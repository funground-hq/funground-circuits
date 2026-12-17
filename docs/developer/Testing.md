# Testing

## Run them

```sh
python -m venv .venv
.venv/bin/python -m pip install maturin==1.16.0                   # Windows: .venv\Scripts\python
.venv/bin/maturin build --release --locked -m rust/funground_circuits_repath/Cargo.toml -o dist
.venv/bin/python -m pip install --no-index --find-links dist funground-circuits-repath
.venv/bin/python -m pip install -e ".[dev]"                        # depends on the Repath wheel just installed
.venv/bin/python -m pytest -q                                       # on Repath, the default
FUNGROUND_CIRCUITS_ENGINE=native .venv/bin/python -m pytest -q      # on the native reference
```

Both must pass before a push. Under Repath, two tests that count the native solver's own steps skip, and one is an
expected failure (`xfail(strict)`: PWM into a capacitor, Repath_Engine.md § Limits); a strict xfail that starts to
pass fails the run, so the mark comes off.

Optional layers switch on by themselves when their tool is there:

| Layer | Needs | Turns on |
|---|---|---|
| The reference circuits, board, document | nothing | always |
| Against ngspice | the `ngspice` program on the PATH (`apt install ngspice`) | `tests/test_ngspice.py` |
| The bench examples | funground (`pip install -e ".[bench]"`) | `tests/test_examples.py` |
| The night light's case as solids | funground-solid (`pip install -e ".[case]"`; until its release, from funground's `fs-scene-resources` branch, as CI does) | the solid half of `tests/test_case.py`, `tests/test_board_bodies.py` and `tests/test_board_case.py` (their plain-number halves always run) |
| The committed test firmware matches its C source | `avr-gcc` and `avr-libc` (`apt install gcc-avr avr-libc binutils-avr`; `tests/firmware/build.sh` rebuilds them) | the last test in `tests/test_avr_serial.py` |
| The committed Arduino sketch's `.hex` matches its source | the same, plus git and GitHub (`tools/arduino/build_sketch.sh` fetches the pinned ArduinoCore-avr once) | the last test in `tests/test_arduino_sketch.py` |
| fg_link's words, against its source | `FUNGROUND_EXAMPLES` as below (the checkout's `fg_link/fg_link/fg_link.ino`) | the last test in `tests/test_fg_link.py` (the rest always run) |
| funground's board lessons, unchanged | funground, and `FUNGROUND_EXAMPLES` set to a funground checkout's `examples/lessons/board` | `tests/test_lesson_sketches.py` |

## What each file holds

| File | Checks |
|---|---|
| `test_circuits.py` | R1–R8, the reference circuits: Ohm's law, two dividers with Kirchhoff's current law at every net, an LED on a pin, the LED reversed, no resistor (the warning cites the numbers), an open wire, a capacitor's time constant (and that the frame rate does not change it), a knob into the converter; a short and a missing ground reported; the document's round trip; explanations made from the numbers |
| `test_ngspice.py` | the same circuits in ngspice with the same models: within 0.1 % (DC), 1 % (over time) |
| `test_avr_serial.py` | Repath's simulated ATmega328P through the binding (FC-S-025): `mcu_state` reads `hi` the chip printed, with the byte spacing its baud rate gives; `send_serial` types `abc` and `bcd` comes back; pin 13 blinks into the circuit meanwhile, its period the same every time; the temperature sensor, not simulated, shows as a notice; unknown names answer `False` or `null` |
| `test_arduino_sketch.py` | an Arduino Uno sketch, compiled with the pinned ArduinoCore-avr, runs on the simulated chip with a circuit (FC-S-026): `analogRead` on four dividers within the datasheet's ±2; pin 13's 100 ms on and off; pin 9's PWM at 490.196 Hz and 128/255; one simulated second in under 5 s |
| `test_real_uno_harness.py` | the real-Uno comparison's harness (FC-S-027, `tools/arduino/real_uno.py`), with no board: a board doing exactly what the simulator does agrees; 0.3 % slow agrees and is named; 1 % slow differs on times but not duty; readings 4 counts off differ; a sigrok CSV is read; exit status 1 on a difference |
| `test_board.py` | line_link as the firmware speaks it; `LED 1` lights an LED on D13; `WIRE 1` sent by itself; a capacitor on A0 charging in the board's own time; `plug_in` |
| `test_lesson_sketches.py` | funground's `04_knob.py`, `02_light.py`, `03_wire.py` run unchanged on a simulated Nano and see solved values |
| `test_examples.py` | every example runs and its bench solves |
| `test_random_circuits.py` | 500 random wirings of batteries, resistors, LEDs, diodes, switches, capacitors, knobs and light sensors: each solves (and obeys Kirchhoff's current law) or reports why; none raises |

**Tolerances are not loosened to pass.** Each comes from the spike's bars (written before the solver) or from a
stated cause (Newton's 1 µV stopping rule).

## Tests in Pyodide (Play's Python)

funground's Play runs the package in Pyodide in the browser, with Repath as WebAssembly, so the tests also run there:
the same sources, in the same Python, under Node. A pass on CPython does not promise a pass in Pyodide.

```sh
tools/repath/build_wasm.sh            # Repath's WebAssembly, from third_party/repath (needs rustup and wasm-bindgen 0.2.126)
cd tools/pyodide
npm ci --ignore-scripts
npm test                              # on Repath
FUNGROUND_CIRCUITS_ENGINE=native npm test   # on the native reference
```

It takes a few seconds and prints one line per failure and a summary such as `25 passed, 0 failed, 0 skipped`. The
exit code is 1 if anything fails or if no test ran. In CI it is the `pyodide` job, on pull requests after the Windows job.

Pyodide has no pytest, so `tools/pyodide/run_tests.mjs` installs a small stand-in. It covers what the tests use:
`pytest.approx` for numbers, `pytest.raises` as a context manager, `mark.skipif`, `mark.xfail`, `mark.parametrize` and
the `monkeypatch` fixture (`setattr`, `setenv`, `delenv`). It does not cover other fixtures (a test that asks for one
is reported as a failure), `approx` on lists, or any plugin. It runs only
`test_circuits.py` and `test_board.py`, because the other files need ngspice, funground or a funground checkout, which
Pyodide does not have. If a new test in those two files needs more of pytest, extend the stand-in in the same change.

The Pyodide version is pinned exactly in `tools/pyodide/package.json` (314.0.8) and in its lock file. It must match the
version Play loads: when Play moves, move this pin with it.

## Lessons that check themselves

A lesson that promises readings has a test that checks them: `tests/test_lesson_11.py` checks every number lesson
11 gives, in plain Python, so it runs in Pyodide too. `tools/lesson11_run.py` drives the lesson's sketch on the drawn
bench as a learner would: it moves the mouse, clicks the voltmeter's card and the scope, pauses, and reads what the
bench shows. `tests/test_lesson_11_bench.py` runs it on desktop CI (Linux and Windows). Its recorded runs, with
pictures, are in [runs/](runs/): [desktop](runs/Lesson_11_desktop_run.md), [Pyodide](runs/Lesson_11_pyodide_run.md).
To record a new desktop run:

```
SDL_VIDEODRIVER=dummy python tools/lesson11_run.py --images docs/images --report docs/developer/runs/Lesson_11_desktop_run.md
```

## Pictures for the docs

```sh
FUNGROUND_HEADLESS=1 .venv/bin/python tools/screenshot.py examples/04_night_light.py docs/images/night_light.png 150 \
    "bench.frame_seconds = 1/60; c['LDR1'].lux = 2"
```

runs a sketch with no window, applies the setup code (the bench's clock fixed at 60 frames a second, a part changed)
and saves the last frame.

## CI

One job on every push that changes code, tests or examples: Windows (the maintainer's system), the Repath wheel built
from the vendored copy, and the suite on it (ngspice and the lesson test skip there). On pull requests to `main`:
Linux 3.11 and 3.14 on Repath and Linux 3.11 on the native reference, each with ngspice and funground; and Pyodide on
Repath's WebAssembly (built in the job), then on the native reference. Path filters, timeouts and
cancel-in-progress as in all funground-hq repositories.
