# Circuits lesson 7: When things go wrong

*Circuits · 20 minutes*

**You will** make the six mistakes the solver knows about, on purpose, and learn to read what it says.

**Open it:** [the example, `07_mistakes.py`](../../examples/07_mistakes.py)

## Run it

```
python examples/07_mistakes.py
```

Point at each card with a coloured border.

## What you see

![The bench titled "What went wrong?". The "no resistor" LED glows bright red with 115 mA and has a red border. The "backwards" LED is dark with an orange border and shows −5 V. The "loose wire" resistor has an orange border and 0 A. Pin D9 has a red border and 115 mA. On the right, four red messages explain each problem.](../images/mistakes.png)

A **red** border means too much: a part is past its rating, or a source is shorted. An **orange** border means
something is missing or the wrong way round. The list on the right gives every problem in words.

The six kinds of problem are below. Each has a name the code uses (its `kind`), a picture, and the message the solver
really gives. You can list them yourself:

```python
for problem in result.problems:
    print(problem.kind, problem.part, problem)
```

## 1. `over_rating`: more than a part can take

Every part has a **rating**: the most current, or power, it should handle for long. Past its **absolute maximum**,
damage is likely. In the example, an LED goes straight onto pin 9 with no resistor:

```
   D9 ────▶|──── GND          (nothing limits the current)
       "no resistor"
```

```
no resistor carries 115 mA, more than the 20 mA it is rated for and its absolute maximum of 30 mA (a typical 5 mm
LED). A real one would likely be damaged; this model does not show the damage.
pin D9 carries 115 mA, more than the 20 mA it is rated for and its absolute maximum of 40 mA (the ATmega328P
datasheet). A real one would likely be damaged; this model does not show the damage.
```

Two parts are hurt by one mistake: the LED **and the pin**. Only the pin's 25 Ω inside limits the current. A real
pin would not give quite this much (it is not a perfect 25 Ω), but it would still be far too much.

A resistor can be over its rating too, by power. With a 47 Ω resistor straight across a 5 V battery:

```
R1 turns 532 mW into heat, more than its 250 mW rating (a common 1/4 W resistor).
```

**Fix:** a bigger resistor. Work it out with Ohm's law, as in lesson 2.

## 2. `reversed`: a diode the wrong way round

```
   D10 ──/\/\/\── b ──|◀──── GND       (cathode faces the pin: blocked)
        R1 220 Ω       "backwards"
```

```
backwards is reverse biased: its cathode is 5 V above its anode, so only 5 pA flows. An LED conducts only from
anode (+) to cathode (-).
```

**Reverse biased** means the diode is turned against the current. Nothing is damaged at 5 V; the LED just stays
dark. **Fix:** swap its two nets, so the anode faces the pin.

## 3. `open`: an end joined to nothing

```
   D11 ──/\/\/\── loose          (and then… nothing)
       "loose wire"
```

```
The b end of loose wire (net loose) is not joined to anything, so no current can flow through loose wire (an open
circuit).
```

An **open circuit** is a gap. Current needs a whole loop, and here the loop stops at `"loose"`. This is the
simulated version of a wire that has slipped out of its hole. Often it is a typing mistake: `"a"` in one place and
`"A"` in another are two different nets.

**Fix:** join the loose end to where it should go.

## 4. `floating`: a net with nothing to set its voltage

```
   A0 ──/\/\/\── x               (A0 is an input: it measures, it does not push)
         R1
```

Build it: `c = circuits.Circuit(); nano = circuits.Nano(c); c.resistor("A0", "x", 10_000)`, then
`nano.analog_read("A0")`. Among the problems:

```
A0 is not joined to anything that sets its voltage (an open circuit). A meter there reads whatever it picks up.
```

A net is **floating** when there is no path for steady current from it to GND. Nothing decides its voltage. On a real
board, a floating input reads random numbers. Lesson 5 fixed one with a pull-up. (The simulation reads 0 there; it
cannot copy the randomness.)

## 5. `short`: a source with its ends joined

```
   plus ──┬───────────┐
          │           │
         B1 9 V      ─o─o─  S1 (closed)
          │           │
   GND ───┴───────────┘
```

```python
c = circuits.Circuit()
c.battery("plus", "GND", 9)
c.switch("plus", "GND", closed=True)
```

```
B1 is shorted: its two ends are joined by wire or a closed switch, so an ideal source would push an unlimited
current. A real battery would get hot and its voltage would fall.
```

A **short circuit** joins two nets with (almost) no resistance. Ohm's law says I = V ÷ R, and R is almost 0, so the
current is enormous. The solver stops here: `result.ok` is `False`, and there are no voltages to show.

A source with a little resistance of its own (`c.battery("plus", "GND", 9, ohms=0.5)`, or a board's 5V pin) can be
solved even when shorted. Then you do get an answer, still a `short` and listed first: all the current it can push,
and almost no voltage left across it.

## 6. `no_ground`: nothing called GND

```
   plus ──/\/\/\── a ──▶|── minus      (and no net named "GND")
```

```python
c = circuits.Circuit()
c.battery("plus", "minus", 9)
c.resistor("plus", "a", 470)
c.led("a", "minus")
```

```
Nothing is joined to GND, so no voltage has a reference.
```

Voltages are always measured from somewhere. Without a **ground**, the solver cannot say what any voltage is.
**Fix:** call the battery's minus end `"GND"`.

## Change it

1. **Fix all three.** In the example, put a 220 Ω resistor before the "no resistor" LED, swap the nets of
   "backwards", and join `"loose"` to an LED going to GND. Run it again. No borders.
2. **Make a typing mistake.** Write `"gnd"` for one end and `"GND"` for another. Both are taken as ground, so it
   still works. Now try `"Gnd"`: that is just a net name, and you get an `open` problem.
3. **Short the board.** Add `c.switch("D9", "GND", closed=True)` to a new Nano with pin 9 HIGH. The pin gives
   200 mA, five times its absolute maximum.

## Islands

If parts are joined only to each other, in a little island with no path to GND at all (two resistors between `"x"`
and `"y"`, say), nothing decides the island's voltage. You get a `floating` problem for each of its nets, and the
meters there read 0. Join the island to the rest of the circuit.

(Behind the scenes the solver puts a tiny conductance, a millionth of a millionth of a siemens, from every net to GND.
That is what lets it give an answer at all, the way SPICE does. It is far too small to change any reading you will
see.)

## Mistakes on purpose, on a breadboard

On a breadboard these mistakes are easy to make by accident. The [breadboard view](on_a_breadboard.md) refuses them
as you place the parts, and tells you why. To see what one would do, make it **on purpose**:

```python
layout.place("LED1", anode="d25", cathode="d24", on_purpose=True)   # turned round
layout.wire("T+3", "T-3", on_purpose=True)                           # 5V straight to GND
```

Then run the program on the circuit the breadboard really builds (`as_built=layout`). The problems are the same
ones as above, now caused by where a leg went:

```
python examples/breadboard/mistakes_on_purpose.py
```

```
== An LED turned round ==
Run on the circuit the breadboard builds: not the document's:
      - in column 25, a–e, the breadboard puts legs the document has on GND and a together, on one net (GND)
      - in column 24, a–e, the breadboard puts legs the document has on GND and a together, on one net (a)
FAIL  LED1 is lit at 1.5 s (at 1.500 s): it carries 0.00 mA
  The circuit says: LED1 is reverse biased: its cathode is 5 V above its anode, so only 0 A flows. An LED
  conducts only from anode (+) to cathode (-).
```

(Long lines are wrapped here.)

The wire across the rails is the worst one. It is a `short` (section 5), on a real supply this time: one with a
little resistance of its own, so there is an answer, and a frightening one: `5V supply is shorted: ... it pushes
all it can, 98 A through its own 50 mΩ`, then `5V supply carries 98 A, more than the 500 mA it is rated for`. A
real USB port cuts the power, or worse. Here, nothing is harmed.

## Your turn

Build a circuit with exactly one of each `open`, `reversed` and `over_rating` problem, without looking at the
example. Print `problem.kind` for each to check.

## Next

**[Circuits lesson 8: Board lessons without a board →](08_board_lessons_without_a_board.md)**
