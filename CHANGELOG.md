# Changelog

## Unreleased

- **Words on an OLED** (FC-S-045, CIR-5): `c.oled(...)`, an SSD1306 128×64 OLED module at 0x3C (0x3D with `sa0`),
  command by command: the control byte, display and charge pump (it starts dark), the three addressing modes, column
  and page windows, invert, all-on and mirroring, with noise in its memory until a program clears it. `picture()`,
  `pixels()` and `lit(x, y)` show the screen, and the bench draws it pixel for pixel. Lesson 24, "Words on an OLED";
  `examples/27_oled.py`. The I2C trio (DS3231, MPU-6050, SSD1306) is complete.
- **Tilt on I2C** (FC-S-044, CIR-5): `c.mpu6050(...)`, an MPU-6050 module at 0x68 (0x69 with AD0), register by
  register: asleep at power-up, WHO_AM_I, full-scale settings, and gravity, temperature and turning as signed 16-bit
  readings from `pitch`, `roll` and `turn`. Noise, bias and drift are not modelled, and its record says so. Two
  devices at one address now both answer, with an open-drain read and a warning in `i2c_problem`. The DS3231 and the
  MPU-6050 share one I2C module base. Lesson 23, "Tilt with an MPU-6050"; `examples/26_tilt.py`.
- **A clock on I2C** (FC-S-043, CIR-5): `c.clock_module(...)`, a DS3231 module at address 0x68, register by register
  (the time in BCD from the circuit's own clock, 12-hour mode, its temperature, control and status); and the board's
  own I2C master, `board.i2c_write(address, data)` and `board.i2c_read(address, count, register)`, meaning what
  fg_link's `I2C W` and `I2C R` mean. A transfer is answered only with SDA and SCL on A4 and A5, the lines resting
  HIGH and the device powered; `board.i2c_problem` says why not. Lesson 22, "A clock on I2C"; `examples/25_clock.py`.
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
