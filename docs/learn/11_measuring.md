# Circuits lesson 11: Measuring

*Circuits · 20 minutes*

**You will** use the bench's instruments: moving dots that show which way current flows, a voltmeter you can move,
and a cursor on the scope that reads one moment. You will use them to measure a capacitor's time constant yourself.

**Open it:** [the example, `06_capacitor_scope.py`](../../examples/06_capacitor_scope.py), the circuit from
[lesson 6](06_capacitors_take_time.md)

## Run it

```
python examples/06_capacitor_scope.py
```

Pin D9 goes HIGH for two seconds, then LOW for two. It charges a 100 µF capacitor through a 10 kΩ resistor, so the
**time constant** is R × C = 10,000 Ω × 0.0001 F = **1 second**.

![The bench for "Charging a capacitor" at 2.65 s, just after D9 went LOW. A diagram shows R1 from D9 to A0 and C1 from A0 to GND, with orange dots along the wires, and the voltmeter's + mark at D9 and − mark at A0. The voltmeter row reads −2.25 V and R1's row −225 µA. On the chart, a grey marker line sits at the start of the charging curve and a white cursor line 1 s later; the readout says "1.6 s ago, Δt 1 s", D9 5 V, and A0 664 with Δ 615.](../images/measuring.png)

## Instrument 1: moving dots for the current

Orange **dots** move along the wires the way the current flows. They move faster when there is more current, in three
steps: under 1 mA, under 10 mA, and more. With almost no current (under 50 µA) there are no dots. Press **A** to hide
the dots, and again to bring them back.

Watch the dots on R1's wire when D9 switches:

| | D9 is HIGH | D9 has just gone LOW |
|---|---|---|
| The dots move | from D9, through R1, to A0 | **from A0, through R1, to D9** |
| Pin D9 | current flows out of the board | current flows **into** the board |

When D9 goes LOW, the capacitor gives back the electricity it stored. It pushes current the other way through R1 and
into the pin. Half a second after D9 goes LOW, 262 µA flows back from A0 to D9. Point at R1, and its row reads
−262 µA at that moment. The minus sign means the current goes backwards: from R1's second end, A0, to its first, D9.

Inside a battery the current goes from minus to plus: in at minus, out at plus.

> **Which way is "the way current flows"?** The dots show **conventional current**: from plus to minus through the
> circuit, the way every textbook and datasheet draws it. Electrons, the tiny charged particles that really move in a
> wire, go the opposite way. Engineers kept the old direction because the sums come out the same.

## Instrument 2: a voltmeter you can move

The top row of the list is a **voltmeter**. It reads the voltage between its **+** lead and its **−** lead, and like
an ideal meter it takes no current from the circuit. A red **+** mark and a black **−** mark in the diagram show where
its leads touch. This example starts it across R1: + on D9, − on A0.

- **Click the left half** of the row to move the + lead to the next net.
- **Click the right half** to move the − lead.

Ground (GND) comes first in the list, then every net a part on the bench touches.

Across R1, the voltmeter shows the voltage that drives the current through it. It starts near 5 V and falls as the
capacitor fills: 3.03 V after 0.5 s, 1.84 V after 1 s, 0.68 V after 2 s. By Ohm's law, the current falls in step:
1.84 V / 10 kΩ = 184 µA.

If a lead is on a **floating** net, the row shows a dash and says so. No number is better than a made-up one.

To put a voltmeter on your own bench:

```python
bench = circuits.Bench(uno, scope=["A0"], voltmeter=("A0", "GND"))
```

## Instrument 3: the scope's cursor and marker

**Point at the scope**, the chart under the diagram. A white line follows the mouse, and the top right of the scope
lists the time and every trace's reading at that moment: D9 in volts, and A0 as the number your code reads, from 0 to
1023 (1023 is 5 V). Pause first (**Space**) so the traces keep still.

**Click on the scope** to leave a grey **marker** there. Now, as you point elsewhere, the readings also show **Δt**
(the time from the marker, said "delta t") and **ΔV** (how much each voltage changed since the marker; for A0 it says
**Δ**, the change in the number). Click again to
take the marker away. A marker that scrolls off the left edge goes away by itself.

The scope keeps one reading each time the circuit moves on. Between two readings, the cursor shows the **earlier**
one: a voltage the circuit really had, never a guess between two. The line drawn between them is only a guide for
your eye.

## Measure the time constant

1. Wait for D9 to go HIGH, then let A0 climb for a while, and press **Space**.
2. Click on the scope where the A0 trace starts to rise. That is your marker.
3. Move the mouse right until **Δt** says about 1 s.
4. Read A0 there. The solver says **3.16 V** after 1 s of the first climb, from empty, and your code would read
   **646**. That is 63 % of the 4.995 V that pin D9 gives here (just under 5 V: the pin's own 25 Ω drops a few
   millivolts). A later climb does not start from empty, so A0 reads a little more.

So one time constant after the start, the capacitor has charged 63 % of the way. That is what "time constant"
means. Now try it with R1 at 4700 Ω (`4700`). The time constant is now 0.47 s. Does your marker agree?

## Instrument 4: when nobody knows the limits

Point at the capacitor C1. Its row says, at the end:

> No rating is known for C1, so nothing here will warn you if it is pushed too far; check its datasheet.

The solver warns you when a resistor gets too hot or an LED carries too much current, because those parts have a
**rating**. Nobody told it the capacitor's: real capacitors have a maximum voltage, printed on them, but these models
have none. So the bench says so, instead of staying quiet and letting you think all is well. `print(result.table())`
ends with the same warning, for every part that has no rating.

> **Checked:** every reading above is checked by a test on each change, on desktop (Linux and Windows) and in
> Pyodide, the Python that runs in a browser. See [a recorded run](../developer/runs/Lesson_11_desktop_run.md).

## Words you met

| Word | What it means |
|---|---|
| **conventional current** | Current drawn as flowing from plus to minus. Electrons really go the other way. |
| **voltmeter** | A meter that reads the voltage between its two leads. An ideal one takes no current. |
| **lead** | One of a meter's two wires, + or −. |
| **cursor** | A line on the scope that reads every trace at one moment. |
| **Δ (delta)** | "The change in". Δt is a change in time, ΔV a change in voltage. |

## Your turn

Put the voltmeter across C1 (+ on A0, − on GND) and point at the scope just as D9 goes LOW. How do the voltmeter and
the A0 trace compare? Then move the + lead to D9. Why does the voltmeter read almost 0 V then, while the dots move
from A0 to D9? (Hint: a LOW pin sits at about 0 V, the same as GND. Pin D9's row tells you how close.)

## Next

Back to **[the lessons](README.md)**.
