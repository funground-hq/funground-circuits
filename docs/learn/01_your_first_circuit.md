# Circuits lesson 1: Your first circuit

*Circuits · 15 minutes*

**You will** build a battery, a resistor and an LED in Python, and read what the solver says about each one.

**Open it:** [the example, `01_first_circuit.py`](../../examples/01_first_circuit.py)

This lesson has no window. The answers are printed in the terminal.

## The circuit

```
            R1 (470 Ω)              LED1 (green)
   plus ────/\/\/\/\──── a ─────────▶|─────────┐
    │                         anode    cathode  │
   (+)                                          │
   B1  9 V battery                              │
   (−)                                          │
    │                                           │
   GND ─────────────────────────────────────────┘
```

Read it from the battery's **+** end. The electricity goes through the resistor R1, then through the LED, and back
to the battery's **−** end. That is a whole loop, and a whole loop is called a **circuit**.

In code, each place where ends are joined gets a name. Here there are three: `"plus"`, `"a"` and `"GND"`. A named
place like this is called a **net** (some books say **node**). Two ends with the same net name are joined, just as if
a wire went between them.

```python
c = circuits.Circuit("first circuit")
c.battery("plus", "GND", volts=9)
c.resistor("plus", "a", ohms=470)
c.led("a", "GND", color="green")
```

## Run it

```
python examples/01_first_circuit.py
```

The first three lines you should see:

```
The LED's anode is at 2.22 volts.
R1 (470 Ω) has 6.78 V across it, so 14.4 mA flows through it (I = V / R), turning 97.8 mW into heat.
LED1 drops 2.22 V and carries 14.4 mA: 72% of its rated current.
```

## Three words: voltage, current, resistance

| Word | Think of it as | Unit | In this circuit |
|---|---|---|---|
| **voltage** | the push | volts (V) | the battery pushes with 9 V |
| **current** | how much flows each second | amps (A), or milliamps (mA): 1 mA = 0.001 A | 14.4 mA goes round the loop |
| **resistance** | how hard a part makes it to flow | ohms (Ω) | R1 is 470 Ω |

A voltage is always **between two places**. When we say "a is at 2.22 V", we mean 2.22 V above **ground**. Ground,
written `GND`, is the place we agree to call 0 V. Every circuit needs one, so that its voltages have something to be
measured from.

## How it works

`c.solve()` works out the voltage at every net and the current through every part. It hands the circuit to
**Repath**, a circuit simulator, which uses two rules:

1. Current is never lost. All that goes into a net comes out again.
2. Each part has its own rule linking its voltage and its current.

The rule for a resistor is **Ohm's law**:

```
   V = I × R          voltage = current × resistance
   I = V / R          so: current = voltage ÷ resistance
```

Check the solver's numbers by hand. The battery gives 9 V. The LED takes 2.22 V of it. That leaves
9 − 2.22 = 6.78 V across R1. So the current is 6.78 ÷ 470 = 0.0144 A, which is **14.4 mA**. That is what the solver
printed.

The resistor and the LED are in **series**: one after the other, on one path. So the same 14.4 mA goes through both.

**Power** is how fast a part turns electricity into something else. Power = volts × amps. R1 turns
6.78 × 0.0144 = 0.0978 W (97.8 mW) into heat.

## Reading `explain()`

`result.explain("R1")` writes a sentence from the solved numbers. It is the same text you see when you point at a
part on the bench in later lessons. It always says three things: how much **voltage** is across the part, how much
**current** goes through it, and how much **power** it uses. For an LED it also says how hard it is working: 72 % of
its **rating**, the most current it should carry for a long time (20 mA for a typical LED).

## Too small a resistor

The second half of the example swaps R1 for 100 Ω and solves again:

```
LED1 drops 2.3 V and carries 67 mA: 335% of its rated current. LED1 carries 67 mA, more than the 20 mA it is rated
for and its absolute maximum of 30 mA (a typical 5 mm LED). A real one would likely be damaged; this model does not
show the damage.
! R1 turns 449 mW into heat, more than its 250 mW rating (a common 1/4 W resistor).
```

Less resistance, more current. By hand: 9 − 2.3 = 6.7 V across R1, and 6.7 ÷ 100 = 0.067 A, which is 67 mA. Two
things are now over their rating:

- **The LED** carries 67 mA. Its rating is 20 mA, and its **absolute maximum**, the point where damage is likely, is
  30 mA.
- **The resistor** turns 6.7 × 0.067 = 0.449 W into heat. A common small resistor is rated for 0.25 W (a "quarter
  watt"). Too much power and a resistor gets hot.

The solver warns you, but it does not show smoke or a broken part. It only knows the numbers.

The last line, starting `model:`, says what the solver assumed about the LED. Lesson 9 is all about those lines.

## Change it

1. **Try 1000 Ω.** Change `ohms=100` on line 15 to `ohms=1000`. The LED now carries 6.82 mA, 34 % of its rating:
   dimmer, and safe.
2. **Find the edge.** Try 330 Ω. The LED carries 20.5 mA, just over its 20 mA rating, and the solver says so. Try
   220 Ω: 30.6 mA, past the absolute maximum.
3. **Break the path.** Change line 7 to `c.led("a", "b", color="green")`. Now the cathode goes to a net called `"b"`
   that nothing else touches. There is a gap, so no current flows. Read the new message.
4. **Two LEDs in series.** Put `c.led("a", "b", color="green")` and `c.led("b", "GND", color="green")` in place of
   line 7. With 470 Ω, each LED drops 2.2 V and both carry the same 9.79 mA.

## Common mistakes

- **No path back.** Every circuit needs a whole loop. If one end of a part goes to a net nothing else touches, no
  current flows through it.
- **No GND.** If no net is called `"GND"`, the solver stops: it has nothing to measure voltages from.
- **Mixing up mA and A.** 14.4 mA is 0.0144 A. Ohm's law wants amps, volts and ohms.

## Your turn

Use a red LED instead of a green one (`color="red"`) with 470 Ω. Before you run it, guess: will the current be more
or less than 14.4 mA? (A red LED takes a little less voltage than a green one, so more is left for the resistor.)

## Next

**[Circuits lesson 2: An LED on a pin →](02_an_led_on_a_pin.md)**
