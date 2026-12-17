# Running a real Arduino program: Repath's simulated chip from Python

Story FC-S-024 (CIR-23, split 1: explore), then FC-S-025 (serial in and out, below). Status: **nothing here is public
API of `funground_circuits`**. FC-S-025 added two calls to the binding, `send_serial` and `mcu_state`; no Python
module uses them yet. The evidence is spike FC-03 (Lekhagar,
`funground-circuits/spikes/03_avr_device/RESULTS.md`).

## The question

Today the simulated board (the Nano, and the Uno proposed in FC-S-021) runs **Python** programs: `board.digital_write`,
`board.analog_read` and so on, modelled pin by pin in `board.py`. A learner's real Arduino sketch is C++, compiled to
machine code for the ATmega328P (the chip on an Uno or a Nano). Can the simulation run that machine code instead, and
what would it take?

## In one picture

```
 today (FC-S-021 .. 023)                         what this note explores
 ─────────────────────────                       ──────────────────────────────────────────────
 learner's Python program                        learner's sketch (.ino / .c)
        │ board.digital_write(13, HIGH)                 │ compiled elsewhere (avr-gcc / arduino-cli)
        ▼                                               ▼
 board.py: pins as parts, our models             Intel HEX text (the chip's flash)
        │                                               │ put in the netlist as an "mcu" device
        ▼                                               ▼
 circuit ─► Repath's analogue solver             Repath's ATmega328P (digital domain, cycle-exact)
                                                        │ "to_analog" bridge per pin  ◄── already works
                                                        ▼
                                                 Repath's analogue solver: LED, resistor, LDR ...
                                                        │
                                                 serial bytes out / in  ◄── missing from our binding
```

**Jargon used here:**

| Term | Meaning |
|---|---|
| ATmega328P | The microcontroller (the small computer chip) on an Arduino Uno and Nano. |
| Firmware | The program as the chip stores it: machine code, not C++. |
| Intel HEX | A text file format for firmware; it is what compilers and Arduino's "Export compiled binary" write. |
| Cycle-exact | Each instruction takes exactly as many clock ticks as on the real chip (16 million ticks a second). |
| Netlist JSON | The text description of a circuit that Repath reads; our `RepathEngine` already writes it. |
| Digital domain / analogue domain | Repath's two simulators: one for logic levels (0 or 1), one for voltages and currents. |
| Bridge | A Repath link that turns a logic level into a voltage on a node (`to_analog`), or the other way (`to_digital`). |
| Port pin (PB5, PD1, PC0 …) | The chip's own name for a pin. The board's labels (13, 1, A0) map to them; table below. |
| UART | The chip's serial port: bytes sent one bit at a time on TX (pin 1), received on RX (pin 0). |
| Binding | `funground_circuits_repath`, our small Rust layer that lets Python call Repath. |
| Pyodide | Python running in the browser; Play uses it, with Repath compiled to WebAssembly (wasm). |

## What Repath already has

Repath (vendored, `third_party/repath`, `748c75f`) ships a full ATmega328P in `repath-core/src/avr/`:

| Part of the chip | In Repath | Notes |
|---|---|---|
| CPU, flash, RAM, EEPROM | yes, cycle-exact | firmware given as Intel HEX text; checksums checked, with line numbers in errors |
| Port pins (input, output, pull-up) | yes | each pin names the digital nets it reaches |
| Timers, PWM, interrupts, watchdog | yes | external clock pins on timers count as stopped |
| ADC (analogue read) | yes | samples the **analogue solver's** voltage at the exact sample-and-hold instant |
| UART (serial) | yes | plus a `usb_serial` device: the serial monitor's end of the cable |
| I2C, SPI master | yes | I2C LCD and MAX7219 parts exist |
| Optiboot (the Uno's bootloader) | optional | `"bootloader": "optiboot"` |
| Not simulated, but **reported** | temperature sensor, auto-triggered ADC, SPI slave, comparator, an unanswered I2C address | the chip lists each as a "notice" with its time, so a learner can be told plainly |

In the netlist it is one device:

```json
{"type": "mcu", "name": "U1", "firmware": "<Intel HEX text>",
 "pins": {"PB5": {"output": "d13"}, "PD1": {"output": "tx"}, "PC0": {"input": "a0_in", "analog": "A0"}},
 "wake": "u1_wake"}
```

and each pin that touches the circuit gets a bridge:
`{"direction": "to_analog", "name": "B13", "net": "d13", "node": "pin13"}`.

## What the spike showed

| Run | What ran | Result |
|---|---|---|
| 1 | Hand-assembled blink, through **our existing binding**, pin 13 bridged into a resistor circuit | toggles every 1.001 ms, as written. **No new Rust.** |
| 2 | A C program compiled with Ubuntu's avr-gcc: prints `hi` over serial, then blinks | blinks every 2.000 ms; TX, decoded from the pin's voltage in Python, reads `hi\n` |
| 3 | One simulated second of run 2's program | **0.06 s** real time |

So the chip runs today. What was missing was only on the Python side, and FC-S-025 closed it:

| Need | wasm build (Play) | Python binding (desktop) |
|---|---|---|
| Load firmware, run, read pin voltages | yes | **yes** (netlist JSON) |
| Read bytes the chip sent (`Serial.print`) | `mcuState(name, from)` | `mcu_state(name, from)`, since FC-S-025 |
| Type into the chip (`Serial.read`) | `sendSerial(name, bytes, baud, at)` | `send_serial(name, bytes, baud, at)`, since FC-S-025 |
| Why the chip stopped (a fault), notices | `mcuState` | `mcu_state`, since FC-S-025 |

## Pin map: Uno and Nano labels to port pins

| Board label | Port pin | | Board label | Port pin |
|---|---|---|---|---|
| 0 (RX) | PD0 | | 8 | PB0 |
| 1 (TX) | PD1 | | 9 | PB1 |
| 2 | PD2 | | 10 | PB2 |
| 3 | PD3 | | 11 | PB3 |
| 4 | PD4 | | 12 | PB4 |
| 5 | PD5 | | 13 (and the L light) | PB5 |
| 6 | PD6 | | A0 to A5 | PC0 to PC5 (ADC0 to ADC5) |
| 7 | PD7 | | A6, A7 (Nano only) | ADC6, ADC7: analogue only, no port pin |

## Options

| | Option | Rust work | What learners get | Risk |
|---|---|---|---|---|
| A | **Pass-through only:** write the `mcu` device and bridges into the netlist the engine already sends | none | blinking, PWM, analogue read | no serial at all; faults invisible |
| B | **A + two binding calls**, copied from the wasm build: `send_serial` and `mcu_state` | ~60 lines, mirrors code Repath already ships | A plus `Serial.print` / `Serial.read`, faults, notices | small; desktop and Play then match |
| C | **B + a firmware board class** (`Uno(firmware=hex)`) that `bench.py`, `checks.run` and `fg_link` accept | B plus Python | the same bench and checks, driven by a real sketch | design work: see open questions |

**Recommendation: B in split 2, C in split 3.** B is small, closes the only gap the spike found, and keeps the desktop
binding equal to Play's wasm build. C needs the open questions answered first.

## Open questions (for the maintainer)

1. **Where firmware comes from.** avr-gcc with avr-libc installs from Ubuntu's packages and compiled the spike's C.
   Arduino sketches need the Arduino core (`arduino-cli`), whose download host is not reachable from our build
   containers. Choices: (a) learners compile on their own machine and load the `.hex` ("Export compiled binary"); (b)
   CI fetches the core from a mirror we allow; (c) bare avr-libc examples only, at first. Recommended: (a) for
   learners, (c) for our own tests.
2. **Licences.** A `.hex` built with the Arduino core contains LGPL code. Committing such a `.hex` as a test fixture
   is fine for an LGPL-2.1 project like ours, but should be a recorded decision. avr-libc is BSD-style.
3. **Play cannot compile.** Pyodide has no avr-gcc, so in Play a learner loads a ready `.hex`.
4. **Two kinds of Uno.** Should a firmware Uno replace the Python-program Uno, or sit beside it? Recommended: beside it,
   since the Python programs are the learning ladder and firmware is the step after.
5. **fg_link parity.** With C and the Arduino core, funground's real `fg_link.ino` could run on the simulated chip and
   be checked against our Python `FgLink` (FC-S-023) line by line: the strongest test either could have.

**Defaults taken (coordination, 16 Dec, under the maintainer's standing word to proceed on defaults; the maintainer can
override, and each is on his list):**

1. Firmware is compiled with gcc-avr and avr-libc from the Ubuntu archive, plus ArduinoCore-avr from GitHub at a
   pinned commit, with the build script in this repository. Not downloads.arduino.cc.
2. ArduinoCore-avr is LGPL-2.1, as this project is. Hex fixtures built with it carry a NOTICE beside them naming the
   core's commit and licence, with the sketch sources alongside. *Proposed until the maintainer confirms.* (FC-S-025's
   fixtures use avr-libc only; their NOTICE is `tests/firmware/NOTICE`.)
3. A firmware Uno sits beside the Python Uno, plugged in as `plug_in(uno, firmware=...)`. The Python Uno stays the
   default for learners.

## Split 2: FC-S-025, serial in and out (built)

**FC-S-025: serial in and out of the simulated chip, from Python.** Status: built on branch
`circuits/fc-s-025-serial`, not merged. Firmware: `tests/firmware/` (C sources, `build.sh`, the `.hex` files, NOTICE).
Tests: `tests/test_avr_serial.py` (nine). Acceptance criteria, all met:

1. The binding gains `send_serial(name, bytes, baud, at) -> bool` and `mcu_state(name, serial_from) -> str (JSON)`,
   with the same meaning and JSON shape as the wasm build's `sendSerial` and `mcuState`.
2. A Rust or Python test loads the spike's `blink_and_echo.hex` (built with avr-libc, committed with its C source and
   the command that built it) and reads `hi\n` through `mcu_state`, with no voltage decoding.
3. The same test types `a` and reads back `b` (the program echoes each byte plus one).
4. A program that hits an unsimulated peripheral shows it in `notices`.
5. No public Python name changes; the suite passes on both engines; the wheel builds in CI.

What the tests found beyond the criteria: the test program's blink period is 4.23 ms, not the 4.00 ms its delays add
up to. The polling loop's own instructions cost about 5 %. A real chip runs the same instructions in the same cycles, so
this is the simulator being exact, not slow. The blink test checks the period is between 4.0 and 4.4 ms and the same
every time.

## Split 2 of the card: FC-S-026, a compiled Arduino sketch with the circuit (built)

Status: built on branch `circuits/fc-s-026-sketch`, not merged. An ordinary Uno sketch
(`tests/firmware/arduino/blink_read.ino`: `Serial`, `digitalWrite`, `delay`, `analogRead`, `analogWrite`) is compiled
by `tools/arduino/build_sketch.sh` with ArduinoCore-avr from GitHub at a pinned commit, the IDE's flags for an Uno,
and Ubuntu's avr-gcc. The `.hex` is committed with a NOTICE; the build is reproducible byte for byte, and a test checks
that where avr-gcc is installed. `tests/test_arduino_sketch.py` runs it with a circuit:

| What the sketch does | What a real Uno must do (source) | Tolerance in the test | Simulated |
|---|---|---|---|
| `analogRead(A0)` at 1.25, 2.5, 3.75 and 5 V | `Vin × 1024 / Vref`, at most 1023 (datasheet, ADC) | ±2 (the datasheet's absolute accuracy) | 255, 511, 767, 1023 |
| pin 13 on: `digitalWrite(HIGH); delay(100)` | at least 100 ms (`delay` counts `micros()`) | 100.0 to 100.1 ms | 100.012 ms |
| pin 13 off: `delay(100)`, `analogRead`, `println` | 100 ms plus one conversion (about 0.1 ms) and a buffered print | 100.0 to 100.5 ms | 100.371 ms |
| `analogWrite(9, 128)` period | 16 MHz / 64 / 510 = 490.196 Hz, 2040 µs (the core's timer 1 set-up) | 0.1 µs | 2040 µs |
| `analogWrite(9, 128)` high time | 128/255 of the period: 1024 µs | 0.1 µs | 1024 µs |
| speed | — | under 5 s per simulated second | about 0.2 s |

How the sketch is built, in one picture:

```
 blink_read.ino ──► + "#include <Arduino.h>" ──► avr-g++ ─┐
 ArduinoCore-avr @ 11b9130 (GitHub) ──► avr-gcc/g++ ──► core.a ─┼─► avr-gcc -flto --gc-sections ──► .elf ──► .hex
 avr-libc (Ubuntu) ───────────────────────────────────────────────┘
```

What the build script does not do that the IDE does: write prototypes for a sketch's functions. Test sketches keep each
function above its first use.

## Split 3: FC-S-027, agreement with a real Uno (simulator side built; real run pending)

The card asks for agreement "with a real Uno within stated timing". [Real Uno timing](Real_Uno_Timing.md) is the test
plan: what to measure, how, the tolerance for each quantity and why (an Uno R3's resonator is good to ±0.5 %; PWM duty
is a ratio, so it is checked far tighter). `tools/arduino/real_uno.py` runs the simulator at the voltages measured on
the board and prints agrees / DIFFERS / pending for each. The run on a real board needs hardware: it is the
maintainer's, and pending.

After that, a firmware board in `funground_circuits`: `plug_in(uno, firmware=...)`.
