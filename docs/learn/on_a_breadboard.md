# On a breadboard

*Circuits · 15 minutes · after lessons 1 to 4*

**You will** see the lessons' circuits laid out on a breadboard, learn which holes are joined, and find out
what happens when two legs share a row they should not.

**Open it:** [the example, `examples/breadboard/draw.py`](../../examples/breadboard/draw.py)

## What a breadboard is

A **breadboard** is a plastic board full of holes for building circuits without solder. Under the holes are strips
of metal clips. Push a leg into a hole and the clip grips it. Every other leg in the same strip is then joined to it.

```
        1   2   3   4   5          each column's a to e is one strip,
   a    ●   ●   ●   ●   ●          and f to j is another.
   b    ●   ●   ●   ●   ●          A leg in a3 and a leg in d3 are joined.
   c    ●   ●   ●   ●   ●          A leg in a3 and a leg in a4 are not.
   d    ●   ●   ●   ●   ●
   e    ●   ●   ●   ●   ●
       ─────────────────────       the channel: e3 and f3 are NOT joined
   f    ●   ●   ●   ●   ●
```

Along each long edge are two **rails**, marked + and −. A rail is one long strip, so it is a handy place to put 5 V
and GND where every part can reach them.

## Run it

```
python examples/breadboard/draw.py
```

It writes a picture for each lesson that has a circuit, from `01_first_circuit.svg` to `13_checking_a_program.svg`.
Open them in a browser. Lessons 12 and 13 use an Uno, drawn as the real board with every pin where it is, so you
can see which hole each wire goes in.

![Lesson 1 on a breadboard. A 9 V battery has its legs in the top + and − rails. R1, 470 Ω, goes from the + rail
to column 10. The green LED, glowing, has its anode in column 10 and its cathode in column 11, and a wire runs from
column 11 to the − rail. The voltmeter panel reads plus 9 V, a 2.22 V and GND 0 V, then LED1: 14.4 mA, 72% of
rated.](../images/breadboard_first_circuit.svg)

The LED glows by the same rule as on the bench: its current divided by its rated current. The panel on the right
works like a voltmeter with its black lead on GND. Each line is one set of joined holes, with where that set is on
the board.

## Live, on the bench

```
python examples/breadboard/night_light_bench.py
```

This opens lesson 4's night light on the bench, drawn on its breadboard instead of as cards. The light sensor's card
is under the board. Drag its slider to the left, towards darkness, and watch the code switch the LED on: it glows on
the breadboard, and the voltmeter panel changes, every frame. Point at any part to bring its card up instead. Press
**B** to see the same circuit as cards, and **B** again to come back.

![The night light on the bench in a dark room, drawn on a breadboard, with the yellow LED glowing.](../images/breadboard_bench.png)

## Two files, one circuit

Next to each picture's source are two files:

| File | Says |
|---|---|
| `04_night_light.json` | the circuit: which parts, and what each leg is joined to (the nets) |
| `04_night_light.breadboard.json` | the breadboard: which hole each leg is in, and the wires |

Moving a part on the breadboard changes only the second file. The circuit stays the same, so the answers stay the
same. That is also true of a real breadboard: moving the LED three columns along, with its wires, changes nothing
electrical.

## The mistake it will not let you make

Put both of the LED's legs in the same column:

```python
from funground_circuits import breadboard
layout.place("LED1", "c10", "e10")
```

```
PlacementError: LED1's anode leg (c10) and LED1's cathode leg (e10) are joined on the breadboard, in column 10,
a–e, but the circuit has them on different nets (a and GND). Move one of them to a strip of its own.
```

On a real breadboard this is the most common mistake there is. The strip joins the LED's two legs, so its two ends
are at the same voltage, no current goes through it, and it stays dark. The breadboard view refuses this placement
before anything is drawn. The same goes for a wire that joins two rows the circuit keeps apart.

A breadboard you have not finished is fine. `layout.unplaced()` lists the parts still to place, and `layout.gaps()`
lists the joins still to make.

## Change it

- In `04_night_light.breadboard.json`, move `LED1` one column along, to `"d25"` and `"d26"`. Run the example. It is
  refused: the wire from `a25` to the − rail now meets the LED's anode, which would join the anode to GND. Read the
  message, then move the wire too.
- Try `layout.place("R1", "e8", "f8")` in a Python prompt. The resistor straddles the channel, so its legs are in
  different strips, which is allowed. Does the circuit still work? (`layout.gaps()` will tell you what is missing.)

## The mistakes, on a breadboard

`07_mistakes.svg` lays out lesson 7's three mistakes faithfully: an LED with no resistor, one the wrong way round,
and a wire whose end goes nowhere. They are all allowed. The breadboard view only refuses what the circuit does not
say. A circuit that is wrong is drawn wrong, so you can see what you would build. The LED with no resistor glows, at
574 % of its rating.

## Is my breadboard right?

Lesson 13 checks a program before you flash it. The same report can check the breadboard too:

```
python examples/breadboard/check_night_light.py
```

The first report passes. The second has the LED turned round on the breadboard. The program's checks still pass,
because the program is fine. The breadboard's checks fail, and each failure says which legs are in the wrong strip.
That is what you would want to know before you switch a real board on.

The last two reports run the program on the breadboard itself, as it is built (`as_built=layout`). With the
breadboard right, the answers are the same as the document's. Then the LED's anode goes one column too far, into
column 23. Nothing is refused, because that column is empty, but nothing joins it to the resistor either. On a real
board the LED would stay dark, and here it does too:

```
Run on the circuit the breadboard builds: not the document's:
      - net a is in 2 pieces the breadboard does not join: column 24, a–e (R2 b); column 23, a–e (LED1 anode)
FAIL  LED1 is lit at 1.5 s (at 1.500 s): it carries 0.00 mA
```

The program is the same and the circuit drawing is the same. Only where one leg went is different, and that is
enough.

Some mistakes are refused as you make them: an LED turned round, or a wire from the + rail to the − rail. To see what
they would do, make them on purpose (`on_purpose=True`). [Lesson 7](07_when_things_go_wrong.md#mistakes-on-purpose-on-a-breadboard)
does.

## Your turn

Lay out lesson 5's button on a breadboard. A push button's two legs must go in different strips. Which strips, and
why?

## Next

Back to [the lessons](README.md). Reference: [Breadboard.md](../reference/Breadboard.md).
