# Merge notes: landing the open stacks (from the integration check, #45)

These notes are for whoever lands the open PRs once Samir approves them. #45 merged them all, in the order below, on
`circuits/integration-check` (never to be merged itself). Steps 1 to 20 are the first check; steps 21 to 29 add
#46 to #55 (the refresh). Each step lists what conflicted and how it was resolved,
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
| 21 | `cir-28-uno-lcd-case` (#47) | #46, #47 | CHANGELOG, README, Architecture, Testing |
| 22 | `fc-s-057-bench-new-pin` (#51) | #51 | CHANGELOG |
| 23 | `fc-s-054-rotary-encoder` (#48) | #48 | CHANGELOG, learn README, API, Circuit_Document, bench.py, board.py, circuit.py, parts.py, test_examples, test_ngspice, test_part_records, run_tests.mjs; **fix 5** |
| 24 | `fc-s-055-ds18b20` (#49) | #49 | as 23, plus Parts_and_Models, ngspice.py, repath_engine.py |
| 25 | `fc-s-056-foil-touch` (#50) | #50 | as 24, without the engines |
| 26 | `fc-s-058-four-digit-display` (#52) | #52 | `__init__.py`, board.py (the watcher lines), circuit.py (the reversed check), parts.py (`KINDS`), the tests and docs |
| 27 | `fc-s-059-pixel-ring` (#53) | #53 | as 24 |
| 28 | `fc-s-060-rfid-lock` (#54) | #54 | as 24; **#54's servo note carried out**, and fix 6 |
| 29 | `fc-s-061-ir-remote` (#55) | #55 | as 24; `_near` once |

## How each kind of conflict is resolved

Nearly every code conflict has one shape: two stacks each add a part at the same place. **Keep both.**

- **Docs, CHANGELOG, README, learn README, test files:** keep both sides, ours then theirs. Lesson and example
  numbers do not collide (lessons 1 to 39, examples 1 to 42). In `tests/test_ngspice.py`, two blank lines between the
  two sides' tests.
- **README's "building on it" row:** one row with every page. The first check left three copies of it; step 21 joined
  them (and added #46's Boards and standoffs page to the "writing sketches" row).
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

## The part stories on #21 (#48 to #55, steps 23 to 29)

Each adds one part the same way, so each meets the last in the same places:

- **`parts.py`:** as above. Take the branch's block whole (its constants and class, from the end of #21's last class
  to `KINDS`) and put it before our `KINDS`. Add its class to our tuple. #52 is the one exception: it puts `Segment`
  in `KINDS` before `Capacitor`, and git merges its class cleanly, so only `KINDS` conflicts.
- **`bench.py`, `Bench._mouse`:** the conflict ends on the slider line, `elif isinstance(p, (P.Potentiometer, ...)) and
  clicked and slider:`, whose body (`self._dragging = ...`) is *after* the conflict. Put the new branch's `elif` before
  that line, never after it. The slider tuple keeps `P.TemperatureProbe` (#49).
- **`bench.py`, the hint under a card:** our side of the conflict runs on past the end of `_card` into `_oled`,
  `_backpack_card`, `_lcd_card` and `_i2c_lcd_card`. Put the new `elif` at the end of `_card`'s chain, before
  `def _oled`.
- **`_kind_label`:** one dict with every kind; **`_value_label`**, **`_readings`**, **`_symbol`**: keep both.
- **The engines:** #48, #49, #53, #54 (its reader) and #55 add the same body, `p.resistors()` as resistors. In
  both `ngspice.py` and `repath_engine.py` this ends as one branch: `(P.RotaryEncoder, P.TemperatureProbe,
  P.PixelRing, P.CardReader, P.IRReceiver)`.
- **`circuit.py`:** the new builder after ours, with a blank line between; the new `explain` branch after ours.
- **The watcher lines** (#52, #54 and #55 each add them to `Nano.advance`): once, inside `Nano._run_for` (below),
  just before `self.circuit.run`. `Circuit.add`'s and `Circuit.remove`'s watcher lines are the same text in #54 and
  #55, and merge as one.
- **`Nano._near`** is the same text in #54 and #55 (in their own sections): keep #54's, delete #55's.
- **#52's `Segment`:** `__init__.py` imports and exports it beside chain A's names, and the reversed-diode check is
  chain A's (with `_across_a_load`) plus `and not isinstance(p, P.Segment)`.

## The servo: #54's merge note, carried out (step 28)

#54's merge note, as its PR body has it (**#26's `Servo` wins**):

> **Servo vs #26 (CIR-5), which also adds a `Servo`:** #26's part wins: its kind, its terminals (`plus, gnd, signal`), its idle/moving/stalled currents (10/250/650 mA) and `c.servo(plus, gnd, signal)`. #54's motion then folds into it:
> - `angle` and `watch`: 600 °/s, no turn under 4 V or without pulses;
> - `watch` sets `load` to `moving` or `idle`;
> - `ServoOut.write` delegates to #26's `board.servo_write`; the pulses are already the same 544 to 2400 µs.
>
> So #54's 200 mA becomes #26's 250 mA, and its example and tests change to `c.servo("5V", "GND", "D3")`.

Done as it says:

- `parts.py`: #54's `SERVO` dict and `Servo` class are not taken. #26's `Servo` gains `angle` (a parameter, so it is
  saved), `moving`, `target`, `asked(circuit)` (from `servo_angle` on its signal pin) and `watch(result, seconds)`
  (600 °/s, not under 4 V). `watch` sets `load` to `moving` or `idle`; a `stalled` servo stays stalled. A small
  `SERVO` dict keeps the two motion numbers, traced in its record with `angle`'s unit and source.
- `board.py`: `ServoOut.write(angle)` calls `servo_write`; `write_microseconds` and `read` use `SERVO_PULSE`.
- `circuit.py`: `c.servo(plus, gnd, signal, load="moving", angle=90.0)`; #54's builder and explanation are not taken.
  `_explain_servo` adds "Its arm is at N degrees".
- `bench.py`: #26's symbol draws the arm at `p.angle`; its label is "SG90 · load · arm N°". #54's symbol and label
  are not taken. (`Bench._signal_pin` is now unused; it is left.)
- The engines: #54's resistor branches keep the reader only. #26's own Repath branch solves the servo.
- Example 41, `tests/test_card_lock.py`, `tests/test_part_records.py`, lesson 38, API, Circuit_Document,
  Parts_and_Models and the CHANGELOG: `c.servo("5V", "GND", "D3", ...)`, 250 mA, one servo row and section.

**What the note did not say (fix 6).** #26's `Servo` is Repath-only: the native engine refuses it. So, beyond the note:
#54's three servo tests carry a `repath` mark (the reader half of its document test is split off and still runs on
both engines); `test_bench_examples_draw` skips example 41 on the native engine; and #54's ngspice cross-check drops
the servo, since #26's servo has no ngspice model.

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

5. **Two `Nano._level`s (step 23).** Chain A's slotted sensors (#41) count edges with `_level(net)` (HIGH at 3.0 V,
   else LOW); #48's encoder has its own `_level` with the in-between band. The second silently replaces the first.
   Rename #48's to `_encoder_level` (its three uses are in its own section). And the two `advance`s: #48's loop
   (each encoder change at its moment) runs each stretch through a new `Nano._run_for(seconds)` that holds chain A's
   body (the wheels turn, their edges are counted); the watcher lines go in `_run_for` too.
6. **The servo, beyond #54's note:** above.

## Decided since (to apply when the stacks meet)

- **FC-D-022 (Lekhagar PR #60): the I2C LCD backpack's two paths.** The bench label for both `i2c_lcd` (#29) and
  `lcd_i2c` (#44) is "16x2 LCD, I2C backpack". Both explanations open: "NAME, a 16x2 LCD with an I2C backpack at
  address 0xAA, has V on VCC and its backlight on/off." #29's `I2cLcd` has no explanation yet. A follow-up story
  makes them one part.
- **D-222 (funground #66): the solid library's decided names. An ordering rule.** After #66, `solid.cylinder(height,
  diameter, ...)` and `sphere(diameter)` take diameters, and `.move`/`.turn` become `.translate`/`.rotate` (the old
  names fail loudly). The case code called `cylinder(h, d / 2)`: after #66 **every hole would be half size, with no
  error**. The rule:
  1. funground #66 merges first.
  2. **#64** (the case's fix, on `fc-s-020-case`) merges immediately after it, never before: it calls `translate` and
     pins CI's funground-solid to #66's commit `537b7da`. Then FC-S-020's case PR.
  3. #46 (CIR-27) and #47 (CIR-28) add their own `cylinder(..., x / 2)` calls (board holes, standoffs, pilots,
     screws), many `.move`/`.turn` calls, and `Boards_and_Standoffs.md` names `.move`/`.turn`. Their fixes:
     **#65** (into #46's branch; #64's change carried as one commit, not a merge of the case branch's later commits,
     plus CIR-27's own) and **circuits #66** (into #47's branch; merges #65, plus CIR-28's upward screws). The full
     order: funground #66, then #64, then #65, then circuits #66, each into its parent; then the case (FC-S-020),
     #46 and #47 as before. Not to be confused: **funground #66** is D-222 itself; **circuits #66** is #47's fix.
  4. When the stacks meet here, every case and board-body `cylinder` takes a diameter and nothing calls `.move` or
     `.turn` on a solid (`knob.turn`, `meter.move` and `imu.turn` are parts, not solids, and stay). Three tests
     measure round things from area and volume, never with `cylinder`, so a half-size hole fails them where a probe
     made with `cylinder` would shrink with it and pass: #64's `test_each_hole_measures_its_planned_diameter`, #65's
     `test_each_board_hole_standoff_pilot_and_screw_measures_its_diameter`, and circuits #66's
     `test_every_post_pilot_board_hole_and_screw_in_the_closed_case_measures_its_diameter`.

## Checking a landing

`tools/integration/audit.py` counts each line that each PR added, once per PR, and checks the merged result
still has it. Its PRS file needs a `BRANCH main` line for any base that is already in main (`fc-s-022-checks`, #14's
base). What it lists after a correct landing is expected: joined tuples and dicts, merged `elif` lines, and the
four identical files. Fixes 2 and 3 were found this way, not by the tests. After steps 21 to 29 it lists 189 lines more than
after step 20, all expected: the joined tuples, dicts and suites, the watcher and `_near` lines kept once, the
`advance` lines moved into `_run_for`, fix 5's rename, and the servo lines the note replaces. Then run both engines and Pyodide on both
engines, as in #45.
