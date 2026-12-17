# Lesson 34: Temperatures on one wire

*20 minutes. You will read two thermometers on the same wire, see why that wire needs a pull-up, and choose between
fine readings and fast ones.*

A **DS18B20** is a thermometer in a tiny black package with three legs, often sold sealed in a steel tube on a long
cable. It doesn't give a voltage to measure, the way the TMP36 does. It works the temperature out itself and sends
the number as bits, on one wire, called **DQ**. Each one has its own address, so many can share that wire, and each
answers only when called by name.

```
python examples/37_two_thermometers.py
```

Drag a card's slider to warm that sensor up or cool it down. The numbers under the bench follow, a moment later.

## Words

| Word | What it means |
|---|---|
| **1-Wire** | A way for chips to talk on one wire (plus ground). The board starts every exchange; each chip answers only to its own address. |
| **address** | A 64-bit number burned into each DS18B20 at the factory: a family code (`28` for a DS18B20), 48 bits of its own, and a check byte. |
| **pull-up** | A resistor from the wire to 5 V, so the wire rests HIGH and any chip can pull it LOW to send a 0. |
| **open drain** | Nobody drives the wire HIGH. Each chip can only pull it LOW or let go, so two talking at once can't harm each other. |
| **conversion** | The sensor measuring and working out the temperature. It takes up to 750 ms. |
| **resolution** | How fine the steps are: 12 bits gives sixteenths of a degree (0.0625 °C), 9 bits gives halves. |
| **CRC** | A check byte worked out from the others, so the board can tell if bits were lost on the way. |

## The picture

```
   5 V ──┬──────────────┬─────────────┐
         │4.7 kΩ        │VDD          │VDD
   pin 2 ┴── DQ ────────┼── DQ ───────┼── DQ      one wire, one pull-up, as many sensors as you like
         indoors ─ GND ─┘  outdoors ─ GND
```

## Why the pull-up?

On the 1-Wire bus nobody drives the wire HIGH: the board and every sensor can only pull it LOW, or let go. The
pull-up is what brings the wire back HIGH when everyone lets go. Without it the wire just lies LOW, and no sensor
can answer:

```python
uno.onewire_search(2)       # []
uno.onewire_problem         # 'D2 stays LOW (0.00 V) when the board lets go of it, ... needs a pull-up, 4.7 kilohms ...'
uno.ds18b20_read(2)         # -127.0: the library's "disconnected"
```

The board's own pull-up (`input_pullup`) doesn't help: the OneWire library sets the pin to a plain input when it lets
go, and the board's 35 kΩ would be too weak anyway. Some breakout boards carry a 4.7 kΩ of their own
(`c.ds18b20(..., module=True)`). Only one pull-up is needed for the whole wire.

## Reading them

In Arduino code, with the OneWire and DallasTemperature libraries:

```cpp
OneWire wire(2);
DallasTemperature sensors(&wire);
sensors.begin();
sensors.requestTemperatures();          // every sensor on the wire measures: up to 750 ms
float t = sensors.getTempCByIndex(0);   // the first one the search found
```

In the simulator:

```python
uno.onewire_search(2)          # ['28 E2 42 55 39 C5 29 CE', '28 A9 84 12 5C 73 DA 35']
uno.ds18b20_request(2)         # 0.75: the board's time moves on 750 ms
uno.ds18b20_read(2, 0)         # 21.0, by its place in the search
uno.ds18b20_read(2, "28 A9 84 12 5C 73 DA 35")   # 4.0, by its address
```

Before its first conversion a DS18B20 reads **85 °C**, the value it powers up with. If your project ever shows
exactly 85 °C, it read before the sensor had measured.

## Fine or fast

Waiting 750 ms every time stops the rest of a sketch. You have two ways round it:

* **Don't wait.** Ask (`wait=False`), carry on, and read once the time is up. The example does this.
* **Use fewer bits.** Coarser steps, quicker conversions:

| Resolution | Step | Conversion takes up to |
|---|---|---|
| 12 bits | 0.0625 °C | 750 ms |
| 11 bits | 0.125 °C | 375 ms |
| 10 bits | 0.25 °C | 187.5 ms |
| 9 bits | 0.5 °C | 93.75 ms |

```python
uno.ds18b20_resolution(2, 9)    # every sensor on pin 2
```

A room that feels 21.37 °C reads 21.375 at 12 bits and 21.5 at 9.

**Explain:** the datasheet says the sensor is accurate to ±0.5 °C. Does 12 bits make it more *accurate*, or only
more *fine*? (Only finer: the steps are smaller, but each reading can still be up to half a degree off.)

## How true is it?

The simulated sensor reads exactly what it feels, unless you ask. A real one can be up to 0.5 °C off (between −10
and 85 °C), each by its own amount, wanders a little from one conversion to the next, and lags behind a change, more
so inside a steel probe: `c.ds18b20(..., error_celsius=0.3, noise=True, respond=True)` does all three. The bits on the wire aren't simulated,
only whole commands, so a very long cable with too weak a pull-up works here but fails on the bench. Parasite power
(VDD joined to GND, the sensor powered from DQ itself) isn't simulated: give VDD 3 to 5 V. The card's record
(`probe.record()`) lists every number and where it comes from.

On a real Uno, this lesson's firmware side isn't ready yet: funground's `fg_link` has no command for 1-Wire
(DEV-28).

## Try

1. Take the pull-up out. What does `onewire_problem` say?
2. Add a third sensor in the same wire. Where does it come in the search's order? Does its order change if you rename
   it? (Its address is made from its name.)
3. Read straight after `ds18b20_request(2, wait=False)`. What do you get, and why?
