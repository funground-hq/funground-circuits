# 21. Modules: a relay, a motion sensor, a sound sensor and a soil probe

**The new idea:** most projects use small ready-made boards called **modules**. Each is a few parts you already know,
on one board with three or more pins. Knowing what is inside tells you what each pin will do.

**Open it:** [the example, `24_modules.py`](../../examples/24_modules.py) · **Time:** about 25 minutes ·
**You need:** [lesson 5](05_buttons_and_pull_ups.md) (pull-ups), [lesson 17](17_a_pin_is_too_weak.md) (a transistor
switch) and [lesson 20](20_a_motor_kicks_back.md) (a coil kicks back)

## Words for this lesson

| Word | What it means |
|---|---|
| **module** | A small board with a part and the few parts it needs around it, and pins to plug wires into: usually VCC (+), GND, and an output or an input. |
| **relay** | A switch thrown by a coil. Current in the coil pulls a lever that joins two contacts. The coil's circuit and the contacts' circuit are separate. |
| **COM, NO, NC** | A relay's three contacts. COM (common) is joined to NC (normally closed) at rest, and to NO (normally open) while the coil is powered. |
| **pull-in / drop-out** | The coil voltage that throws a relay (3.75 V here) and the lower one that lets it go (0.5 V). Between the two it stays as it was. |
| **PIR** | Passive infrared: a sensor that sees the warmth of a moving body. *Passive* because it sends nothing out. |
| **comparator** | A chip that compares two voltages and switches its output: here, the microphone's level against the level a knob sets. |
| **open collector** | An output that can only pull down. Something else, a **pull-up** resistor, must pull it up. |

## A relay module: lesson 17 on one board

The blue relay board has a 5 V relay, a transistor to drive its coil, a resistor into the transistor's base and a
diode across the coil. It is exactly the circuit from lessons 17 and 20:

```
  5V ──┬───────────┐
       │           │
    [K1 coil]   1N4148 (DK1, stripe to 5V)
       │           │
    K1_coil ───────┘           K1's contacts:  COM ── NO   (joined while the coil is on)
       │                                       COM ── NC   (joined at rest)
  D7 ─[1 kΩ, RK1]─ K1_base ── 2N3904 (QK1, emitter to GND)
```

```python
c.relay_module("5V", "GND", "D7", "6V", "fan", "nc")   # VCC, GND, IN, then COM, NO, NC
c.motor("fan", "GND")                                    # the fan, on its own 6 V supply, through COM and NO
```

A coil needs **71 mA** (5 V / 70 Ω, from its datasheet). A pin gives at most 20 mA, so the pin switches the
transistor and the transistor switches the coil. The contacts are a separate circuit: here they switch a fan on its
own 6 V supply. A real one switches mains too, and **that is not a beginner's project**. Keep the contacts on a
battery.

**It takes time.** Run the example. Three milliseconds after the PIR sees motion the relay is still off, because the
coil's current is still rising. It throws at 53.6 mA (3.75 V / 70 Ω), about 4 ms after the pin goes HIGH. When the pin goes LOW the
diode keeps the coil's current going, so the relay **holds for a few more milliseconds** before it lets go:

```
3 ms after motion:           PIR 1  relay off   fan     0 rpm
half a second of motion:     PIR 1  relay on    fan 10696 rpm
3 ms after it stops:         PIR 0  relay on    fan 10698 rpm
30 ms later:                 PIR 0  relay off   fan 10508 rpm
```

The fan is still turning 30 ms later even though the relay is off. It is coasting down on its own weight.

## A PIR motion sensor: an output of 3.3 V

```python
c.motion_sensor("5V", "D2", "GND")      # VCC, OUT, GND
```

Its OUT pin goes to **3.3 V** while it sees motion. That is less than the Uno's 5 V, but an Uno reads anything above
3 V as HIGH, so it works. If you load OUT, it can drop below that line, and `explain()` says so. On the bench, **hold
the card** to wave at it.

## A sound sensor: a pull-up you did not fit

```python
c.sound_sensor("5V", "D3", "GND")       # VCC, OUT, GND
```

Inside is a microphone, a comparator and a knob. The comparator's output is **open collector**: it can only pull
down. The module's own 10 kΩ pull-up holds OUT at 5 V while it is quiet. On a clap the comparator pulls OUT down to
0.03 V, so this one goes **LOW on a sound**. Others go HIGH. Check yours, and set `low_when_loud=False` if it is one of
those.

That pull-up is weak, just like the input pull-ups in lesson 5. Put a 1 kΩ load on OUT and it sits at 0.45 V, which reads LOW
even while it is quiet. On the bench, **hold the card** to clap.

## A soil probe: a resistance you read on A0

```python
c.soil_probe("5V", "A0", moisture=0.2)  # two prongs in the soil
c.resistor("A0", "GND", 10000)          # a divider, just like the light sensor in lesson 4
```

Water carries current, so wetter soil has less resistance between the prongs: about 1 MΩ dry and 5 kΩ standing
in water. In this divider, dry soil reads near 0 and water reads 682. **Drag the slider** in its row on the bench.

```
soil  20% of the way to water: A0 reads   28  (water it)
soil  60% of the way to water: A0 reads  198
soil 100% of the way to water: A0 reads  682
```

## How true is it?

Each module's record (`c["K1"].record()`) says what is left out:

- **The relay's** coil resistance, pull-in, drop-out and contact resistance are from its datasheet. Its inductance
  is assumed, because the datasheet gives none. The lever's travel and the contacts bouncing are not modelled.
- **The PIR's** OUT follows `motion` at once. A real HC-SR501 holds OUT high for a time set by a knob (a few seconds
  and up), ignores motion for about 2.5 s after that, and needs up to a minute to settle after power-up.
- **The sound sensor** has no microphone and no level: `loud` stands for "louder than the knob's setting". A real
  clap makes OUT flicker for a few tens of milliseconds.
- **The soil probe's** numbers are typical (assumed). Soil is not a resistor: it polarises, and the prongs corrode,
  faster if they are powered all the time.

## Explain

```python
r = uno.now()
print(r.explain("K1"))     # coil current, which contacts are joined, and why it holds or lets go
print(r.explain("DK1"))    # the module's own flyback diode
print(r.explain("MIC1"))   # which way its OUT goes, and why
```

## Try this

1. Take the diode out: build the relay yourself with `c.relay(...)`, a 2N3904 and a 1 kΩ resistor, and no diode.
   Switch it off and read the transistor's problem. Then add the diode and see it hold for a few milliseconds.
2. Put a 1 kΩ resistor from the sound sensor's OUT to GND. What does the Uno read while it is quiet?
3. Find the soil reading where your program should say "water it", and test it at 0.1, 0.2 and 0.3.

## Summary

- A module is a few known parts on one board: read what is on it, and you know what its pins do.
- A relay module is a transistor switching a coil, with a flyback diode. It takes milliseconds to throw and to let go.
- A PIR gives 3.3 V, which still reads HIGH on a 5 V board. A sound module's OUT is pulled up by a weak 10 kΩ, and
  it may go LOW or HIGH on a sound.
- A soil probe is a resistance. Read it like the light sensor.
