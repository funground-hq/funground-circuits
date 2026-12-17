# Changelog

## Unreleased

- **Circuits over time** (FC-S-028, CIR-12): every capacitor's time constant is a line in `Result.assumptions()`,
  `time constant, C1: τ = R × C = …`, with R the resistance the capacitor actually sees (a divider halves it), and
  `Result.time_constants()` gives the numbers. The scope gets a **time base**: `Bench(..., scope_time_base=0.1)` is
  100 ms a division, ten across, with grid lines at fixed circuit times; on the shared clock a division is a whole
  number of steps. Lesson 14, *Smoothing PWM*, builds an RC filter (`examples/15_smoothing_pwm.py`).
- CIR-11 (the Nano) closed out against the Uno (FC-S-029): funground's board lessons and the frame-rate test now run on
  both boards, and PWM dimming is checked on both, with the same current.
- **An Uno** (FC-S-021, CIR-22): `circuits.Uno(circuit)`, the same chip as the Nano on the bigger board. A0 to A5
  only, the same PWM pins, 5 V and 3.3 V, and the L light driven through a buffer that follows pin 13, as on the R3.
  Its headers are listed in order as printed on the board, and `uno_picture.wiring_svg` draws them with a lead from
  every pin a circuit uses to its parts. Lesson 12 moves the night light onto it. Reading an unwired pin now makes it
  an input that reads 0, on either board.
- **Checking a program** (FC-S-022, CIR-25): `checks.run(board, program, checks, seconds)` runs a program (a
  generator whose `yield` is `delay`, or a `loop(board, t)`) in the circuit's time and judges checks on pin levels,
  blink timing, PWM duty and currents, with events (the room goes dark, a button is pressed). The report names the
  first failed check and its time. Lesson 13 and `docs/reference/Checks.md`.
- **A case for the night light** (FC-S-020, the 3-day rung's days 2 and 3). `case.plan(circuit)` works out a tray,
  a lid and a USB slot from the parts list, as plain numbers: every hole is the part plus its tolerance plus a
  clearance, each with its reason, and every choice not in the circuit is an assumption line. Your caliper readings
  replace the nominal sizes. `case.make_solids(plan)` turns the plan into a tray, a lid and a test coupon to print,
  with funground-solid, through the new optional extra `case`. `examples/ladder/night_light_case.py` saves them as
  3MF files and a picture.
- **Find the fault** (FC-S-032, CIR-10): `faults.case(name)` gives a broken circuit (a dark LED, a broken wire, a
  dim LED), a story and a meters-only probe. `case.answer(part, fault, why)` says whether the part and kind of fault
  are right and whether the why quotes a reading the meters show (in the unit written, to the figures written).
  `case.explain()` shows the solver's own view after a right answer. Answers go into a `faults.Log` that prints and
  saves as JSON. Lesson 16 and `examples/17_find_the_fault.py`.
- **Lesson 11 checks itself** (FC-S-033, CIR-9): `tests/test_lesson_11.py` checks every reading lesson 11 promises,
  also in Pyodide; `tools/lesson11_run.py` drives its sketch on the drawn bench as a learner would (on desktop CI,
  Linux and Windows). Recorded runs in `docs/developer/runs/`. The lesson now says D9 gives 4.995 V, not 4.99 V.
- **Every part has a record** (FC-S-030, CIR-6): `part.record()`, `circuit.records()` and `circuit.card()` list
  each value with its unit and where it came from (your circuit, the board, or a default and its source), the
  model's assumptions with their numbers, the rating labelled `typical` or `datasheet`, and what is not known. Made
  of funground's honest model (ADR-014): funground's own when it ships `core_contracts`, a copy otherwise. Every
  number in every line is traced. Lesson 9 shows it.
- **Power and safety** (FC-S-031, CIR-13): a battery has a capacity (`mah=`, or typical for 1.5 to 9 V), shown in
  its record, or said to be unknown. `result.battery_life()` says how long it lasts at the circuit's draw, with its
  assumptions (steady draw, 80 % usable, no shelf loss) as labelled lines. A closed switch across a battery that has
  internal resistance is now solved and reported as a `short`, with the current. Lesson 15 and
  `examples/16_battery_life.py`.

## 0.1.0 (not yet on PyPI)

The first release of **funground-circuits**, circuits you can code with, and **funground-circuits-repath**, the
circuit simulator it uses on a computer. Publishing needs the maintainer's PyPI set-up (`docs/developer/Releasing.md`).

**For learners and hobbyists**

- Build a circuit in Python: resistors, switches and buttons, potentiometers, light sensors, batteries, diodes, LEDs
  and capacitors. Every number is solved by [Repath](https://github.com/Agustin-Delgado/repath) (MIT), never made
  up.
- A simulated Arduino Nano whose pins are part of the circuit: `write`, `analog_write` (PWM), `digital_read`,
  `analog_read`. funground's board lessons run on it unchanged.
- A live bench drawn with funground. LEDs glow with their solved current, every part has meters, switches click and
  knobs turn. There are arrows for which way each current flows, a voltmeter you can move between any two points, and
  a scope with a cursor and a marker for measuring time and voltage.
- Explanations made from the solved numbers, and warnings when a part is pushed past its rating, wired backwards or
  left open. When a part's limits are not known, it says so.
- Eleven lessons, from Ohm's law to measuring a capacitor's time constant, and nine example sketches.

**How true it is**

- Repath passed every reference-circuit check against ngspice (spike FC-02). The one known gap is PWM into a capacitor, where
  an average current can be a few per cent off (lesson 9; `docs/developer/Repath_Engine.md`).
- The project's own first solver stays as a reference: `FUNGROUND_CIRCUITS_ENGINE=native`.

**Install**

- `pip install funground-circuits`, which brings funground-circuits-repath; `pip install "funground-circuits[bench]"`
  adds funground to draw the bench.
- Wheels for Windows x64, macOS (Intel and Apple silicon), and Linux x86_64 and aarch64, for Python 3.10 and later
  (funground-circuits itself needs 3.11). No Rust is needed unless your platform has no wheel.

**Licences**

- Both packages are LGPL-2.1-only, as funground is (FC-D-001).
- Repath and the Rust crates built into the wheel keep their own licences. Their notices are in each wheel's
  `THIRD_PARTY_NOTICES.txt`.
