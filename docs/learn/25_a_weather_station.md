# 25. A weather station with a DHT11

**The new idea:** some sensors don't give you a voltage to read. They send **numbers**, as a burst of bits on one
wire, and only when you ask. The DHT11 tells you the temperature and the humidity like that.

**Open it:** [the example, `28_weather.py`](../../examples/28_weather.py) · **Time:** about 20 minutes ·
**You need:** [lesson 5](05_buttons_and_pull_ups.md) (pull-ups)

## Words for this lesson

| Word | What it means |
|---|---|
| **humidity** | How much water is in the air, as a percentage of the most it could hold at that temperature (**relative** humidity, % RH). |
| **one-wire protocol** | A way of talking on a single wire: both sides take turns pulling it LOW. The timing of the pulses carries the bits. |
| **start signal** | The board pulls DATA LOW for 18 ms. That's how it says "please measure and tell me". |
| **byte** | Eight bits: a whole number from 0 to 255. |
| **checksum** | An extra byte made from the others (here, their sum, keeping only the low 8 bits). If it doesn't match, a bit got garbled on the way. |
| **settle** | Wait until a part is ready. The DHT11 needs 1 second after power, and 1 second between readings. |

## The circuit

A three-pin module: VCC to 5V, DATA to pin 2, GND to GND. The module has its own 10 kΩ pull-up on DATA, so the line
rests HIGH.

```python
dht = c.dht11("5V", "D2", "GND")          # a module, feeling 22 °C and 45 % humidity
dht.celsius, dht.humidity = 30, 70        # change the weather
```

## How a reading travels

```
 DATA  ‾‾‾‾‾‾‾\_________________/‾‾\__/‾‾‾‾\__/‾\__/‾‾‾‾\ ... /‾‾‾‾‾‾‾
              |<- board: 18 ms ->|  DHT11 answers: 40 bits, about 5 ms
                  "measure now"      a short HIGH is 0, a long HIGH is 1

 40 bits = 5 bytes:
   [ humidity ] [ 0 ] [ temperature ] [ 0 ] [ checksum ]
       45        0          22         0         67        45 + 0 + 22 + 0 = 67 ✓
```

`board.dht_read(2)` does the whole conversation, as Arduino's DHT libraries do, and gives you the five bytes. It takes
23 ms of circuit time.

```python
r = uno.dht_read(2)                        # [45, 0, 22, 0, 67], or None
humidity, _, celsius, _, checksum = r
ok = (r[0] + r[1] + r[2] + r[3]) & 0xFF == checksum
```

`& 0xFF` keeps only the low 8 bits, so the sum fits in one byte, as the sensor computed it.

## When it says nothing

`dht_read` gives `None` and puts the reason in `uno.dht_problem`. The usual ones:

| You see | Why | Fix |
|---|---|---|
| "needs 1 s to settle first" | Read straight after power-up | `delay(1000)` in `setup()` |
| "needs 1 s between readings" | Read again too soon | Read every 2 seconds, as most sketches do |
| "nothing answers on D3" | DATA is on another pin | Match the pin in the code to the wire |
| "D2 stays LOW" | Something holds DATA down | Look for a short to GND |
| "needs 3 V" | Not enough on VCC | Power it from 5V or 3V3 |

## On the bench

![the bench, with the DHT11's card and its temperature slider](../images/bench_dht11.png)

Drag the slider under the DHT11 to change the temperature (0 to 50 °C, its range), and read it again.

## How true is it?

`dht.record()` says what's left out:

- **Exact, unless you ask.** A real DHT11 can be 2 °C and 5 % off, and its readings wander. This one reads exactly,
  rounded to whole numbers; `c.dht11(..., error_celsius=1.5, noise=True)` makes it read like a real one.
- **Instant, unless you ask.** A real one takes seconds to follow a change: about 10 s to get most of the way.
  `respond=True` makes it, so a reading straight after a change is somewhere in between.
- **Range.** It keeps to 0–50 °C and 20–90 %. Beyond that it reports the edge.
- **Tenths are 0.** Its datasheet says so. Some newer DHT11s send tenths of a degree too.
- **Electrically**, it's its small standby draw (100 µA) and the module's pull-up. The bits themselves aren't
  simulated as voltages.

## Try this

1. Read it twice in a row. What does `dht_problem` say? How long must you wait?
2. Set `humidity = 95`. What does it send, and why?
3. Make it the bare sensor (`module=False`). Does it still answer? (The board's own pull-up, set by the library,
   holds the line HIGH.)

## Summary

- The DHT11 answers a start signal with five bytes: humidity, 0, temperature, 0, checksum.
- Check the checksum: the low byte of the first four added up.
- Wait a second after power, and a second between readings.
