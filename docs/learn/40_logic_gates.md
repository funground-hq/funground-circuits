# 40. Logic gates

**The new idea:** a **logic gate** looks at its inputs, each HIGH or LOW, and sets its output by a fixed rule. AND,
OR, XOR and NAND are four rules. Every computer is built from gates like these, wired one into the next.

**Open it:** [the example, `43_logic_gates.py`](../../examples/43_logic_gates.py) · **Time:** about 25 minutes ·
**You need:** [lesson 5](05_buttons_and_pull_ups.md) (a switch and its resistor),
[lesson 26](26_eight_leds_from_three_pins.md) (a 74HC chip)

## Words for this lesson

| Word | What it means |
|---|---|
| **logic level** | An input read as HIGH (1, near 5 V) or LOW (0, near 0 V). A 74HC chip reads HIGH above 0.7 of its supply (3.5 V at 5 V) and LOW below 0.3 of it (1.5 V). |
| **gate** | A tiny circuit with one output and a rule: for these inputs, this output. |
| **truth table** | The rule written out: every way the inputs can be, and the output for each. |
| **AND** | HIGH only when both inputs are HIGH. |
| **OR** | HIGH when either input is HIGH (or both). |
| **XOR** (exclusive or) | HIGH when the inputs differ. |
| **NAND** (not and) | The opposite of AND: LOW only when both inputs are HIGH. |
| **NOT** (an inverter) | One input, and the opposite out. A NAND with its two inputs joined is one. |
| **pull-down resistor** | A resistor from an input to GND: when nothing else drives the input, it is a clear LOW. |
| **float** | An input joined to nothing that sets its voltage. A logic chip reads it as HIGH or LOW by chance. |

## The circuit

```
   5V ──o/o── A ──┬───────────────┬─── 1A of each chip
        SA        │               │
                10 kΩ          (pull-down)
                  │
                 GND             B is the same, with switch SB

   74HC08 (AND) ─ 1Y ─ 1 kΩ ─ LED ─ GND
   74HC32 (OR)  ─ 1Y ─ 1 kΩ ─ LED ─ GND
   74HC86 (XOR) ─ 1Y ─ 1 kΩ ─ LED ─ GND
   74HC00 (NAND)─ 1Y ─ 1 kΩ ─ LED ─ GND      gate 2 of the 74HC00, both inputs on A: a NOT
```

Each switch closed puts 5 V on its input: HIGH. Open, its 10 kΩ resistor pulls the input to GND: LOW. All four chips
share one pinout, so one picture does for all of them:

```
            +----u----+
      1A  1 |         | 14  VCC  ── 5V
      1B  2 |         | 13  4B
      1Y  3 |  74HC08 | 12  4A
      2A  4 |  74HC32 | 11  4Y
      2B  5 |  74HC86 | 10  3B
      2Y  6 |  74HC00 |  9  3A
     GND  7 |         |  8  3Y
            +---------+
```

```python
c.gates("74hc08", "5V", "GND", [("A", "B", "and")], name="U1")    # gate 1: inputs A and B, output "and"
c.gates("74hc00", "5V", "GND", [("A", "B", "nand"), ("A", "A", "not")], name="U4")
```

A gate you leave out has its inputs tied to GND. A real chip needs that too: an unused input left floating makes the
gate switch by itself, and draws current while it does.

## What you will see

```
 A B | AND  OR  XOR  NAND | NOT A
 0 0 |  0    0    0    1   |   1
 0 1 |  0    1    1    1   |   1
 1 0 |  0    1    1    1   |   0
 1 1 |  1    1    0    0   |   0
```

Read down a column and you have that gate's truth table. Each 1 is a lit LED, with about 3 mA through it:

```
LED and drops 1.94 V and carries 2.97 mA: 15% of its rated current.
```

## Two gates add two bits

In binary, 0 + 0 = 0, 0 + 1 = 1, 1 + 0 = 1, and 1 + 1 = 2, written `10`. The right-hand digit (the **sum**) is 1 when
exactly one input is 1: that is XOR. The left-hand digit (the **carry**) is 1 only when both are: that is AND.

```
  A + B = carry sum        carry = A AND B
  0 + 0 =   0    0         sum   = A XOR B
  0 + 1 =   0    1
  1 + 0 =   0    1         Chain these (with an OR for the carries) and you add numbers of any length:
  1 + 1 =   1    0         that is how a computer adds.
```

## The mistake: an input with no resistor

The example takes away B's 10 kΩ resistor and opens its switch. Nothing sets B now, and the circuit says so:

```
B is not joined to anything that sets its voltage (an open circuit). ... It is U1's 1B, U2's 1B, U3's 1B, U4's 1B,
each a logic input: a real one left like this reads HIGH or LOW by itself, and can change when a hand comes near.
Give the net a resistor to GND (or to 5V), so that it has a level when nothing else drives it.
```

## How true is it?

- **Its logic, at each solve.** An output follows its inputs at the next solve. How long a real gate takes (a few
  nanoseconds) is not modelled.
- **Each output is a switch** to 5 V or GND through about 30 Ω, so a lit LED pulls a HIGH output down a little.
- **Only the total is checked**: 50 mA through the chip's VCC or GND.
- **A floating input** keeps whatever it last read, here; a real one wanders. Either way, the circuit warns.

## Try this

1. Make an OR from NANDs: NOT A and NOT B into a NAND. Check its truth table against the 74HC32's.
2. Make XOR from four NANDs (look it up, or work it out). NAND alone can make every other gate.
3. Change a pull-down to a **pull-up** (10 kΩ to 5V) and the switch to go to GND. What changes in the table?

## Summary

- A gate: inputs HIGH or LOW, an output by a fixed rule. A truth table lists every case.
- AND, OR, XOR, NAND; a NOT from a NAND. XOR and AND together add two bits.
- Every input needs a level: a resistor to GND (or 5V) when nothing else drives it.
