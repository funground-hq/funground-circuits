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
