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
| `c.battery(plus, minus, volts, ohms=0.0, name=None)` | plus, minus | `volts`; `ohms` its internal resistance (0: ideal) |
| `c.switch(a, b, closed=False, name=None)` | a, b | `closed` |
| `c.button(a, b, name=None)` | a, b | a switch that is closed only while held on the bench |
| `c.potentiometer(a, wiper, b, ohms=10000, turn=0.5, name=None)` | end a, wiper, end b | `turn`: 0 puts the wiper at b, 1 at a |
| `c.light_sensor(a, b, lux=300.0, name=None)` | a, b | `lux`: the light on it |
| `c.mpu6050(vcc, gnd, sda, scl, pitch=0.0, roll=0.0, ad0=False, noise=False, gyro_bias=0.0, seed=0, on="", at_mm=0.0, name=None)` | VCC, GND, SDA, SCL | an MPU-6050 motion sensor module (`IMU1`, ...), a GY-521, at I2C address 0x68 (0x69 with `ad0`), asleep at first; tilt it with `pitch` and `roll` (degrees), turn it with `part.turn = (x, y, z)` (degrees a second); `celsius` sets its temperature; `noise` adds its datasheet noise (from `seed`), `gyro_bias` (°/s) offsets its turning; `on="SERVO1"` makes it ride on that servo's load, `at_mm` from the shaft: it leans and turns with the load, feels its swing, and lags through its low-pass filter (`part.lag()`) |
| `c.clock_module(vcc, gnd, sda, scl, time="2026-01-01 00:00:00", name=None)` | VCC, GND, SDA, SCL | a DS3231 clock module (`RTC1`, ...) at I2C address 0x68, holding `time` now; its 4.7 kΩ pull-ups on SDA and SCL; read and set it with the board's `i2c_read` and `i2c_write`. `part.now(circuit.time)` gives its `datetime` and day-of-week register; `celsius` sets the temperature it reports |
| `c.capacitor(a, b, farads, start_volts=0.0, name=None)` | a, b | `farads`; `start_volts` its charge at the start |
| `c.npn(collector, base, emitter, name=None)` | collector, base, emitter | a 2N3904-like NPN transistor (`Q1`, ...); Repath only |
| `c.nmos(drain, gate, source, threshold=2.1, name=None)` | drain, gate, source | a 2N7000-like N-channel MOSFET (`M1`, ...); Repath only |
| `c.regulator(inp, gnd, out, volts=5.0, name=None)` | in, gnd, out | a 7805-like linear regulator (`U1`, ...); Repath only |
| `c.piezo(a, b, farads=20e-9, name=None)` | a, b | a passive piezo buzzer (`PZ1`, ...); play it with `board.tone` |
| `c.servo(plus, gnd, signal, load="moving", angle=90.0, mass_g=0.0, arm_mm=0.0, upright=90.0, inertia_g_cm2=0.0, name=None)` | plus (red), gnd (brown), signal (orange) | an SG90-like servo: its arm, at `angle`, turns in the board's time carrying `mass_g` at `arm_mm` (straight above the shaft at `upright`) with `inertia_g_cm2` of the load's own about its centre, so it slows or stalls; `load` (idle, moving, stalled) says what it is doing, and made `stalled` its arm is held; `part.speed` in °/s, `part.lean` (angle less upright); the world can set `part.upright_turn` (°/s: the foot under it tilting); Repath only |
| `c.tmp36(vs, out, gnd, celsius=25.0, name=None)` | vs, out, gnd | a TMP36 temperature sensor (`TEMP1`, ...); Repath only |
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
| `r.assumptions()` | one line per kind of part: every simplification behind the numbers |
| `r.table()` | every part's volts, amps and watts, and the problems, as text to `print`; a last `?` line names your parts that have no known rating |
| `r.solution` *(developer)* | the raw solution: `.voltages`, `.time`, `.step`, `.iterations` |

Problem kinds: `no_ground`, `short`, `open`, `floating`, `reversed`, `over_rating`, `singular`, `no_convergence`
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
| `nano.servo_write(pin, degrees)` | Servo pulses, as Arduino's `Servo.write`: 50 Hz, 544 µs for 0° to 2400 µs for 180°. A servo on that pin turns towards the angle as `nano.advance` moves time on |
| `nano.mode(pin, mode)` | `"input"`, `"input_pullup"` or `"output"` |
| `nano.digital_read(pin)` | 1 or 0 from the pin's voltage (thresholds 3.0 V and 1.5 V; in between, the last reading) |
| `nano.analog_read(pin)` | 0 to 1023 from the pin's voltage (10 bits, 5 V reference) |
| `nano.volts(net)` | the voltage at any net now |
| `nano.advance(seconds)` | move the circuit's time on (capacitors charge) |
| `nano.i2c_write(address, data)` | an I2C write to the device at `address`, as fg_link's `I2C W` and Arduino's `Wire`: for a device with registers, the first byte is the register to start at. True if acknowledged. A4 and A5 become pulled-up inputs, as `Wire.begin()` makes them |
| `nano.i2c_read(address, count, register=None)` | `count` bytes from `address`, from `register` if given (written first), as fg_link's `I2C R`; None if nothing answered |
| `nano.i2c_problem` | why the last I2C transfer got no answer, in words: no device at the address, its SDA and SCL not on A4 and A5, a line not resting HIGH (naming an unpowered module whose pull-ups drag it down), or the device not powered; or, when two devices share the address and both answered, that their answers were mixed |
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

### Lean from an MPU-6050 (`funground_circuits.lean`, CIR-29)

The sketch's side, in plain Python with nothing C lacks: what SIM-33 turns into C.

| Call | What it does |
|---|---|
| `counts(data)` | the fourteen bytes read from 0x3B as seven signed numbers: acceleration x, y, z, temperature, turning x, y, z |
| `pitch_from_accel(ax, ay, az)` | the pitch, in degrees, that gravity alone says |
| `LeanFilter(alpha=0.98, bias=0.0, gyro_lsb=131.0)` | a complementary filter; `.calibrate(readings)` sets `bias` from still readings, `.update(reading, seconds)` returns the lean in degrees and keeps `.rate` (°/s); `gyro_lsb` is 65.5 at ±500 °/s |

### A body on a servo (`funground_circuits.body`, CIR-30)

| Call | What it does |
|---|---|
| `Block(mass_g, centre_mm, size_mm=(across, along))` | a solid block, its centre `centre_mm` from the shaft; its own inertia `m·(a² + b²)/12` |
| `Point(mass_g, at_mm)` | a small part, with no inertia of its own |
| `Body(*pieces)` | `.mass_g`, `.centre_mm`, `.inertia_g_cm2` (its own, about its centre), `.about_shaft_g_cm2`; `.servo_load()` gives `c.servo(..., **body.servo_load())` its three numbers |
| `STAND_IN` | physics' one-servo body: solids' block (48.9 g, 30 × 220 mm, centre 95.3 mm up) and the 2 g lean sensor at its centre (assumed) |

## Bench

`circuits.Bench(nano_or_circuit, scope=(), scope_seconds=5.0, x=0, y=0, columns=3, title=None, voltmeter=None,
clock=None)`: draws the circuit with funground (needs funground installed). `voltmeter=("a", "GND")` adds a voltmeter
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

`circuits.Scope(nets, seconds=5.0, samples=600)`: remembers the voltages at `nets`.

| | |
|---|---|
| `scope.sample(result)` | take one reading of every net |
| `scope.trace(net)` | `[(time, volts), ...]` within the last `seconds` |
| `scope.at(net, t)` | the reading taken at or just before circuit time `t`, as `(time, volts)`, or None; never a blend of two readings |
| `scope.last_time` | the circuit time of the newest reading, or None |
| `scope.clear()` | forget everything |

## Instruments

`from funground_circuits.instruments import Voltmeter, flow`: the instruments without a bench (the bench uses these).

| | |
|---|---|
| `Voltmeter(plus, minus="GND")` | `.read(result)`: plus minus minus in volts, or None when a lead is on a floating net; `.floating(result)`: those leads; `.move(lead, nets)`: the `"plus"` or `"minus"` lead to the next of `nets` |
| `flow(part, solution)` | what `r.flow(name)` gives, for a part and a raw solution |
| `rating_known(part)`, `unknown_rating_note(part)` | whether any limit of a part is known; the sentence said when none is |

## Talking line_link: running funground's board lessons on a simulated board

| | |
|---|---|
| `circuits.plug_in(nano, clock=None)` | from now on `import serial` gives a stand-in whose every port is this Nano; the lessons' `board.py` then works unchanged |
| `circuits.serial_module(nano, clock=None)` *(developer)* | the stand-in module itself |
| `circuits.LineLink(nano, clock=None, max_step=0.25)` *(developer)* | the serial port: `in_waiting`, `read(n)`, `write(bytes)` |

`clock` is a function returning seconds (default `time.monotonic`). Protocol: [Nano_and_line_link.md](Nano_and_line_link.md).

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
