# Changelog

## Unreleased

- **Physics' body on the servo** (CIR-30): `funground_circuits.body` adds up a body from blocks and small parts
  (mass, centre, inertia about the shaft); `c.servo(..., inertia_g_cm2=...)` carries a body's own inertia, and the
  world can tilt the foot under it (`upright_turn`). `c.mpu6050(..., on="ANKLE", at_mm=...)` rides on the servo's
  load: it leans and turns with it, feels its swing as well as gravity, and lags through its low-pass filter.
  `LeanFilter` takes the gyroscope's scale and keeps the lean's rate. `examples/44_stand_on_a_servo.py`: a PD
  controller at 30 decisions a second stands physics' body up from 10° and holds it within 1.7° on a foot rocking
  ±8°; how it differs from physics' figure is said at its top.
- **A servo with a load, and a lean** (CIR-29, for physics' one-servo stand-in): the servo's arm now turns in the
  board's time, as a small DC motor through gears (an SG90's 1.8 kgf·cm and 600 °/s), carrying `mass_g` at `arm_mm`
  (gravity and inertia), so it slows, stalls at 650 mA or is pushed back; its current follows its work (10 mA still,
  250 mA free, up to 650 mA). `c.mpu6050(..., noise=True, gyro_bias=..., seed=...)` adds the datasheet's noise
  (400 µg and 0.005 °/s per √Hz, over its low-pass filter's bandwidth) and a gyroscope bias.
  `funground_circuits.lean` is the sketch's side: a complementary filter with bias calibration.
  `examples/43_lean_servo.py` reads the lean and writes the servo 30 times a second: the shape of the sketch SIM-33
  turns into C. The bench draws the servo's arm where it is.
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
