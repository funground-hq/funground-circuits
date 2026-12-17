# Changelog

## Unreleased

- **A breadboard view** (FC-S-004, slice 1): `breadboard.Layout(circuit)` keeps where each part's legs go on a
  half-size breadboard, in its own file beside the circuit document (`x.breadboard.json` next to `x.json`), keyed by
  part name. The circuit document and its schema do not change, and moving a part changes only the layout. A
  placement or wire that would join two legs the circuit does not join raises `PlacementError` and is not made.
  `breadboard.svg(layout, result)` draws it with the LEDs glowing as on the bench and a voltmeter panel. There are
  layouts for lessons 1 to 4 in `examples/breadboard/`, a learner page (`docs/learn/on_a_breadboard.md`) and a
  reference page (`docs/reference/Breadboard.md`).
- **The breadboard on the bench, live** (FC-S-004b): `Bench(..., breadboard=layout)` draws the parts on the
  breadboard instead of as cards, from the bench's own answer every frame. LEDs glow by the cards' formula, and a
  voltmeter panel reads every row in use. Point at a part to bring up its card (meters and controls) under the board.
  B switches between the breadboard and the cards. The SVG and the pane share their readings
  (`breadboard.meters`, `glow_of`, `led_lines`). Example: `examples/breadboard/night_light_bench.py`.
- **Every lesson on a breadboard, and the Uno as it is** (FC-S-004e): every lesson with a circuit now has a layout
  beside its document in `examples/breadboard/`, from 01 to 13, and each one is checked in `test_examples.py`. The
  Uno is drawn as the R3, at the breadboard's scale and with every header pin in its real position, so a wire to
  `pin:D9` lands on the `~9` hole (`breadboard.board_picture`).
- **Mistakes on purpose** (FC-S-004j): `layout.place(..., on_purpose=True)` and `layout.wire(..., on_purpose=True)`
  make a join the circuit does not have (an LED turned round, a resistor in one column, a wire across the rails),
  kept in the file under `"on_purpose"` and listed by `layout.mistakes()`. `place` and `wire` still refuse by
  default, and now also refuse two of the board's pins joined through wires (a short). The built run shows the
  consequence with the circuit's own problems (`reversed`, `open`, `over_rating`).
  `examples/breadboard/mistakes_on_purpose.py`; lesson 7 has a section on it.
- **Running the breadboard as built** (FC-S-004i): `breadboard.build(layout)` makes the circuit the breadboard
  really builds (each set of joined strips one net, parts not placed left out, legs not placed joined to nothing, a
  board's pins joined on the breadboard shorted). `checks.run(..., as_built=layout)` runs a program on it, and the
  report starts with how it differs from the document. A layout that matches gives identical answers (tested for
  every lesson, over time); an LED one column off really stays dark.
- **Checking a breadboard** (FC-S-004f): `checks.matches_circuit(layout)` and `checks.all_placed(layout)` (both:
  `*checks.breadboard(layout)`) run beside a program's checks in `checks.run`. A layout that does not match the
  circuit, is unfinished, is for another circuit, or cannot be read, is a failed check, never an exception. Its
  reasons are `outcome.lines`, printed by `outcome.explain()` and in the report. `layout.gaps()` now also reports a
  leg on a board pin's net that is not joined to that pin's strip.
- **An Uno** (FC-S-021, CIR-22): `circuits.Uno(circuit)`, the same chip as the Nano on the bigger board. A0 to A5
  only, the same PWM pins, 5 V and 3.3 V, and the L light driven through a buffer that follows pin 13, as on the R3.
  Its headers are listed in order as printed on the board, and `uno_picture.wiring_svg` draws them with a lead from
  every pin a circuit uses to its parts. Lesson 12 moves the night light onto it. Reading an unwired pin now makes it
  an input that reads 0, on either board.
- **Checking a program** (FC-S-022, CIR-25): `checks.run(board, program, checks, seconds)` runs a program (a
  generator whose `yield` is `delay`, or a `loop(board, t)`) in the circuit's time and judges checks on pin levels,
  blink timing, PWM duty and currents, with events (the room goes dark, a button is pressed). The report names the
  first failed check and its time. Lesson 13 and `docs/reference/Checks.md`.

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
