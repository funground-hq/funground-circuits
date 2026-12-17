# Circuits lesson 15: Power and safety

*Circuits · 15 minutes*

**You will** work out how long a battery lasts, see what changes it, and learn the three ways the solver warns you
that a circuit is unsafe.

**Open it:** [the example, `16_battery_life.py`](../../examples/16_battery_life.py). It prints its answers; no window.

```
python examples/16_battery_life.py
```

## How long does a battery last?

A battery holds a fixed amount of charge, its **capacity**. It is printed on the battery (or in its datasheet) in
**milliamp-hours, mAh**: 550 mAh can give 550 mA for one hour, or 55 mA for ten hours, or 5.5 mA for a hundred.

```
                capacity (mAh) × usable share
   hours  =   ─────────────────────────────────
                      current drawn (mA)
```

The **usable share** is there because a battery's voltage falls as it empties. Long before it is truly empty, it is
too low for the circuit. funground takes 80 % as usable.

```python
c = circuits.Circuit()
c.battery("plus", "GND", volts=9)
c.resistor("plus", "a", ohms=470)
c.led("a", "GND", color="red")
print(c.solve().battery_life())
```

```
B1 gives 14.8 mA. At that draw, 80 % of its 550 mAh lasts about 29.6 hours.
  model (simplified): it gives 14.8 mA all the time
  model (simplified): 80 % of its capacity is usable before its voltage falls too far
  model (simplified): it loses no charge by itself, sitting unused
  model (typical): its capacity is 550 mAh: a 9 V (PP3) alkaline battery, at a low steady draw
```

Check the sum: 550 × 0.8 ÷ 14.8 = 29.7, and 29.6 once it is worked out from the exact current. Every number in
the answer comes from somewhere, and the `model` lines below it say what was **assumed** to get it.

| Assumed | Why it matters |
|---|---|
| the draw stays the same | a night light that is off in daylight draws less, so it lasts longer |
| 80 % is usable | it depends on how low a voltage the circuit can still work at |
| no charge is lost sitting unused | real alkaline cells slowly lose charge on a shelf over the years |
| 550 mAh (`typical`) | that is for a gentle draw; a heavy one gets less out of a battery |

**Try it:** change the resistor to 2200 Ω. The LED is dimmer, the current is about a fifth (3.21 mA), and the
battery lasts between four and five times longer: **5.71 days**.

### Batteries funground knows, and ones it does not

For a common battery voltage, funground uses a typical capacity:

| Volts | Taken as | Capacity |
|---|---|---|
| 1.5 | one AA alkaline cell | 2500 mAh |
| 3 | two AA alkaline cells | 2500 mAh |
| 4.5 | three AA alkaline cells | 2500 mAh |
| 6 | four AA alkaline cells | 2500 mAh |
| 9 | a 9 V (PP3) alkaline battery | 550 mAh |

Cells in a row add up their **voltage**, not their capacity: two AA cells give 3 V and still 2500 mAh.

For any other voltage, the capacity is **not known**, and the answer says so instead of guessing:

```
B1 gives 12 mA, but its capacity is not known, so how long it lasts cannot be worked out. Give it one: circuit.battery(..., mah=...).
```

Give it the number printed on your battery: `c.battery("plus", "GND", volts=12, mah=2000)`. The battery's record
(`print(c["B1"].record())`, lesson 9) shows the capacity and where it came from.

## Three warnings about safety

### 1. A short

A **short** is a path with (almost) no resistance straight across a battery: a wire, or a closed switch. With no
resistor to limit it, the current is as large as the battery can push.

```
! B1 is shorted: its two ends are joined by wire or a closed switch, so only its own 1.5 Ω limits the current, 5.96 A. A real battery would get hot, and its voltage would fall.
```

Every real battery has a little resistance inside it (its **internal resistance**: about 1 to 2 Ω for a 9 V one).
That alone limits the current: 9 V ÷ 1.51 Ω (its 1.5 Ω and the switch's 0.01 Ω) is about 6 A. That is enough to
make a battery hot to touch. A battery with no `ohms=` is ideal; a short across it cannot be solved at all, so the
solver stops and says so (lesson 7).

### 2. Too much current

A part carrying more than its rating is flagged (`over_rating`), as in lesson 7:

```
! LED1 carries 42 mA, more than the 20 mA it is rated for and its absolute maximum of 30 mA (a typical 5 mm LED). A real one would likely be damaged; this model does not show the damage.
```

### 3. No rating is known

Some parts have no rating in funground, the battery among them. Nothing can warn you about those, so funground says
that instead of staying quiet:

```
B1 gives 42 mA into the circuit at 3 V. No rating is known for B1, so nothing here will warn you if it is pushed too far; check its datasheet.
```

## What you learned

- How long a battery lasts = capacity × usable share ÷ current. Less current, longer life.
- The answer states what it assumed. A capacity funground does not know is said to be unknown.
- A short, too much current, and "no rating is known" are the three safety messages.

**Next:** use the instruments (lesson 11) to find what draws the most current in your own circuit, and make it last
longer.
