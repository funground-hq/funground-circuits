# Lesson 12: Nano or Uno

*10 minutes. You will move the night light from a Nano to an Uno, see what changes, and get a picture to wire a real
Uno from.*

An Uno is the bigger Arduino, the one with headers you push wires into. Inside, it has **the same chip** as the
Nano. So the same code, the same pins and the same numbers work on both; one word changes:

```python
nano = circuits.Nano(c)      # lessons 1 to 11
uno = circuits.Uno(c)        # this lesson
```

Run:

```
python examples/12_uno.py
```

It prints the night light's table (A0 reads 250 in the dark, simulated, exactly as on the Nano) and saves
`uno_wiring.svg`. Open that in a browser:

![The night light on an Uno](../images/uno_wiring.svg)

The yellow pins are the ones this circuit uses, and each lead says what goes on it: **D9** to the 220 Ω resistor
(R2), **A0** to the light sensor and the 10 kΩ resistor, **5V** to the light sensor, **GND** to the 10 kΩ resistor
and the LED. Wire a real Uno the same way and it is the same circuit.

## What is different

| Try this | Nano | Uno |
|---|---|---|
| `analog_read("A6")` | works: a Nano has A6 and A7 | *an Uno has no A6: its analogue pins are A0 to A5* |
| `analog_write(13, 100)` | refused: 13 cannot do PWM | refused the same way; the board marks the PWM pins with `~` |
| `mode(13, "input_pullup")` | the L light stays off | **the L light comes on** |

**Explain:** the last row. On a Nano, pin 13 feeds the L light through 1 kΩ, and a pull-up (about 35 kΩ) is far too
weak to light it. On an Uno, a small amplifier (a *buffer*) watches pin 13's voltage and drives the light itself. With
the pull-up, pin 13 sits at 5 V, so the buffer drives the light at full. The buffer takes no current from pin 13 at
all: check the pin's card on the bench.

**Done when** you can say which pin on a real Uno each wire of the night light goes to, and why the L light comes on
with the pull-up.

More: [the Uno reference](../reference/Uno.md).
