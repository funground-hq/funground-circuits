# Circuits lesson 9: How true is it?

*Circuits · 15 minutes*

**You will** find out what each part's model leaves out, how sure each one is, and why a simplified model is still
good for learning.

**Open it:** any example. Point at a part on the bench: after its explanation comes `Model:` and what it assumes.

## Run it

You can list the assumptions behind any result from Python:

```python
import funground_circuits as circuits

c = circuits.Circuit()
c.battery("plus", "GND", volts=9)
c.resistor("plus", "a", ohms=470)
c.led("a", "GND", color="green")
for line in c.solve().assumptions():
    print(line)
```

```
led (simplified): Shockley's law with n = 2, fitted so the LED drops its colour's typical forward voltage at 10 mA.
No series resistance, no reverse breakdown, no heating. Brightness is taken as proportional to current.
```

## Every part's record

The assumptions say how each kind of part is simplified. A part's **record** goes further: every value it has, where
that value came from, and what is not known about the real part. Print the records of the same circuit:

```python
print(c.card())
```

```
B1 (battery, ideal)
  voltage: 9 V, set in this circuit
  internal resistance: 0 Ω, funground's default: none, an ideal source (ideal)
  ? No rating is known for it, so nothing here warns if it is pushed too far; check its datasheet.
  ? How much charge it holds is not known, so it never runs down.

R1 (resistor, ideal)
  resistance: 470 Ω, set in this circuit
  model (typical): rated at most 0.25 W (a common 1/4 W resistor)
  ? Its tolerance is not known: the model takes the resistance as exact.
  ? It does not warm up: its resistance stays the same however much heat it makes.

LED1 (led, simplified)
  colour: green, set in this circuit
  forward voltage at 10 mA: 2.2 V, a typical 5 mm LED of its colour (typical)
  model (simplified): Shockley's law with n = 2, fitted so the LED drops ...
  model (typical): rated at most 20 mA for long; damage likely beyond 30 mA (a typical 5 mm LED)
  ? How bright it is in light units is not known: only its share of the rated current.
  ? This LED's own forward voltage is not known: LEDs of one colour differ.
```

Read it in three parts:

| Line | Tells you |
|---|---|
| `resistance: 470 Ω, set in this circuit` | a value **you** chose |
| `forward voltage ...: 2.2 V, a typical 5 mm LED ... (typical)` | a value you left out, so funground **assumed** one, and says where from |
| `? ...` | something **nobody knows** here. The model goes on without it, and tells you so |

A rating labelled `datasheet` comes from that part's own datasheet (the light sensor's); one labelled `typical` is
a common part's (the resistor's). To check a real part, look up its datasheet and compare.

`c.card(board=True)` adds the board's own parts (its pins, its 5V supply, its L light).

## What a model is

A **model** is a simplified description of a part: a few numbers and a rule. A real resistor is a little tube of
carbon or metal film. Its model is one line: V = I × R. The solver only ever sees the model.

Every part says how close its model is, with one of three words (its **fidelity**):

| Fidelity | It means | Example |
|---|---|---|
| **ideal** | the textbook law, exactly | a resistor is exactly V = I × R |
| **simplified** | a real effect, boiled down to a few numbers | an LED's curve, fitted from one forward voltage |
| **typical** | numbers from a datasheet's "typical" column | the light sensor's curve, from the GL5528's datasheet |

A **datasheet** is the maker's document about a part. "Typical" means a middle value: real ones vary around it.

## Part by part

| Part | Fidelity | What the model does | What it leaves out |
|---|---|---|---|
| Resistor | ideal | V = I × R. Rated 0.25 W | Real ones are off by up to a few per cent, and change a little when hot |
| Potentiometer | ideal | Two resistors that change as you turn. Rated 0.1 W | Wear, scratchy contact, tracks that are not straight lines |
| Battery | ideal | Holds its voltage exactly (unless you give it `ohms=`) | Its voltage sagging under load, and running down |
| Switch, button | simplified | Closed is 0.01 Ω; open leaks 1,000,000,000,000 Ω | **Bounce**: a real button opens and closes a few times as you press |
| Diode | simplified | Shockley's law, the standard curve for a diode | Series resistance, breakdown when reversed hard, heating |
| LED | simplified | A diode curve fitted to its colour's forward voltage at 10 mA | Its light: brightness is taken as current ÷ 20 mA. Differences between LEDs |
| Light sensor | typical | R = 10 kΩ × (lux ÷ 10)^−0.7, between 100 Ω and 1 MΩ. With `respond=True` it takes its datasheet's 20 to 30 ms to follow a change; with `noise=True` the light it sees wanders by 1 % | They vary a lot from one to the next |
| Capacitor | ideal | Charges in small steps of time; the solver picks each step's length so it is off by less than 0.1 % | Leaking, and its own small resistance |
| Nano pin | simplified | Output: 5 V or 0 V behind 25 Ω. Input: 100 MΩ to GND. Pull-up: 35 kΩ | The real sag is a curve, not a straight line, and every chip differs a little |
| Nano 5V and 3V3 | simplified | A steady supply with a fraction of an ohm inside | Any limit on how much current they can give |

The pin's numbers are all in one place, `circuits.PIN_MODEL`:

| Number | Value | Where it comes from |
|---|---|---|
| output resistance | 25 Ω | about 4.5 V at 20 mA, from the ATmega328P datasheet's graphs |
| pull-up | 35 kΩ | the datasheet says 20 to 50 kΩ |
| reads 1 above | 3.0 V | 0.6 × 5 V, the datasheet's limit |
| reads 0 below | 1.5 V | 0.3 × 5 V |
| ADC | 10 bits, 0 to 1023, against 5 V | the chip's converter |
| pin rating | 20 mA, absolute maximum 40 mA | the datasheet |

## What is not simulated at all

- **Heat.** The solver says how many watts a part turns into heat, but nothing gets warmer, and no part changes
  because it is hot.
- **Damage.** A part past its absolute maximum gets a warning. It keeps working in the model. A real one might not.
- **Light.** An LED's brightness is a guess from its current. How much light really comes out, and what colour
  exactly, is not worked out.
- **Motors, transistors, speakers,** and many other parts. They are not in the package.
- **Noise,** unless you ask for it. No stray electricity, no wobble in readings by default. A floating pin reads 0,
  not random numbers. A sensor can be made noisy and slow, as its datasheet says (below).
- **Your own Arduino programs.** The simulated board answers line_link's commands. It does not run C++ code.

## A sensor is not a perfect window

A real sensor stands between the world and its reading in three ways:

1. **Its range.** Past its limits it stops counting: it *saturates*. An LDR in sunlight is stuck at its lowest
   resistance; brighter sun changes nothing.
2. **Its noise.** Read the same light twice and the numbers differ a little.
3. **Its response time.** Switch the lamp on and the reading climbs over tens of milliseconds, not at once.

Lessons leave all three off, so the number you set is the number you read. Turn them on to see what a real one
does:

```python
ldr = c.light_sensor("5V", "A0", lux=10, respond=True, noise=True, seed=1)
```

Each figure the model uses is labelled **datasheet** (the maker's sheet says so) or **typical** (what such parts
usually do, or an assumption): `circuits.LightSensor.FIGURES`.

## Why that is fine for learning

The models get the **big things** right, and the big things are what you need to learn:

- which way current flows, and roughly how much;
- why an LED needs a resistor, and how big;
- when a part is over its rating;
- how a divider turns a resistance into a voltage, and how the ADC turns that into a number;
- how fast a capacitor charges, and why it curves.

The solver itself is careful. It is **Repath**, a circuit simulator built the way professional ones are. The
package's tests solve the same circuits again with **ngspice**, a professional circuit simulator, and with the
project's own first solver, using the same model numbers, and check that the answers agree (within 1 % for a capacitor
charging, and closer still for steady circuits).

Models even catch some surprises. Put a red and a green LED side by side, in parallel, behind one 470 Ω resistor
from 9 V. The solver says the red one takes 14.5 mA and the green one only 309 µA. The red LED needs less voltage, so
it takes almost everything. Real LEDs do this too.

But a simulation is a rehearsal, not the real thing. When you build a circuit for real, expect numbers that are close
to the solver's but not the same, and **always** check the ratings.

## Change it

1. **A battery that sags.** In the circuit above, give the battery some resistance of its own:
   `c.battery("plus", "GND", volts=9, ohms=2)`. The battery now gives 8.97 V, and the LED still carries 14.4 mA:
   2 Ω hardly matters next to 470 Ω. Try `ohms=50`, like a tired battery: 8.35 V, and the LED drops to 13.1 mA.
2. **Your own LED.** Real LEDs of one colour differ. Make one with a forward voltage you choose:
   `c.add(circuits.LED("LED1", color="green", forward_volts=2.4), "a", "GND")` in place of the `c.led` line. With
   2.4 V it carries 14 mA; with 2.0 V, 14.9 mA. The resistor keeps the current close, whatever the LED.
3. **Read the numbers.** Print `circuits.PIN_MODEL` and find each value in the table above.

## Your turn

Pick one row of "What it leaves out" and think of a circuit where it would matter a lot. For example: a button
counter with no code to ignore bounce. On a real board, how many presses would one press count?

## Next

You have finished the circuits lessons. Go back to [the list](README.md), or mix what you have learned: a knob that
sets how dark the night light waits for, or a button that changes the LED's colour.
