# The simulated Nano and line_link

Everything on this page holds for the Uno too, except its pins (A0 to A5 only) and its L light (driven by a buffer
that follows pin 13): see [Uno](Uno.md). funground's board lessons, PWM dimming and the frame-rate rule are tested on
both boards (FC-S-029).

## The board's nets

| Net | What it is |
|---|---|
| `D2` … `D13` | digital pins |
| `A0` … `A7` | analogue pins (they can be read as digital too) |
| `5V` | the regulator's output: 5 V behind 0.05 Ω; rated 500 mA (USB's fuse), warned past that |
| `3V3` | 3.3 V behind 0.2 Ω; rated 50 mA, warned past that |
| `GND` | ground, 0 V |
| `L` | inside the board: the L light's anode (D13 → 1 kΩ → L → GND) |

A pin gets its `Pin` part the first time the circuit uses its net (`nano.sync()` does this; every read and write
calls it).

## A pin, electrically

```text
           output HIGH                 input_pullup                 input
        5 V ──25 Ω──┬── pin        5 V ──35 kΩ──┬── pin            ┬── pin
                    │                           │                   │
             (the chip)                  (the chip)             100 MΩ
                                                                    │
                                                                   GND
```

| Number | Value | `PIN_MODEL` key | From |
|---|---|---|---|
| supply | 5.0 V | `supply_volts` | |
| output resistance | 25 Ω | `output_ohms` | ATmega328P typical output curves (about 4.5 V at 20 mA), as a straight line |
| input leak | 100 MΩ | `input_ohms` | simplified |
| pull-up | 35 kΩ | `pullup_ohms` | datasheet: 20 to 50 kΩ |
| reads 1 at or above | 3.0 V | `high_above` | V_IH min = 0.6 Vcc |
| reads 0 at or below | 1.5 V | `low_below` | V_IL max = 0.3 Vcc |
| converter | 10 bits, int(V × 1024 / 5), 0 to 1023 | `adc_bits` | the ATmega328P's ADC with a 5 V reference |
| current per pin | 20 mA recommended, 40 mA absolute maximum | `pin_max_amps`, `pin_absolute_amps` | datasheet |

Between 1.5 V and 3.0 V a real input's reading is uncertain; the simulation keeps the last reading (as hysteresis
would) rather than inventing noise.

**PWM** (`nano.analog_write(pin, value)`, as Arduino's `analogWrite`): an output HIGH for value/255 of each period
from the period's start, on pins 3, 9, 10, 11 at 16 MHz / 64 / 510 = 490.196 Hz and 5, 6 at 16 MHz / 64 / 256 =
976.5625 Hz (`PWM_HERTZ`). 0 is plain LOW, 255 plain HIGH; `nano.write` stops it. Readings are averages over the
switching; ratings are checked against the current while on. Design: [PWM.md](../developer/PWM.md). line_link has
no PWM command, so PWM is in the Python API only.

**Not modelled:** the total current limit of the chip (200 mA across all pins), the output sagging more steeply at
high current, the converter's own noise and its sample time, phase-correct PWM's centred pulses (pins 3, 9, 10, 11:
same average), timers, interrupts, the 3.3 V pins' current limit.

## line_link

funground's board lessons put one fixed program on a real Uno, `line_link`, and talk to it in plain text lines at
115200 baud. The simulated Nano answers the same lines from the solved circuit:

| The sketch sends | The board does | It answers |
|---|---|---|
| (on connecting) | starts | `READY uno line_link 1`, then `WIRE 1` or `WIRE 0` |
| `HELLO` | nothing | `UNO line_link 1` |
| `LED 1` / `LED 0` | D13 HIGH / LOW | `OK LED 1` / `OK LED 0` |
| `READ 7` (2 to 12) | makes the pin an input with pull-up, reads it | `PIN 7 1` |
| `READ A0` (A0 to A5) | reads the converter | `A0 512` |
| anything else | nothing | `ERR <the line>` |
| — | pin 2 joined to GND or let go (it is an input with pull-up) | `WIRE 1` / `WIRE 0`, by itself |

Commands are not case-sensitive. Each time the sketch looks at the port (`in_waiting`, `write`), the circuit's time
is moved on to the clock's time (at most 0.25 s at once), so capacitors charge as the sketch runs.

## Running a lesson on the simulated board

```python
import funground_circuits as circuits

c = circuits.Circuit()
c.potentiometer("5V", "A0", "GND", turn=0.6)
circuits.plug_in(circuits.Nano(c))     # `import serial` now finds this board

import board                           # the lesson's own helper, unchanged
```

`plug_in` puts a module called `serial` into `sys.modules`; its `Serial(...)` returns a `LineLink` on the Nano,
whatever port is named. It also forgets a `board` module imported before, so the helper picks up the new `serial`.
