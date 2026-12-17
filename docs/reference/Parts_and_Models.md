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

## Rotary encoder · `simplified`

A KY-040-style module with an EC11-type encoder (FC-S-054). Contacts A (CLK) and B (DT) close to GND through 1 Ω in a
Gray-code cycle: four changes a click, 20 clicks a turn, both open at rest. Clockwise, A closes first. CLK and DT have
the module's 10 kΩ pull-ups to VCC. SW has none, as on most modules (its place on the board is empty), so give its
pin `input_pullup`. `knob.turn(clicks, seconds=None)` turns it in the circuit's own time, 50 ms a click unless
given, and the board makes each change at its moment (`board.advance`). Its contacts never bounce, unlike a real
encoder's. Every number is typical; the pull-ups and contact resistance are assumed. Checked against ngspice.
## DS18B20 temperature sensor · `simplified`

A 1-Wire digital thermometer (FC-S-055), simulated at the level of whole commands, not bits. Every number is from
Maxim's datasheet:
- Range −55 to 125 °C; steps of 0.0625 °C at 12 bits, up to 0.5 °C at 9.
- Conversions take the datasheet's longest time: 750 ms at 12 bits, down to 93.75 ms at 9.
- It reads 85 °C until its first conversion.
- Its address is family code `28`, 48 bits made from its name (or `serial`), and a CRC-8. Its scratchpad matches the
  datasheet byte for byte at power-up.
- On the circuit: its standby draw (1 µA), and with `module=True` a 4.7 kΩ pull-up on DQ.
- A bus with no pull-up, a sensor with too little on VDD, and parasite power (VDD to GND, not simulated) each give
  −127 °C and a reason in `board.onewire_problem`.
- It reads exactly: a real one can be 0.5 °C off, and lags. Checked against ngspice.
## Touch plate (foil) · `simplified`

A capacitor from its pin to GND (FC-S-056): 10 pF for the foil, its wire and the pin, and 100 pF more while
`touched`, the human-body model's figure. Both are typical, not measured. A real body's capacitance is to the room and
the earth, not the board's GND, and only part of it couples through a cover. Real readings jump about with mains hum
and noise; these don't. `board.capacitive_sense(send, receive, samples=30)` times it as the CapacitiveSensor library
does, by solving the circuit through each edge. The answer is in microseconds; the library's loop counts differ by a
factor that depends on the chip. Checked against the RC formula and ngspice.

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

## 16×2 LCD on an I2C backpack (PCF8574) · `simplified`

A register-level I2C device at 0x27 (0x3F for the PCF8574A). Each byte written sets the PCF8574's eight pins at
once, wired as on nearly every backpack: P0 RS, P1 R/W, P2 E, P3 backlight, P4–P7 D4–D7. Its pins wake HIGH, so the
backlight starts on. The LCD's controller is the HD44780 ported from Repath (`hd44780.py`): the datasheet's
instructions and times, and anything sent while busy lost. Bytes are timed 90 µs apart (nine clocks at 100 kHz),
counting the address byte, so one long transfer behaves as on a real bus. A read gives its pins, with D4–D7 from the
LCD while a read holds E HIGH.

On the circuit, assumed from typical modules: 4.7 kΩ pull-ups on SDA and SCL; 3.3 kΩ of draw (1.5 mA at 5 V), and
250 Ω more while the backlight is on (20 mA). The contrast trimmer's share of VCC shows the dots clearly at 4 V,
faintly from 3.5 V. It does nothing below 2.7 V. Not modelled: other pin orders, bit-level signals on SDA and SCL,
and resetting its controller when power returns.
## Temperature and humidity sensor (DHT11) · `simplified`

`c.dht11(vcc, data, gnd, celsius, humidity, module)`: a DHT11, on a three-pin module by default. On the circuit: its
standby draw (50 kΩ, 100 µA at 5 V, the datasheet's standby current) and, on a module, a 10 kΩ pull-up from DATA to
VCC. On its wire, the protocol, not the voltages: `board.dht_read(pin)` pulls the pin LOW for 18 ms, lets it go with
the pin's pull-up, and advances the circuit 23 ms in all. The sensor answers five bytes: humidity and temperature,
rounded to whole numbers and kept in its range (20 to 90 %, 0 to 50 °C), each followed by 0 for tenths, then the
checksum (the four added, low byte). It does not answer within 1 s of `powered_at`, nor within 1 s of its last
answer; nor with less than 3 V on VCC, with DATA still LOW after the start, or with another DHT11 on the same pin.
Each is named in `board.dht_problem`. Not modelled: its error (±2 °C, ±5 %), its lag, and the bits as pulses.
## Slotted optical sensor (wheel speed) · `simplified`

A module with a light and a light sensor facing each other across a gap, and a wheel with `slots` slots turning in
it. Its supply draws through 330 Ω (about 15 mA, mostly the light). OUT has a 10 kΩ pull-up to VCC; while a slot
lets the beam through, OUT is pulled LOW through 60 Ω. `phase` is where the wheel is, in slots: the beam gets
through for the first half of each slot and is blocked for the second.

The wheel turns at `turns_per_second` (negative is backwards). A board's `count_pulses` on pin 2 or 3 works out
each edge from the wheel's position, so it counts exactly however big the simulator's steps; `digital_read` only
sees the pin when it is read. Below 3 V the module does nothing useful and the explanation says so. Real modules
can give a few extra edges as a slot's edge crosses the beam; this one does not, and some are wired with OUT the
other way round.
## Line sensor (TCRT5000 module) · `simplified`

An infrared light and a light sensor looking down at the floor, and an LM393 comparator. The sensor is a
resistance of 1 kΩ ÷ `reflectance` (at most 1 MΩ) under a 10 kΩ pull-up, so AO is a share of VCC. DO is pulled
LOW through 60 Ω while that share is under `trip` (the knob), and is HIGH through its own 10 kΩ pull-up
otherwise. It decides from the share alone, so whatever else is wired to AO does not move it. It draws 250 Ω from
VCC, about 20 mA at 5 V. Below 3 V it does not work, and the explanation says so.

| Floor | reflectance | AO share of VCC | `analog_read` at 5 V | DO (knob in the middle) |
|---|---|---|---|---|
| white paper | 0.8 | 11% | 113 | LOW |
| light wood | 0.3 | 25% | 255 | LOW |
| black tape | 0.05 | 67% | 682 | HIGH |

Height above the floor, shine, room light, and a comparator flickering at the tape's edge are not modelled.
## Motor driver (L293D) · `simplified`

`c.motor_driver(vcc1, vcc2, gnd, en12, a1, a2, y1, y2, ...)`: an L293D, its logic as its datasheet's function table.
While a pair's enable is HIGH, each output follows its input: HIGH is a resistance from VCC2 (2.33 Ω, which drops the
datasheet's typical 1.4 V at 0.6 A), LOW one to GND (2 Ω: 1.2 V at 0.6 A). With the enable LOW both let go. An input
is HIGH above 2.3 V and LOW below 1.5 V, keeping its level in between; an input on a PWM pin follows the pin's state
in each piece of a switching answer, so analogWrite on an enable gives the load that share of the time (exact for a
resistive load; both engines). It does nothing below 4.5 V on VCC1 or VCC2. Its logic draws 16 mA from VCC1 (typical).
Rated 600 mA from each output, 1.2 A peak; its report's `amps` is the largest output's. Outputs let go and the
second pair's unwired outputs are not reported as floating or open. Not modelled: its clamp diodes, heating, timing,
and drops that are nearly constant with current (with a light load it loses too little).
## Darlington array (ULN2003) · `simplified`

`c.uln2003(gnd, com, inputs, outputs)`: seven switches to GND, on the logic hook. An input is on above 2.4 V and off
below 1 V, keeping its level between; each input is a resistance to GND drawing its datasheet's 0.93 mA at 3.85 V.
An output that is on is a 9 Ω resistance to GND (0.9 V at 0.1 A, typical); off, it lets go (not reported floating).
Rated 500 mA from each output. Not modelled: its clamp diodes to COM, and a drop that varies with current.

## Stepper motor (28BYJ-48) · `simplified`

`c.stepper(common, a, b, c, d)`: four 50 Ω coils (its datasheet) from the common wire. On each solve a coil with more
than 20 mA is on; the coils that are on point to one of eight half steps (A, AB, B, ... DA); the rotor turns to it if
it is at most two half steps away and 2 ms of circuit time have passed since it last moved, and waits otherwise. If
the coils jump further ahead, or straight across, it does not follow and `missed` counts it. 4096 half steps turn its
shaft once (64 inside, geared down 64 times). Not modelled: inductance, torque, a load, and the real gear ratio
(a little under 64).

## Shift register (74HC595) · `simplified`

`c.shift_register(vcc, gnd, ser, srclk, rclk, q, oe, srclr, q7s)`: a 74HC595, its logic as its datasheet's function
table. A rise of SRCLK shifts SER into Q0's place (unless SRCLR is LOW); a rise of RCLK copies the shift register to
the storage register, which Q0 to Q7 show; RCLK rising with SRCLK copies the shift register as it was before. SRCLR
LOW empties the shift register; OE HIGH lets Q0 to Q7 go (nothing drives them); Q7S is always the shift register's
bit 7. An input is HIGH above 0.7 × VCC, LOW below 0.3 × VCC, and keeps its level in between. Below 2 V on VCC it does
nothing. The logic acts on each solve (`Circuit._logic`): every chip reads its inputs from one answer and then all
act together, so chained chips shift as one, and the circuit is solved again until nothing changes. Each output is a
switch to VCC or GND behind 30 Ω (typical, rounded from the datasheet's 6 mA point); an input only leaks 1 pS. Its
registers start as a fixed pattern from its name. Rated: 70 mA through VCC or GND, absolute maximum (its report's
`amps` is the larger of the two). Not modelled: timing, and a single output's own 35 mA limit. An output left
unwired is not reported as an open end.

## 16×2 LCD (HD44780) · `simplified`

Its controller is vendored Repath's HD44780 model, ported to Python (`funground_circuits/hd44780.py`, MIT licence)
with its tests: the datasheet's instruction set, 37 µs an instruction or character and 1.52 ms to clear or go home
(at 270 kHz), 10 ms busy after power-up, and anything sent while busy lost (`controller.ignored`). The character ROM
(code A00) is generated from Repath's table by `tools/repath/make_a00.py`; of the upper half only the degree sign
and the solid block are drawn.

On the circuit, all at 5 V and assumed from typical modules:

| What | Model |
|---|---|
| logic and glass | 3.3 kΩ VDD to VSS (1.5 mA) |
| VO | a 10 kΩ ladder from VDD |
| RS, R/W, D0–D7 | 40 kΩ pull-ups (125 µA); unwired D0–D3 read HIGH |
| E | no pull-up: left unwired it floats, and the circuit says so |
| a read (R/W HIGH, E HIGH) | D7–D0 driven through 1 kΩ |
| inputs | HIGH above 2.2 V, LOW below 0.6 V (the datasheet's), keeping their last level between |
| contrast | dots show at VDD − VO ≥ 4 V, faintly from 3.5 V; unlit dots begin to show from 4.8 V |
| power | does nothing below 2.7 V; starts again from its reset when power comes back |
| backlight | added by `c.lcd`: a blue LED behind the module's 100 Ω (about 20 mA at 5 V) |

E's fall is seen when one solve finds E LOW after one found it HIGH, at the circuit's time then, so a program must
let time pass (`board.advance`, which `LiquidCrystal` does) as a real one waits. E's pulse width is not checked.

## Diode · `simplified`

Shockley's law, I = Is (e^(V / n·Vt) − 1), with Is = 2.52 nA and n = 1.752 (1N4148-like), Vt = kT/q at 27 °C =
25.865 mV (as SPICE uses). Repath solves it behind a series resistance of n·Vt per amp (45 mΩ here, 52 mΩ for an
LED): far too small to matter at a hobby circuit's currents, and enough that a diode wired straight across a battery
gives a large, finite current and an `over_rating` problem rather than an overflow (a real diode's own resistance
does the same). (The spike's native solver instead adds a 1e-12 S leak and carries on as a straight line above 1 A.)
No reverse breakdown, no heating, no capacitance.
Rated 200 mA, 300 mA absolute maximum.

## Segment (of a four-digit display) · `simplified`

An LED like any other (FC-S-058), fitted to its colour's forward voltage at 10 mA, rated 20 mA held on and likely
damaged beyond 30 mA (a typical 0.56-inch display; *typical*). `FourDigitDisplay` adds 32 of them. Held backwards, as
a multiplexed display holds most of its segments most of the time, it is not warned about; the most voltage it takes
backwards is not known. What the eye sees is the display's own reckoning, not a part's: each segment's current
averaged over the last 200 ms (*assumed*), lit above 20 µA on average (*assumed*), and a digit lit fewer than 60
times a second flickers (*typical*: people differ). Writing a pin takes no time here, so the faint ghost a real
display shows when its segments change before its digits does not appear. Checked against ngspice with one digit
showing "8." through 470 Ω.
## Pixel ring (WS2812B) · `simplified`

A ring of colour pixels (FC-S-059), whole frames only. Each pixel takes 24 bits (green, red, blue) at 1.25 µs a bit,
and a frame latches once DIN has rested LOW for 50 µs (*datasheet*: WS2812B; newer parts need 280 µs). It takes no
colour unless VDD is at least 3.5 V and a HIGH reaches DIN at 0.7 of VDD (*datasheet*). Each colour of each pixel
draws its share of 20 mA at full (*typical*: 60 mA a pixel at full white), modelled as a resistance from VDD to GND
sized for 5 V, so it draws a little less as VDD sags, where real pixels hold their current. DIN is a 100 MΩ input
(*assumed*). Not known: a dark pixel's own current (here nothing), how bright a colour looks, a ring's own colour
order. DOUT isn't modelled: one ring to a pin. Checked against ngspice with a lit ring on a supply with 0.5 Ω in it.
## Card reader (RC522) · `simplified`

An MFRC522 on SPI (FC-S-060), at register level: its registers, FIFO, CRC unit and timer as the datasheet has them,
and MIFARE Classic cards with 4-byte UIDs that answer REQA, WUPA, anticollision, SELECT and HLTA (ISO/IEC 14443-3).
No authentication or block reads, one card at a time, no IRQ pin. SPI bytes take 2 µs (a 4 MHz clock); a card's
answer comes after its bits at 106 kbit/s. Electrically: 26 mA from VCC (*typical*), VCC 2.5 to 3.6 V, an input reads
HIGH at 0.7 of VCC and takes at most VCC + 0.5 V (*datasheet*), each input 100 MΩ and MISO behind 50 Ω (*assumed*).
A 5 V HIGH on an input is an `over_rating` problem, whether it is there at rest or only while sending.
## Infrared receiver (VS1838B) · `simplified`

A 38 kHz infrared receiver module (FC-S-061): OUT is LOW exactly while a burst from an aimed `infrared.Remote`
arrives, through 100 Ω (*assumed*), and HIGH between bursts through its own 30 kΩ pull-up (*assumed*). It draws
1.5 mA from VCC (*typical*), modelled as a resistor; VCC 2.7 to 5.5 V (*typical*), and under 2.7 V the board hears
nothing. The bursts are kept in the circuit's time and played as the board's time moves on, so `nano.advance` in big
steps loses nothing. Not modelled: the receiver's delay and its stretching of marks, range and angle, sunlight and
other remotes, carriers other than 38 kHz.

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

## Inductor (coil) · `simplified` · Repath only

`c.inductor(a, b, henries)`: V = L × dI/dt. Steady (`solve()`), a plain wire. Over time (`run()`, `advance()`),
Repath's `inductor`, its current carried from one run to the next as a capacitor's charge is (`part.amps`, a to b).
Ideal: no winding resistance (add a resistor: a relay coil is about 10 mH and tens of ohms), no core saturation, no
losses, no capacitance between turns.

**Switched off.** A coil's current cannot stop at once. In a circuit with a coil, a pin that changes level does so
over 250 ns at the start of the next run (about a small transistor's switch-off time), so the switch-off happens
inside the run. With a flyback diode across the coil, its current flows on through the diode and dies away; the
switch sees the supply plus one diode drop. With nothing, the model's voltage climbs as far as the coil's energy
pushes it (kilovolts, since the model has no capacitance and no breakdown). While a coil is in the circuit, each part
with a voltage rating keeps the highest voltage it saw since the circuit last changed (`part.peak_volts`), and an
`over_voltage` problem gives both numbers: what the simplified model computes, and the voltage a real part breaks
down at, which it never gets past.

## DC motor · `simplified` · Repath only

`c.motor(plus, minus)`: a small "130" hobby motor as the electrical twin of its mechanics, all inside Repath. Its
winding is a resistance R (2.5 Ω) and an inductance L (1 mH) in series with a back-EMF k·ω (k = 0.005 V·s/rad, ω its
speed in rad/s). Its speed is the voltage of an inner net (`M1~w`): its torque k·i is a current pushed into that net,
its spinning weight (inertia J = 1e-6 kg·m²) a capacitor on it, its friction (B = 6.25e-7 N·m·s) a resistor of 1/B,
and `load_torque` a current drawn out of it. So the motor turns free at V·k / (k² + R·B), about 10800 rpm and 0.14 A
at 6 V; stalled it takes V / R, 2.4 A; its speed rises with a time constant J·R / (k² + R·B), about 0.1 s. These
numbers are typical for a 130 motor, not one maker's (its record lists them as `typical`). `stalled=True` holds the
inner net at 0 V. Steady (`solve()`) gives the speed it ends at; over time, its current and speed are carried from
run to run (`part.amps`, `part.speed`). Not modelled: brushes and their sparks, cogging, a changing load, heating,
and saturation. Switched off, it is a coil like any other (above).

## Relay · `simplified` · Repath only

`c.relay(coil_a, coil_b, com, no, nc)`: an SRD-05VDC-SL-C, the relay on the blue modules. Its coil is an inductor
(0.2 H, assumed: the datasheet gives none) and a resistor (70 Ω, datasheet: 71.4 mA at 5 V). Its contacts are two of
Repath's **latched** switches reading the coil's current times its resistance (the net `K1~x` to coil_b): COM to NO
closes at 3.75 V (the datasheet's pull-in, 75 % of 5 V at most) and opens again only at 0.5 V (its drop-out, 10 % at
least); COM to NC is the same curve mirrored. Between the two it keeps its place, so a relay holds while its coil's
current decays through a flyback diode, and throws about 4 ms after its coil is switched on (L / R is 2.9 ms). A
closed contact is 0.1 Ω (at most 100 mΩ). After each run the engine replays Repath's latch over every step the run
took, so `part.energised` is where the contacts were left, and the next run starts from there. Not modelled: the
lever's travel and the contacts bouncing; the contacts' 10 A rating is not checked. An unused NO or NC is not an open
circuit. `c.relay_module(...)` adds the module's own transistor, base resistor and diode.

## Sensor modules

**PIR motion sensor** · `simplified` · `c.motion_sensor(vcc, out, gnd)`: an HC-SR501. OUT is 3.3 V (datasheet) while
`motion` is set and 0 V otherwise, behind 1 kΩ (assumed), at once. Its own draw is 100 kΩ, 50 µA at 5 V (datasheet:
under 50 µA). Not modelled: its hold time after the motion (a knob, a few seconds and up), its 2.5 s blind time, the
minute it needs to settle at power-up, and how far it sees.

**Sound sensor** · `simplified` · `c.sound_sensor(vcc, out, gnd)`: an LM393 comparator module. OUT is open collector
with the module's 10 kΩ pull-up to VCC; while it signals, the comparator pulls OUT down behind 60 Ω (LM393 datasheet:
250 mV at 4 mA). `low_when_loud` (default True, the common three-pin module) says which way it signals; some modules
go the other way. Its own draw is 1.25 kΩ, 4 mA at 5 V (assumed). Not modelled: the microphone, the level, the knob.

**Soil moisture probe** · `typical` · `c.soil_probe(a, b, moisture)`: a resistance from 1 MΩ dry to 5 kΩ standing in
water, even on a log scale (typical of readings people report with a 10 kΩ divider at 5 V; assumed). Not modelled:
polarisation and the prongs corroding.

All three work on both engines.

**Voltage ratings** (`Rating.max_volts`, from each datasheet): 2N3904 and 2N2222 40 V, TIP120 and 2N7000 60 V,
1N4148 100 V, 1N4007 1000 V. A part past its rating steadily (a diode backwards on too high a supply) is an
`over_voltage` problem too.

## Battery (voltage source) · `ideal`

V(plus) − V(minus) = volts, with `ohms` of internal resistance (0 by default: ideal). An ideal source shorted by wire
or a closed switch is reported as a `short` and not solved: an ideal source would push an unlimited current. Give it
some `ohms` (a 9 V battery is roughly 1 to 2 Ω) to see what a real short does: it is solved, and reported as a
`short` that names the current only its internal resistance limits.

**Capacity** (`mah`, milliamp-hours): given, or typical for its voltage (`parts.TYPICAL_BATTERIES`: 1.5, 3, 4.5 and
6 V are one to four AA alkaline cells, 2500 mAh; 9 V is a PP3 alkaline battery, 550 mAh; at a low steady draw, from
makers' datasheets, rounded down). Any other voltage has no capacity until it is given. `Result.battery_life()`:
hours = mAh × 0.8 (the usable share, an estimate) ÷ mA drawn, assuming a steady draw (a switching pin's average) and no
loss on the shelf. The simulation itself never runs a battery down. No rating is known for a battery.

## 1N4007 rectifier diode · `simplified`

`c.diode(anode, cathode, model="1N4007")`. The same model as the diode above, with the 1N4007's published SPICE
numbers: Is = 7.03 nA, n = 1.808, so about 0.9 V at 1 A (its datasheet: at most 1.1 V). Rated 1 A, 30 A for one
8.3 ms surge, 1000 V backwards (`datasheet`). Put across a motor's or a relay's coil, stripe to the + side, it is a
**flyback diode**: a plain diode whose two ends are the same as another part's is not reported as `reversed`, and
`explain()` says why it is there. Not modelled: breaking down backwards, and its reverse recovery (it switches off at
once, where a real one takes microseconds).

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

### 2N2222 · `typical` · Repath only

`c.npn(collector, base, emitter, model="2N2222")`: the same model with the 2N2222's published SPICE numbers (Is =
14.34 fA, BF = 255.9, BR = 6.092, VAF = 74.03 V), rated 600 mA and 625 mW (P2N2222A datasheet). Also not modelled:
its gain falling at large currents (SPICE's IKF, which Repath's `bjt` does not have), so near its rating it switches
on more easily than a real one.

### TIP120 Darlington · `simplified` · Repath only

`c.npn(collector, base, emitter, model="TIP120")`: two of Repath's `bjt`s, the first's emitter on the second's base,
each with BF = 50 and no Early effect (together about 2500; the datasheet's least is 1000), the first with Is = 1 pA
and the second ten times that (assumed, a generic small power transistor). Inside, as its datasheet draws them: 8 kΩ
from base to the inner node, 120 Ω from there to emitter, and a diode from emitter to collector. Fully on it keeps
about 0.7 V across it (the datasheet allows 2 V at 3 A), so `explain()` calls it fully on once its collector is below
its base, and says how much heat it makes. Rated 5 A, 8 A peak, and **2 W in free air** (65 W only on a heatsink):
the 2 W is the limit warned about, since nothing here models a heatsink. Not modelled: heating, capacitance, and its
own gain. Checked against ngspice with the same numbers (`tests/test_power_parts.py`).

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

## HC-SR04 ultrasonic distance sensor · `simplified` · Repath only

`c.ultrasonic(vcc, trig, echo, gnd, distance_cm=100.0)`, timed with `board.pulse_in(echo)`. A HIGH pulse of 10 µs or
more on `trig` (`write(trig, 1)`, `advance(10e-6)`, `write(trig, 0)`) makes it answer: its echo goes HIGH for the time
sound takes to reach the nearest thing and come back, at 343 m/s (air at 20 °C), so 58 µs a centimetre. With nothing
in its 2 to 400 cm range (`distance_cm=None`, or outside it) the echo lasts 38 ms. It draws 15 mA; its trig input is
10 kΩ to gnd (assumed); its echo is driven from its own supply by Repath's `op_amp`, so it must read HIGH on the pin.
It needs 4.5 V or more. `pulse_in` returns the echo in microseconds, as Arduino's `pulseIn`, and moves the circuit's
time on by it; with no trigger, a trigger under 10 µs or no supply, it waits `timeout` (1 s) and returns 0. Not
modelled: the beam's spread, soft or angled things that send little back, and the speed of sound changing with the
temperature.

## 16×2 display on an I2C backpack · `simplified` · Repath only

`c.i2c_lcd(vcc, gnd, sda, scl, address=0x27, pullups=True)`: an HD44780 character LCD driven by a PCF8574 backpack,
filled by a compiled sketch (`firmware.run`). The record carries each layer with its own fidelity:

| Layer | Fidelity | What is modelled |
|---|---|---|
| The bus | ideal | Repath's I2C inside its ATmega328P: whole transactions (an address, its answer, the bytes), no voltages on SDA and SCL, no timing |
| The display | simplified | the HD44780's commands and its A00 font (from Repath's `a00.rs`); no contrast knob, no response time |
| The pull-ups | simplified | 4.7 kΩ from SDA and from SCL to `vcc` as real resistors; 100 pF of bus capacitance assumed; the rise time is UM10204's formula, not a simulated edge |
| What it draws | typical | 21 mA from `vcc` (20 mA backlight, 1 mA logic): typical for such a module, not measured, and always the backlight-on figure |

It needs 4.5 V or more. A display is on the chip's bus only if its `sda` is A4 and its `scl` A5 (Repath's rule: the
chip's PC4 and PC5); otherwise it stays in its power-on 1-line mode, its first line a row of blocks. The checks on the
wires are in [API.md](API.md#running-a-compiled-sketch-provisional). Not known: this module's own backlight current
(measuring one is on the maintainer's hardware list).

These seven are solved by Repath only (the piezo is a capacitor, which both engines solve; the NPN, MOSFET, regulator, servo, TMP36, HC-SR04 and display are not): with `FUNGROUND_CIRCUITS_ENGINE=native` a circuit that has one raises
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

**Riding on a servo's load** (CIR-30): `c.mpu6050(..., on="ANKLE", at_mm=95.3)`. Its z axis is along the load and its
y axis along the shaft. In each of the servo's 1 ms steps it is given the load's lean (its `pitch`), its turning
(`turn_y`, the servo's speed less `upright_turn`) and how fast that changes. Its accelerometer then feels gravity and
the load's swing: `r·α` across it and `r·ω²` along it, inwards, with the shaft taken as still. At 95 mm, an SG90
snapping the body 10° feels up to 3.5 g across (past its ±2 g power-up scale, so it clips): the accelerometer's pitch
swings by tens of degrees, which is why the filter leans on the gyroscope. Everything it reads passes through its
low-pass filter, taken as one first-order lag at the bandwidth CONFIG sets (`lag()`: 16 ms at 10 Hz, 3.6 ms at 44 Hz;
the datasheet gives each setting's bandwidth and delay, 13.8 ms at 10 Hz, not the filter's shape). The first step
settles it. Not modelled riding: roll, the foot's own motion, and the sample rate (a read gives the filtered value at
that moment). A snap of the ankle passes 250 °/s, the gyroscope's power-up full scale, and clips at 32767: a sketch
sets ±500 °/s (GYRO_CONFIG `1 << 3`, 65.5 counts per °/s).

**Lean from both sensors**: `funground_circuits.lean` is a sketch's side, not a part: `counts(bytes)` turns the
fourteen bytes into seven numbers, `pitch_from_accel(ax, ay, az)` gives the pitch gravity says, and `LeanFilter` is
a complementary filter (`alpha` 0.98: at 30 readings a second, a 1.6 s pull towards the accelerometer) that
`calibrate`s the gyroscope's bias from still readings. `examples/43_lean_servo.py` uses it.

**Two devices at one address** (an MPU-6050 and a DS3231 are both 0x68) both answer: a write goes to both, and a
read is their bytes ANDed, as on an open-drain bus. The board says so in `i2c_problem`.

## OLED display module (SSD1306) · `simplified`

`c.oled(vcc, gnd, sda, scl, sa0)`: a 0.96 inch, 128 by 64 pixel OLED with an SSD1306, an I2C device at 0x3C (0x3D
with `sa0`). On the circuit: its draw (500 Ω, 10 mA at 5 V, whatever is lit; assumed) and 4.7 kΩ pull-ups on SDA and
SCL (assumed). It needs 3 V on VCC for its module's regulator. On the bus, the SSD1306's command set: each write
starts with a control byte (0x00 commands, 0x40 data; with bit 7 set, one byte then another control byte). A command
waiting for its bytes keeps waiting into the next write. It starts dark: display off (0xAE) and charge pump off; it
shows its memory only after 0x8D 0x14 and 0xAF. Its memory is 8 pages of 128 bytes, bit 0 at the top of each page,
filled at power-up with a fixed pattern of noise. Modelled: page, horizontal and vertical addressing (0x20), the
column and page windows (0x21, 0x22), page mode's 0xB0–0xB7 and 0x00–0x17, invert (0xA6, 0xA7), all on (0xA4, 0xA5),
and the two mirrorings: the screen shows column 0 at the left and page 0 at the top with 0xA1 and 0xC8, as on most
modules, and is turned half a turn without. A read gives its status byte (bit 6 while the display is off). Kept, but
changing nothing on the screen: contrast, start line, offset, multiplex, clock, precharge, scrolling. Not modelled:
brightness, timing, a draw that rises with lit pixels, burn-in.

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
