# Parts and their models

What each part is to the solver, the numbers it uses, where they come from, and how far to trust it. The **fidelity**
label is on every part (`part.fidelity`) and its **assumptions** are in `Result.assumptions()`:

| Fidelity | Means |
|---|---|
| `ideal` | the textbook law exactly (V = I × R). Real parts differ by their tolerance (a 220 Ω resistor is 209 to 231 Ω at 5 %). |
| `simplified` | a real effect reduced to a few numbers; right in shape and roughly in size |
| `typical` | numbers from a datasheet's typical values for a common part |

## Every part's record

`part.record()` (or `circuit.card()` for all of them) lists, for one part:

- **each value**, with its unit and **where it came from**: set in your circuit, set by the board, or a default with its
  source ("a common 10 kΩ knob", "GL5528 datasheet"). A default you left alone is an assumption, so it is labelled
  `ideal`, `typical` or `datasheet`;
- **its model**: the `assumptions` sentence, labelled with the part's fidelity, with every number in it;
- **its rating**, labelled `typical` (a common part) or `datasheet` (this part's datasheet), with its source;
- **what is not known** (`?` lines): a missing rating, tolerance, how the real part differs from the typical one.

```
POT1 (potentiometer, ideal)
  end-to-end resistance: 10 kΩ, a common 10 kΩ knob (typical)
  turn, from end b to end a: 0.5, funground's default: half way (ideal)
  model (typical): rated at most 0.1 W (a small trimmer)
  ? Its tolerance is not known: the model takes the resistance as exact.
  ? Its track is taken as perfectly even, with no wear and no crackle.
```

Records are made of funground's honest model (ADR-014), and every number in every line is one of the line's values.

## Resistor · `ideal`

I = V / R. Rated 0.25 W (a common through-hole resistor): above that, an `over_rating` problem.

## Switch and button · `simplified`

Closed: 0.01 Ω. Open: a 1e-12 S leak (1 TΩ). It never bounces (a real one chatters for a few milliseconds; the
line_link firmware waits 20 ms for that). A button (`momentary=True`) is closed only while held on the bench.

## Potentiometer (knob) · `ideal`

Two resistors meeting at the wiper: from end a to the wiper R × (1 − turn), from the wiper to end b R × turn (never
below a millionth of R). Rated 0.1 W.

## Light sensor (LDR) · `typical`

R = 10 kΩ × (lux / 10)^−0.7, kept between 100 Ω and 1 MΩ: a GL5528-like cell (8 to 20 kΩ at 10 lux, gamma about
0.7, at least 1 MΩ in the dark).

| Light | lux | Resistance |
|---|---|---|
| dark room | 1 | 50 kΩ |
| dim | 10 | 10 kΩ |
| a desk | 300 | 925 Ω |
| daylight | 10,000 | 100 Ω (the floor) |

It answers light at once; a real one takes tens of milliseconds to follow a change.

## Diode · `simplified`

Shockley's law, I = Is (e^(V / n·Vt) − 1), with Is = 2.52 nA and n = 1.752 (1N4148-like), Vt = kT/q at 27 °C =
25.865 mV (as SPICE uses). Repath solves it behind a series resistance of n·Vt per amp (45 mΩ here, 52 mΩ for an
LED): far too small to matter at a hobby circuit's currents, and enough that a diode wired straight across a battery
gives a large, finite current and an `over_rating` problem rather than an overflow (a real diode's own resistance
does the same). (The spike's native solver instead adds a 1e-12 S leak and carries on as a straight line above 1 A.)
No reverse breakdown, no heating, no capacitance.
Rated 200 mA, 300 mA absolute maximum.

## LED · `simplified`

A diode with n = 2 and Is fitted so that it drops its colour's typical forward voltage at 10 mA:

| Colour | Forward voltage at 10 mA | Is |
|---|---|---|
| red | 2.0 V | from 0.010 / e^(V / (2 × 25.865 mV)) |
| orange | 2.05 V | 〃 |
| yellow | 2.1 V | 〃 |
| green | 2.2 V | 〃 |
| blue, white | 3.0 V | 〃 |

```text
 current
  20 mA ┤                         ╭─  rated
        │                        ╱
  10 mA ┤                      ╭╯   ← 2.0 V for red
        │                     ╱
        │                   ╭╯
   0 mA ┼━━━━━━━━━━━━━━━━━━━╯
        0 V      1 V      2 V      voltage across it
```

`forward_volts` overrides the colour's value; the saturation current is fitted again whenever it changes.
Brightness on the bench is current / 20 mA. Rated 20 mA, 30 mA absolute maximum (a typical 5 mm LED). Not modelled:
the light's colour shift, efficiency, heating, reverse breakdown (about 5 V on a real LED), or damage.

## Capacitor · `ideal`

I = C × dV/dt. In a steady state (`solve()`), an open gap with a 1e-12 S leak. Over time (`run()`), Repath's steps,
sized by its error estimate to about 0.1 % each (SPICE's usual tolerance; see
[Repath_Engine.md](../developer/Repath_Engine.md)). With a PWM pin driving it, Repath's steps do not stop at the
pin's edges, so a small average current can be a few % off ([Repath_Engine.md § Limits](../developer/Repath_Engine.md#limits)). No leakage, no
series resistance, no polarity (electrolytic capacitors are polarised in life; here either way round works).

## Battery (voltage source) · `ideal`

V(plus) − V(minus) = volts, with `ohms` of internal resistance (0 by default: ideal). An ideal source shorted by wire
or a closed switch is reported as a `short` and not solved: an ideal source would push an unlimited current. Give it
some `ohms` (a 9 V battery is roughly 1 to 2 Ω) to see what a real short does.

## NPN transistor · `typical` · Repath only

`c.npn(collector, base, emitter)`. A small current into the base lets a current up to about β (beta) times larger
flow from collector to emitter. The model is Ebers-Moll with the Early effect, Repath's `bjt`, with the 2N3904's
published SPICE numbers: Is = 6.734 fA, BF (β) = 416.4, BR = 0.7371, VAF = 74.03 V. Its report adds `base_amps`
and `base_volts` (base to emitter); `volts` is collector to emitter, `amps` into the collector, and `watts` counts
both junctions. Rated 200 mA and 625 mW (2N3904 datasheet, so labelled `datasheet`). Not modelled: junction
capacitance (how fast it switches), series resistances, heating, and the spread of β between transistors of one type
(several times over, in life).

`explain()` says which of three states it is in: **off** (no base current), **fully on** (*saturated*: less than
0.3 V from collector to emitter, so the load sets the current) or **part-way on** (the current is β times the base
current and the transistor drops the rest of the voltage, as heat).

## N-channel MOSFET · `simplified` · Repath only

`c.nmos(drain, gate, source, threshold=2.1)`. A voltage on the gate, above its **threshold**, lets current flow from
drain to source; the gate takes no current. The square-law model (Repath's `mosfet`, level 1), fitted to a 2N7000:
Vth = 2.1 V, Kp = 0.2 A/V² (W = L = 1), so about 1.7 Ω from drain to source with 5 V on the gate. Its report adds
`gate_volts`. Rated 200 mA and 400 mW (2N7000 datasheet). Not modelled: the body diode (a real MOSFET conducts
backwards from source to drain), heating, and the spread of the threshold (0.8 to 3 V on the datasheet). A gate joined
to nothing is reported: a real one picks up charge and turns on or off by itself.

## Regulator · `simplified` · Repath only

`c.regulator(inp, gnd, out, volts=5.0)`. A 7805-like linear regulator: it holds `out` at `volts` above `gnd` while
`inp` is at least its **dropout** (2 V, the 7805 datasheet's typical figure at 1 A) higher, and turns the difference
into heat. Made of Repath's parts: a reference source, an error amplifier (an `op_amp`, gain 100 000, powered from
`inp`), a 100 Ω base resistor and a pass NPN (β = 100), with a 5 mA quiescent draw (a `supply_current`) from `inp`
to `gnd`. Its report: `volts` and `amps` at `out`, `in_volts` and `in_amps` at `inp`, `watts` the heat. Below its
dropout the output follows the input down and a `dropout` problem says so. Rated 1 A and 1.5 W (a TO-220 without a
heatsink, so labelled `typical`). Not modelled: the current limit and the thermal shutdown a real 7805 has, reverse
protection, and how it answers a fast change of load.

## Piezo buzzer · `simplified`

`c.piezo(a, b, farads=20e-9)`, played with `board.tone(pin, hertz)` and stopped with `board.no_tone(pin)`. A passive
piezo disc taken as its capacitance alone: 20 nF, from a 27 mm disc's datasheet (Murata 7BB-27-4). A tone is a square
wave, HIGH half of each period, as Arduino's `tone` (any digital pin, 31 Hz and up). Each edge charges or empties the
disc in a fraction of a microsecond, through the pin's 25 Ω: a spike of 200 mA straight from the pin (past its 40 mA
absolute maximum, so it is reported), 40 mA through 100 Ω, 20 mA through 220 Ω. `explain()` names the pin, its
frequency and the nearest note (A4 = 440 Hz). Not modelled: loudness and the disc's resonance. Both engines solve it.
Its average current over a tone reads a little off zero (tens of µA), because Repath's steps do not stop at the
pin's edges ([Repath_Engine.md § Limits](../developer/Repath_Engine.md#limits)).

## Servo · `typical` · Repath only

`c.servo(plus, gnd, signal, load="moving", angle=90, mass_g=0, arm_mm=0, upright=90)`, turned with
`board.servo_write(pin, degrees)`: a pulse every 20 ms, 544 µs for 0° and 2400 µs for 180°, as Arduino's `Servo`
library sends them. Its signal input is 10 kΩ to gnd (assumed).

**Its arm** (CIR-29) turns towards the angle its pulses ask for as the board's time goes on (`board.advance`, which
calls the servo's `watch`). It is driven as a small DC motor through gears: the torque it can give falls in a
straight line from its stall torque, 1.8 kgf·cm (0.18 N·m), standing still, to nothing at 600 °/s (an SG90's
datasheet at 4.8 V, used at any supply from 4 V up). It pushes fully until within 2° of the angle asked, then less
the closer it is (assumed). Under 4 V, or with no pulses, it holds where it is. It stops at 0° and 180°.

**A load on its arm**: `mass_g` grams at `arm_mm` from the shaft, a point mass on a light arm, straight above the
shaft at the angle `upright` (an upside-down pendulum: a body standing on the servo). Gravity pulls with
`m·g·r·sin(angle − upright)` and the mass must be got moving, with inertia `m·r²`. The arm moves in steps of at most
1 ms: `J·dω/dt = τ_stall·(push − ω/ω_free) + τ_gravity`, the motor's damping taken at the new speed so the step is
stable for any load (and with no load at all the arm turns at once at the speed its push gives: 600 °/s exactly, as
FC-S-060's motion did). Too much load and it slows, stalls, or is pushed back.

**A body, not a point** (CIR-30): `inertia_g_cm2` adds the load's own inertia about its centre, so the inertia is
`m·r² + J_own`. `funground_circuits.body` works the three numbers out from pieces: a `Block`'s own is
`m·(a² + b²)/12`, from its two sides in the plane it turns in; pieces apart add their masses at their distances
from the body's centre. Physics' body (`body.STAND_IN`: 48.9 g, 30 × 220 mm, its centre 95.3 mm above the ankle, and
the 2 g sensor) is 50.9 g at 95.3 mm with 2009 g·cm² of its own: 6632 g·cm² about the shaft, 43 % more than a point
of the same mass. **The foot under it**: the world can move `upright` at `upright_turn` degrees a second (a foot
rocking under the servo); the servo moves `upright` on in each 1 ms step. `lean` is `angle − upright`. The foot is
not pushed back, and its own turning and sliding are not felt by the body: physics simulates that, not the circuit.

| Load on an SG90's arm, lifting from level for 50 ms | Gravity at level, as a share of its stall torque | Where it gets, its speed, its current |
|---|---|---|
| nothing | 0 % | 30°, 600 °/s, 250 mA |
| 49 g at 50 mm (physics' body) | 14 % | 22°, 522 °/s, 354 mA |
| 100 g at 50 mm | 28 % | 16°, 420 °/s, 443 mA |
| 400 g at 50 mm | 111 % | 0°, `stalled`, 650 mA |

**Its current follows its work**: 10 mA holding still, 250 mA turning freely, rising in a straight line to 650 mA at
its stall torque (an SG90 as commonly measured, not a datasheet, so `typical`), at most 650 mA, falling away as its
supply falls towards nothing. Holding a load still, it draws for the torque it gives. The board sees the current
averaged over each `advance`. `load` says what it is doing (`idle`, `moving`, `stalled`). Made with
`load="stalled"`, its arm is `held`: it does not turn and draws 650 mA. A stalled servo on the board's 5V passes the
USB supply's 500 mA and is reported. `explain()` gives the angle asked, where its arm is, and its load's pull.

Not modelled: the motor's and gears' own inertia and play; how its torque and speed change with its supply; its own
control loop (how hard a real one pushes near the angle, and whether it overshoots); the bursts a moving servo really
draws; the 20 ms between pulses (a new angle is taken at once).

## TMP36 temperature sensor · `typical` · Repath only

`c.tmp36(vs, out, gnd, celsius=25.0)`. Its output is 0.5 V + 10 mV per °C (the datasheet's line, −40 to 125 °C), so
25 °C gives 0.75 V and `analog_read` 153. The output is held by an amplifier (Repath's `op_amp`) powered from `vs`, so
what a load takes from `out` is drawn from `vs`, and the output cannot rise above `vs`; it draws 50 µA itself. A
supply outside 2.7 to 5.5 V is reported (`unpowered` below, `over_rating` above). Not modelled: its accuracy (±1 to
2 °C), self-heating, and how slowly it follows the air.

These five are solved by Repath only (the piezo is a capacitor, which both engines solve): with `FUNGROUND_CIRCUITS_ENGINE=native` a circuit that has one raises
`ValueError` naming the part, rather than solving it wrong.
## Clock module (DS3231) · `simplified`

`c.clock_module(vcc, gnd, sda, scl, time)`: a DS3231 on a ZS-042-style module, an I2C device at address 0x68. On the
circuit it is its module: its draw from VCC (45 kΩ, about 110 µA at 5 V; datasheet: 110 µA standby) and its 4.7 kΩ
pull-ups from SDA and SCL to VCC (assumed). On the bus it is register by register, as its datasheet numbers them:
0 to 6 the time in BCD (seconds, minutes, hours with bit 6 for 12-hour mode and bit 5 for PM, day of the week 1 to 7,
date, month, year 00 to 99 from 2000), 7 to 13 its alarms, 14 control (0x1C at power-up), 15 status (0x88 at power-up:
OSF, which can only be cleared, and EN32kHz), 16 aging, 17 and 18 its temperature (whole degrees, then quarters in
the top two bits). A write's first byte sets the register pointer; reads and writes move it on and wrap after 18. A
date that does not exist (the 31st of February) is not taken.

Its time is the circuit's own clock counted on from when it was set (`time` at `set_at`), exactly. Not modelled: its
drift (up to 2 ppm), measuring its own temperature (it reports `celsius`, within 3 °C on a real one), its alarms going
off, the bus's bit timing and clock stretching, and the memory chip on the same module (nothing answers there).

**The board's I2C master** (`board.i2c_write`, `board.i2c_read`) answers only when the bus would work on a real board:
the device's SDA and SCL on A4 and A5, both lines resting HIGH in the solved circuit (A4 and A5 are pulled-up inputs,
as `Wire.begin()` leaves them), and the device powered (2.3 V for a DS3231). Otherwise it NACKs, and
`board.i2c_problem` says which. Repath's own I2C bus is inside its simulated chip and takes only its built-in LCD, so
these devices live in Python, for programs on the Python board and fg_link's `I2C W` and `I2C R`.

## Motion sensor module (MPU-6050) · `simplified`

`c.mpu6050(vcc, gnd, sda, scl, pitch, roll, ad0)`: an MPU-6050 on a GY-521 module, an I2C device at 0x68 (0x69 with
AD0 HIGH). On the circuit: its draw (1.25 kΩ, about 4 mA at 5 V; datasheet: 3.9 mA with both sensors on) and 2.2 kΩ
pull-ups on SDA and SCL (assumed). It needs 3 V on VCC for its module's regulator. On the bus, its register map:
WHO_AM_I (0x75) is 0x68 whatever AD0 says; PWR_MGMT_1 (0x6B) starts at 0x40, asleep, and every measurement reads 0
until bit 6 is cleared; bit 7 resets every register. From 0x3B, fourteen read-only bytes: acceleration x, y, z, the
temperature, turning x, y, z, each signed 16-bit, high byte first. Acceleration is gravity alone, from `pitch` (about
y) and `roll` (about x): (−sin pitch, sin roll cos pitch, cos roll cos pitch) g, at 16384, 8192, 4096 or 2048
counts a g by ACCEL_CONFIG (0x1C) bits 4 and 3. Turning is `turn_x`, `turn_y`, `turn_z` exactly, at 131, 65.5, 32.8
or 16.4 counts a degree a second by GYRO_CONFIG (0x1B). Both clip at the 16-bit limits. The temperature is
(°C − 36.53) × 340 counts, the datasheet's formula.

**Its noise** (CIR-29): `c.mpu6050(..., noise=True, gyro_bias=0, seed=0)`. With `noise`, every reading has the
datasheet's noise added: a density of 400 µg/√Hz for the accelerometer and 0.005 °/s/√Hz for the gyroscope, over the
bandwidth its low-pass filter lets through (CONFIG, 0x1A, DLPF_CFG bits 2 to 0):

| DLPF_CFG | Accelerometer bandwidth | Its noise (rms) | Gyroscope bandwidth | Its noise (rms) |
|---|---|---|---|---|
| 0 (power-up) | 260 Hz | 6.4 mg | 256 Hz | 0.08 °/s |
| 3 | 44 Hz | 2.7 mg | 42 Hz | 0.032 °/s |
| 5 | 10 Hz | 1.3 mg | 10 Hz | 0.016 °/s |
| 6 | 5 Hz | 0.89 mg | 5 Hz | 0.011 °/s |

The noise is white and Gaussian, drawn from `seed` (so a run repeats), fresh each time the circuit's time has moved
on, and the same for every read at one moment. `noise_rms()` gives it now. `gyro_bias` (°/s) adds a fixed offset to
each turning, as a real chip's does (by its datasheet, up to ±20 °/s before calibration). Not modelled: the
accelerometer's offset; drift as it warms; force from moving it; the filters' delay, the sample rate, interrupts,
FIFO and motion processor (their registers keep what is written).

**Riding on a servo's load** (CIR-30): `c.mpu6050(..., on="ANKLE", at_mm=95.3)`. Its z axis is along the load and
its y axis along the shaft. In each of the servo's 1 ms steps it is given the load's lean (its `pitch`), its turning
(`turn_y`, the servo's speed less `upright_turn`) and how fast that changes. Its accelerometer then feels gravity and
the load's swing: `r·α` across it and `r·ω²` along it, inwards, with the shaft taken as still. At 95 mm, an SG90
snapping the body 10° feels up to 3.5 g across (past its ±2 g power-up scale, so it clips): the accelerometer's
pitch swings by tens of degrees, which is why the filter leans on the gyroscope. Everything it reads passes through its low-pass filter, taken as one
first-order lag at the bandwidth CONFIG sets (`lag()`: 16 ms at 10 Hz, 3.6 ms at 44 Hz; the datasheet gives each
setting's bandwidth and delay, 13.8 ms at 10 Hz, not the filter's shape). The first step settles it. Not modelled
riding: roll, the foot's own motion, and the sample rate (a read gives the filtered value at that moment). A snap of
the ankle passes 250 °/s, the gyroscope's power-up full scale, and clips at 32767: a sketch sets ±500 °/s (GYRO_CONFIG
`1 << 3`, 65.5 counts per °/s).

**Lean from both sensors**: `funground_circuits.lean` is a sketch's side, not a part: `counts(bytes)` turns the
fourteen bytes into seven numbers, `pitch_from_accel(ax, ay, az)` gives the pitch gravity says, and `LeanFilter` is
a complementary filter (`alpha` 0.98: at 30 readings a second, a 1.6 s pull towards the accelerometer) that
`calibrate`s the gyroscope's bias from still readings. `examples/43_lean_servo.py` uses it.

**Two devices at one address** (an MPU-6050 and a DS3231 are both 0x68) both answer: a write goes to both, and a
read is their bytes ANDed, as on an open-drain bus. The board says so in `i2c_problem`.

## Nano pin · `simplified`

See [Nano_and_line_link.md](Nano_and_line_link.md): an output is 5 V or 0 V behind 25 Ω; an input leaks 100 MΩ; a
pull-up is 35 kΩ; rated 20 mA, 40 mA absolute maximum, from the ATmega328P datasheet. A PWM output switches between
HIGH and LOW at 490 or 977 Hz; readings are averaged exactly over the switching ([PWM.md](../developer/PWM.md)).

## Uno's L buffer · `simplified`

The Uno R3 drives its L light from an LMV358 op-amp wired as a voltage follower of pin 13, so the light draws nothing
from the pin. Here: a source on its own net that copies pin 13's voltage (its PWM, if it switches) behind 25 Ω
(assumed), then 1 kΩ and the orange LED. With pin 13 an input, the buffer copies the voltage solved for it: 5 V with
the pull-up (the light is on, as on a real Uno), about 0 V bare. A real bare input floats and can glow the light
faintly; here it does not. See [Uno.md](Uno.md).

## Board supply (5V, 3V3) · `simplified`

Steady voltage sources behind 0.05 Ω (5V) and 0.2 Ω (3V3). Rated 500 mA (the USB supply's fuse) and 50 mA. Past
that you get an `over_rating` problem; the fuse never trips and the regulator never sags.

## Checked against ngspice

The tests (`tests/test_ngspice.py`) build the same circuits in ngspice with the same model numbers: a divider, a
green LED on a pin with a knob and the L light, and an RC charge. They agree within 0.1 % (DC) and 1 % (over time);
measured in spike FC-01: every net equal to 7 digits for the LED on a pin.
