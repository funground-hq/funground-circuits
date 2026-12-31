# The simulated Uno

*FC-S-021 (CIR-22). `circuits.Uno(circuit)`; code in `funground_circuits/board.py` (`Uno`, `Buffer`, `UNO_HEADERS`)
and `funground_circuits/uno_picture.py`.*

An Arduino Uno and an Arduino Nano carry the same chip, the ATmega328P, at the same 16 MHz and 5 V. So in the
simulation their pins are the same part (`Pin`, [Parts_and_Models.md](Parts_and_Models.md)), with the same numbers
(`PIN_MODEL`). What differs is the board around the chip.

The Uno is the board the lessons use. The Nano is kept for later: it has the same pins and runs the same code.

## What differs from the Nano

| | Nano | Uno R3 | In the simulation |
|---|---|---|---|
| Analogue inputs | A0 to A7 (A6 and A7 analogue only) | A0 to A5 | `analog_read("A6")` on an Uno: *an Uno has no A6: its analogue pins are A0 to A5* |
| PWM pins | 3, 5, 6, 9, 10, 11 | the same, marked `~` on the board | the same; any other: *D13 cannot do PWM on an Uno: use pin 3, 5, 6, 9, 10 or 11 (marked ~ on the board)* |
| 5 V and 3.3 V pins | yes | yes | the same supplies: 5 V behind 0.05 Ω (500 mA fuse), 3.3 V behind 0.2 Ω (50 mA) |
| The L light | pin 13 → 1 kΩ → LED | pin 13 → LMV358 follower → 1 kΩ → LED | Nano: pin 13 feeds the LED (about 2.9 mA). Uno: pin 13 gives nothing; the buffer copies its voltage |
| L with `pinMode(13, INPUT_PULLUP)` | off (the 35 kΩ pull-up gives about 0.1 mA) | **on**: the follower copies 5 V | as on the real boards |
| USB | Mini-B (classic) | USB-B | not simulated: D0 and D1 carry it on both boards |

```
   Nano                              Uno R3
   D13 ──1 kΩ──▶|── GND               D13 ──▶[LMV358 follower]── L drive ──1 kΩ──▶|── GND
        (pin 13 feeds the LED)               (draws nothing from pin 13)
```

## The headers

Seen from above with the USB socket on the left, the R3's four headers read, left to right
(`funground_circuits.board.UNO_HEADERS`):

| Edge | Header | Pins, left to right |
|---|---|---|
| top | digital, 10 pins | SCL · SDA · AREF · GND · 13 · 12 · ~11 · ~10 · ~9 · 8 |
| top | digital, 8 pins | 7 · ~6 · ~5 · 4 · ~3 · 2 · TX→1 · RX←0 |
| bottom | power, 8 pins | NC · IOREF · RESET · 3.3V · 5V · GND · GND · VIN |
| bottom | analogue, 6 pins | A0 · A1 · A2 · A3 · A4 · A5 |

The two top headers are 0.16 inch apart (pin 8 to pin 7), not the 0.1-inch pitch: the R3's famous gap, which
`uno_picture.pin_positions()` keeps.

`header_net(label)` gives the circuit's net for a label: `~9` → `D9`, `3.3V` → `3V3`. Pins the simulation has no net
for (SCL, SDA, AREF, IOREF, RESET, VIN, NC, and 0 and 1, the USB serial line) give `None`: they are on the board and
drawn, but nothing is simulated behind them.

## The wiring picture

`uno_picture.wiring_svg(uno)` draws the board from above, every pin labelled as printed, the pins the circuit uses in
yellow, and a lead from each to the parts on it. GND is on three pins; the picture leads from the power header's
first, beside 5V, as any of them will do.

![The night light on an Uno: D9 to R2, A0 to LDR1 and R1, 5V to LDR1, GND to R1 and LED1](../images/uno_wiring.svg)

**How true it is:** pin order, which edge each header is on and the gap between the top headers are the R3's.
Positions follow the R3's published 0.1-inch shield grid, to about 0.5 mm. The USB socket and the power jack are drawn
where they are, at approximate sizes. It is a map for wiring, not a drawing to make a board from.

`examples/12_uno.py` builds lesson 4's night light on an Uno, prints its table and saves this picture.
