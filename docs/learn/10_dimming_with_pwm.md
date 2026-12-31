# Circuits lesson 10: Dimming with PWM

*Circuits · 20 minutes*

**You will** dim an LED with a knob, the way an Arduino does it: by switching the pin on and off very fast.

**Open it:** [the example, `09_fade.py`](../../examples/09_fade.py)

## Run it

```
python examples/09_fade.py
```

Drag the slider in the **POT1** row, at the right of the window. The green LED gets brighter and dimmer.

## What you see

![The bench titled "Dimming an LED with PWM". A diagram has a knob into A0 on the Uno's left, marked 3 V and "reads 614", and a 220 Ω resistor and a glowing green LED from D9 on its right. The POT1 slider is at 60 %. The LED1 row says 6.84 mA. The chart shows A0 at 614, shaded and labelled "LED1 on". Below: "A0 reads 614, so analog_write(9, 153): on 60 % of the time".](../images/fade.png)

With the knob at 60 %, A0 reads 614. The code turns that into 153, and pin 9 is on **60 % of the time**. The LED
carries 6.84 mA **on average**. While a pin is doing this, the volts, current and power on the bench are averages.

## A pin cannot give "a bit of" 5 V

A digital pin is either HIGH (5 V) or LOW (0 V). There is nothing in between. So how do you dim an LED?

You switch it on and off, faster than an eye can follow:

```
   5 V ┐ ┌──┐  ┌──┐  ┌──┐  ┌──┐  ┌──┐
       │ │  │  │  │  │  │  │  │  │  │      on 60 % of each period
   0 V └─┘  └──┘  └──┘  └──┘  └──┘  └──
        ◀──▶
        one period: about 2 ms (490 times a second)
```

This is **PWM**, short for **pulse-width modulation**. "Pulse width" is how long each "on" lasts, and "modulation"
means changing it. The share of the time the pin is on is the **duty cycle**: 60 % here.

Your eye cannot see 490 flashes a second. It sees the **average** light: on for 60 % of the time gives 60 % of the
light, and looks like a dimmer LED.

## The code

```python
knob = uno.analog_read("A0")     # 0 to 1023
level = knob // 4                 # 0 to 255
uno.analog_write(9, level)
```

`analog_write(pin, value)` takes 0 to 255. The pin is on for value ÷ 255 of each period: 153 ÷ 255 = 60 %. 0 is
always off and 255 always on. On a real Arduino this is `analogWrite(9, level)`: the same name, the same numbers.

`//` divides and drops what is left over, so 614 // 4 is 153. It squeezes 0 to 1023 into 0 to 255.

Only some pins can do PWM. On an Uno they are **3, 5, 6, 9, 10 and 11** (marked ~ on the board). Pins 5 and 6
switch about 980 times a second, and the others about 490. Try `uno.analog_write(4, 100)` and you get an error that
says so. `uno.write(9, 1)` stops the PWM, as `digitalWrite` does on a real board.

## Why not just use a lower voltage?

You might think 60 % of the time at 5 V is the same as 3 V all the time. For an LED it is not.

| What drives the LED (220 Ω in front) | Its current |
|---|---|
| 5 V all the time | 11.40 mA |
| PWM 60 %: 5 V for 60 % of the time | 6.84 mA on average, which is exactly 60 % of 11.40 mA |
| A steady 3 V | 3.49 mA |
| A steady 1.25 V (25 % of 5 V) | 0 mA: below the LED's turn-on voltage, so it stays dark |

An LED needs about 2 V before any current flows (lesson 2). A steady 3 V leaves only 0.8 V for the resistor. PWM
always gives the LED the full 5 V when it is on, so each pulse is a full-strength pulse, and only how long it lasts
changes. That is why PWM dimming is smooth all the way down, and why the solver has to work out the on and off
parts separately and then average them, not just use the average voltage.

## How it works: averages

The solver works out the circuit **twice**: once with pin 9 HIGH and once with it LOW. Then it weights each answer
by how long it lasts: 60 % and 40 %.

```
   average = 60 % × (the answer with the pin on) + 40 % × (the answer with it off)
           = 0.6 × 11.40 mA + 0.4 × 0 mA = 6.84 mA
```

A real multimeter does the same: it is too slow to follow 490 flashes, so it shows the average. So does the bench.

The **peak** still matters. Pin 9's rating (20 mA, 40 mA at most) is for the current **at any moment**, not the
average. Put a 50 Ω resistor on pin 9 with `analog_write(9, 64)` (25 %): on average it is only about 17 mA, but
while on it is 67 mA, and the bench warns about that.

## Smoothing PWM into a voltage

A capacitor (lesson 6) can turn PWM into a steady voltage. Put a resistor and a capacitor after the pin:

```python
c.resistor("D9", "f", 10_000)
c.capacitor("f", "GND", 10e-6)    # time constant: 10,000 × 0.00001 = 0.1 s
uno.analog_write(9, 64)          # 25 %
```

The capacitor fills during each "on" and empties a little during each "off". It is far too slow (0.1 s) to follow
2 ms flashes, so it settles near the average: 25 % of 5 V is about **1.25 V**. Here the solver does follow every
flash: it stops at each switch, 980 times a second, so this costs more work than a plain LED.

## Try this

1. Turn the knob all the way down, then all the way up. Point at pin D9's row. What does it say at 0 and at 255?
2. Change `color="green"` to `color="blue"`. A blue LED needs about 3 V before it turns on. Does PWM still dim it
   smoothly?
3. Change the 220 Ω resistor to `50` and turn the knob to about 25 %. Which part turns red, and what does the message
   say about the current while on and the average?
4. Add the resistor and capacitor above to a new circuit, run it for a second with `c.run(1.0)`, and print
   `c["C1"].volts`. Is it close to 1.25 V?

## Words

- **PWM (pulse-width modulation):** switching a pin on and off fast, so its average is somewhere between off and on.
- **Duty cycle:** the share of each period the pin is on, as a percentage.
- **Period:** the time for one on-and-off. At 490 times a second, about 2 ms.
- **Average:** what a slow meter or your eye sees when something switches too fast to follow.

## Next

**[Circuits lesson 11: Measuring →](11_measuring.md)**
