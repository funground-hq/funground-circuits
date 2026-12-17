# Circuits lesson 18: Sense, sound and move

*Circuits · 20 minutes*

**You will** build a thermometer on an Uno. A **TMP36** measures the temperature, a **servo** points a dial at it, and
a **piezo buzzer** sounds an alarm above 30 °C. You will see what each part asks of the board.

**Open it:** [the example, `19_project_parts.py`](../../examples/19_project_parts.py)

```
python examples/19_project_parts.py
```

These three parts open up more of funground's projects than any others circuits was missing. Of 55 projects, 12
measure a voltage (this one with a TMP36), 9 play a tone and 4 turn a servo. Every number is simulated by Repath.

## The circuit

```
   5V ──┬──────────── TMP36 vs                    red    ─┐
        │             TMP36 out ── A0                     │ SERVO1
        └──────────────────────────────────────── red    ─┤ (SG90)
   D9 ───────────────────────────────────────────── orange ┤
   GND ─┬─ TMP36 gnd ─────────────────────────────── brown ┘
        │
   D8 ──100 Ω── p ──[PZ1 piezo]── GND
```

```python
c.tmp36("5V", "A0", "GND", celsius=25)     # vs, out, gnd
c.servo("5V", "GND", "D9")                 # red, brown, orange (the signal)
c.resistor("D8", "p", 100)
c.piezo("p", "GND")
```

## Sense: the TMP36

The TMP36 turns temperature into a voltage: **0.5 V at 0 °C, and 10 mV more for every degree**. At 25 °C that is
0.75 V, and `analog_read("A0")` gives 153. The sketch turns the reading back into degrees:

```python
celsius = (reading * 5.0 / 1024 - 0.5) * 100       # 153 → 24.7 °C
```

24.7 °C, not 25: one step of the converter is 4.9 mV, half a degree. A real TMP36 adds an error of a degree or two of
its own, which the model leaves out. It needs a supply of 2.7 to 5.5 V; give it less and the solver says its reading
means nothing.

## Move: the servo

A servo turns its arm to the angle its **signal** asks for. The signal is a pulse every 20 ms, 544 µs long for 0° and
2400 µs for 180°: Arduino's `Servo.write` sends exactly that, and so does `uno.servo_write(9, degrees)`.

```
== The room at 25 °C ==
SERVO1 is moving: pin D9's pulses tell it to turn to 111 degrees. Its arm is at 90 degrees. It draws 250 mA from its 4.99 V supply.
```

The pin only sends the pulses. The servo's motor takes its current from **5V**: 10 mA while it holds still, about
250 mA while it moves, and 650 mA if it is held so it cannot turn (*stalled*). The last part of the output stalls it:

```
5V supply carries 650 mA, more than the 500 mA it is rated for (the USB supply's 500 mA fuse).
```

That is why bigger servo projects give the servos their own supply, with its GND joined to the board's.

The arm is still at 90 degrees: this sketch never lets the board's time pass. `uno.advance(seconds)` does, and the
arm turns, at 600 degrees a second with nothing on it. Put something on it and it works harder:
`c.servo("5V", "GND", "D9", mass_g=49, arm_mm=50)` carries 49 g at 50 mm from the shaft, and gravity pulls with 14 %
of the most an SG90 can push. It turns more slowly and draws more; with 400 g it cannot lift at all, and stalls.
`examples/43_lean_servo.py` uses one to keep a body upright, from an MPU-6050's lean
([Parts and models](../reference/Parts_and_Models.md#servo--typical--repath-only)).

### A real body on the servo

A body is not a point. A block 220 mm tall is harder to get turning than the same grams all at its centre: its top
and bottom are further from the shaft. `funground_circuits.body` adds the pieces up, and the servo carries all of
it:

```python
from funground_circuits.body import STAND_IN       # physics' body: a 48.9 g block and a 2 g sensor

ankle = c.servo("5V", "GND", "D9", angle=80, name="ANKLE", **STAND_IN.servo_load())
imu = c.mpu6050("5V", "GND", "A4", "A5", on="ANKLE", at_mm=95.3)   # stuck on the body
```

`on="ANKLE"` puts the sensor on the body: nobody sets its pitch by hand any more; it leans and turns with the body.
`examples/44_stand_on_a_servo.py` starts with the body leaning 10°, and a sketch reads the sensor 300 times a second
and decides 30 times a second, with a **PD controller**: it turns the ankle against the lean (P, *proportional*)
and against how fast the lean is changing (D, *derivative*).

```
from a 10 degree lean, after a second it leans at most 0.2 degrees
with the foot rocking 8 degrees each way, after two seconds the body leans at most 1.7 degrees
the servo drew at most 650 mA; more than the USB supply's 500 mA in 7 of 180 decisions
so on a real board give the servo its own 5 V supply, its GND joined to the Uno's: USB's 500 mA is not enough for it
```

Each snap of the ankle draws the servo's stall current, 650 mA, for a few milliseconds: more than USB's 500 mA. On a
real build this servo needs its own 5 V supply (four rechargeable AA cells, 4.8 V, or a 5 V adapter), with its GND joined to the Uno's.

Three things the circuit taught the sketch on the way:

1. **Read faster than you decide.** The ankle turns 10° in about 40 ms. Read only at each decision (every 33 ms) and
   the gyroscope's turning is mostly over by then: the lean the filter adds up is wrong, and the body wobbles.
2. **Set the gyroscope's range.** Snapping the body, the ankle passes 250 °/s, the most the gyroscope reads at
   power-up: its numbers stop at 32767. The sketch sets it to ±500 °/s.
3. **The accelerometer feels the swing.** 95 mm up, a snap pushes the sensor sideways at up to 3.5 g, and gravity's
   pitch jumps by tens of degrees. The filter trusts it only slowly (0.2 % each reading).

Physics simulates the rest, the rocker foot rolling on the ground. Here the servo's case stays put (or is tilted by
a stand-in that does not answer back), so a servo held still holds the body up; on physics' rocker it falls over.

## Sound: the piezo buzzer

At 35 °C the sketch calls `uno.tone(8, 880)`: pin 8 switches between 5 V and 0 V 880 times a second.

```
PZ1 is driven by pin D8 at 880 Hz, so it sounds near A5; each edge charges or empties its 20 nF, a spike of up to 40 mA.
```

A piezo disc is, to the circuit, a small **capacitor**. Each edge of the tone fills or empties it in well under a
microsecond, and the disc bends a little each time: that is the click you hear, 880 times a second. Each spike is
limited only by the pin's 25 Ω and the resistor. Without the 100 Ω it would be 200 mA, past the pin's 40 mA absolute
maximum, and the solver reports that. Real boards usually survive such short spikes, but a 100 Ω resistor costs
nothing.

## One more: how far away is it?

An **HC-SR04** measures distance with sound. Send its **trig** pin HIGH for 10 µs, and it sends a burst of sound too
high to hear; its **echo** pin then stays HIGH until the sound comes back. Sound covers a centimetre there and back in
58 µs, so `cm = microseconds / 58`.

```
python examples/20_distance.py
```

```
Something 42 cm away: the echo lasts 2449 µs, so the sketch says 42.2 cm.
Forgot delayMicroseconds(10)? pulse_in gives 0 after waiting a whole second.
```

`uno.pulse_in(10)` is Arduino's `pulseIn(10, HIGH)`: it waits for the echo and times it. If the trig pulse was too
short (or never sent), the sensor never answers, and `pulseIn` gives up after a second and returns 0. With nothing in
range the echo lasts 38 ms: that means "nothing there", not 655 cm.

## Explain

1. What does A0 read at 0 °C, and why is the sketch's answer half a degree out at 25 °C?
2. Where does a moving servo's 250 mA come from, and why does a stalled one cause a problem on USB?
3. Why does a piezo draw current only at the edges of a tone?
4. Why does an HC-SR04 sketch that leaves out `delayMicroseconds(10)` read 0?

**Done when** you can wire the thermometer on a real Uno from the drawing, and say which part of the board each part
leans on: A0's converter, the 5V supply, and pin 8's edges.

More: [the parts and their models](../reference/Parts_and_Models.md) (piezo buzzer, servo, TMP36).
