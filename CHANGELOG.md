# Changelog

## Unreleased

- **A 16×2 character LCD** (FC-S-052): `c.lcd(rs, e, data, ...)` driven from a board's pins in 4-bit or 8-bit
  mode, with its controller ported from vendored Repath's HD44780 model (`hd44780.py`, its tests too) and its
  character ROM generated from Repath's table (`tools/repath/make_a00.py`). `LiquidCrystal(board, rs, e, d4..d7)`
  is Arduino's library on a simulated board, waiting as it does. The explanation names the three classic faults:
  contrast, never started (a row of boxes), and characters lost while it was busy. The bench draws the glass.
  The logic hook gains `see(circuit)` (as in #39): a part reads the circuit's time before it senses.
  Example 34, lesson 31.
- **Eight LEDs from three pins** (FC-S-047, CIR-5): `c.shift_register(...)`, a 74HC595 with its logic (shift, latch,
  output enable, clear, Q7S for chaining), and `board.shift_out(data, clock, value, bit_order)` as Arduino's
  `shiftOut`. Logic chips act on each solve, all together, so two chained chips shift as one. Each output is a switch
  to VCC or GND; its 70 mA total is checked, so eight bright LEDs are flagged. The bench shows its outputs as dots.
  Lesson 26, "Eight LEDs from three pins"; `examples/29_shift_register.py`.
- **An Uno** (FC-S-021, CIR-22): `circuits.Uno(circuit)`, the same chip as the Nano on the bigger board. A0 to A5
  only, the same PWM pins, 5 V and 3.3 V, and the L light driven through a buffer that follows pin 13, as on the R3.
  Its headers are listed in order as printed on the board, and `uno_picture.wiring_svg` draws them with a lead from
  every pin a circuit uses to its parts. Lesson 12 moves the night light onto it. Reading an unwired pin now makes it
  an input that reads 0, on either board.
- **Checking a program** (FC-S-022, CIR-25): `checks.run(board, program, checks, seconds)` runs a program (a
  generator whose `yield` is `delay`, or a `loop(board, t)`) in the circuit's time and judges checks on pin levels,
  blink timing, PWM duty and currents, with events (the room goes dark, a button is pressed). The report names the
  first failed check and its time. Lesson 13 and `docs/reference/Checks.md`.
- **Every part has a record** (FC-S-030, CIR-6): `part.record()`, `circuit.records()` and `circuit.card()` list
  each value with its unit and where it came from (your circuit, the board, or a default and its source), the
  model's assumptions with their numbers, the rating labelled `typical` or `datasheet`, and what is not known. Made
  of funground's honest model (ADR-014): funground's own when it ships `core_contracts`, a copy otherwise. Every
  number in every line is traced. Lesson 9 shows it.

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
