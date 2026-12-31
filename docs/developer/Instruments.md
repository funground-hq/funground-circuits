# Instruments

*FC-S-016. Code: `funground_circuits/instruments.py`, `scope.py` (`at`, `last_time`), `bench.py` (arrows, the
voltmeter card, the scope's cursor and marker; S-506: the dots on the diagram). Tests: `tests/test_instruments.py`. Learner page:
[lesson 11](../learn/11_measuring.md).*

## Problem

The bench showed every part's volts, amps and watts, but four things a hobbyist reaches for were missing:

1. **Which way a current flows.** A signed number such as −262 µA tells a learner nothing unless they know which end
   the part counts from.
2. **A voltage between any two nets.** The cards show the voltage *across* each part and each net from ground. To read
   it across two parts in series, a learner had to subtract in their head.
3. **A reading at one moment on the scope.** The scope drew a curve, but the only number was the newest one, so a
   time constant could not be measured from the picture.
4. **Silence about unknown limits.** A part with no rating, such as a capacitor here, was never warned about. Saying
   nothing let a learner believe it was safe.

## Design

All four only **read** a solved `Result`. Nothing here solves, and nothing changes an answer.

### Which way: `Flow` and `flow(part, solution)`

Each part already reports a signed current, and each kind of part means something different by the sign:

| Part | Positive amps means |
|---|---|
| two-ended parts (resistor, switch, LED, diode, capacitor, light sensor) | from its first net to its second |
| potentiometer | from its first end into the wiper |
| battery (`VoltageSource`) | out of its plus end into the circuit |
| pin | out of the pin into the circuit |

`flow()` turns each into one form: `Flow(part, amps ≥ 0, source, to)`, with net names and `"the board"` for a pin's
other side. Under `STILL_AMPS` (1 nA) there is no direction: an open switch leaks picoamps (its 1e-12 S leak), and an
arrow for that would be noise. For a switching pin the average current is used, as every other meter does.

The bench draws an amber arrow under each symbol. A part's first net is on the symbol's left (a battery's plus, the
board's side of a pin), so the arrow points right when the current goes from the first net to the second. A battery's
arrow therefore points left, minus to plus, as the current runs inside one. The arrow shows **conventional current**,
plus to minus; the learner page says that electrons go the other way.

### A voltmeter between two nets: `Voltmeter`

`Voltmeter(plus, minus)` reads `result.volts(plus, minus)`, an ideal meter that takes no current. When either lead is
on a **floating** net (a `floating` problem), it reads **None**, and the bench says so. A floating net's number comes
only from the tiny leaks the solver adds, and showing it would invent a reading.

Beside the circuit diagram it is the first row of the list, and a "+" and a "−" mark stand where its leads touch the
drawing (at a column's dot or loose end, else at the board's pin). Among cards it is the last card. Clicking the left
half of the row or card moves the + lead to the next net, and the right half moves the − lead. The nets are GND first,
then every net a card's part touches, so a lead can be on a net the diagram does not draw (inside the board or a
display): the row then says "(not drawn)". Clicking is used instead of a menu
because the bench has no menus, and five or six nets go round quickly.

### The time base: `Scope(time_base=..., step=...)` (FC-S-028)

A bench oscilloscope is set in time per division, ten divisions across; so is ours. `time_base` sets the window to ten
of them. Its grid lines (`divisions()`) sit at whole multiples of the time base **in circuit time**, so they scroll
with the trace rather than staying on the screen. That is how a rolling chart reads, and it means a line always marks
the same moment of the circuit.

On the shared clock (ADR-P2) the time base is rounded to a whole number of steps `k`, and a line's time is computed
as `(m × k) × h`, exactly as the clock computes `t = n × h`. So every line falls on a sample, to the bit, and a
cursor on a line reads a voltage the circuit really had there. Rounding, not refusing, because a learner asks for
"0.1 s" and gets 6 steps of 1/60 s, which is 0.1 s; one asking for 0.04 s gets 2 steps (33 ms), and the label says
so: `33.3 ms/div · 2 steps`. The scope also keeps enough samples for a whole screen at one a step: the old 600 cut a
20-second screen in half.

### A reading at one moment: `Scope.at(net, t)`, the cursor and the marker

`at` returns the **last sample at or before `t`**, never a blend of two. A blend is a number the solver never
computed. This is the honest-model draft's rule (lekhagar `circuits-core-drafts`): show computed values, and use
interpolation only to draw. The line between two samples stays a guide for the eye.

The cursor is the circuit time under the mouse:
`last_time − seconds × (1 − (mouse_x − left) / width)`, the inverse of how the traces are drawn. A click on the scope
leaves a marker there, and a second click takes it away. The readings then add Δt and ΔV from the marker. A marker that
scrolls off the left edge is dropped. Both are circuit times, not pixels, so they scroll with the traces.

### Unknown limits said aloud

`rating_known(part)` is true when any of `max_current`, `absolute_current` or `max_power` is set. Otherwise
`Result.explain()` ends with *"No rating is known for C1, so nothing here will warn you if it is pushed too far;
check its datasheet."*, and `Result.table()` ends with a `?` line that names every such part. The board's own parts
are left out: they are the simulation's, not the learner's, and the pins are rated anyway.

### On the circuit diagram: dots along the wires (S-506, FC-D-024)

The bench draws a circuit diagram (`diagram.py`, `bench.py`; design note `Circuit_Diagram.md` in lekhagar), so there
are now wires to draw along. The same `Flow` of a column's first part (every part in a column carries one current)
drives **moving dots** along the column's wire, from its pin round the rails to the bottom pin. Each earlier reason
for rejecting them is answered:

- *Their speed suggests a scale with no meaning.* There are three speeds only (under 1 mA, under 10 mA, more), and no
  dots under 50 microamps. They are a picture of "current is flowing, and more or less", not a measurement; the
  numbers are on the row of the part pointed at.
- *A draw call per dot every frame.* The number of dots is bounded (`MAX_DOTS`, 60 across the diagram: when the wires
  are long the dots are further apart), none are drawn inside a part's box, and the cost was **measured** in Play
  (headless Chrome on one PC, Night light, three runs): 13.2, 12.2 and 13.0 frames a second with the diagram against
  13.5, 13.2 and 12.5 (and 12.0, 13.0 on a later run) for the cards. With the dots left out the diagram ran at 9.5
  and 9.2 when it drew a sentence under every row, so the dots themselves cost under a tenth.
- *The cards still show an arrow* (A hides the arrows, and the dots). A circuit drawn as cards keeps its arrows.

What did cost frames in Play was text: about 0.06 ms a character. A sentence under each of the six rows took Night
light from 13.1 to 9.2 frames a second, so only the row of the part pointed at (else the one last pointed at, else the
LED) says what the part is doing.

## Rejected

- **Arrows drawn along wires, while the bench drew cards.** There were no wires to draw along; the diagram has them
  now, and draws dots.
- **Animated dots for current, while there were only cards.** See above for why they were rejected then and are
  drawn now.
- **Interpolating the scope at the cursor.** Rejected for the reason above: it would be a number nobody computed.
- **Ratings made up for the capacitor and the battery** (for example 16 V and 1 A). They are not part of the models'
  sources, and saying "unknown" is more honest than a typical number dressed up as this part's.

## Invariants

- Instruments never change a part or a solution. `Voltmeter.move` changes only the meter.
- `Flow.amps` is never negative. `source` and `to` are both None or both set.
- `Scope.at` returns a stored sample or None.
- Only `bench.py` imports funground (the import rule, Architecture § 2).

## Limits

- Arrows are drawn on the cards; on the diagram the current is the dots.
- A potentiometer's arrow is for its upper half (first end to wiper) only. The lower half's current differs by
  whatever the wiper carries away.
- The voltmeter's net list follows the bench's cards, so it holds no net that only a hidden part (the board's supply,
  the L resistor) touches.
- One voltmeter per bench.

## The picture

`docs/images/measuring.png` (lesson 11) was made from the example itself, with the cursor and the marker set by hand:

```
FUNGROUND_HEADLESS=1 python tools/screenshot.py examples/06_capacitor_scope.py docs/images/measuring.png 53 \
  "bench.frame_seconds = 0.05
bench.marker = 0.05
bench._scope_mouse = lambda *_: setattr(bench, 'cursor', 1.051)"
```
