# fg_link on the simulated Uno

*FC-S-023 (CIR-24). `funground_circuits.fg_link.FgLink`; `circuits.plug_in(uno, firmware="fg_link")`.*

**fg_link 2** is funground's one program for a real Uno (funground S-458,
`examples/lessons/board/fg_link/fg_link.ino`). You load it once. After that, a sketch on the computer sends it plain
text lines over USB, such as `PWM 9 128`, and the board does them and answers. The simulated Uno runs the same
protocol, so a sketch can talk to it unchanged, and every line both ways is kept.

```
sketch ──"PWM 9 200"──▶ FgLink (the firmware's rules) ──▶ the simulated Uno's pins ──▶ the circuit
       ◀──"OK PWM 9 200"──                                  ◀── readings, settled changes
                    transcript: every line, both ways, with the board's time
```

```python
circuits.plug_in(uno, firmware="fg_link")        # import serial now reaches the simulated Uno
# or, to keep hold of it:
serial = circuits.serial_module(uno, firmware="fg_link")
port = serial.Serial("COM4", 115200)
...
print(serial.links[0].transcript_text())
```

`examples/14_fg_link.py` runs this conversation:

```
0.000 s < READY uno fg_link 2
   0.000 s < WIRE 0
   0.000 s > HELLO
   0.000 s < UNO fg_link 2
   0.050 s > CAPS
   0.050 s < CAPS DOUT DIN AIN PWM TONE SERVO WATCH PULSE SHIFT STEP DHT I2C COUNT
   0.100 s > WATCH A0 50
   0.100 s < OK WATCH A0 50
   0.100 s < A0 937
   0.160 s < A0 250
   0.250 s > PWM 9 200
   0.250 s < OK PWM 9 200
   0.300 s > PWM 13 200
   0.300 s < ERR PWM 13 200 dims only on pins 3 5 6 9 10 11
   0.350 s > PULSE 7 6
   0.350 s < CM 7 -1
   0.425 s > STOP
   0.425 s < OK STOP
```

## What it does

| Command | On the simulated Uno |
|---|---|
| `HELLO`, `CAPS` | `UNO fg_link 2`; `CAPS` lists all the firmware's commands: `DOUT DIN AIN PWM TONE SERVO WATCH PULSE SHIFT STEP DHT I2C COUNT` |
| `LED`, `MODE`, `WRITE`, `READ`, `PWM` | move the circuit's pins, as on the real board; `READ` on pins 3 to 12 turns the pull-up on, as the firmware does |
| `TONE pin f [ms]`, `NOTONE` | a square wave at f on the pin (half the time HIGH); with ms, it stops by itself, the pin left LOW |
| `SERVO pin angle`, `SERVO pin OFF` | Arduino's Servo pulse: 544 to 2400 µs, 50 times a second; six at most |
| `WATCH pin [ms]`, `WATCH A0 [step]` | the starting value at once, then each change that holds for ms (default 20), or each move of step or more (default 8), checked 50 times a second |
| `COUNT 2 ON`, `COUNT 2 ?` | counts every falling edge on pin 2 or 3, as the interrupt does (`board.count_pulses`) |
| `PULSE trig echo` | a 10 µs trigger, then the echo timed (`board.pulse_in`, 25 ms at most): `CM trig cm`, `-1` for no echo |
| `SHIFT data clock latch b...` | each byte out MSB first (`board.shift_out`) between latch LOW and HIGH: `OK SHIFT n` |
| `STEP a b c d n [ms]` | n half steps (negative: backwards), one each ms (default 2, at most one a 5 ms tick): `OK STEP n`, then `DONE STEP` |
| `DHT pin` | a DHT11 read (`board.dht_read`): `DHT pin °C %` |
| `I2C W addr b...`, `I2C R addr n [reg]` | `board.i2c_write`, `board.i2c_read`: `OK I2C W addr n`, `I2C addr b...` |
| `STOP` | servos, tone, watches, stepping and counting off; every pin LOW, then an input |
| the wire report | `WIRE 1` / `WIRE 0` when pin 2 is joined to GND or let go, believed after 20 ms; it stops when a command uses pin 2 for anything but `READ`, or after `STOP` |

## Refusals

Every refusal is the real board's, word for word: `ERR <the line> <why>`. The firmware's reasons include:

| Line | Reply |
|---|---|
| `PWM 13 5` | `ERR PWM 13 5 dims only on pins 3 5 6 9 10 11` |
| `WRITE 1 1` | `ERR WRITE 1 1 pins 0 and 1 carry the USB serial line` |
| `READ A6` | `ERR READ A6 no such pin (0..13 or A0..A5)` |
| `PWM 3 10` while a tone plays | `ERR PWM 3 10 pins 3 and 11 cannot dim while a tone plays (Timer2)` |
| `PWM 9 10` while a servo runs | `ERR PWM 9 10 pins 9 and 10 cannot dim while a servo runs (Timer1)` |
| a line of 64 characters or more | `ERR  line too long (63 characters at most)` (two spaces, as the firmware prints it) |
| anything else | `ERR <the line> unknown command (try CAPS)` |

With a funground checkout (`FUNGROUND_EXAMPLES` set, as CI does), `tests/test_fg_link.py` checks every reason and
fixed reply against `fg_link.ino` itself.

**Every command is simulated** on the integration branch: each through the board call its own story added. Their
refusals are the firmware's too: `no reply from a DHT11 on that pin`, `no device answered at that address`, `the
device sent fewer bytes`, `I2C W or I2C R`, `steps is a whole number, negative to reverse`.

## Time

The board's loop runs every 5 ms of the circuit's time, catching up with the computer's clock each time the sketch
reads or writes (at most 0.25 s at a time). So a watched pin or the wire report sees a change to within 5 ms. COUNT
sees every edge, as the interrupt does. PULSE and DHT take the board the time they would take (the transcript's
clock moves on by it). A tone or servo is a switching pin, averaged as PWM is ([PWM.md](../developer/PWM.md)). The firmware's own timing on the chip needs the AVR device (CIR-23).

Hardware is the maintainer's: this is checked against the firmware's source, not against a board.
