# Changelog

## Unreleased

- **A case for the night light** (FC-S-020, the 3-day rung's days 2 and 3). `case.plan(circuit)` works out a tray,
  a lid and a USB slot from the parts list, as plain numbers: every hole is the part plus its tolerance plus a
  clearance, each with its reason, and every choice not in the circuit is an assumption line. Your caliper readings
  replace the nominal sizes. `case.make_solids(plan)` turns the plan into a tray, a lid and a test coupon to print,
  with funground-solid, through the new optional extra `case`. `examples/ladder/night_light_case.py` saves them as
  3MF files and a picture.
- **An Uno and a 16×2 LCD as solids, on standoffs** (CIR-27, for the 3-week case project). `bodies.BOARDS` holds
  each board's outline, mounting holes and tall parts. Every number carries its label and source: the Uno's outline
  and holes are its official drawing's mils, and what no source gives (the LCD's sizes, the jacks, the pilot holes)
  says *typical*. `case.on_standoffs("uno")` stands a board on printed standoffs with its screws. `case.clashes()` and
  `case.mistakes()` list every overlap except a screw biting its own standoff, with the pattern from funground-solid's
  board_tray example. `examples/ladder/uno_and_lcd_on_standoffs.py` checks both boards and saves their standoffs.
- **A case for an Uno with a 16×2 LCD in its lid** (CIR-28). `case.board_case_plan()` sizes a base and a lid from
  `bodies.BOARDS`, with a clearance (default 0.2 mm, as funground-solid's fit test). It gives the LCD window in the
  lid, openings for the USB-B socket and the power jack, and room for jumper wires. `case.make_board_case(plan)` makes
  the solids. The check passes with no overlaps but the eight screws' bites (`case.mistakes(..., bites=plan.bites())`)
  and no plastic thinner than 1.6 mm (`plan.thinnest()`). `examples/ladder/uno_lcd_case.py` saves both parts as 3MF.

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
