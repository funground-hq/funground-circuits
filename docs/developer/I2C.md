# I2C: the smallest simulated bus, and its first part

Story FC-S-037 (CIR-5, the I2C step: explore). Status: **design note only, for review.** Nothing here is public API,
and no code changes with it. It builds on [AVR_Device.md](AVR_Device.md) (FC-S-024 to FC-S-026): a compiled Arduino
sketch running on Repath's simulated ATmega328P.

## The question

Six of the 55 projects in funground's catalogue (`roadmap/backlog/lane-c-firmware.md`) need **I2C**: a 16×2 LCD on a
backpack, an MPU-6050 motion sensor, a DS3231 clock and an OLED screen. What is the smallest simulated I2C bus that
makes those sketches honest? Which one part should come first? And what should its fidelity label say?

**Jargon used here:**

| Term | Meaning |
|---|---|
| I2C ("I squared C") | A two-wire bus. **SDA** carries the data and **SCL** the clock. Each device has a 7-bit **address**. On an Uno, SDA is A4 and SCL is A5. |
| Master / device | The master (the Arduino) starts every transfer. A device (the LCD, the sensor) answers only to its own address. |
| ACK / NACK | After each byte, the receiver pulls SDA LOW to say "got it" (ACK). Left HIGH, it is a NACK. An address nobody has gets a NACK. |
| Open drain | No device ever drives a line HIGH. Each one can only pull it LOW. A **pull-up resistor** brings the line back HIGH. |
| Pull-up | The resistor from SDA or SCL to the supply. Most modules carry their own: 4.7 kΩ on the LCD backpack. |
| Rise time | How long a line takes to climb back up through its pull-up and the wire's capacitance. Standard mode (100 kHz) allows 1 µs. |
| Transaction level | Simulating whole bytes and ACKs, not the voltage on SDA and SCL bit by bit. |
| TWI | Atmel's name for the ATmega328P's I2C hardware ("two-wire interface"). Arduino's `Wire` library drives it. |
| PCF8574 | An 8-bit I2C port expander. The LCD backpack is one, wired to the LCD's pins. |
| HD44780 | The controller chip inside almost every 16×2 character LCD. |

## What Repath already has

Repath (vendored, `third_party/repath`) already simulates I2C, **at the transaction level, inside its ATmega328P**:

| Piece | In Repath | Where |
|---|---|---|
| The chip's TWI as bus master | yes. Bytes are handed over whole, at the instant the datasheet's bit timing ends them. An empty address is NACKed. | `repath-core/src/avr/twi.rs` |
| The bus | yes. A device is on it only if its SDA and SCL are on the chip's PC4 and PC5 nets. Two devices at one address both answer. A read is open-drain: a 0 from either wins. | `repath-core/src/i2c/mod.rs` |
| A 16×2 LCD on a PCF8574 backpack | yes. The real HD44780 instruction set, the A00 character ROM, the backlight bit, and an un-initialised screen showing a line of blocks, as a real one does. | `i2c/lcd.rs`, `hd44780.rs`, `pcf8574.rs`, `a00.rs` |
| Netlist device | `{"type": "i2c_lcd", "name", "address", "sda", "scl"}` (0x27 or 0x3F) | `netlist.rs` |
| Reading the screen | in the **wasm** build only: `lcdState(name)` gives the dots, cursor, backlight and `version` | `repath-wasm/src/lib.rs` |
| Any other I2C device (MPU-6050, DS3231, OLED, BMP280) | **no** | |
| The electrical bus (pull-ups, rise time) | **no, on purpose**: its module comment explains that a bus on the wires would cost a chip run per edge. Modules are assumed to carry their own pull-ups. | `i2c/mod.rs` |

Two things follow:

1. **The master is Repath's chip, not `board.py`.** Only a compiled sketch (FC-S-026) can talk to Repath's LCD. The
   Python boards (`Nano`, `Uno`) cannot: Repath gives no way to hand bytes to a device from outside (its digital
   domain has `device(name)` but no mutable form).
2. **There is one device to start from, and it is the most common one:** the LCD backpack.

## Two routes, in one picture

```
 Route A: a compiled sketch (recommended)             Route B: a Python board program
 ────────────────────────────────────────             ───────────────────────────────────────────────
 sketch.ino with LiquidCrystal_I2C                    board.wire.begin_transmission(0x27) ...
        │ compiled (tools/arduino/build_sketch.sh)            │
        ▼                                                     ▼
 Repath's ATmega328P ── TWI ── bus ── i2c_lcd          a Python I2C master in board.py
                               (Repath, as is)                │ needs EITHER our own HD44780 in Python
        │                                                     │ (a copy of Repath's 667 lines)
        ▼                                                     │ OR a change to vendored Repath
 binding: lcd_state(name)  ◄── one new method,                ▼   (a mutable device, upstream first)
 the same as the wasm build's                          the same screen, by another path
        │
        ▼
 bench: the 16×2 screen drawn from its dots
```

| | Route A: compiled sketch | Route B: Python board |
|---|---|---|
| New Rust | one binding method, `lcd_state` (the wasm build's, ported) | a mutable device in repath-core (vendored, so upstream first), or none if we copy the LCD |
| New Python | an `I2cLcd` part (netlist device + pull-ups + record), and the bench screen | a `Wire` master, a `LiquidCrystal_I2C` stand-in, and possibly an HD44780 copy |
| What a learner writes | real Arduino C++, unchanged on a real Uno | Python calls named like Arduino's |
| How true | the real library's bytes, at the chip's own timing | our library's bytes, timed by us |
| Size | small | medium to large |

**Recommendation: Route A for the LCD**, and no Python I2C master until a Python-board lesson needs one. If one does,
offer Repath upstream a mutable device accessor rather than copying its HD44780.

## The bus's electrical side, which Repath leaves out

Repath assumes every module brings its pull-ups. That is true for the backpack, but it hides the two mistakes a
learner actually makes. funground-circuits can check them on the **analogue** side, where it already solves every net.
The `I2cLcd` part puts its module's 4.7 kΩ pull-ups from SDA and SCL to its VCC, as resistors. Before a run, a check
then looks at three things:

- **Too weak (no pull-up, or only the chip's own).** The ATmega's internal pull-ups (20 to 50 kΩ, 35 kΩ in our pin
  model) with an assumed 100 pF of wire give a rise time of 0.8473 × 35 kΩ × 100 pF ≈ 3 µs. That is three times the
  1 µs standard mode allows. A real bus like that often works on a short cable and fails on a long one, so it should
  be a warning, not a refusal.
- **Too strong (many modules, each with its own pull-ups).** A device must pull the line down to 0.4 V while sinking
  at most 3 mA. So the pull-ups together must be at least (5 V − 0.4 V) ÷ 3 mA ≈ 1.53 kΩ. One 4.7 kΩ module gives
  4.7 kΩ; three in parallel give 1.57 kΩ, still fine; four give 1.18 kΩ, too strong. This is a real failure: the LOW
  is not low enough.
- **Not on the bus.** SDA or SCL on the wrong pin (swapped, or not on A4 and A5) is already Repath's rule: the device
  is not on the bus, and the sketch's `endTransmission` returns 2 (NACK). The check names the reason in words.

All of these numbers come from NXP's I2C specification (UM10204): the 1 µs rise time, the 3 mA at 0.4 V, and the
0.8473 RC rise time (from 30 % to 70 % of the supply). The bus capacitance is the one assumed value. It is labelled as
such and can be changed per circuit.

## The first part: a 16×2 LCD on an I2C backpack

Why this part and not a BMP280:

- It is the most common I2C part in the catalogue's projects.
- Repath already models it, from a real controller's instruction set.
- It is something to **see** on the bench.

A BMP280 (or an MPU-6050, a DS3231, an OLED) would need a new device inside vendored Repath first. That is upstream
work, so it waits for a project that needs it.

A sketch of the shape, not a promise of names. FC-S-026 runs a compiled sketch through the binding directly
(`tests/test_arduino_sketch.py`) and added no public name, so how a learner starts one is FC-S-026's follow-up to
settle:

```python
c.i2c_lcd(vcc="5V", gnd="GND", sda="A4", scl="A5", address=0x27)   # the part, with its pull-ups
# ... the circuit's netlist, with the "mcu" device running hello_lcd.hex, advanced 0.5 s ...
lcd_text(sim.lcd_state("LCD1"))     # ["Hello, world!   ", "                "]
```

## What its fidelity labels should say

A part has one `fidelity`, so the record carries each layer's assumption with its own label:

| Layer | Label | Why |
|---|---|---|
| The bus protocol | `ideal` | Each byte arrives whole and on time, with no glitches, no clock stretching (a device holding SCL LOW to ask the master to wait) and no noise. That is exactly the textbook protocol. |
| The LCD module | `simplified` | The real HD44780 instructions and A00 characters. No contrast knob: a real module with its knob turned wrong shows nothing, the most common first-day problem, and the record says so. No response time. |
| The pull-ups and rise time | `simplified` | Real resistors, but an assumed 100 pF of bus capacitance and a formula for the rise time, not a simulated edge. |
| What it draws | `typical` | Repath leaves this out. A backpack with its backlight on draws tens of mA. The figure needs measuring before it is given, and until then it is listed as not known. |

The part's overall `fidelity` is `simplified`, its least true layer that a learner sees.

## FC-S-038, an I2C LCD from a compiled sketch: acceptance criteria

Acceptance criteria:

1. `c.i2c_lcd(vcc, gnd, sda, scl, address=0x27)` adds the netlist `i2c_lcd` device and its two 4.7 kΩ pull-ups, with a
   CIR-6 record carrying the layer labels above.
2. The binding gains `lcd_state(name)`, ported from the wasm build, in both the desktop wheel and the Pyodide path.
3. A committed test sketch (`hello_lcd.ino` and its hex, built by `build_sketch.sh` with LiquidCrystal_I2C at a pinned
   commit) writes two lines. The test reads them back as text, and checks the backlight.
4. The three electrical checks report too weak, too strong and not on the bus, with the numbers above. Tests cover
   one, three and four modules, internal pull-ups only, and SDA and SCL swapped (where `endTransmission` returns 2).
5. The bench draws the screen from its dots (a green 16×2 grid; blocks while un-initialised).
6. Docs: Parts_and_Models, API and a short lesson section. The library's licence (LiquidCrystal_I2C is LGPL-2.1) is
   recorded in the test firmware's NOTICE, as FC-S-026's core is.

## What FC-S-038 built

All six criteria, with these choices (each can be overturned in review):

- **The sketch drives the display with its own few lines**, not LiquidCrystal_I2C: `hello_lcd.ino` sends the same
  bytes for the backpack's usual wiring. That keeps a third-party library, its pin and its licence out of the test
  firmware; only ArduinoCore-avr's own Wire library is linked (recorded in the NOTICE). `build_sketch.sh` compiles Wire
  when a sketch includes `<Wire.h>`.
- **A provisional runner**, `funground_circuits/firmware.py`: `firmware.run(circuit, hex, seconds)` builds the
  circuit's netlist without the board's pin parts, adds Repath's `mcu` device with the Uno's port map, bridges D2 to
  D13 both ways and the L light's buffer, gives A0 to A3 to the converter, and puts every `i2c_lcd` device on A4 and
  A5's digital nets. Not yet: `INPUT_PULLUP` on the chip's pins, and anything but an Uno.
- **The checks** (`funground_circuits/i2c.py`) run in every `Result.problems`, so the bench shows them before any run.
  A run adds `i2c_no_answer` from Repath's I2C notice, which covers the wrong address.
- **Blocks:** Repath's `overdriven` (the controller still in its power-on 1-line mode) is what "un-initialised"
  means; the screen's first line is then a row of blocks, as a real one shows.
- **The draw:** 21 mA (20 mA backlight, 1 mA logic), labelled typical and listed as not known, with measuring a real
  module on the maintainer's hardware list. No datasheet figure is cited: none could be fetched from here, and
  modules differ.
- **The font** for reading dots back as text is generated from Repath's `a00.rs` by `tools/repath/lcd_font.py`, and a
  test checks it has not drifted.

## Open questions for review

1. **Route A only, for now?** That means I2C works for compiled sketches but not for Python board programs. The
   alternative is to start with Route B's Python master.
2. **The internal-pull-ups-only case:** a warning (it often works on a short cable) or a refusal? This note proposes a
   warning.
3. **Upstream:** should we offer Repath a mutable device accessor now, so Route B never needs a copy of the HD44780?
   Opening an issue or PR there is an outward action and needs the maintainer's go-ahead.
4. **The backlight's current:** should it be measured on a real module before FC-S-038 gives a figure? Until then the
   record says it is not known.
