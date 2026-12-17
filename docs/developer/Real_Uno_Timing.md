# Does the simulated Uno keep time with a real one? Test plan

Story FC-S-027 (CIR-23, split 3: "timing agreement with a real Uno"). Status: **the simulator's side is built; the
real-board run is pending** (it needs the hardware, so it is the maintainer's). Earlier steps:
[AVR device](AVR_Device.md) (FC-S-024 to FC-S-026).

## In one picture

```
                       the same bytes: tests/firmware/arduino/blink_read.hex
                     ┌───────────────────────────────┴────────────────────────────────┐
                     ▼                                                                 ▼
  real Uno R3 on the bench                                         simulated Uno (Repath's ATmega328P)
     │ logic analyser on pins 13 and 9 ─► CSV                           ▲  run at the 5 V and A0 volts
     │ meter on 5V and A0 ─────────────► volts ─────────────────────────┘  the meter read
     │ serial monitor ─────────────────► analogRead values
     ▼
  my_results.json ──► python tools/arduino/real_uno.py my_results.json --pin13 a.csv --pin9 b.csv
                                       │
                                       ▼
            quantity · real · simulated · allowed ± · agrees / DIFFERS / pending
            + "this board's clock runs 0.12 % fast"
```

**Jargon used here:**

| Term | Meaning |
|---|---|
| Logic analyser | A USB box that records when pins go high and low, many million times a second. A cheap "24 MHz, 8 channel" one works with the free sigrok / PulseView software. |
| Edge | The moment a pin changes level: rising (low to high) or falling. |
| Resonator, crystal | The part that sets the chip's 16 MHz clock. A ceramic resonator is cheap and good to about ±0.5 %; a crystal (a metal can marked 16.000) to about ±0.003 %. |
| LSB, counts | One step of `analogRead`: 5 V / 1024 ≈ 4.9 mV on an Uno. |
| Duty | The share of each PWM cycle the pin is high. |
| Median | The middle value of a sorted list: one odd cycle does not move it. |

## Why these tolerances

| Quantity | Allowed difference | Why |
|---|---|---|
| pin 13 on and off, pin 9 period and high time | ±0.5 % + 0.1 µs | An Uno R3's ATmega328P runs from a 16 MHz ceramic resonator, good to about ±0.5 %; every time the chip makes scales with it. 0.1 µs covers a 24 MHz analyser's sampling. The simulator's clock is exact. |
| pin 9 duty (high ÷ period) | 0.2 µs ÷ period (about ±0.0001) | A ratio of two times from the same clock: the resonator's error cancels out. This is the sharpest check. |
| `analogRead(A0)` | ±3 counts | The datasheet's absolute accuracy is ±2 LSB; one more for the meter's reading of the volts. The simulator is run at the volts the meter read, as an ideal source (the divider's resistance is left out: on these values it moves a reading by at most 1). |

A board with a crystal (many clones) should agree far inside the time tolerances. A difference in every time but
agreement in the duty means the clock is off, not the program: the report then says by how much.

## What you need

- An Arduino Uno R3 (note who made it, and whether the 16 MHz part next to the ATmega328P is a small 3-legged
  resonator or a metal-can crystal).
- A USB cable, and avrdude (it comes with the Arduino IDE) to upload a `.hex`.
- A logic analyser with sigrok-cli or PulseView. (A scope with measurements will do; type the numbers in by hand.)
- A multimeter.
- Resistors: one 10 kΩ, plus 3.3 kΩ, 10 kΩ and 30 kΩ (or 2 × 15 kΩ in series) for the other leg. A breadboard and
  jumper wires.

## Steps

1. **Upload the test sketch's exact bytes** (not a fresh compile: the point is the same `.hex`):
   `avrdude -p atmega328p -c arduino -P <port> -b 115200 -U flash:w:tests/firmware/arduino/blink_read.hex:i`
2. **Serial check:** open a serial monitor at 115200 baud. It prints `ready`, then one number every 0.2 s.
3. **Supply:** measure the board's 5V pin to GND with the meter. Write it as `vcc_volts`.
4. **A0, four times:** wire 10 kΩ from 5V to A0, and the other leg from A0 to GND (3.3 kΩ, then 10 kΩ, then 30 kΩ);
   last, A0 straight to 5V. Each time, measure A0 to GND with the meter (`volts`) and note the number the board
   prints once it is steady (`reading`). Unplug USB while rewiring.
5. **Pin 13:** analyser channel on pin 13, ground to GND. Record at least 2 s at 1 MHz or faster. Export CSV with a
   time column (`sigrok-cli -d <driver> -c samplerate=1m --time 2s -C D0 -O csv:time=true -o pin13.csv`, or
   PulseView's CSV export with timestamps). The harness skips the first 50 ms and takes medians, so the first,
   slightly longer, cycle does not count.
6. **Pin 9:** the same on pin 9, at 24 MHz if the analyser can, for 0.2 s (`-o pin9.csv`).
7. **Fill in** a copy of `tests/firmware/arduino/real_uno_results.template.json` (steps 3 and 4; the board and
   date), then run:
   `python tools/arduino/real_uno.py my_results.json --pin13 pin13.csv --pin9 pin9.csv`
   It needs the Repath wheel (`funground-circuits-repath`), as the tests do. Exit status 0: nothing differs.
8. **Record** the results file, the two CSVs and the printed table in Lekhagar
   (`funground-circuits/spikes/04_real_uno/`), and the outcome on the story.

The CSV reader wants a header row, then rows whose first column is the time in seconds and whose other columns are
0 or 1; lines starting `;` or `#` are skipped. Use `--channel D0` if the pin is not the second column. If your
analyser's export looks different, type the medians into the results file by hand (`pin13.on_ms`, `off_ms`,
`pin9.period_us`, `high_us`).

## What the simulator says now

From `python tools/arduino/real_uno.py tests/firmware/arduino/real_uno_results.template.json` (nominal volts, nothing
measured yet):

| Quantity | Simulated | Allowed ± | Real Uno |
|---|---|---|---|
| `analogRead` at 1.241 V | 254 | 3 | pending |
| `analogRead` at 2.500 V | 512 | 3 | pending |
| `analogRead` at 3.750 V | 768 | 3 | pending |
| `analogRead` at 5.000 V | 1023 | 3 | pending |
| pin 13 on | 100.012 ms | 0.500 ms | pending |
| pin 13 off | 100.276 ms | 0.502 ms | pending |
| pin 9 period | 2040.0 µs | 10.3 µs | pending |
| pin 9 high | 1024.0 µs | 5.2 µs | pending |
| pin 9 duty | 0.5020 | 0.0001 | pending |

(Pin 13 is off longer than on: the loop's `analogRead` and `Serial.println` run while it is off. The first cycle's off
is longer still, 100.37 ms, which is why the harness takes medians after 50 ms.)

## If something differs

| Seen | Likely meaning | Next |
|---|---|---|
| Every time differs by the same percentage; duty agrees | the board's clock is off more than ±0.5 % | note the board's clock part; not a simulator fault |
| Duty differs | the simulator's timer 1, or the core's PWM set-up, is wrong | a Repath issue, with the CSV |
| One time differs, others agree | the simulator times some instruction or peripheral wrongly | narrow it with a smaller sketch |
| `analogRead` differs by more than 3, more at one end | the reference (AVcc on an Uno) differs from the 5V pin, or the meter | measure AREF to GND, rerun with that as `vcc_volts` |

## Harness tests

`tests/test_real_uno_harness.py` checks the harness without a board: the template is all pending; a "board" that does
exactly what the simulator does agrees on all nine; one 0.3 % slow agrees and is reported as slow; one 1 % slow differs
on every time but not on the duty; readings 4 counts off differ and 2 off agree; a wrong duty differs; a sigrok-style
CSV gives the same timing; the command line exits 1 when something differs.
