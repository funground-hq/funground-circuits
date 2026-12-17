# Boards and standoffs: an Uno and a 16×2 LCD as solids (CIR-27)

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
| `case.screw(x, y, top, across, long)` | a screw's thread as a rod, its head resting at `top` |
| `case.on_standoffs(name, tall)` | all of these together, named, ready to check |
| `case.clashes(parts)` | every overlapping pair, largest first |
| `case.mistakes(parts, name)` | the overlaps that aren't a screw's expected bite, each with a reason |
| `case.screw_bite(name)` | the bite each screw should make, in mm³ |

Every solid moves with funground-solid's own `.translate(x, y, z)` and `.rotate(...)` (D-222's names, funground #66;
round solids take a diameter: `solid.cylinder(height, diameter)`). To place a board, translate all its parts by the
same amount.

The example `examples/ladder/uno_and_lcd_on_standoffs.py` prints every number with its source, checks both boards
and saves their standoffs as 3MF files to print.

## Limits

* The screw heads aren't drawn. An M3 head (about 5.5 mm across) on the Uno's hole by the power jack comes close to
  the jack: check yours.
* The female headers on the Uno, and its other parts, aren't drawn. The Uno's underside is taken as flat; on a real
  one, solder joints stand about 1.5 mm proud.
* Only the parts that matter for standoffs and a case's end wall are blocks. A lid needs the display's window, which
  belongs to the case project's next story.
