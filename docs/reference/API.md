# API reference

Everything `import funground_circuits as circuits` gives you. Names marked *(developer)* are for people building on
the package; a sketch does not need them.

Units are always volts (V), amps (A), ohms (Ω), farads (F), watts (W), seconds and lux. Nets are strings; `"GND"`
(or `"0"`) is 0 V.

## Circuit

`circuits.Circuit(name="circuit")`: an empty circuit.

### Adding parts

Each helper adds a part, gives it a name if you leave `name` out (`R1`, `LED1`, ...) and returns it. The arguments
before the values are the nets its ends join, in order.

| Call | Ends, in order | Values |
|---|---|---|
| `c.resistor(a, b, ohms, name=None)` | a, b | `ohms` |
| `c.led(anode, cathode, color="red", forward_volts=None, name=None)` | anode (+, long leg), cathode (−, flat side) | `color`: red, orange, yellow, green, blue, white. `forward_volts`: the drop at 10 mA, if your LED's data sheet differs from the colour's usual value. Change `c["LED1"].forward_volts` later and it is fitted again. |
| `c.diode(anode, cathode, name=None)` | anode, cathode | a 1N4148-like small-signal diode |
| `c.battery(plus, minus, volts, ohms=0.0, name=None, mah=None)` | plus, minus | `volts`; `ohms` its internal resistance (0: ideal); `mah` its capacity (None: typical for its voltage, if any: [Parts_and_Models.md](Parts_and_Models.md#battery-voltage-source--ideal)) |
| `c.diode(anode, cathode, model="1N4148", name=None)` | anode, cathode | a small-signal diode; `model="1N4007"`: a 1 A rectifier, the flyback diode across a coil |
| `c.battery(plus, minus, volts, ohms=0.0, name=None)` | plus, minus | `volts`; `ohms` its internal resistance (0: ideal) |
| `c.switch(a, b, closed=False, name=None, bounce_ms=0.0, seed=0)` | a, b | `closed`; `bounce_ms` above 0 makes its contact bounce for that long after each change (FC-S-063) |
| `c.button(a, b, name=None, bounce_ms=0.0, seed=0)` | a, b | a switch that is closed only while held on the bench; `bounce_ms=5` is a typical bouncing one. `part.contact` is what its contact does now, `part.bouncing` whether it still is, `part.closed` what the hand did. The board's `advance` stops at each break and make, so a chip on it sees each one |
| `c.potentiometer(a, wiper, b, ohms=10000, turn=0.5, name=None)` | end a, wiper, end b | `turn`: 0 puts the wiper at b, 1 at a |
| `c.light_sensor(a, b, lux=300.0, name=None)` | a, b | `lux`: the light on it |
| `c.mpu6050(vcc, gnd, sda, scl, pitch=0.0, roll=0.0, ad0=False, name=None)` | VCC, GND, SDA, SCL | an MPU-6050 motion sensor module (`IMU1`, ...), a GY-521, at I2C address 0x68 (0x69 with `ad0`), asleep at first; tilt it with `pitch` and `roll` (degrees), turn it with `part.turn = (x, y, z)` (degrees a second); `celsius` sets its temperature |
| `c.oled(vcc, gnd, sda, scl, sa0=False, name=None)` | VCC, GND, SDA, SCL | an SSD1306 128×64 OLED display module (`OLED1`, ...) at I2C address 0x3C (0x3D with `sa0`), dark at first; `part.picture()` gives the screen as 64 lines of `#` and `.`, `part.pixels()` as booleans, `part.lit(x, y)` one pixel; `part.dark` says why nothing shows |
| `c.clock_module(vcc, gnd, sda, scl, time="2026-01-01 00:00:00", name=None)` | VCC, GND, SDA, SCL | a DS3231 clock module (`RTC1`, ...) at I2C address 0x68, holding `time` now; its 4.7 kΩ pull-ups on SDA and SCL; read and set it with the board's `i2c_read` and `i2c_write`. `part.now(circuit.time)` gives its `datetime` and day-of-week register; `celsius` sets the temperature it reports |
| `c.lcd_backpack(vcc, gnd, sda, scl, address=0x27, contrast=0.85, name=None)` | VCC, GND, SDA, SCL | a 16×2 LCD with an I2C backpack (a PCF8574) at `address` (0x27, or 0x3F for the PCF8574A). Each byte written sets P0 RS, P1 R/W, P2 E, P3 backlight, P4–P7 D4–D7. `contrast` is its trimmer. `part.text()`, `part.screen()`, `part.controller` (the HD44780: `ignored` counts what came while it was busy), `part.port`, `part.backlight` |
| `c.dht11(vcc, data, gnd, celsius=22.0, humidity=45.0, module=True, name=None)` | VCC, DATA, GND | a DHT11 temperature and humidity sensor (`DHT1`, ...), on a module with a 10 kΩ pull-up on DATA (`module=False`: the bare sensor); powered from the circuit's time now. Read it with `board.dht_read(pin)` |
| `c.slot_sensor(vcc, gnd, out, slots=20, turns_per_second=0.0, name=None)` | vcc, gnd, out | `turns_per_second` (negative turns backwards), `phase`, `blocked`: OUT is HIGH while the beam is blocked, LOW through a slot |
| `c.line_sensor(vcc, gnd, do, ao=None, over="white", trip=0.5, name=None)` | vcc, gnd, do, ao | `over` ("white" or "black") or `reflectance` (0 to 1), `trip` (its knob, a share of VCC): DO is LOW over white, HIGH over black; AO is low over white |
| `c.motor_driver(vcc1, vcc2, gnd, en12, a1, a2, y1, y2, en34="GND", a3="GND", a4="GND", y3=None, y4=None, name=None)` | VCC1, VCC2, GND, EN12, EN34, 1A–4A, 1Y–4Y | an L293D (`U1`, ...): VCC1 its logic's 5 V, VCC2 the motors' supply; the second pair's inputs tied to GND and outputs unwired unless given. `part.outputs()` is Y1 to Y4 as `"H"`, `"L"` or `"-"` (let go); a PWM pin on an input is followed as it switches |
| `c.uln2003(gnd, com, inputs, outputs, name=None)` | GND, COM, IN1–IN7, OUT1–OUT7 | a ULN2003 (`U1`, ...): an input HIGH joins its output to GND. `inputs` and `outputs` are lists of up to seven nets; inputs left out are tied to GND, outputs left out unwired. `part.on()` says which are on |
| `c.stepper(common, a, b, c, d, name=None)` | red common, coils A–D | a 28BYJ-48 stepper (`M1`, ...). `part.position` counts half steps, `part.degrees` its shaft's angle (4096 half steps a turn), `part.missed` the steps it lost |
| `c.shift_register(vcc, gnd, ser, srclk, rclk, q, oe="GND", srclr=None, q7s=None, name=None)` | VCC, GND, SER, SRCLK, RCLK, OE, SRCLR, Q0–Q7, Q7S | a 74HC595 (`U1`, ...); `q` is the nets of Q0 to Q7 (None or missing: left unwired); SRCLR is tied to VCC unless given. `part.outputs` is Q7 to Q0 as text (`-` while OE lets them go), `part.shift` and `part.storage` its two registers |
| `c.gates(chip, vcc, gnd, gates, name=None)` | VCC, GND, 1A, 1B, 1Y … 4A, 4B, 4Y | a 74HC00 (NAND), 74HC08 (AND), 74HC32 (OR) or 74HC86 (XOR) (`U1`, ...), `chip` its name, e.g. `"74hc08"`; `gates` is up to four `(a, b, y)` nets, gate 1 first. A gate left out has its inputs tied to GND and its output unwired. `part.bit("1y")` is an output (1, 0, or None let go), `part.lines` all four as text, `part.gate` `"AND"` and so on (CIR-14) |
| `c.schmitt(vcc, gnd, inverters, name=None)` | VCC, GND, 1A–6A, 1Y–6Y | a 74HC14 (`U1`, ...): six inverters with Schmitt-trigger inputs, HIGH above 0.53 × VCC and LOW below 0.31 × VCC, kept in between. `inverters` is up to six `(a, y)` nets; one left out has its input tied to GND. `part.thresholds` is the two shares (FC-S-063) |
| `c.flip_flops(vcc, gnd, flops, name=None)` | VCC, GND, 1D, 1CP, 1S̄D, 1R̄D, 2D … 2R̄D, 1Q, 1Q̄, 2Q, 2Q̄ | a 74HC74 (`U1`, ...): two D flip-flops; `flops` is up to two dicts of nets, `d`, `cp` (the clock), `q`, and if wanted `qn` (Q̄), `sd` (set, LOW sets), `rd` (reset, LOW resets). Set and reset are tied to VCC unless given; a flip-flop left out has D and CP tied to GND. `part.held(1)` is what flip-flop 1 holds (CIR-14) |
| `c.counter(vcc, gnd, cp, q, mr=None, second=None, name=None)` | VCC, GND, 1CP̄, 1MR, 2CP̄, 2MR, 1Q0–1Q3, 2Q0–2Q3 | a 74HC393 (`U1`, ...): two 4-bit counters, each counting the falls of its clock. `q` is the first's Q0 (1s) to Q3 nets (None: unwired); `mr` its reset (HIGH holds it at 0), tied to GND unless given; `second` the other's `(cp, q, mr)`. `part.count(1)` is the first's count, 0 to 15 (CIR-14) |
| `c.decoder(vcc, gnd, d, segments, le=None, bl=None, lt=None, name=None)` | VCC, GND, D0–D3, LE, B̄L, L̄T, a–g | a 74HC4511 (`U1`, ...): D0 (1s) to D3 in, segments a to g out (a dict or a list of seven nets). LE tied to GND (let the number through), B̄L and L̄T to VCC unless given. 10 to 15 show nothing; its 6 has no top bar and its 9 no bottom one. `part.number` is the number it holds, `part.lit` the segments it lights (CIR-14) |
| `c.lcd(rs, e, data, vss="GND", vdd="5V", vo="GND", rw="GND", backlight=("5V", "GND"), name=None)` | VSS, VDD, VO, RS, RW, E, D0–D7 | a 16×2 character LCD (`LCD1`, ...). `data` is D4–D7's nets (4-bit) or D0–D7's (8-bit). `backlight` adds a blue LED behind 100 Ω (`LCD1 backlight`, `LCD1 R8`), or None. `part.text()` is its two lines as a person could read them, `part.screen()` its dots, `part.contrast()` (lit, unlit) from VDD − VO, `part.controller` the HD44780 (`ignored` counts what came while it was busy) |
| `c.capacitor(a, b, farads, start_volts=0.0, name=None)` | a, b | `farads`; `start_volts` its charge at the start |
| `c.inductor(a, b, henries, start_amps=0.0, name=None)` | a, b | a coil (`L1`, ...): a wire when steady; over time its current (`part.amps`) is carried from run to run; Repath only |
| `c.motor(plus, minus, load_torque=0.0, stalled=False, name=None)` | plus, minus | a 130 DC motor (`M1`, ...), simplified: its speed (`part.speed`, rad/s) and current (`part.amps`) carried from run to run; `load_torque` in N·m; `stalled=True` holds the shaft; reads `rpm` and `back_emf`; Repath only |
| `c.relay(coil_a, coil_b, com, no, nc, name=None)` | coil a, coil b, COM, NO, NC | a 5 V relay (`K1`, ...), SRD-05VDC-SL-C: 70 Ω coil; COM joins NO from 3.75 V across the coil until it falls to 0.5 V, else NC; `part.energised`; reads `energised` and `contact_amps`; Repath only |
| `c.relay_module(vcc, gnd, signal, com, no, nc, name=None)` | VCC, GND, IN, COM, NO, NC | a one-channel relay module: the relay `K1` with `QK1` (2N3904), `RK1` (1 kΩ) and `DK1` (1N4148) across its coil, on nets `K1_coil` and `K1_base`; HIGH on IN throws it; returns the relay; Repath only |
| `c.motion_sensor(vcc, out, gnd, motion=False, name=None)` | VCC, OUT, GND | a PIR module (`PIR1`, ...), HC-SR501: OUT 3.3 V while `motion`, else 0 V, behind 1 kΩ; reads `out` and `active` |
| `c.sound_sensor(vcc, out, gnd, loud=False, low_when_loud=True, name=None)` | VCC, OUT, GND | an LM393 sound module (`MIC1`, ...): a 10 kΩ pull-up on OUT, pulled to GND while `loud` (or while quiet, with `low_when_loud=False`) |
| `c.soil_probe(a, b, moisture=0.5, name=None)` | a, b | a soil moisture probe (`S1`, ...): 1 MΩ dry (`moisture` 0) to 5 kΩ in water (1), even on a log scale |
| `c.npn(collector, base, emitter, model="2N3904", name=None)` | collector, base, emitter | an NPN transistor (`Q1`, ...): `"2N3904"` (200 mA), `"2N2222"` (600 mA) or `"TIP120"`, a Darlington (5 A); Repath only |
| `c.nmos(drain, gate, source, threshold=2.1, name=None)` | drain, gate, source | a 2N7000-like N-channel MOSFET (`M1`, ...); Repath only |
| `c.regulator(inp, gnd, out, volts=5.0, name=None)` | in, gnd, out | a 7805-like linear regulator (`U1`, ...); Repath only |
| `c.piezo(a, b, farads=20e-9, name=None)` | a, b | a passive piezo buzzer (`PZ1`, ...); play it with `board.tone` |
| `c.servo(plus, gnd, signal, load="moving", angle=90.0, name=None)` | plus (red), gnd (brown), signal (orange) | an SG90-like servo as a load: `load` is idle, moving or stalled; `.angle` where its arm is, turning as time goes on; Repath only |
| `c.tmp36(vs, out, gnd, celsius=25.0, name=None)` | vs, out, gnd | a TMP36 temperature sensor (`TEMP1`, ...); Repath only |
| `c.ultrasonic(vcc, trig, echo, gnd, distance_cm=100.0, name=None)` | vcc, trig, echo, gnd | an HC-SR04 distance sensor (`US1`, ...); `None` means nothing in range; Repath only |
| `c.i2c_lcd(vcc, gnd, sda, scl, address=0x27, pullups=True, name=None)` | vcc, gnd, sda, scl | a 16×2 display on an I2C backpack (`LCD1`, ...), with its own 4.7 kΩ pull-ups unless `pullups=False`; a compiled sketch fills it (`firmware.run`); Repath only |
| `c.rotary_encoder(vcc, gnd, clk, dt, sw, name=None)` | VCC, GND, CLK (A), DT (B), SW (push) | a rotary encoder module (`K1`...): `.turn(clicks, seconds=None)` turns it in the circuit's time, `.pressed` pushes the knob, `.clicks` and `.steps` say where it is |
| `c.ds18b20(vdd, dq, gnd, celsius=22.0, module=False, name=None)` | VDD, DQ, GND | a DS18B20 temperature sensor (`T1`...). Many can share one DQ, with one 4.7 kΩ pull-up to VDD (`module=True`: a breakout board that has one) |
| `c.touch_plate(plate, gnd="GND", touched=False, name=None)` | plate, GND | a foil touch plate (`F1`...): 10 pF, 110 pF while `.touched`. Join its pin to another through 1 MΩ or more |
| `c.pixel_ring(vdd, din, gnd="GND", count=16, name=None)` | VDD, DIN, GND | a ring of WS2812B colour pixels (`RING1`...); `.pixels` its latched colours. Drive it with `nano.neopixel(pin, count)` |
| `c.card_reader(sda, sck, mosi, miso, rst, vcc="3V3", gnd="GND", uids="DEADBEEF", name=None)` | VCC, GND, SDA, SCK, MOSI, MISO, RST | an RC522 module (`RFID1`...); `.hold(card)` puts a card on it (an index, a UID in hex, or None) |
| `c.ir_receiver(out, vcc="5V", gnd="GND", name=None)` | OUT, GND, VCC | a VS1838B infrared receiver (`IR1`...); `.active` while a burst arrives |
| `c.add(part, *nets)` *(developer)* | | any `Part` object |

```python
c = circuits.Circuit("divider")
c.battery("p", "GND", volts=9)
c.resistor("p", "m", 1000)
c.resistor("m", "GND", 2000)
```

### Changing and reading parts

| | |
|---|---|
| `c["R1"]` | the part called R1; change its values directly: `c["R1"].ohms = 470`, `c["S1"].closed = True`, `c["POT1"].turn = 0.8`, `c["LDR1"].lux = 5` |
| `c.remove("R1")` | take a part out |
| `c.nets` | every net name, in the order first used |
| `c.parts` | the parts, in the order added |
| `c.time` | the circuit's own clock, in seconds |
| `c.board` | the `Nano` or `Uno` wired in, or None |
| `c.records(board=False)` | every part's record (below); the board's own parts too with `board=True` |
| `c.card(board=False)` | the records as text, to `print`: each value, where it came from, and what is not known |
| `c["R1"].record()` | one part's record: a `Record` with `.name`, `.kind`, `.fidelity`, `.values` (honest `Value`s: name, value and unit as shown, `source`, `si`), `.lines` (`Assumption`s, each labelled `ideal`, `simplified`, `typical` or `datasheet`), `.unknowns` (`Explanation`s of kind `unknown`), `.untraced()` (`[]`: every number is one of its values) and `str(record)`. See [Parts_and_Models.md](Parts_and_Models.md#every-part-s-record) |

### Solving

| | Returns |
|---|---|
| `c.solve()` | a `Result` for the steady state: what the meters settle on. Capacitors are open gaps. |
| `c.run(seconds, step=None)` | a `Result` after moving the circuit's time on by `seconds`. The steps are chosen from the circuit: short while things change fast, one a frame once settled ([Time_Steps.md](../developer/Time_Steps.md)). Give `step` for equal steps of that size. Capacitors charge. With no capacitor it is the same as `solve()`. |
| `c.now()` | a `Result` for this instant, without moving time: capacitors keep the charge they have. This is what a board's `digital_read` and `analog_read` use. With no capacitor it is the same as `solve()`. |

`c.revision` counts parts added and removed. A `Nano` compares it with the revision it last solved, so
`nano.result` is never stale after you add a part. `Solution.v(net)` raises `KeyError` for a net it does not know
(one added after that solve), instead of quietly reading 0.

### Saving

| | |
|---|---|
| `c.to_dict()` | the circuit as plain data (JSON-ready), schema `funground-circuits/1` |
| `circuits.Circuit.from_dict(data)` | a circuit from that data; a saved board is wired in again |

Format: [Circuit_Document.md](Circuit_Document.md).

## Result

What `solve()` and `run()` return.

| | |
|---|---|
| `r.ok` | True when the circuit was solved; False when a problem stopped it (then only `problems` is useful) |
| `r.v(net)` | the voltage at a net, from GND |
| `r.volts(a, b="GND")` | a voltmeter between two nets (an ideal one: it takes no current) |
| `r.amps(name)` | an ammeter in series with a part (an ideal one: no resistance) |
| `r.part(name)` | a dict: `volts` across, `amps` through, `watts` used; and `wiper_volts` for a knob, `ohms` for a light sensor |
| `r.flow(name)` | which way the current through a part flows: a `Flow` with `.amps` (never negative), `.source` and `.to` (net names; `"the board"` for a pin's other side; both None when under 1 nA flows), and `str(flow)`, a sentence |
| `r.explain(name)` | one or two sentences about a part, made from the solved numbers; it ends by saying so when no rating is known for the part |
| `r.problems` | a list of `Problem`; each has `.kind`, `.part` (a part or net name, or None) and `str(problem)`, the message |
| `r.assumptions()` | one line per kind of part: every simplification behind the numbers; then one per capacitor, its time constant (`time constant, C1: τ = R × C = 10 kΩ × 100 µF = 1 s. …`) |
| `r.time_constants()` | each capacitor's time constant: `TimeConstant(capacitor, farads, ohms, seconds, left_out)`. `ohms` is what the capacitor sees with every source held still (an output pin counts its 25 Ω); `inf` when nothing charges it. `left_out` names diodes and LEDs on its nets, which are not counted |
| `r.assumptions()` | one line per kind of part: every simplification behind the numbers |
| `r.battery_life(name=None)` | how long a battery lasts at this draw (the only battery when `name` is None): a `BatteryLife` with `.hours` (None when the capacity is not known or nothing is drawn), `.amps`, `.mah`, `.usable`, `.explanation` (an honest `Explanation`), `.assumptions` (labelled honest `Assumption`s), and `str()` to print. Lesson 15 |
| `r.table()` | every part's volts, amps and watts, and the problems, as text to `print`; a last `?` line names your parts that have no known rating |
| `r.solution` *(developer)* | the raw solution: `.voltages`, `.time`, `.step`, `.iterations` |

Problem kinds: `no_ground`, `short`, `open`, `floating`, `reversed`, `over_rating`, `over_voltage`, `singular`, `no_convergence`
Problem kinds: `no_ground`, `short`, `open`, `floating`, `reversed`, `over_rating`, `singular`, `no_convergence`, `logic_not_settling` (a logic chip's outputs still changing after `LOGIC_ROUNDS`, 10, solves in a row: an output wired back to an input)
(meanings in [Architecture.md § 5](../developer/Architecture.md#5-diagnostics-and-explanations)).

## Nano

`circuits.Nano(circuit=None, onboard_led=True, step=None)`: a simulated Arduino Nano wired into `circuit` (a new one
if None). Nets named `D2`…`D13`, `A0`…`A7`, `5V`, `3V3` and `GND` are its pins. It adds its 5V and 3V3 supplies and,
with `onboard_led`, the L light on D13.

| | |
|---|---|
| `nano.write(pin, level)` | make a pin an output, HIGH (1) or LOW (0); solves at once. `pin` is `9`, `"9"` or `"D9"` |
| `nano.analog_write(pin, value)` | PWM, as Arduino's `analogWrite`: HIGH for value/255 of each period, 0 to 255, on pins 3, 5, 6, 9, 10, 11 (any other is a `ValueError`). 0 is LOW and 255 HIGH; `write` stops it. Every `Result` is then an average over the switching ([PWM.md](../developer/PWM.md)) |
| `nano.tone(pin, hertz)` / `nano.no_tone(pin)` | A square wave, HIGH half of each period, as Arduino's `tone`: any digital pin, 31 Hz and up. For a piezo buzzer. `no_tone` leaves the pin LOW |
| `nano.servo_write(pin, degrees)` | Servo pulses, as Arduino's `Servo.write`: 50 Hz, 544 µs for 0° to 2400 µs for 180°. A servo on that pin reports the angle |
| `nano.pulse_in(pin, level=1, timeout=1.0)` | How long the pin stays HIGH, in µs, as Arduino's `pulseIn`: an HC-SR04's echo, after a trig pulse of 10 µs or more. Moves the circuit's time on by the echo; 0 after `timeout` when nothing answers |
| `nano.mode(pin, mode)` | `"input"`, `"input_pullup"` or `"output"` |
| `nano.digital_read(pin)` | 1 or 0 from the pin's voltage (thresholds 3.0 V and 1.5 V; in between, the last reading) |
| `nano.analog_read(pin)` | 0 to 1023 from the pin's voltage (10 bits, 5 V reference) |
| `nano.dht_read(pin)` | read a DHT11 whose DATA is on `pin`, as Arduino's DHT libraries do (18 ms start signal, then its answer; 23 ms of circuit time): five numbers, humidity, 0, temperature, 0, checksum, or None with the reason in `nano.dht_problem`. The pin is left an input with its pull-up |
| `nano.count_pulses(pin, edge="FALLING")` | like `attachInterrupt`: count every `"FALLING"`, `"RISING"` or `"CHANGE"` edge on pin 2 or 3 from now on, however fast (a slotted sensor's edges are exact between steps) |
| `nano.pulses(pin)` | the count so far |
| `nano.stop_counting(pin)` | like `detachInterrupt`; returns the count |
| `LiquidCrystal(board, rs, e, d4, d5, d6, d7)` | Arduino's LiquidCrystal on a simulated board: `begin(16, 2)`, `print(text_or_number)`, `write(code)`, `set_cursor(column, row)`, `clear()`, `home()`, `display()`/`no_display()`, `cursor()`/`no_cursor()`, `blink()`/`no_blink()`, `scroll_display_left()`/`right()`, `left_to_right()`/`right_to_left()`, `autoscroll()`/`no_autoscroll()`, `create_char(n, rows)`, `command(byte)`. It moves the pins as the library does and lets the board's time pass for each of its waits. Give 8 data pins for 8-bit mode |
| `nano.shift_out(data, clock, value, bit_order="MSBFIRST")` | as Arduino's `shiftOut`: for each of the 8 bits, write `data`, then `clock` HIGH, then LOW. `"LSBFIRST"` sends bit 0 first |
| `nano.volts(net)` | the voltage at any net now |
| `nano.advance(seconds)` | move the circuit's time on (capacitors charge; a turning encoder makes each change at its moment) |
| `LiquidCrystal_I2C(board, address=0x27, columns=16, rows=2)` | the LiquidCrystal_I2C library on a simulated board (`from funground_circuits.liquid_crystal_i2c import LiquidCrystal_I2C`): `init()` or `begin(16, 2)`, `backlight()`, `no_backlight()`, and every call `LiquidCrystal` has (`print`, `set_cursor`, `clear`, `create_char`, ...). Each half byte is three I2C writes, with the library's waits as board time. `acknowledged` turns False if a write had no answer (`board.i2c_problem` says why) |
| `nano.i2c_write(address, data)` | an I2C write to the device at `address`, as fg_link's `I2C W` and Arduino's `Wire`: for a device with registers, the first byte is the register to start at. True if acknowledged. A4 and A5 become pulled-up inputs, as `Wire.begin()` makes them |
| `nano.i2c_read(address, count, register=None)` | `count` bytes from `address`, from `register` if given (written first), as fg_link's `I2C R`; None if nothing answered |
| `nano.i2c_problem` | why the last I2C transfer got no answer, in words: no device at the address, its SDA and SCL not on A4 and A5, a line not resting HIGH (naming an unpowered module whose pull-ups drag it down), or the device not powered; or, when two devices share the address and both answered, that their answers were mixed |
| `nano.track_encoder(clk, dt)` | count a rotary encoder's every change from now, as the Encoder library does on interrupts: +1 a change clockwise, 4 a click. Only pins 2 and 3 |
| `nano.encoder_read(clk)` / `nano.encoder_write(clk, count=0)` | the count, as `knob.read()`; set it, as `knob.write(0)` |
| `nano.encoder_missed(clk)` | changes that came too fast to tell which way (0 on interrupts, as here) |
| `nano.onewire_search(pin)` | the addresses of the DS18B20s that answer on a pin, in the 1-Wire search's order (`"28 A0 80 ..."`) |
| `nano.ds18b20_request(pin, wait=True)` | every DS18B20 on the pin measures, as `sensors.requestTemperatures()`; with `wait` the time moves on until they are done (up to 750 ms). Returns the seconds a conversion takes |
| `nano.ds18b20_read(pin, which=0)` | one sensor's last conversion in °C (`which`: its place in the search, or its address), 85 °C before the first; 12 ms of circuit time. `-127.0` (`parts.DEVICE_DISCONNECTED_C`) if it does not answer, with the reason in `nano.onewire_problem` |
| `nano.ds18b20_resolution(pin, bits, which=None)` | 9 to 12 bits, for one sensor or all |
| `nano.capacitive_sense(send, receive, samples=30)` | as `cs.capacitiveSensorRaw(samples)`: microseconds for a resistor from `send` to charge `receive` (a touch plate) to HIGH and let it fall to LOW, added up over the samples; the board's time moves on by them. Bigger: touched. `-2` (the library's timeout, 2 s) with the reason in `nano.touch_problem` |
| `nano.neopixel(pin, count)` | a strip of WS2812B pixels on `pin`, as `Adafruit_NeoPixel strip(count, pin)`: `set_pixel_color(n, r, g, b)` or `(n, packed)`, `fill(color, first, count)`, `clear()`, `set_brightness(0..255)`, `color(r, g, b)`, `color_hsv(hue)`, `get_pixel_color(n)`, `num_pixels()`. `show()` checks the wiring and voltages, sends the frame (green, red, blue; `strip.frame`), latches it and moves the board's time on by it (`strip.last_show_seconds`); `False` with `strip.problem` if the ring cannot take it. `strip.current()`: the ring's supply current |
| `nano.spi_transfer(ss, data)` | one SPI exchange with the device whose chip select is on `ss` (SCK D13, MOSI D11, MISO D12): the bytes back. 2 µs a byte of the board's time. All zeros, with the reason in `nano.spi_problem`, if no reader is chosen, it is unpowered or held in reset, or a HIGH does not reach it as HIGH |
| `nano.servo(pin)` | as `Servo s; s.attach(pin)`: `write(angle)` (544 or more: microseconds), `write_microseconds(us)`, `read()`, `detach()`. A pulse every 20 ms, 1500 µs to start |
| `nano.ir_receiver(pin)` | as IRremote's `IrReceiver.begin(pin)`: an `infrared.IRIn` with `decode()` (True once a whole code has arrived), `decoded` and `resume()`. Nothing decodes, with the reason in `.problem`, if no receiver's OUT is on the pin (directly or through one resistor), its VCC is under 2.7 V, or its LOW and HIGH don't reach the pin as LOW and HIGH |
| `nano.now()` | solve for this moment without moving time; returns the Result (also `nano.result`) |
| `nano.result` | the last `Result` |
| `nano.pin(pin)` *(developer)* | the `Pin` part for a pin |
| `circuits.PIN_MODEL` | the numbers behind every pin (output resistance, pull-up, thresholds, ratings) and where they come from |

Every read solves the circuit again first, so a knob turned or a switch clicked since is seen. Reading a pin nothing
is wired to makes it an input; with nothing on it, it reads 0.

## Uno

`circuits.Uno(circuit=None, onboard_led=True, step=None)`: a simulated Arduino Uno (R3) wired into `circuit`. The same
chip as the Nano, so everything in the table above works the same, with these differences
([Uno.md](Uno.md)):

| | Nano | Uno |
|---|---|---|
| analogue inputs | `A0`…`A7` | `A0`…`A5`; `A6` or `A7` is a `ValueError` that says so |
| the L light | on D13 through 1 kΩ: pin 13 feeds it | driven by a buffer that follows pin 13: pin 13 gives it nothing, and it lights with `input_pullup` |
| `circuit.to_dict()["board"]["type"]` | `"nano"` | `"uno"` |

`funground_circuits.board.UNO_HEADERS` lists the R3's four headers in order, as printed on the board (`~` marks PWM);
`board.header_net(label)` gives a label's net. `funground_circuits.uno_picture.wiring_svg(uno, title=None)` returns an
SVG of the board from above with a lead from every pin the circuit uses to its parts.

## Four-digit display

`circuits.FourDigitDisplay(circuit, name="display", common="cathode", color="red", pins=None)` adds a four-digit
seven-segment display: 32 `Segment` parts (each an LED) on twelve nets, `"<name> a"` to `"<name> dp"` (segment pins)
and `"<name> 1"` to `"<name> 4"` (digit pins), or the nets given in `pins`, e.g. `{"1": "D10", "2": "D11"}`.

| | |
|---|---|
| `display.text()` | what a person reads: one character a digit, `.` after a lit dot, `?` for a pattern no character has |
| `display.lit(digit)` | the segments of digit 1 to 4 seen lit, e.g. `"bcfg"` |
| `display.glow(digit, segment)` | a segment's average current over the last 200 ms as a share of its rated 20 mA |
| `display.average_amps(digit, segment)` | the same, in amps |
| `display.refresh_hertz()` | how many times a second the slowest lit digit comes on again; `None` if none switches |
| `display.flickers()` | whether that is under 60 times a second |
| `display.describe()` | a sentence: what it shows, how bright, and whether it flickers |
| `display.problems(result)` | the result's problems about its segments |
| `display.forget()` | start the glow again from now |
| `display.segment(digit, segment)` | one `Segment` part |
| `FourDigitDisplay.find(circuit, name="display")` | the display in a circuit loaded from a document |

`funground_circuits.display.pattern(char)` gives the segments for a character (`pattern("4") == "bcfg"`);
`display.PATTERNS` has them all and `display.DISPLAY` the numbers it assumes. The display follows the circuit's own
time: `nano.advance(seconds)` tells it how long each state lasted, and between writes no time passes. Run a
multiplexing program with `checks.run` (its `yield` is the delay) or call `nano.advance` between digits. On the bench
it is one card, drawn as it glows, with its refresh rate under it.

`circuits.OneDigitDisplay(circuit, name, common="cathode", color="red", pins=None)` is one digit: eight `Segment`
parts on nine nets, `"<name> a"` to `"<name> dp"` and `"<name> common"`, or the nets in `pins`, e.g.
`{"a": "U3 a", "common": "GND"}`. It reads as a four-digit display does (`text()`, `lit(1)`, `glow(1, "a")`, ...),
and adds `display.number()`, the digit it shows, 0 to 9 (a 74HC4511's 6 and 9 included) or `None`, and
`display.art()`, the digit drawn in three lines of `_` and `|`. `OneDigitDisplay.find(circuit, name)` gives it back
from a document. Lesson 43 drives one from a 74HC4511 (CIR-14).
## Card reader (`funground_circuits.rfid`)

`MFRC522(board, ss=10, rst=9)` is the Arduino MFRC522 library in Python: every call is register reads and writes over
`board.spi_transfer`. `pcd_init()`, `pcd_reset()`, `version()` (0x92), `pcd_read_register(reg)`,
`pcd_write_register(reg, *values)`, `pcd_calculate_crc(data)`, `pcd_transceive_data(send, valid_bits, check_crc)`,
`picc_is_new_card_present()`, `picc_read_card_serial()` (then `.uid`, `.sak`), `picc_halt_a()`. It polls the chip
every 0.5 ms of the board's time. `Chip` is the MFRC522's side (registers, FIFO, CRC, timer); `Card` a MIFARE
Classic's (REQA, WUPA, anticollision, SELECT, HLTA); `crc_a(data)` and `bcc(uid)` as ISO/IEC 14443-3.
## Infrared (`funground_circuits.infrared`)

`Remote(address=0x00, buttons=KIT_REMOTE)` is a remote that sends NEC codes. `aim(receiver)` points it at a
`c.ir_receiver(...)`; `press(button, hold=0.0)` sends a button (its name, or a command number) as soon as the remote is
free, then a repeat code every 108 ms while held; `press_next()` sends the button after the last one; `pressed` lists
each press and when. The board's time going on (`nano.advance`) plays the bursts. `IRIn.decoded` is a `Decoded`:
`protocol` (`"NEC"` or `"UNKNOWN"`), `address`, `command`, `repeat`, `raw` (marks and spaces in 50 µs ticks).
`nec_code(address, command)`, `repeat_code()` and `bursts(code, start)` give the timings; `NEC`, `DECODER` and
`KIT_REMOTE` hold the numbers.

## Bench

`circuits.Bench(nano_or_circuit, scope=(), scope_seconds=5.0, x=0, y=0, columns=3, title=None, voltmeter=None,
clock=None, scope_time_base=None)`: draws the circuit with funground (needs funground installed). `scope_time_base=0.1`
sets the scope to 100 ms a division, ten across (in place of `scope_seconds`); with a clock, a division is a whole number
of its steps. `voltmeter=("a", "GND")` adds a voltmeter
card, + lead on `a` and − lead on GND. `clock=` hands time to the shared simulation clock, which then runs fixed steps
of the circuit ([Simulation_Clock.md](../developer/Simulation_Clock.md); for builders, ADR-P2).

| | |
|---|---|
| `bench.update(seconds=None)` | in `draw()`, before drawing: works the controls with the mouse, then moves time on by `seconds` (default: the frame's own `f.delta_time`, at most 0.1 s) |
| `bench.draw()` | draws the cards, the scope, the explanation of the part under the mouse and every problem |
| `bench.paused` | True stops the circuit's time (Space toggles it). With a clock, it is the clock's own pause, whoever set it |
| `bench.frame_seconds` | None for real time; a number to move time on by exactly that each frame |
| `bench.scope` | the `Scope`, or None |
| `bench.voltmeter` | the `Voltmeter`, or None |
| `bench.arrows` | True draws an arrow under each part the way its current flows (A toggles it) |
| `bench.step()` | with a clock: one step of it, paused or not |
| `bench.cursor`, `bench.marker` | the circuit times the mouse points at on the scope, and that was last clicked there; None when there is none |

Mouse: click a switch; hold a button; drag the slider at the bottom of a knob's or a light sensor's card; click the
left or right half of the voltmeter's card to move its + or − lead to the next net; point at the scope to read it at
that moment, and click there to leave a marker (Δt and ΔV are measured from it). Keys: Space pauses, A shows or hides
the current arrows.

## The circuit as a clock domain

`from funground_circuits.domain import CircuitDomain`: `CircuitDomain(nano_or_circuit, on_step=None)` is what the
shared clock steps (ADR-P2). `domain.advance_to(t)` moves the circuit to the clock's time `t` exactly;
`domain.publish()` gives this step's values in SI units (`time`, `<part>.volts`/`.amps`/`.watts`, `net.<net>.volts`);
`domain.result` is the step's Result. See [Simulation_Clock.md](../developer/Simulation_Clock.md).

## Scope

`circuits.Scope(nets, seconds=5.0, samples=600, time_base=None, step=None)`: remembers the voltages at `nets`.
`time_base` is seconds a division, with ten across, so it sets `seconds`. `step` is the shared clock's h: the time base
is then rounded to a whole number of steps, at least one, and the scope keeps a whole screen at one sample a step.

| | |
|---|---|
| `scope.sample(result)` | take one reading of every net |
| `scope.trace(net)` | `[(time, volts), ...]` within the last `seconds` |
| `scope.at(net, t)` | the reading taken at or just before circuit time `t`, as `(time, volts)`, or None; never a blend of two readings |
| `scope.last_time` | the circuit time of the newest reading, or None |
| `scope.divisions()` | the circuit times of the grid lines on screen now: whole multiples of the time base, each on a clock step's sample to the bit; `[]` with no time base |
| `scope.label()` | `"100 ms/div · 6 steps"` (with a clock), `"100 ms/div"`, or `"last 5 s"` with no time base |
| `scope.time_base`, `scope.steps_per_division` | seconds a division (None without one); clock steps a division (None without a clock) |
| `scope.clear()` | forget everything |

## Instruments

`from funground_circuits.instruments import Voltmeter, flow, capture`: the instruments without a bench (the bench uses
these).

| | |
|---|---|
| `Voltmeter(plus, minus="GND")` | `.read(result)`: plus minus minus in volts, or None when a lead is on a floating net; `.floating(result)`: those leads; `.move(lead, nets)`: the `"plus"` or `"minus"` lead to the next of `nets` |
| `capture(circuit, seconds, nets, every)` | move the circuit on by `seconds` in steps of `every` and return `(times, {net: volts})`: a trace finer than the scope's one sample a frame, for a spike that lasts microseconds. 100 steps take about a tenth of a second |
| `flow(part, solution)` | what `r.flow(name)` gives, for a part and a raw solution |
| `rating_known(part)`, `unknown_rating_note(part)` | whether any limit of a part is known; the sentence said when none is |

## Talking line_link: running funground's board lessons on a simulated board

| | |
|---|---|
| `circuits.plug_in(board, clock=None, firmware="line_link")` | from now on `import serial` gives a stand-in whose every port is this board; the lessons' `board.py` then works unchanged. `firmware="fg_link"` (an Uno only) answers funground's fg_link 2 ([fg_link.md](fg_link.md)) |
| `circuits.serial_module(board, clock=None, firmware="line_link")` | that stand-in module, without putting it in place; `module.links` holds every connection, each with its `transcript` |
| `circuits.serial_module(nano, clock=None)` *(developer)* | the stand-in module itself |
| `circuits.LineLink(nano, clock=None, max_step=0.25)` *(developer)* | the serial port: `in_waiting`, `read(n)`, `write(bytes)` |

`clock` is a function returning seconds (default `time.monotonic`). Protocol: [Nano_and_line_link.md](Nano_and_line_link.md).

## Find the fault

`from funground_circuits import faults` (lesson 16).

| | |
|---|---|
| `faults.CASES` | the cases by name: `"dark LED"`, `"broken wire"`, `"dim LED"` |
| `faults.FAULTS` | the kinds of fault and what each means: `"backwards"`, `"open"`, `"wrong value"`, `"short"` |
| `case = faults.case(name, log=None)` | start a case: `case.story`, `case.circuit`, `case.probe`, `case.hint()` |
| `case.probe` | meters only: `.volts(a, b="GND")`, `.amps(part)`, `.flow(part)`, `.table()`, `.readings()`, `.parts`, `.nets` |
| `case.answer(part, fault, why)` | an `Answer`: `.right` (part and fault), `.backed` (the why quotes a reading), `.quoted`, `.feedback`, `str()` |
| `case.explain()` | after a right answer: the solver's problems and its explanation of each part |
| `faults.Log(learner="")` | every answer: `.answers`, `.solved()`, `str()`, `.save(path)`, `Log.load(path)` |
## Running a compiled sketch *(provisional)*

`from funground_circuits import firmware`. Its name and shape may change when a fuller runner is designed
([I2C.md](../developer/I2C.md)).

| Call | What it does |
|---|---|
| `firmware.run(circuit, hex_text, seconds, watch=("L",))` | Runs a compiled Uno sketch (Intel HEX text, as `tools/arduino/build_sketch.sh` or the Arduino IDE makes it) on Repath's ATmega328P with the circuit attached, for `seconds` of simulated time. The circuit must have an Uno. Returns a `Run`. |
| `run.lcd(name=None)` | A display's screen at the end (`i2c.LcdScreen`): `lines` (two strings of 16), `backlight`, `initialised`, `cursor` (row, column) or None, `blink`, `overdriven`. `print()` it to see a box. |
| `run.v(net)` | A watched net's voltage at the end. `run.times` and `run.volts[net]` hold every sample. |
| `run.problems` | The circuit's checks (the I2C ones among them, below) and `i2c_no_answer` if the sketch sent to an address nothing answered. |
| `run.notices`, `run.fault`, `run.serial` | What the chip reported: Repath's notices, a fault (or None), and what the sketch printed on its serial port. |

Pins: D2 to D13 work both ways (no `INPUT_PULLUP` yet), A0 to A3 are analogue inputs, A4 and A5 are the I2C bus.

**I2C checks** (`funground_circuits.i2c`), in every `Result.problems` of a circuit with an `i2c_lcd`, numbers from
NXP's I2C specification (UM10204):

| Kind | When |
|---|---|
| `i2c_not_on_bus` | SDA or SCL is not on A4 and A5 (swapped, or elsewhere) |
| `i2c_weak_pullups` | a bus line has no pull-up resistor, only the chip's own 35 kΩ: a rise time of 0.8473 × R × 100 pF ≈ 3 µs, over the 1 µs allowed at 100 kHz. A warning: short buses often work |
| `i2c_strong_pullups` | the pull-ups on a line together are less than (supply − 0.4 V) ÷ 3 mA, 1.53 kΩ at 5 V |

`i2c.rise_seconds(ohms, farads=None)` and `i2c.min_pullup_ohms(supply_volts=5.0)` give those numbers.
`i2c.screen(state)` turns Repath's `lcd_state` into an `LcdScreen`.

## Parts *(developer)*

The classes behind the helpers: `Resistor`, `LED`, `Diode`, `Capacitor`, `Switch`, `Potentiometer`, `LightSensor`,
`VoltageSource`, `Pin`, all subclasses of `Part`, each with a `Rating` (limits, `source`, and `label`: `typical` or
`datasheet`). Every part has `name`, `nodes`, `kind`, `terminals`, `fidelity` (`ideal`, `simplified` or `typical`),
`assumptions`, `rating`, `params()`, `report(solution)`, `record()`, and for its record `units`, `sources`,
`model_values` and `unknowns` ([Part_Records.md](../developer/Part_Records.md)).
Models and their numbers: [Parts_and_Models.md](Parts_and_Models.md). Adding one: [Adding_a_part.md](../developer/Adding_a_part.md).

## Backends *(developer)*

`circuits.backend(name="native")` returns a backend with `operating_point(circuit)` and
`transient(circuit, stop, step, nets)`. Names: `"native"` (always), `"ngspice"` (when the ngspice program is
installed). See [Backends.md](../developer/Backends.md).

`circuits.SolveError` is raised by the solver itself (`kind` is `"singular"` or `"no_convergence"`); `Circuit.solve()`
and `run()` catch it and report it as a problem instead.
