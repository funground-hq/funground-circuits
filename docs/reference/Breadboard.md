# The breadboard view (FC-S-004)

*Module: `funground_circuits/breadboard.py`. Tests: `tests/test_breadboard.py`. Example:
[`examples/breadboard/`](../../examples/breadboard/).*

A breadboard view shows where each leg of each part goes on a real breadboard. It draws the same circuit the bench
shows as cards, and it adds no electrical information. The circuit document says what is joined to what, and the
layout says where things sit.

![The night light on a half-size breadboard. A Nano's 5V, GND, A0 and D9 pins are wired to the top rails and to
columns. The light sensor, a 10 kΩ resistor, a 220 Ω resistor and a yellow LED, which glows, sit in the top half. A
panel on the right reads 5V 5 V, A0 1.9 V, GND 0 V, D9 4.71 V and a 2.11 V, then LED1: 11.8 mA, 59% of
rated.](../images/breadboard_night_light.svg)

## Where positions live

```
lessons/
  night_light.json              ← the circuit document, schema funground-circuits/1 (unchanged, view-free)
  night_light.breadboard.json   ← its layout, schema funground-circuits-breadboard/1
```

`breadboard.beside("night_light.json")` gives `"night_light.breadboard.json"`. A layout is keyed by **part name**,
which is the part's ID in the document ([Circuit_Document.md](Circuit_Document.md)). Moving a part rewrites one line
of the layout file and changes nothing in the document. The circuit's `revision`, its `to_dict()` and every solved
number stay the same, and a test checks that.

### The layout file

```json
{
  "schema": "funground-circuits-breadboard/1",
  "circuit": "Night light",
  "breadboard": "half-size",
  "parts": {
    "LDR1": {"a": "c5", "b": "c8"},
    "LED1": {"anode": "d24", "cathode": "d25"}
  },
  "wires": [
    ["pin:5V", "T+1"],
    ["T+5", "a5"]
  ]
}
```

| Field | Meaning |
|---|---|
| `schema` | always `"funground-circuits-breadboard/1"`; a reader refuses any other |
| `circuit` | the document's `name`, for people reading the file (not checked) |
| `breadboard` | `"half-size"`, the only board so far |
| `parts` | part name → {terminal → hole}. Terminal names are the part's own (`a`/`b`, `anode`/`cathode`, `a`/`wiper`/`b`, `plus`/`minus`). A part may have only some legs placed |
| `wires` | jumper wires, each a pair of ends. An end is a hole, or `"pin:<net>"` for a pin of the board (`pin:D9`, `pin:A0`, `pin:5V`, `pin:GND`) |

### Holes

A half-size breadboard has 30 columns and 10 rows, `a` to `j`, with a channel down the middle. It also has two power
rails along each long edge.

```
   T+  ● ● ● ● ● … ●      top + rail       ┐ each rail is one strip, the whole length
   T-  ● ● ● ● ● … ●      top − rail       ┘
        1 2 3 4 5    30
   a   ● ● ● ● ● … ●   ┐
   b   ● ● ● ● ● … ●   │  in each column, a to e is one strip (5 holes joined underneath)
   c   ● ● ● ● ● … ●   │
   d   ● ● ● ● ● … ●   │
   e   ● ● ● ● ● … ●   ┘
       ─ ─ ─ channel ─ ─ ─   not joined across
   f   ● ● ● ● ● … ●   ┐
   …                   │  f to j: another strip per column
   j   ● ● ● ● ● … ●   ┘
   B+  ● ● ● ● ● … ●      bottom + rail
   B-  ● ● ● ● ● … ●      bottom − rail
```

A hole is named by its row and column, as `c7`, or by its rail and column, as `T+3` or `B-12`. A **strip** is a set
of holes joined by the metal clip under the board. `strip_of(hole)` gives a hole's strip, and `describe(strip)` says
it in words ("column 9, a–e", "the top + rail").

## The rule

> The breadboard may not join two legs that the circuit does not join.

Every hole in a strip is joined, and a wire joins its two strips. A board pin carries its own net. So each set of
joined strips is one electrical node, and every leg placed in it must have the same net in the document. `GND` and
`0` count as the same net.

A placement that breaks the rule raises `breadboard.PlacementError` and leaves the layout as it was. The message
names both legs, the strip and the two nets:

```
LED1's anode leg (c10) and LED1's cathode leg (e10) are joined on the breadboard, in column 10, a–e, but the
circuit has them on different nets (a and GND). Move one of them to a strip of its own.
```

The same error covers:
- two of the board's pins joined through wires (the 5V and GND rails wired together: a short), new in FC-S-004j;
- a hole that does not exist;
- a hole already in use;
- a part the circuit does not have;
- a part that belongs to the board itself (the L light);
- a pin the board does not have.

The following are **not** refused, because a half-built breadboard is normal:

| | Ask |
|---|---|
| a part with legs not placed yet | `layout.unplaced()` → `["B1"]` |
| two legs on one net, in strips not yet joined | `layout.gaps()` → `[("a", ["R1 b", "LED1 anode"])]` |

### Mistakes on purpose

*FC-S-004j.* For lesson 7's "make mistakes on purpose", a join the rule refuses can be made anyway:

```python
layout.place("LED1", anode="d25", cathode="d24", on_purpose=True)   # an LED turned round
layout.place("R2", "c20", "b20", on_purpose=True)                    # a resistor with both legs in one column
layout.wire("T+3", "T-3", on_purpose=True)                           # a wire across the rails: a short
```

- **Opt-in, one placement at a time.** `place` and `wire` still refuse by default. A clash is allowed only when a
  part or wire placed on purpose is in the strips it joins. Anything else is still refused, and so is a hole that
  does not exist or is taken.
- **It stays a mistake.** `layout.mistakes()` lists each one, ending "Made on purpose.".
  `checks.matches_circuit(layout)` still fails, with "(all made on purpose)".
- **Ending it.** Placing the part again without `on_purpose`, `lift` or `unwire` ends it, and the part is checked as
  usual.
- **Kept in the file.** It is saved under an `"on_purpose"` key (`{"parts": [...], "wires": [[a, b]]}`), only when
  there is one. A file without that key is checked as before, so a clash written by hand is still refused on
  `load`.
- **The built run shows what it does** (`breadboard.build`, `checks.run(..., as_built=layout)`), with the circuit's
  own problems:

| Mistake made on purpose | What the built run shows |
|---|---|
| an LED turned round | `reversed`: "LED1 is reverse biased: its cathode is 5 V above its anode"; `lit` fails |
| a resistor with both legs in one column | the resistor joins D9 to D9; `open`: "The anode end of LED1 (net a) is not joined to anything"; `lit` fails |
| a wire across the rails | first `short`: "5V supply is shorted: something joins its two ends with almost no resistance, so it pushes all it can, 98 A through its own 50 mΩ, and only 98 mV is left across them"; then `over_rating`: "more than the 500 mA it is rated for". A real USB port would cut the power; the simulator keeps going and says so |

`examples/breadboard/mistakes_on_purpose.py` makes all three on lesson 13's night light. For each, it shows the
refusal you get as a slip, then the program's run on what the breadboard builds.

## API

`from funground_circuits import breadboard`

| | |
|---|---|
| `breadboard.Layout(circuit, name=None)` | an empty breadboard for `circuit` (read, never changed) |
| `layout.place(name, *holes)` / `layout.place(name, **{terminal: hole})` | put a part's legs in holes, in `terminals` order or by name. Placing again moves it. `move` is the same call |
| `layout.lift(name)` | take a part off (it stays in the circuit) |
| `layout.wire(a, b)` / `layout.unwire(a, b)` | add or remove a jumper between two holes, or between a `pin:` end and a hole |
| `layout.check()` | raise `PlacementError` if the layout joins what the circuit does not (for example after the circuit changed) |
| `layout.unplaced()`, `layout.gaps()` | what is left to do |
| `layout.groups()`, `layout.legs()` | the joined sets of strips, and every placed leg with its net |
| `layout.to_dict()`, `Layout.from_dict(data, circuit)` | plain data. Reading checks, and refuses a file that breaks the rule |
| `layout.save(path)`, `Layout.load(path, circuit)` | the file: one line per part and per wire, so a move is a one-line diff |
| `breadboard.beside(document_path)` | the layout file's path for a document |
| `breadboard.svg(layout, result=None, title=None)` | the drawing, as SVG text (described below) |
| `breadboard.strip_of(hole)`, `breadboard.describe(strip)`, `breadboard.hole_xy(hole)` | holes, strips, and where a hole is drawn |
| `breadboard.body_xy`, `part_at`, `end_xy`, `glow_of`, `meters`, `channel_labels`, `led_lines`, `status` | what the SVG and the bench's pane both draw, from one place |
| `breadboard.board_picture(layout)`, `breadboard.bounds(layout)`, `breadboard.uno_xy(x_mm, y_mm)` | the board and its pins as drawn (the Uno with the R3's headers), the picture's extent, and a point on the Uno |

## The drawing

`breadboard.svg(layout, result)` draws:
- the breadboard;
- the board's pins that the wires use, on the left;
- the wires;
- each part over the middle of its legs.

With a solved `result` (`circuit.solve()`, or a board's `result`), it reads that result the same way the bench does:
- Each LED glows in proportion to its brightness, which is its current divided by its rated current. This is the
  formula `Bench` uses.
- A **voltmeter panel** gives the voltage of each joined set in use, measured from GND, and lists where that set is
  on the breadboard.
- Each LED's current is shown as a share of its rated current.
- Each column strip in use is labelled with its net in the centre channel.

Under the board, the drawing lists what is unplaced and unjoined, or says that every part is placed and every join is
made. It refuses (with `PlacementError`) a layout that breaks the rule.

The drawing is pure Python. Like `uno_picture`, it needs neither funground nor a window, so it also runs in Pyodide.

## On the bench, live

*FC-S-004b.* Give the bench the layout and it draws the breadboard in place of the cards, from the bench's own live
answer, every frame:

```python
layout = breadboard.Layout.load(breadboard.beside("night_light.json"), c)
bench = circuits.Bench(nano, scope=["A0", "a"], breadboard=layout)
```

![The night light live on the bench, in a dark room. The breadboard fills the left: a Nano's pins wired to the rails
and columns, the light sensor, two resistors and a yellow LED, which glows. Under it, the light sensor's card reads
23.2 kΩ, 3.5 V, 150 µA and 526 µW, with its light slider at 3 lux, and a voltmeter panel reads 5V 5 V, A0 1.5 V,
GND 0 V, D9 4.71 V and a 2.11 V, then LED1: 11.8 mA, 59% of rated. The scope on the right traces A0 and
a.](../images/breadboard_bench.png)

- **The same answer, every frame.** The pane reads `bench.result`, the answer `bench.update()` has just made, whether
  that comes from frame time, a board or the shared clock. It does no solving of its own.
- **The same glow and meters.** LEDs glow by `breadboard.glow_of`, which is the cards' formula (current over rated
  current, at most 1). The voltmeter panel and the LED lines come from `breadboard.meters` and
  `breadboard.led_lines`, which the SVG uses too, so the picture and the pane cannot disagree. With PWM each reading
  says `avg`, as on the cards.
- **The cards are one point away.** Point at a part on the breadboard and its card appears under the board, with its
  meters, its explanation in the notes, and its controls (a knob's or light sensor's slider). The card stays until
  another part is pointed at. `bench.selected = c["LDR1"]` shows one from the start. A switch clicks, and a button is
  held, on the breadboard itself.
- **Problems show here too.** A part with a problem is ringed in the cards' problem colour.
- **B switches** between the breadboard and the cards. Without a layout, B does nothing.
- **Refused:** a layout for another circuit (`ValueError`), or one that breaks the rule (`PlacementError`).

The pane uses funground's drawing calls only, as the rest of the bench does, so it runs wherever the bench runs,
Play's Pyodide included. Its geometry is `breadboard.py`'s, scaled to the cards' width.

Example: [`examples/breadboard/night_light_bench.py`](../../examples/breadboard/night_light_bench.py).

## The board's pins

*FC-S-004e.* A wire end `"pin:D9"` is drawn on the board, and the board is drawn as it is:

- **Uno:** the R3 itself, at the breadboard's own scale (0.1 inch is one hole). It is turned a quarter clockwise, so
  its USB socket is at the top and its digital header faces the breadboard. Every header pin sits where the R3 has
  it, from `uno_picture.pin_positions()` (the shield grid, the same positions `uno_picture.wiring_svg` uses), so
  `pin:D9` lands on the `~9` hole. That includes the 0.16 inch gap between 8 and 7. A net on several pins (GND) is
  wired to the power header's first, beside 5V, as `wiring_svg` does. Pins the simulation has no net for (SCL, AREF,
  RESET...) are drawn and labelled, but a wire cannot reach them.
- **Nano:** a strip of the pins the wires use, in the order they are first used. The Nano's real pinout is a later
  story (FC-S-004h).

![The Uno night light: an Uno R3 turned so its USB socket is at the top, every header pin labelled. Wires from its
5V, GND, A0 and ~9 pins run to the breadboard, where the yellow LED glows. The voltmeter panel reads A0 1.22 V and
LED1: 11.8 mA, 59% of rated.](../images/breadboard_uno.svg)

`breadboard.board_picture(layout)` gives what to draw: the outline, the extras (USB socket, power jack) and every pin
with its label, its net and the wire end that uses it. `breadboard.bounds(layout)` gives the whole picture's extent;
the Uno lies left of x = 0. The SVG and the bench both draw from these.

## Every lesson

`examples/breadboard/` has a circuit document and a layout beside it for every lesson with a circuit.
`test_examples.py` checks that each one passes `check()`, places every part, makes every join and draws, and that
no lesson's example is missing one.

| Lesson | Files | Board | Note |
|---|---|---|---|
| 1 | `01_first_circuit` | none | battery in the rails |
| 2 | `02_bench_led` | Nano | |
| 3 | `03_knob_colour` | Nano | the knob in the bottom half, on the bottom rails |
| 4 | `04_night_light` | Nano | |
| 5 | `05_button_counter` | Nano | the button straddles the channel, as a real one does |
| 6, 11 | `06_capacitor_scope` | Nano | |
| 7 | `07_mistakes` | Nano | the three mistakes, laid out faithfully: the breadboard does not fix a circuit |
| 8 | `08_board_lesson_simulated` | Nano | funground's board lesson 4: a knob |
| 10 | `09_fade` | Nano | |
| 12 | `12_uno` | Uno | |
| 13 | `13_checking_a_program` | Uno | |

Lesson 9 (how true is it?) has no circuit of its own.

The examples from `14_fg_link` to `42_ir_lamp` reached main after these were laid out by hand. Their layouts are made
by rule, with `tools/make_breadboard_layouts.py`. It runs each example, keeps the biggest circuit it builds, and
writes that circuit's document and a layout:

- each net gets a strip of its own, and a net with more legs than five holes carries on in the next strip, joined by
  a wire;
- GND goes on the top − rail, 5 V on the top +, and 3.3 V on the bottom +;
- a net on one of the board's pins gets a wire from that pin.

So each one is right (it passes `check()`, places every part and makes every join) but not tidy: a part's legs can
be columns apart, and its body is drawn between them. Laying these out by hand, as a person would build them, is a
later slice. On the native engine, the test only places and draws a layout whose circuit has a part only Repath
solves.

![Lesson 7's mistakes on a breadboard. The LED with no resistor glows red and reads 115 mA, 574% of rated; the
backwards LED is dark; the loose wire's resistor has one leg in a column of its own.](../images/breadboard_mistakes.svg)

## Checking a breadboard with a program

*FC-S-004f.* `checks.matches_circuit(layout)` and `checks.all_placed(layout)` (both: `*checks.breadboard(layout)`)
run beside a program's checks in `checks.run`. A layout that does not match, or is unfinished, is a failed check
whose reasons are `explain()` lines. It is never an exception. See [Checks.md](Checks.md#the-breadboard).

## The circuit the breadboard builds

*FC-S-004i.* `breadboard.build(layout)` returns a `Built`: `built.circuit` is the circuit the breadboard really makes,
and the rest says how it differs from the document. `checks.run(..., as_built=layout)` runs a program on it
([Checks.md](Checks.md#running-on-the-circuit-the-breadboard-builds)).

**How it is made.** Each set of joined strips (`layout.groups()`: strips joined by their own metal and by wires) is
one net:

| The set of strips holds | Its net is called |
|---|---|
| a wire to a board pin | the pin's net (`D9`, `5V`, `GND`) |
| legs of one document net, in one place | that net, as the document has it |
| legs of a net in several places | the place with the most legs keeps the name; the others are `a at column 23, a–e` |
| legs of a board net with no wire to its pin | `D9 at column 20, a–e`: not the pin's net, so not joined to it |

- A part with no leg on the breadboard is left out. A leg not placed is on a net of its own (`LED1 cathode, off the
  breadboard`), joined to nothing.
- Two of the board's pins wired into one set are joined by a 1 mΩ resistor (`breadboard join D9-D10`, assumed): a
  short, as the breadboard really makes one.
- Its board is the document's kind, with its pins set as they are now. Capacitors keep their charge.
- The parts keep the document's order, so a layout that matches gives the same equations and the same answers, to
  the last bit.

| `Built` | Means |
|---|---|
| `circuit` | the circuit, with its own board; the document is never changed |
| `same` | True when it is just the document's circuit |
| `left_out`, `off_board` | parts with no leg placed; (part, leg) not placed |
| `split` | document net → its pieces, where each is and whose legs it holds |
| `joined` | net → the document nets the breadboard puts on it (a layout made before the circuit changed, or two pins joined) |
| `renamed` | board net → its legs' own net, when no wire reaches its pin |
| `differences()` | all of that in words, one line each |

The mistakes it runs:
- gaps: a leg one column off, a missing wire, a part not placed;
- layouts made before the circuit changed;
- joins made on purpose ([Mistakes on purpose](#mistakes-on-purpose)), such as an LED turned round or a short.

A join made by a slip is refused before it can be run.

## How true it is

- **True:** the strips of a half-size breadboard (columns of five, the centre channel), the 0.1 inch spacing, and
  rails that run the whole length.
- **Simplified:**
  - Some long breadboards split each rail in the middle; this one does not.
  - A leg can go in any free hole. The view does not know a part's real lead spacing, so it cannot tell that a 5 mm
    LED's legs will not stretch across ten columns.
  - Parts are drawn as small symbols, not to scale.
- **Not drawn:** contact resistance and the clip's own capacitance. The view adds nothing to the circuit, so the
  answers are the document's, and the built circuit's (`build`) are the same when the layout matches.

## Later slices (not in this one)

| Story | What |
|---|---|
| FC-S-004c | move a part or a wire with the mouse; a refused move snaps back and shows the reason |
| FC-S-004d | lead spacing per part (an LED's legs are 0.1 inch apart, a resistor's bend to 0.4–0.5 inch), as a warning |
| FC-S-004h | the Nano's real pinout (two rows of 15, 0.6 inch apart), so a Nano sits on the breadboard as a real one does |
