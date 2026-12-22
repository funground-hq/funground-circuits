# Circuits lesson 2: An LED on a pin

*Circuits · 20 minutes*

**You will** blink an LED from code on a simulated Arduino Uno, and work out the resistor it needs.

**Open it:** [the example, `02_bench_led.py`](../../examples/02_bench_led.py)

## Run it

```
python examples/02_bench_led.py
```

## What you see

![The bench titled "An LED on pin 9". A wire goes from pin D9 of the Uno through R1 (220 Ω) and LED1 (a red LED, glowing) to GND, with orange dots along it and 2.01 V written between the two parts. A list on the right shows R1, LED1 and pin D9; LED1's row says 2.01 V, 12.2 mA and 24.5 mW. Under the diagram a chart shows two square waves: D9 at 4.69 V in orange and the net a at 2.01 V in blue.](../images/bench_led.png)

The LED glows for half a second, then goes dark for half a second, again and again. The diagram shows the board and
your parts, joined by wires. The dots show the current going round. The list on the right has a row for each part.
Point at a part, or at its row, to read about it: the row then shows the part's voltage, current and power. The dark
panel under the diagram is a **scope**: a graph of voltage against time. Its two lines go up and down together, like
steps.

The Uno also has its own small orange light, called L, joined to pin 13. The bench draws it on the board only when
your sketch uses pin 13, so you do not see it here.

## The circuit

```
     inside the Uno                     on your bench
   ┌──────────────────────┐
   │  5 V or 0 V ─/\/\/\─ │── D9 ───/\/\/\/\──── a ────▶|──── GND
   │              25 Ω    │          R1 220 Ω         LED1 (red)
   └──────────────────────┘
```

```python
c = circuits.Circuit("An LED on pin 9")
uno = circuits.Uno(c)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="red")
```

Once there is a `Uno`, the net names `"D2"` to `"D13"`, `"A0"` to `"A5"`, `"5V"`, `"3V3"` and `"GND"` are its
pins. Writing `"D9"` joins the resistor to pin 9.

## What a pin is

A **pin** is one of the board's metal legs. When code makes a pin an **output**, it becomes a tiny power supply:

- `uno.write(9, 1)` sets it **HIGH**: about 5 V.
- `uno.write(9, 0)` sets it **LOW**: 0 V.

It is not a perfect 5 V. Inside the chip there is a little resistance, about **25 Ω**, between the 5 V and the pin.
The more current you take, the more the voltage at the pin sags. That is why the scope reads D9 at 4.69 V and not 5 V.

The line in `draw()` that blinks it:

```python
uno.write(9, f.frame_count // 30 % 2)       # on for half a second, off for half a second
```

`f.frame_count // 30` counts up by one every 30 frames, and `% 2` turns that into 0, 1, 0, 1… At 60 frames a second,
30 frames is half a second.

## Why an LED needs a resistor

An **LED** (light-emitting diode) is a light that only lets current through one way: in at its **anode** (the long
leg, +) and out at its **cathode** (the short leg, −). In the symbol, the triangle points the way current goes.

```
   anode  ──▶|──  cathode
   (+)            (−)
```

Once an LED is lit, it takes about the same voltage whatever the current: its **forward voltage**, about 2 V for a
red one. So it cannot limit its own current. Joined straight to a pin, it would take as much as it could get.
A resistor in series sets the current.

## Working out the resistor

Say you want about 12 mA, comfortably under the LED's 20 mA rating.

```
   the pin gives            5 V
   the red LED takes      − 2 V
   left for resistance      3 V

   R = V ÷ I = 3 ÷ 0.012 = 250 Ω
```

The pin already has about 25 Ω inside, so 250 − 25 = 225 Ω is left to add. Resistors come in standard values, and
the nearest is **220 Ω**.

Check it against the solver. Its LED drops 2.01 V, so 5 − 2.01 = 2.99 V is across 220 + 25 = 245 Ω.
2.99 ÷ 245 = 0.0122 A, which is **12.2 mA**. Point at LED1 on the bench:

```
LED1 drops 2.01 V and carries 12.2 mA: 61% of its rated current.
```

## Change it

1. **A bigger resistor.** Change `220` to `1000`. The LED carries 2.99 mA, 15 % of its rating. It glows much more
   faintly. The pin now reads 4.93 V: less current, less sag.
2. **Turn the LED round.** Change the LED line to `c.led("GND", "a", color="red")`. Now its cathode faces the pin.
   It never lights. While the pin is HIGH, the LED gets an orange box, and pointing at it says:

   ```
   LED1 is reverse biased: its cathode is 5 V above its anode, so only 0 A flows. An LED conducts only from
   anode (+) to cathode (-).
   ```

   **Reverse biased** means put in the wrong way round. So little gets through that the solver says 0 A.
3. **Another colour.** Try `color="blue"`. Blue LEDs need about 3 V, so less is left for the resistor: 8.21 mA,
   41 % of its rating.
4. **Blink faster.** Change `// 30` to `// 10`. Watch the scope's steps get narrower.

## When nothing happens

- **The LED never lights.** Is it the right way round? The anode (the first net you give `c.led`) must face the pin.
- **The LED has a red box round it.** Too much current. Did you leave the resistor out? Lesson 7 shows what happens.
- **The window opens but nothing changes.** The circuit's time may be paused. Press **Space**.

## Your turn

Add a second LED, green, on pin 10 with its own 220 Ω resistor. Make it blink the other way round: on while the
red one is off. Hint: `1 - (f.frame_count // 30 % 2)`.

## Next

**[Circuits lesson 3: A knob on A0 →](03_a_knob_on_a0.md)**
