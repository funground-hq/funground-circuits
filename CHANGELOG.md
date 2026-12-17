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
  `pin:D9` lands on the `~9` hole (`breadboard.board_picture`). The examples that reached main after it (14 to 42)
  have layouts made by rule (`tools/make_breadboard_layouts.py`): right, but not laid out as a person would.
- **Circuits over time** (FC-S-028, CIR-12): every capacitor's time constant is a line in `Result.assumptions()`,
  `time constant, C1: τ = R × C = …`, with R the resistance the capacitor actually sees (a divider halves it), and
  `Result.time_constants()` gives the numbers. The scope gets a **time base**: `Bench(..., scope_time_base=0.1)` is
  100 ms a division, ten across, with grid lines at fixed circuit times; on the shared clock a division is a whole
  number of steps. Lesson 14, *Smoothing PWM*, builds an RC filter (`examples/15_smoothing_pwm.py`).
- CIR-11 (the Nano) closed out against the Uno (FC-S-029): funground's board lessons and the frame-rate test now run on
  both boards, and PWM dimming is checked on both, with the same current.
- **Modules** (FC-S-042, CIR-5): the parts the catalogue's three biggest abilities still lacked. `c.relay(...)` (an
  SRD-05VDC-SL-C: a coil and latched contacts with its datasheet's pull-in and drop-out, Repath only) and
  `c.relay_module(...)` (with its transistor, resistor and diode); `c.motion_sensor(...)` (an HC-SR501 PIR, 3.3 V out);
  `c.sound_sensor(...)` (an LM393 module, open collector with a 10 kΩ pull-up); `c.soil_probe(...)`. Each has an honest
  record, an explanation, a bench card (hold to wave, hold to clap, a moisture slider) and an ngspice form. A relay's
  unused contact is not an open circuit. Lesson 21, "Modules"; `examples/24_modules.py`.
- **A DC motor** (FC-S-041, CIR-26): `c.motor(plus, minus)`, a simplified 130 motor (winding, back-EMF, inertia and
  friction), Repath only, its speed and current carried from run to run; `load_torque=` and `stalled=`. `explain()`
  gives its speed, back-EMF and stall current. In a circuit with a coil, a run's first 2 µs are stepped finely so a
  switch-off spike's height does not depend on how the run is cut. `instruments.capture()` records a fine trace.
  Lesson 20, "A motor kicks back", draws the switch-off with and without a flyback diode; `examples/23_motor.py`.
- **Coils over time** (FC-S-040, CIR-12 slice): `c.inductor(a, b, henries)`, Repath only, its current carried from
  run to run. Switched off without a diode, the spike is reported as an `over_voltage` problem with the simplified
  model's number and the voltage a real switch breaks down at (each transistor and diode now has its datasheet
  `max_volts`); with a flyback diode it is clamped to the supply plus a diode drop. In a circuit with a coil a pin
  changes level over 250 ns, about a small transistor's switch-off time.
- **Bigger loads** (FC-S-039, CIR-21 slice 2): `c.npn(..., model="2N2222")` (600 mA) and `model="TIP120"`, a
  Darlington (5 A, 2 W in free air) built from two of Repath's transistors with its own resistors and diode;
  `c.diode(..., model="1N4007")` (1 A). Each has a record naming its datasheet and what is not modelled. A plain diode
  across another part (a flyback diode) is no longer reported as `reversed`, and `explain()` says why it is there.
  Lesson 17 gains "Bigger loads"; `examples/22_big_loads.py`.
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
- **A 16×2 LCD on an I2C backpack** (FC-S-053): `c.lcd_backpack(vcc, gnd, sda, scl, address)`, a PCF8574 on the
  board's I2C master whose bytes set the LCD's pins, driving the HD44780 ported from Repath (the same
  `hd44780.py`, `a00.py` and `tools/repath/make_a00.py` as FC-S-052). `LiquidCrystal_I2C` is the library on a
  simulated board, with its waits as board time. Bytes are timed as on a 100 kHz bus. Example 35 scans the bus,
  shows a wrong address's NACK, then puts a DS3231's time on the LCD. Lesson 32.
- **A clock on I2C** (FC-S-043, CIR-5): `c.clock_module(...)`, a DS3231 module at address 0x68, register by register
  (the time in BCD from the circuit's own clock, 12-hour mode, its temperature, control and status); and the board's
  own I2C master, `board.i2c_write(address, data)` and `board.i2c_read(address, count, register)`, meaning what
  fg_link's `I2C W` and `I2C R` mean. A transfer is answered only with SDA and SCL on A4 and A5, the lines resting
  HIGH and the device powered; `board.i2c_problem` says why not. Lesson 22, "A clock on I2C"; `examples/25_clock.py`.
- **A weather station** (FC-S-046, CIR-5): `c.dht11(...)`, a DHT11 temperature and humidity sensor on a module, and
  `board.dht_read(pin)`, which asks it as Arduino's DHT libraries do and gives its five bytes (humidity, 0,
  temperature, 0, checksum). It keeps to its range, needs a second after power and between readings, and the board
  names why it did not answer in `dht_problem`. The bench shows its readings with a temperature slider. Lesson 25,
  "A weather station with a DHT11"; `examples/28_weather.py`.
- **A slotted optical sensor and pulse counting** (FC-S-050): `c.slot_sensor(vcc, gnd, out, slots,
  turns_per_second)`, a wheel turning in a beam, and `board.count_pulses(pin, edge)` / `pulses` / `stop_counting`,
  like `attachInterrupt` on pins 2 and 3. Edges are worked out from the wheel's position, so the count is exact at
  any step size. The bench draws the wheel with a speed slider. Example 32 and lesson 29 show an interrupt counting
  100 pulses a second that polling at 50 reads a second does not see at all.
- **A line sensor** (FC-S-051): `c.line_sensor(vcc, gnd, do, ao, over, trip)`, a TCRT5000 module with AO low
  over white and high over black, and DO decided by its knob. A part's `outputs_may_be_unused` terminals are not
  called open, so a module with AO left unwired is no problem. The bench card has a reflectance slider and draws
  the floor's shade. Example 33 and lesson 30 calibrate the knob and steer a robot along tape with two sensors.
- **Both ways, and how fast** (FC-S-048, CIR-5): `c.motor_driver(...)`, an L293D: two H-bridges with enables, its
  datasheet's drops at 0.6 A and 600 mA rating, and PWM on an enable followed piece by piece, so `analog_write` sets
  the share. Repath's steady answers now record each PWM pin's state, as the native solver's do. Lesson 27, "Both
  ways, and how fast: an L293D"; `examples/30_motor_driver.py`.
- **Turning by steps** (FC-S-049, CIR-5): `c.uln2003(...)`, a ULN2003's seven switches to GND, and `c.stepper(...)`,
  a 28BYJ-48 whose rotor follows its coils a half step at a time on the logic hook: 4096 half steps a shaft turn,
  2 ms between steps, and steps it misses counted when it is rushed. Bench cards show the ULN2003's LEDs and the
  rotor. Lesson 28, "Turning by steps"; `examples/31_stepper.py`.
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
  A chip's outputs are part of what starts a new run, so outputs it changes reach a circuit with a capacitor too
  (found by the integration check, #45).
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
- **The bench draws what the sketch just changed** (FC-S-057): a pin a sketch writes for the first time between
  `bench.update()` and `bench.draw()` adds a part, and `draw()` failed with "no net 'D13'" because it drew the answer
  `update()` kept. `draw()` now takes the circuit's answer as it is when it draws; the scope still samples in
  `update()`. Also fixed: the current arrow on the Uno's L-light buffer (one-ended, like a pin) crashed whenever pin 13
  was high.
- **A rotary encoder** (FC-S-054, QUAD): `c.rotary_encoder(vcc, gnd, clk, dt, sw)`, a KY-040-style module whose
  contacts close to GND in quadrature, four changes a click. `knob.turn(clicks)` turns it in the circuit's own time,
  and the board makes each change at its moment. `board.track_encoder(2, 3)` counts every change as the Encoder library
  does on interrupts (`encoder_read`, `encoder_write`, `encoder_missed`). The card on the bench turns it a click at a
  time and presses it. It has a record with every number traced, agrees with ngspice, and comes with example 36 and
  lesson 33 (which way it turns, and how polling too slowly counts backwards). Its firmware side is not there yet:
  fg_link has no command for an encoder (DEV-28).
- **DS18B20 temperature sensors on a 1-Wire bus** (FC-S-055, ONEW): `c.ds18b20(vdd, dq, gnd)`, many on one wire,
  each with its own address (family `28`, a CRC-8 that checks). Its datasheet's numbers throughout: 9 to 12 bits, up
  to 750 ms a conversion, 85 °C at power-up, and the datasheet's temperature bytes and power-up scratchpad, byte for
  byte. The board reads them as OneWire and DallasTemperature do: `onewire_search`, `ds18b20_request` (waiting or
  not), `ds18b20_read` (−127 with a reason if a sensor doesn't answer, as with no pull-up) and
  `ds18b20_resolution`. A bench card with a temperature slider, a traced record, ngspice agreement, example 37 and
  lesson 34. Its firmware side is not there yet: fg_link has no command for 1-Wire (DEV-28).
- **A touch plate made of foil** (FC-S-056, CAP): `c.touch_plate(pin)`, a 10 pF capacitor that grows by a body's
  100 pF while touched (typical numbers, said to be so). `board.capacitive_sense(send, receive, samples)` times it as
  the CapacitiveSensor library does: each edge is solved through in the circuit's own time, so the readings follow
  the RC formula (and ngspice), the pin's own input leak included. It gives −2 with a reason when there is no
  resistor. A bench card you hold to touch, a traced record, example 38 (a touch lamp) and lesson 35. Its firmware
  side is not there yet: fg_link has no command for touch sensing (DEV-28).
- **A four-digit seven-segment display, multiplexed** (FC-S-058, MUX): `circuits.FourDigitDisplay(c, pins=...)` adds
  32 segments (`Segment`, an LED with its own traced record) on twelve nets, common cathode or common anode. It
  follows the circuit's own time (`nano.advance` tells it how long each state lasted), and reads what the eye sees:
  `text()`, each segment's `glow`, the `refresh_hertz()` and whether it `flickers()` (under 60 times a second). A
  segment held backwards is normal here and not warned about; a digit pin sinking a whole digit is, by its own
  rating. One bench card for the display, example 39 (minutes and seconds) and lesson 36. Its firmware side is not
  there yet: fg_link has no command for driving a multiplexed display (DEV-28).
- **A ring of WS2812B colour pixels** (FC-S-059, NEO): `c.pixel_ring(vdd, din)` and `board.neopixel(pin, count)`,
  the Adafruit_NeoPixel library's calls (`set_pixel_color`, `fill`, `set_brightness` scaling as the library does,
  `show`). Whole frames: `show()` checks the ring is on the pin, VDD at least 3.5 V and a HIGH at DIN of 0.7 VDD, then
  sends 24 bits a pixel in green-red-blue order at 1.25 µs a bit and latches after 50 µs LOW, moving the board's time
  on by it. The ring draws 20 mA a colour at full from its supply, so a full-white ring of sixteen trips the USB
  supply's 500 mA. A traced record, a bench card drawing the ring's colours, example 40 and lesson 37. Its firmware
  side is not there yet: fg_link has no command for WS2812B pixels (DEV-28).
- **A card lock: an RC522 reader over SPI, and a servo** (FC-S-060, SPI): `c.card_reader(...)` is an MFRC522 at
  register level (registers, FIFO, CRC, timer) with MIFARE Classic cards that answer REQA, anticollision, SELECT and
  HLTA; `board.spi_transfer(ss, data)` reaches it, and `rfid.MFRC522` ports the Arduino library onto it. SPI checks
  the wiring, VCC, RST and that a HIGH arrives as HIGH each way; a 5 V HIGH on the 3.3 V chip's inputs is flagged
  against its VCC + 0.5 V limit. `board.servo(pin)` (the Servo library) drives `c.servo(plus, gnd, signal)`, the servo
  of FC-S-035, whose arm now turns at its own speed in the circuit's time, drawing more while it turns. Traced records, bench cards (click the reader to hold the
  next card), example 41 and lesson 38. Its firmware side is not there yet: fg_link has no command for SPI or servos
  (DEV-28).
- **An infrared remote: a VS1838B receiver and NEC codes** (FC-S-061, IR): `c.ir_receiver(out)` pulls OUT LOW for
  each burst from an aimed `infrared.Remote`, which sends NEC codes (leader, address, ~address, command, ~command,
  stop) and a repeat code every 108 ms while a button is held. `board.ir_receiver(pin)` decodes them as the IRremote
  library does (50 µs ticks, 25 % tolerance, a code whole after 5 ms of HIGH, `resume()` to listen again), and
  refuses, with the reason, a receiver that is unpowered or whose LOW or HIGH doesn't reach the pin. Traced record,
  a bench card (click it to press the remote's next button), example 42 and lesson 39. Its firmware side is not there
  yet: fg_link has no command for infrared (DEV-28).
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
- A test plan and harness for checking the simulated Uno against a real one (FC-S-027):
  `docs/developer/Real_Uno_Timing.md` and `tools/arduino/real_uno.py`. The real-board run is pending.
- An Arduino Uno sketch compiled with ArduinoCore-avr runs on the simulated chip with a circuit attached, and its
  `analogRead`, `delay` and `analogWrite` timings are checked against the datasheet and the core (FC-S-026). The build
  script, `tools/arduino/build_sketch.sh`, needs no Arduino IDE. No `funground_circuits` name changes.
- The Repath binding gains `send_serial` and `mcu_state`, as Repath's WebAssembly build has them: type into a simulated
  ATmega328P's serial port, and read what it printed, its notices and faults (FC-S-025). No `funground_circuits` name
  changes. Design note: `docs/developer/AVR_Device.md`.
- **fg_link on the simulated Uno** (FC-S-023, CIR-24): `plug_in(uno, firmware="fg_link")` answers funground's fg_link 2
  as the firmware does: pins, PWM, tones and servos as switching pins, WATCH, COUNT, STOP and the wire report. Every
  refusal is the firmware's own words; what needs parts the simulation lacks (PULSE, SHIFT, STEP, DHT, I2C) is refused
  in the same form and left out of CAPS. A two-way transcript keeps every line with the board's time.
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
