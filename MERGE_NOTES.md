# Merge notes: landing the open stacks (from the integration check, #45)

These notes are for whoever lands the open PRs once Samir approves them. #45 merged them all, in the order below, on
`circuits/integration-check` (never to be merged itself). Each step lists what conflicted and how it was resolved,
so the same can be done PR by PR. Landing in another order gives the same conflicts in a different place.

## The order used

From main at 2ee858e. Each line merges a leaf branch, which brings its whole stack.

| # | Branch (PR) | Brings | Conflicts |
|---|---|---|---|
| 1 | `fc-s-020-case` (#10) | #10 | CHANGELOG |
| 2 | `fc-s-028-over-time` (#19) | #19 | none |
| 3 | `fc-s-029-nano-closeout` (#20) | #20 | CHANGELOG |
| 4 | `fc-s-032-find-the-fault` (#23) | #23 | CHANGELOG, learn README |
| 5 | `fc-s-033-lesson-11-runs` (#24) | #24 | CHANGELOG |
| 6 | `fc-s-031-power-safety` (#22) | #21, #22 | CHANGELOG, Architecture, learn README, API, test_examples |
| 7 | `fc-s-036-ultrasonic` (#27) | #25, #26, #27 | CHANGELOG, learn README, parts.py, run_tests.mjs |
| 8 | `fc-s-042-modules` (#33) | #30 to #33 | as 7, plus API, bench.py, circuit.py, test_examples |
| — | **fix 1** | | test_case.py (below) |
| 9 | `fc-s-045-ssd1306` (#36) | #34, #35, #36 | as 8, plus Circuit_Document, board.py, ngspice.py, repath_engine.py, test_part_records |
| 10 | `fc-s-053-lcd-backpack` (#44) | #44 | as 9, without board.py |
| 11 | `fc-s-046-dht11` (#37) | #37 | as 9, plus Parts_and_Models |
| 12 | `fc-s-050-slot-sensor` (#41) | #41 | as 11 |
| 13 | `fc-s-051-line-sensor` (#42) | #42 | as 11, without board.py |
| — | **fix 2** | | circuit.py (below) |
| 14 | `fc-s-048-l293d` (#39) | #38, #39 | as 11 |
| 15 | `fc-s-049-stepper` (#40) | #40 | as 13 |
| 16 | `fc-s-052-lcd` (#43) | #43 | as 13, plus `__init__.py` |
| 17 | `fc-s-027-real-uno` (#18) | #15 to #18 | CHANGELOG, README, Testing |
| 18 | `fc-s-038-i2c-lcd` (#29) | #28, #29 | CHANGELOG, README, learn README, API, bench.py, parts.py, test_examples, test_part_records, run_tests.mjs |
| — | **fix 3** | | run_tests.mjs (below) |
| 19 | `fc-s-023-fg-link` (#14) | #14 | CHANGELOG, Testing |
| 20 | the follow-ups: #38, #22, #39 again | fix 4 on #38, #22's rounding, #39's known limit | CHANGELOG, circuit.py (`_signature`, below) |

## How each kind of conflict is resolved

Nearly every code conflict has one shape: two stacks each add a part at the same place. **Keep both.**

- **Docs, CHANGELOG, README, learn README, test files:** keep both sides, ours then theirs. Lesson and example
  numbers do not collide (lessons 1 to 32, examples 1 to 35).
- **`parts.py`:**
  - Take each new class whole, as its branch has it, and put it before `KINDS`.
  - Then join the two `KINDS` tuples into one that has every class.
  - **Do not merge `parts.py` line by line.** Two new classes that end with the same methods (`stamp`, `dc_paths`,
    `report`) are spliced together. At step 11, git put the DHT11 class inside the LCD backpack class.
- **`bench.py`, `circuit.py`, `ngspice.py`, `repath_engine.py`:**
  - Keep both new `elif isinstance(p, P.X)` branches.
  - Where the bodies are the same, join them into one tuple. In `repath_engine.py` the resistor-list parts end as one
    branch: `(HumiditySensor, SlotSensor, LineSensor, ShiftRegister, MotorDriver, DarlingtonArray, Stepper,
    CharacterLcd)`. In `ngspice.py`: `(LcdBackpack, DarlingtonArray, Stepper, CharacterLcd)`, and
    `(_I2cModule, RealTimeClock)`.
  - **Watch the lines after a conflict.** When both new branches end with the same lines (a `min_volts` check, a
    drawing's `f.stroke(*INK)` and `f.no_fill()`, an "Its SDA is on…" check), git shows those lines once, after the
    conflict. Both branches need them. Steps 13 and 10 lost them that way (fix 2).
- **The bench slider tuple** `(P.Potentiometer, P.LightSensor, …) and clicked and slider` becomes one tuple that also
  has `SoilProbe`, `HumiditySensor`, `SlotSensor` and `LineSensor`. `PROBLEM_COLORS` keeps both `"dropout"` and
  `"logic_not_settling"`. `_kind_label` is one dict with every kind.
- **`__init__.py`:** keep chain A's export list and add `LiquidCrystal` (#43).
- **The two bench cards at step 16** (#43's `_lcd_card`, #44's `_backpack_card`) were interleaved line by line. Keep
  ours, then add #43's `_lcd_card` whole and its dispatch, `if isinstance(p, P.CharacterLcd)`.
- **Step 18: #29 and #43 both define `Bench._lcd_card`.** #29's is renamed `_i2c_lcd_card`, and dispatched for
  `P.I2cLcd`.
- **`run_tests.mjs`:** one `suites` array with every suite. Keep every other line from both sides as well (fix 3).
- **Files #43 and #44 both add:** `hd44780.py`, `a00.py`, `liquid_crystal.py` and `tools/repath/make_a00.py` are
  byte-identical on the two branches, and merge cleanly.

## The fixes

1. **#10 × #21, `tests/test_case.py`.** #10's test forbids funground imports outside `case.py`, but #21's
   `records.py` optionally imports `funground.core_contracts`. Allow that one import in the test's rule.
2. **The OLED's pin check, `circuit.py` `explain`.** After the `OledDisplay` branch's mirror text, it needs its own
   check:

   ```python
   if tuple(p.nodes[2:4]) != ("A4", "A5"):
       text += (" Its SDA is on %s and its SCL on %s, so a board cannot reach it: they go to A4 and A5."
                % tuple(p.nodes[2:4]))
   ```

   It is lost when #44 meets #36, through the shared lines described above. It does not apply to #44 by itself:
   #44's stack has no OLED.
3. **`tools/pyodide/run_tests.mjs`.** After the `copy(... [...suites, "clock_fake.py"])` line, keep #29's three lines
   that copy `tests/firmware/arduino/hello_lcd.hex` into the in-browser file system (`py.FS.mkdirTree` and
   `py.FS.writeFile`).
4. **Logic chips in the signature.** This is now on #38 itself (7274cde): `Circuit._signature` includes
   `self._driving(p)`. When chain A meets it (#27 adds `p.state()` to the same line), keep both:

   ```python
   return (self.revision, tuple((p.name, p.nodes, repr(sorted(p.params().items())), p.state(), self._driving(p))
                                for p in self.parts))
   ```

## Decided since (to apply when the stacks meet)

- **FC-D-022 (Lekhagar PR #60): the I2C LCD backpack's two paths.** The bench label for both `i2c_lcd` (#29) and
  `lcd_i2c` (#44) is "16x2 LCD, I2C backpack". Both explanations open: "NAME, a 16x2 LCD with an I2C backpack at
  address 0xAA, has V on VCC and its backlight on/off." #29's `I2cLcd` has no explanation yet. A follow-up story
  makes them one part.

## Checking a landing

`tools/integration/audit.py` counts each line that each PR added, once per PR, and checks the merged result
still has it. What it lists after a correct landing is expected: joined tuples and dicts, merged `elif` lines, and the
four identical files. Fixes 2 and 3 were found this way, not by the tests. Then run both engines and Pyodide on both
engines, as in #45.
