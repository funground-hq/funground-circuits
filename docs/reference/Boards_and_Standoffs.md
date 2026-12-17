# Boards and standoffs: an Uno and a 16×2 LCD as solids, and a case for both (CIR-27, CIR-28)

A case has to hold whole boards, not only parts. This page covers the two boards the 3-week case project uses:
an **Arduino Uno R3** and a **16×2 LCD module** (the common "1602"). It explains where their sizes come from, how to
stand each one on printed standoffs, and how to check that nothing overlaps before you print.

The sizes are plain numbers in `funground_circuits.bodies` and need nothing else. The solids live in
`funground_circuits.case` and need funground-solid: `python -m pip install "funground-circuits[case]"`.

## Where every number comes from

Each number carries one of three labels:

| Label | Means | Used for |
|---|---|---|
| **official drawing** | the maker's published board drawing gives it | the Uno's outline and its four hole positions |
| **datasheet** | a part's datasheet gives it | (none yet: no single 1602 datasheet speaks for every maker) |
| **typical** | no source can be cited; common parts measure about this | the LCD's sizes, the Uno's jacks, board thickness, pilot holes |

The Uno's drawing is in **mils**, thousandths of an inch (1 mil = 0.0254 mm). The board is 2700 × 2100 mil, which is
68.58 × 53.34 mm. Its holes are at (550, 100), (600, 2000), (2600, 300) and (2600, 1400) mil, measured from the
corner by the power jack. The code keeps the mils in the source text, and a test converts them again, so the two
cannot drift apart.

"Typical" is a warning. Two LCDs from different sellers can differ by a millimetre. **Measure yours with calipers**
before printing anything that must line up.

```python
from funground_circuits import bodies
for line in bodies.board("lcd1602").lines():
    print(line)        # 16×2 LCD module (1602): 80 × 36 mm (typical: common 1602A module drawings; ...)
```

## The board's frame

```
   y ↑                                    seen from above, parts up
     │  ●(15.24, 50.8)
 ┌───┼──────────────────────────────┐
USB  │                   ●(66.04, 35.56)        z = 0      the board's underside
 │   │                              │          z = 1.6    its top: tall parts start here
jack │  ●(13.97, 2.54)  ●(66.04, 7.62)         z < 0      hangs under (the LCD's header pins)
 └───┴──────────────────────────────┴──→ x
   (0, 0) the board's corner
```

The USB socket and power jack stand past the board's end (x below 0). A case's end wall must open for them.

## Standing a board on standoffs

A **standoff** is a printed post that holds the board above the floor. Its **pilot hole** is smaller than the screw
(2.5 mm for an M3, which is 3.0 mm), so the screw cuts its own thread into the plastic.

```python
from funground_circuits import case
parts = case.on_standoffs("uno", tall=5)      # "floor", "standoff 1".., "uno board", "uno USB-B socket", .., "screw 1"..
for a, b, mm3 in case.clashes(parts):
    print(a, b, round(mm3, 1))               # standoff 1 screw 1 9.5 ... four of them, nothing else
print(case.mistakes(parts, "uno"))           # []
```

`clashes()` lists every pair of parts that overlap. Parts that only touch, such as the board resting on a post,
don't count. Each screw **must** overlap its own standoff: that overlap is the thread biting. Its size is the ring
between the thread and the pilot, times the screw's length below the board:

```
bite = π/4 × (thread² − pilot²) × (screw length − board)
     = π/4 × (3.0² − 2.5²) × (6 − 1.6) ≈ 9.5 mm³     for the Uno's M3 screws
```

`mistakes()` drops the expected bites and keeps everything else:

* **A standoff off its hole.** At 1 mm off, the screw cuts the post's wall and bites 17 mm³, not 9.5. A smaller
  error can't be seen: the screw has (3.0 − 2.5) / 2 = 0.25 mm of room in the pilot.
* **Standoffs too short.** The LCD's soldered header pins hang 8.5 mm under it, so on 5 mm standoffs they go into the
  floor. On 10 mm standoffs they clear.

## The pieces, one by one

| Function | Gives |
|---|---|
| `bodies.board(name)` | the numbers: outline, holes, screw, pilot, tall parts, each with label and source |
| `case.board_parts(name)` | the board (minus its holes) and each tall part as solids, in the board's frame |
| `case.standoff(x, y, tall, across, pilot, floor)` | one post with its pilot hole, standing on the floor |
| `case.screw(x, y, head, across, long, up=False)` | a screw's thread as a rod, its head resting at `head`; `up=True` for one put in from below |
| `case.on_standoffs(name, tall)` | all of these together, named, ready to check |
| `case.clashes(parts)` | every overlapping pair, largest first |
| `case.mistakes(parts, name)` or `case.mistakes(parts, bites=...)` | the overlaps that aren't a screw's expected bite, each with a reason |
| `case.screw_bite(name)` | the bite each screw should make, in mm³ |

Every solid moves with funground-solid's own `.translate(x, y, z)` and `.rotate(...)` (D-222's names, funground #66;
round solids take a diameter: `solid.cylinder(height, diameter)`). To place a board, translate all its parts by the
same amount.

The example `examples/ladder/uno_and_lcd_on_standoffs.py` prints every number with its source, checks both boards
and saves their standoffs as 3MF files to print.

## A case for both: the Uno in the base, the LCD in the lid (CIR-28)

`case.board_case_plan()` works out a two-part case from these sizes, as plain numbers. `case.make_board_case(plan)`
turns the plan into solids.

```
side view, the Uno's sockets at the left
        window ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓    lid top = the display's top (flush)
   ┌────┐  ┌─────────────────────┐ ┌──┐    lid: a plate, a lip inside the walls, posts down to the LCD
   │    │  │     LCD display     │ │  │
   │    ╞══╧══════ LCD board ════╧═╡  │    M2 screws up from under the LCD into the posts
   │    │    ║ header pins ║          │
   │    │   room for jumper wires     │    14 mm of plug above 8.5 mm of header (typical)
   ▢USB ▬▬▬▬▬▬▬▬ Uno board ▬▬▬▬▬▬▬▬▬   │    M3 screws down into standoffs
   │    ┃                         ┃   │
   └──────────────────────────────────┘    floor
```

How each size is chosen:

| Size | From |
|---|---|
| inside length and width | the Uno (its sockets a clearance from the end wall, its standoffs) or the LCD inside the lid's lip, whichever is bigger |
| height | the Uno on its standoffs, then the wires plugged into its headers, 1 mm of air, the LCD's pins, the LCD, its display flush with the lid's top |
| the window | the display's frame plus the clearance each side |
| each opening in the end wall | the bigger of the socket and its plug's moulding (typical), plus the clearance each side |

**Clearance** is the gap left round every part, opening and fit, each side. The default is 0.2 mm, the same as
funground-solid's fit test. Print that test first and use the tightest gap your printer gets right.

The check has two parts:

* `case.mistakes(made["parts"], bites=plan.bites())` must be empty. With the case closed, the only overlaps are the
  eight screws biting their own posts. A board whose holes are 1 mm off its posts shows up as four wrong bites. An
  LCD 1 mm off also hits the window's edge.
* `plan.thinnest()` lists every wall and web of plastic, thinnest first: walls, floor, lid, lip, and the plastic
  round each opening. Each should be at least 1.6 mm, four lines of a 0.4 mm nozzle. `wall=1.2` shows up as too thin.

```python
from funground_circuits import case
plan = case.board_case_plan(clearance=0.2)
print("\n".join(plan.describe()))           # 88.8 × 58.7 × 47.2 mm base, 49.2 mm closed, the window, the openings ...
made = case.make_board_case(plan)           # {"base", "lid", "parts"}
assert case.mistakes(made["parts"], bites=plan.bites()) == []
made["base"].save("base.3mf"); made["lid"].save("lid.3mf")
```

The example `examples/ladder/uno_lcd_case.py` does all of this.

## Limits

* The screw heads aren't drawn. An M3 head (about 5.5 mm across) on the Uno's hole by the power jack comes close to
  the jack: check yours.
* The female headers on the Uno, and its other parts, aren't drawn. The Uno's underside is taken as flat; on a real
  one, solder joints stand about 1.5 mm proud.
* Only the parts that matter for standoffs and a case's end wall are blocks. A lid needs the display's window, which
  belongs to the case project's next story.
* The case's height comes mostly from the room for jumper wires (`wires=14`, typical). If you solder the wires or use
  shorter plugs, give a smaller number and the case gets shorter, down to the Uno's tallest socket.
* There are no holes for the wires between the Uno and the LCD: they stay inside. There are no air vents.
* The lid sits on the base, held by its lip. There are no clips or screws holding it shut.
