# Lesson 38: A card lock

*30 minutes. You will read a card's ID with an RC522 reader over SPI, open a lock with a servo, and see why a 3.3 V
part needs its 5 V signals brought down.*

An RC522 is a cheap card reader module. Its chip, the MFRC522, talks to cards by radio and to your board over
**SPI**. You don't send commands to the card yourself: you write bytes into the chip's registers, tell it to send
them, and read the card's answer back out of the chip. This lesson does exactly that, one register at a time, the
way the Arduino MFRC522 library does.

```
python examples/41_card_lock.py
```

Click the reader's card to hold a card on it. DEADBEEF opens the lock for three seconds; 12345678 doesn't.

![The bench: four dividers, the reader holding card DEADBEEF, the bolt servo at 90 degrees](../images/card_lock.png)

## Words

| Word | What it means |
|---|---|
| **SPI** | A way for chips to talk: a clock (SCK), data out (MOSI), data back (MISO), and a chip-select line (here SDA) that picks which chip listens. |
| **register** | A numbered byte inside a chip that you read or write to control it. The MFRC522 has 64. |
| **FIFO** | The chip's 64-byte queue: bytes for the card go in, the card's answer comes out. |
| **UID** | The card's ID number: 4 bytes on these cards, written in hex, like DEADBEEF. |
| **hex** | Numbers in base 16, each digit 0 to 9 or A to F. Two hex digits make one byte. |
| **3.3 V part** | A chip powered at 3.3 V. Its inputs can take at most about 3.8 V; an Uno's HIGH is 5 V. |
| **divider** | Two resistors that bring a voltage down: 1 kΩ over 2 kΩ turns 5 V into 3.3 V. |
| **servo** | A motor that turns its arm to the angle each pulse asks for. |

## The picture

```
  Uno                        RC522 (3.3 V)              card (no battery: the radio powers it)
 pin 10 ─[1k]┬─ SDA   ─┐
 pin 13 ─[1k]┼─ SCK    │    registers ──13.56 MHz──▶    REQA ─────────────▶ ATQA 04 00
 pin 11 ─[1k]┼─ MOSI   ├─▶  FIFO      ◀──────────────   anticollision ────▶ UID DE AD BE EF + check byte
 pin 12 ─────┼─ MISO   │    timer                        SELECT ───────────▶ SAK 08 (a MIFARE Classic 1K)
 pin  9 ─[1k]┼─ RST   ─┘                                 HLTA ─────────────▶ (quiet now)
           [2k] to GND, under each of the four
 3V3 ────────── VCC            pin 3 ── servo signal (a pulse every 20 ms: 544 µs = 0°, 2400 µs = 180°)
```

## Writing it

In Arduino code:

```cpp
#include <SPI.h>
#include <MFRC522.h>
#include <Servo.h>
MFRC522 rfid(10, 9);                       // SDA on 10, RST on 9
Servo bolt;

void setup() { SPI.begin(); rfid.PCD_Init(); bolt.attach(3); bolt.write(0); }

void loop() {
  if (rfid.PICC_IsNewCardPresent() && rfid.PICC_ReadCardSerial()) {
    // rfid.uid.uidByte[0..3] is the card's ID
    bolt.write(90);                        // open
    rfid.PICC_HaltA();
  }
}
```

In the simulator, the same calls:

```python
from funground_circuits.rfid import MFRC522

reader = c.card_reader("sda", "sck", "mosi", "D12", "rst", uids="DEADBEEF 12345678")
c.servo("5V", "GND", "D3", name="bolt")             # red to 5V, brown to GND, orange (signal) to D3
rfid = MFRC522(uno, ss=10, rst=9)
rfid.pcd_init()
bolt = uno.servo(3)

reader.hold("DEADBEEF")                     # put a card on it (or click its card on the bench)
if rfid.picc_is_new_card_present() and rfid.picc_read_card_serial():
    rfid.uid.hex()                          # 'deadbeef'
    bolt.write(90)
    rfid.picc_halt_a()
```

## Inside one call

`picc_is_new_card_present()` is about a dozen register reads and writes:

| Step | Register write or read | What it does |
|---|---|---|
| 1 | CommandReg ← Idle | stop whatever the chip was doing |
| 2 | ComIrqReg ← 0x7F | clear its "something happened" flags |
| 3 | FIFOLevelReg ← 0x80 | empty the FIFO |
| 4 | FIFODataReg ← 0x26 | REQA, the "any new card here?" command |
| 5 | BitFramingReg ← 0x07 | REQA is only 7 bits long |
| 6 | CommandReg ← Transceive, then BitFramingReg bit 7 | send it, and listen |
| 7 | ComIrqReg, again and again | wait: RxIRq (an answer) or TimerIRq (nobody answered) |
| 8 | FIFOLevelReg, FIFODataReg × 2 | read the answer: ATQA, 04 00 |

Each register byte on SPI takes 2 µs. A card answers in about 0.3 ms. With no card, the chip's timer gives up after
25 ms. The library sets that timer itself in `pcd_init`: 13.56 MHz ÷ 339 = 40 kHz, counting 1001 ticks.

**Explain:** why does a card held on the reader stop being found after `picc_halt_a()`? (HLTA puts the card in HALT,
and REQA only wakes cards that are IDLE. Take it away and bring it back, and it starts again IDLE.)

## Five volts into a 3.3 V part

The MFRC522's inputs take at most VCC + 0.5 V, about 3.8 V. An Uno drives its pins to 5 V. Wire SDA, SCK, MOSI and
RST straight to the Uno and each one is over its limit. The bench says so, in red:

```
RFID1's SCK is at 5.00 V, more than its VCC + 0.5 V (3.79 V), the most its inputs take (MFRC522 datasheet)
```

Many tutorials wire it straight, and many modules survive it for a while. Bring each line down with a divider:
1 kΩ from the pin, 2 kΩ to GND, gives 5 × 2 ÷ 3 = 3.3 V. That's still a HIGH to the chip, which needs 0.7 × 3.3 V =
2.3 V. MISO goes the other way: the chip's 3.3 V HIGH is above the 3.0 V the Uno reads as HIGH, just.

**Explain:** what if you used 1 kΩ over 470 Ω? (5 × 470 ÷ 1470 = 1.6 V: under 2.3 V, so the chip never sees a HIGH.
`uno.spi_problem` says so, and nothing answers.)

## The servo

A pulse every 20 ms. Its width asks for an angle: 544 µs for 0°, 2400 µs for 180°, as the Arduino Servo library
makes them. The arm turns there at about 600° a second, so 0° to 90° takes 0.15 s. While it turns it draws about
250 mA; standing still, about 10 mA. (The servo is solved by the Repath engine only.) Power it from 5 V, not 3.3 V: under about 4 V it won't turn.

## How true is it?

The chip's registers, FIFO, CRC and timer follow its datasheet, and the cards follow the ISO 14443 standard for
finding and choosing a card. Real cards hold data too, behind MIFARE's own security, and reading that isn't modelled.
Nor are cards with 7-byte UIDs, two cards at once, or how far away a card can be. The simulated library waits 0.5 ms
between polls where the real one polls flat out, so it sees an answer a little later. The servo's speed and currents
are typical SG90 numbers, and a real one's ends may not be exactly at 544 and 2400 µs. A servo starting to move draws
a surge that can reset a board on a weak supply; that isn't modelled either.

On a real Uno, this lesson's firmware side isn't ready yet: funground's `fg_link` has no command for SPI or servos
(DEV-28).

## Try

1. Take the dividers out (wire pins 10, 13, 11 and 9 straight to the reader). Does it still read cards? What does the
   bench say?
2. Read `rfid.version()`. Then hold RST LOW (`uno.write(9, 0)`) and read it again. Why 0?
3. Time `picc_is_new_card_present()` with no card and with one (`c.time` before and after). Which is slower, and
   why?
4. Make the lock close slowly: write the servo one degree at a time, with `uno.advance(0.01)` between.
