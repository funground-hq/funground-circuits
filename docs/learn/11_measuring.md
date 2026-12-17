# Circuits lesson 11: Measuring

*Circuits · 20 minutes*

**You will** use the bench's instruments: arrows that show which way each current flows, a voltmeter you can move,
and a cursor on the scope that reads one moment. You will use them to measure a capacitor's time constant yourself.

**Open it:** [the example, `06_capacitor_scope.py`](../../examples/06_capacitor_scope.py), the circuit from
[lesson 6](06_capacitors_take_time.md)

## Run it

```
python examples/06_capacitor_scope.py
```

Pin D9 goes HIGH for two seconds, then LOW for two. It charges a 100 µF capacitor through a 10 kΩ resistor, so the
**time constant** is R × C = 10,000 Ω × 0.0001 F = **1 second**.

![The bench for "Charging a capacitor" at 2.65 s, just after D9 went LOW. Under R1, C1, pin A0 and pin D9, amber arrows point left: the capacitor is emptying back through R1 into pin D9. The voltmeter card, + on D9 and − on A0, reads −2.25 V. On the scope, a grey marker line sits at the start of the charging curve and a white cursor line 1 s later; the readout says "1.6 s ago, Δt 1 s", D9 5 V, and A0 3.25 V with ΔV 3 V.](../images/measuring.png)

## Instrument 1: arrows for the current

Under each part's symbol, an amber **arrow** shows which way its current flows. The arrow points from the part's
first net to its second when the current goes that way, and the other way round when it does not. A part with no
current to speak of (less than a billionth of an amp) has no arrow. Press **A** to hide the arrows, and again to bring
them back.

Watch R1's arrow when D9 switches:

| | D9 is HIGH | D9 has just gone LOW |
|---|---|---|
| R1's arrow | from D9 to A0 | **from A0 to D9** |
| Pin D9 | current flows out of the board | current flows **into** the board |

When D9 goes LOW, the capacitor gives back the electricity it stored. It pushes current the other way through R1 and
into the pin. Half a second after D9 goes LOW, 262 µA flows back from A0 to D9. Point at R1, and the note on the right
says it in words: *The current flows through R1 from A0 to D9.*

Through a battery the arrow points from minus to plus, because that is the way the current goes inside one: in at
minus, out at plus.

> **Which way is "the way current flows"?** The arrow shows **conventional current**: from plus to minus through the
> circuit, the way every textbook and datasheet draws it. Electrons, the tiny charged particles that really move in a
> wire, go the opposite way. Engineers kept the old direction because the sums come out the same.

## Instrument 2: a voltmeter you can move

The last card is a **voltmeter**. It reads the voltage between its **+** lead and its **−** lead, and like an ideal
meter it takes no current from the circuit. This example starts it across R1: + on D9, − on A0.

- **Click the left half** of the card to move the + lead to the next net.
- **Click the right half** to move the − lead.

Ground (GND) comes first in the list, then every net a part on the bench touches.

Across R1, the voltmeter shows the voltage that drives the current through it. It starts near 5 V and falls as the
capacitor fills: 3.03 V after 0.5 s, 1.84 V after 1 s, 0.68 V after 2 s. By Ohm's law, the current falls in step:
1.84 V / 10 kΩ = 184 µA.

If a lead is on a **floating** net, the card shows a dash and says so. No number is better than a made-up one.

To put a voltmeter on your own bench:

```python
bench = circuits.Bench(nano, scope=["A0"], voltmeter=("A0", "GND"))
```

## Instrument 3: the scope's cursor and marker

**Point at the scope.** A white line follows the mouse, and the top right of the scope lists the time and every
trace's voltage at that moment. Pause first (**Space**) so the traces keep still.

**Click on the scope** to leave a grey **marker** there. Now, as you point elsewhere, the readings also show **Δt**
(the time from the marker, said "delta t") and **ΔV** (how much each voltage changed since the marker). Click again to
take the marker away. A marker that scrolls off the left edge goes away by itself.

The scope keeps one reading each time the circuit moves on. Between two readings, the cursor shows the **earlier**
one: a voltage the circuit really had, never a guess between two. The line drawn between them is only a guide for
your eye.

## Measure the time constant

1. Wait for D9 to go HIGH, then let A0 climb for a while, and press **Space**.
2. Click on the scope where the A0 trace starts to rise. That is your marker.
3. Move the mouse right until **Δt** says about 1 s.
4. Read A0's voltage there. The solver says **3.16 V** after 1 s. That is 63 % of the 4.995 V that pin D9 gives here
   (just under 5 V: the pin's own 25 Ω drops a few millivolts).

So one time constant after the start, the capacitor has charged 63 % of the way. That is what "time constant"
means. Now try it with R1 at 4700 Ω (`4700`). The time constant is now 0.47 s. Does your marker agree?

## Instrument 4: when nobody knows the limits

Point at the capacitor C1. The note ends:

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
the A0 trace compare? Then move the + lead to D9. Why does the voltmeter read almost 0 V then, while R1's arrow points
from A0 to D9? (Hint: a LOW pin sits at about 0 V, the same as GND. The meter on D9's card tells you how close.)

## Next

Back to **[the lessons](README.md)**.
