# Parts and their models

What each part is to the solver, the numbers it uses, where they come from, and how far to trust it. The **fidelity**
label is on every part (`part.fidelity`) and its **assumptions** are in `Result.assumptions()`:

| Fidelity | Means |
|---|---|
| `ideal` | the textbook law exactly (V = I × R). Real parts differ by their tolerance (a 220 Ω resistor is 209 to 231 Ω at 5 %). |
| `simplified` | a real effect reduced to a few numbers; right in shape and roughly in size |
| `typical` | numbers from a datasheet's typical values for a common part |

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

It answers light at once, exactly, unless you ask for more (CIR-16):
`c.light_sensor(a, b, lux=300, respond=False, noise=False, seed=0)`.

| Figure | Value | Label | Where it comes from |
|---|---|---|---|
| dark resistance | 1 MΩ | datasheet | GL5528: at least 1 MΩ, 10 s after the light goes |
| resistance at 10 lux | 10 kΩ | datasheet | GL5528: 8 to 20 kΩ; the middle |
| least resistance | 100 Ω | typical | where it stops in bright light (no sheet gives it; assumed) |
| rise time (getting brighter) | 20 ms | datasheet | GL5528 |
| decay time (getting darker) | 30 ms | datasheet | GL5528 |
| noise | 1 % of the light, rms | typical | room light's flicker and shadows (assumed); the cell's own noise is far smaller |

**Its range saturates.** Past about 7,000 lux it stops at 100 Ω, and in the dark at 1 MΩ: more light, or less, makes
no difference to the circuit. **`respond=True`**: it follows a change of light with the datasheet's rise and decay
as time constants on the logarithm of its resistance (brighter quickly, darker more slowly). The circuit tells it
the time before each solve and at the start of each run (`board.advance`), so a sketch reading every frame sees the
reading come up over tens of milliseconds; one long run takes it as it was at the start. **`noise=True`**: the
light it sees wanders by 1 % rms, a fresh draw from `seed` for each moment of the circuit's time (the same for every
read in that moment), so 0.7 % of its resistance. The figures are `P.LightSensor.FIGURES`; the shared arithmetic is
`funground_circuits.sensing` (`Figure`, `saturate`, `Lag`, `Noise`).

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
