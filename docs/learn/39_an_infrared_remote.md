# Lesson 39: An infrared remote

*25 minutes. You will send a button from a TV-style remote to a VS1838B receiver, read it on the board as the NEC
code the IRremote library decodes, and set a lamp's brightness with it.*

A remote doesn't talk to the board with wires. It flashes an infrared LED you can't see, and the flashes are the
message. The receiver is a small three-legged module with a dark dome. Inside, a light sensor and a chip listen
only for light flickering 38,000 times a second (the **carrier**). Sunlight and room lamps don't flicker like that,
so they are ignored. While a **burst** of that flicker arrives, the receiver pulls its OUT pin LOW. Between bursts,
OUT goes back HIGH. So the board never sees the 38 kHz flicker. It sees a slow pattern of LOW **marks** and HIGH
**spaces**, and the pattern is the button.

```
python examples/42_ir_lamp.py
```

Press 1 to 9 on the keyboard to send that button: the bigger the number, the brighter the lamp. 0 turns it off.
+ and - hold VOL+ and VOL- for half a second. Clicking the receiver's card sends the remote's next button.

![The bench: the receiver on pin 2, the lamp on pin 9 at 246 of 255 after VOL+ was held](../images/ir_lamp.png)

## Words

| Word | What it means |
|---|---|
| **infrared (IR)** | Light just too red for eyes to see. A phone camera often shows a remote's LED blinking. |
| **carrier** | The fast flicker the light is sent with: 38 kHz here. The receiver listens only for it. |
| **burst** | A stretch of carrier: the light flickering for a while, then stopping. |
| **mark / space** | What the board sees: a mark is a burst (OUT LOW), a space the gap between bursts (OUT HIGH). |
| **NEC** | The most common way kit remotes turn a button into marks and spaces. Named after the company that made it. |
| **address / command** | NEC sends two numbers: the address says which remote (or which device), the command which button. |
| **LSB first** | Least significant bit first: the 1s bit is sent before the 2s, the 4s and so on. |
| **repeat code** | A short code a held button sends every 108 ms. It means "the same button, still held". |
| **tick** | IRremote samples OUT every 50 µs and counts each mark and space in these ticks. |

## The picture

```
 remote ))) 38 kHz bursts )))   VS1838B            Uno
                                 OUT ─────────────── pin 2   (LOW during a burst, HIGH between)
                                 GND ─────────────── GND
                                 VCC ─────────────── 5V      (2.7 to 5.5 V; 3V3 works too)

                                                     pin 9 ─[220]─▶|─ GND   the lamp (PWM)
```

One button, as NEC sends it (each `▄` is a burst, so OUT is LOW there):

```
 ▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄          ▄ ▄ ▄ ▄   ▄ ...   32 bits ...   ▄
 └──── 9 ms ────┘└ 4.5 ms ┘└─ a bit ─┘
   leader mark    space     0: 562.5 µs mark + 562.5 µs space   (1.125 ms)
                            1: 562.5 µs mark + 1687.5 µs space  (2.25 ms)

 the 32 bits:  address  ·  ~address  ·  command  ·  ~command      (~ means every bit flipped)
```

The flipped copies are a check. If a bit is lost on the way, a byte and its flipped copy won't match, and the board
throws the code away instead of acting on a wrong button.

Held down, the remote doesn't send the whole code again. 108 ms after the code began, and every 108 ms after that,
it sends a **repeat code**: a 9 ms mark, a 2.25 ms space and one 562.5 µs mark.

## Writing it

In Arduino code, with the IRremote library:

```cpp
#include <IRremote.hpp>

int level = 0;

void setup() {
  IrReceiver.begin(2);                    // OUT on pin 2
  pinMode(9, OUTPUT);
}

void loop() {
  if (IrReceiver.decode()) {              // a whole code has arrived
    int command = IrReceiver.decodedIRData.command;
    bool repeat = IrReceiver.decodedIRData.flags & IRDATA_FLAGS_IS_REPEAT;
    if (command == 0x46) level = min(255, level + 16);     // VOL+ (and each repeat of it)
    if (command == 0x15) level = max(0, level - 16);       // VOL-
    if (command == 0x16) level = 0;                        // 0
    analogWrite(9, level);
    IrReceiver.resume();                  // listen for the next one
  }
}
```

In the simulator, the same thing:

```python
import funground_circuits as circuits
from funground_circuits.infrared import Remote

c = circuits.Circuit("lamp")
uno = circuits.Uno(c)
receiver = c.ir_receiver("D2")
c.resistor("D9", "lamp", 220)
c.led("lamp", "GND")

remote = Remote().aim(receiver)          # the kit remote, pointed at the receiver
ir = uno.ir_receiver(2)                  # IrReceiver.begin(2)

remote.press("VOL+", hold=0.3)           # the code, then a repeat every 108 ms for 0.3 s
for _ in range(100):
    uno.advance(0.005)                   # the board's time moves on; the bursts play
    if ir.decode():
        print(ir.decoded)                # NEC address 0x00 command 0x46, then (repeat) three times
        ir.resume()
```

`ir.decoded` has `protocol`, `address`, `command`, `repeat` and `raw` (every mark and space in 50 µs ticks, as
IRremote's raw buffer).

## Three things that catch people out

1. **A code isn't ready the moment it ends.** The board can't know the last space has finished until OUT has stayed
   HIGH for a while: IRremote waits 5 ms. Until then, `decode()` is False.
2. **Forgetting `resume()`.** After a decode, the library stops listening, so the next button isn't lost while you
   read this one. Until you call `resume()`, every code that arrives is missed. In the simulator, as on the board.
3. **Something else on OUT.** The receiver's own pull-up is weak (about 30 kΩ, *assumed*). Put a 10 kΩ resistor
   from OUT to GND and a space only reaches about 1.25 V, which the board reads as LOW. Nothing decodes, and
   `ir.problem` says why.

## How true is it?

The NEC timings and the way the board measures them follow the code's own timings and the IRremote library. The
receiver is kept simple: OUT goes LOW exactly as each burst starts and HIGH exactly as it ends. A real VS1838B is
a little late, and stretches each mark by up to a hundred microseconds or so. Decoders allow 25 % either way for
exactly this reason. Being far away, at an angle, in sunlight, or near another remote doesn't stop a code here: an
aimed remote is always heard. The kit remote's button numbers are the ones commonly listed for it; check yours by
printing what it sends.

On a real Uno, this lesson's firmware side isn't ready yet: funground's `fg_link` has no command for infrared
(DEV-28).

## Try

1. Print `ir.decoded.raw[:4]`. Why 180 and 90? (Hint: 50 µs ticks.)
2. Hold VOL+ for 1 second. How many repeat codes arrive? Work it out from 108 ms first.
3. Press two buttons, then call `uno.advance(0.3)` before the first `decode()`. Which one do you get, and where did
   the other go?
4. Move the receiver's VCC to `"3V3"`. Does it still work? Is a 3.3 V HIGH enough for the Uno?
5. Give the remote another address: `Remote(address=0x1234)`. What does `decoded.address` say, and why can't an
   address of 0x10EF be told apart from 0xEF?
