# Circuits lesson 16: Find the fault

*Circuits · 25 minutes*

**You will** find what is wrong in three broken circuits using only meters, and say why each fault stops the circuit,
quoting what you measured. This is how people fix real circuits: measure first, then decide.

**Open it:** [the example, `17_find_the_fault.py`](../../examples/17_find_the_fault.py). It prints; no window.

```
python examples/17_find_the_fault.py
```

## How a case works

Each **case** is a circuit with one fault hidden in it, and a story: what someone saw go wrong. You get a **probe**:
the meters from lesson 11, and nothing else. The solver's problem list stays hidden until you have answered.

```python
from funground_circuits import faults

case = faults.case("dim LED")
print(case.story)
print(case.probe.table())              # every part: volts across, amps through
case.probe.volts("a", "GND")           # a voltmeter between two nets
case.probe.amps("LED1")                # an ammeter in series with a part
case.hint()                            # stuck? a hint, then a better one
```

Then answer with three things:

```python
case.answer(part, fault, why)
```

| | What to give |
|---|---|
| `part` | the part you blame, by name: `"R1"`, `"LED1"` |
| `fault` | which kind of fault (below) |
| `why` | a sentence that **quotes a reading**: `"LED1 carries only 0.146 mA"` |

The kinds of fault:

| Fault | It means | What you measure |
|---|---|---|
| `"backwards"` | a part that works one way round only is in the wrong way | the full voltage across it, the wrong way (a minus sign), and no current |
| `"open"` | a connection is missing: a broken wire, an open circuit | no current anywhere; the full voltage across the gap |
| `"wrong value"` | a part has the wrong value: the circuit works, but badly | a current far from what it should be |
| `"short"` | two points are joined that should not be | no voltage across the part that is skipped |

### Why the why must quote a reading

Anyone can guess "the resistor is wrong". The why is checked for a **number a meter really shows**, in the unit you
wrote, to the figures you wrote. `0.146 mA` and `146 µA` both quote the same reading; `0.136 mA` does not, because no
meter shows it. Name the part or net first: `"LED1 carries 0.146 mA"` is checked against LED1's readings only. A
resistor's value (`22 kΩ`) is not a reading, so it does not count. A tiny current the model leaks (a few picoamps)
reads `0`, as a real meter would show.

Answers come back like this:

```
Right: LED1, backwards. Your why quotes LED1 volts = -9 V; LED1 amps = 0 A. An LED conducts only from its anode
(+, the long leg) to its cathode (−). Turned round, it blocks: the whole 9 V sits across it, the wrong way, and no
current flows, so it cannot light.
```

A right part and fault with a why that quotes nothing gets "Right part and fault ... add the measurement that shows
it". A wrong answer gets a pointer: the right part but the wrong fault, or the right fault in the wrong part.

## The three cases

**1. Dark LED.** A 9 V battery, a 470 Ω resistor and a red LED. The LED should glow; it stays dark. *(Answered for
you in the example, as a model.)*

**2. Broken wire.** A 5 V battery, a 220 Ω resistor and a green LED in a loop. The LED stays dark, and every part
seems fine. *Look at the nets: `case.probe.nets`. Measure the voltage at each one. Where does 5 V stop?*

**3. Dim LED.** A 5 V battery, a resistor and a red LED. The LED is lit, but only just. *No part is broken, and the
solver itself finds no problem. Only measuring finds this one. How much current does a red LED need to glow brightly?
Then Ohm's law on R1: what resistance lets only the current you measured through?*

## After a right answer: what the solver says

```python
print(case.explain())
```

Once you have the right part and fault, this shows the solver's own problems and its explanation of every part
(lesson 7). Compare it with your why: did you see the same thing?

## Your log

Every answer, right or wrong, goes into a **log**. Print it, or save it for your teacher:

```python
log = faults.Log("your name")
case = faults.case("dim LED", log)
...
print(log)                             # ✓ found and explained, ~ right but no reading quoted, ✗ not right
log.save("find_the_fault.json")
```

```
your name: 3 of 3 cases found and explained
✓ dark LED: LED1, backwards. Why: LED1 has -9 V across it and 0 A through it
...
```

## What you learned

- Measure before deciding: a broken wire, a backwards part and a wrong value each leave a different trace on the
  meters.
- An explanation is only as good as the measurement it quotes.
- Some faults the solver cannot name (a wrong value is still a working circuit); measuring finds them.
