# Changelog

## Unreleased

- **A 16×2 display on I2C, filled by a compiled sketch** (FC-S-038, CIR-5): `c.i2c_lcd(vcc, gnd, sda, scl,
  address=0x27)`, Repath only, with its backpack's 4.7 kΩ pull-ups and a record carrying each layer's fidelity. The
  provisional `firmware.run(circuit, hex, seconds)` runs a compiled Uno sketch on Repath's chip with the circuit
  attached and returns the display's screen as text (`run.lcd()`), the watched voltages and the chip's notices. Three
  I2C checks, with UM10204's numbers, join every result's problems: not on the bus (A4 and A5), pull-ups too weak
  (rise time against 1 µs) and too strong (under 1.53 kΩ together); a run adds `i2c_no_answer`. The bench draws the
  screen from its dots. The Repath binding gains `lcd_state`, as Repath's WebAssembly build has it. Lesson 19,
  `examples/21_hello_lcd.py`, `tests/firmware/arduino/hello_lcd.ino` and its hex.
- An Arduino Uno sketch compiled with ArduinoCore-avr runs on the simulated chip with a circuit attached, and its
  `analogRead`, `delay` and `analogWrite` timings are checked against the datasheet and the core (FC-S-026). The build
  script, `tools/arduino/build_sketch.sh`, needs no Arduino IDE. No `funground_circuits` name changes.
- The Repath binding gains `send_serial` and `mcu_state`, as Repath's WebAssembly build has them: type into a simulated
  ATmega328P's serial port, and read what it printed, its notices and faults (FC-S-025). No `funground_circuits` name
  changes. Design note: `docs/developer/AVR_Device.md`.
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
- **A transistor, a MOSFET and a regulator** (FC-S-034, CIR-21): `c.npn(collector, base, emitter)` (2N3904's SPICE
  numbers, `typical`), `c.nmos(drain, gate, source)` (2N7000-like, `simplified`) and `c.regulator(inp, gnd, out)`
  (7805-like, `simplified`, made of Repath's reference, op-amp and transistor), each with a record, a datasheet
  rating, a bench card and an explanation that says off, fully on or part-way on. A regulator below its dropout is a
  `dropout` problem; a gate joined to nothing is reported. The transistor and the MOSFET agree with ngspice to 2 mV.
  Repath only: the native engine refuses them by name. Lesson 17 switches five LEDs from one pin with each.
- **A piezo buzzer, a servo and a TMP36** (FC-S-035, CIR-5), the three parts that unlock the most projects in
  funground's catalogue of 55 (a tone: 9 projects; an analogue sensor: 12; a servo: 4). `c.piezo` with
  `board.tone` / `no_tone`; `c.servo` (a load of 10, 250 or 650 mA) with `board.servo_write`; `c.tmp36` (0.5 V and
  10 mV a degree, from an amplifier powered by its own supply). Each has a record; the explanations name the note, the
  angle and the temperature; a stalled servo on USB and a TMP36 below 2.7 V are reported. Lesson 18 and
  `examples/19_project_parts.py`: a thermometer with a dial and an alarm.
- **An HC-SR04 distance sensor** (FC-S-036, CIR-5; PULSE: 3 projects): `c.ultrasonic(vcc, trig, echo, gnd)` and
  `board.pulse_in(echo)`, which times the echo in µs as Arduino's `pulseIn` and moves the circuit's time on with it.
  It answers only a trig pulse of 10 µs or more and only on 4.5 V or more, so a sketch that forgets
  `delayMicroseconds(10)` gets 0, as on a real one. `examples/20_distance.py`; lesson 18 measures with it.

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
