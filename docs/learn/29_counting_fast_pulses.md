# Lesson 29: Counting fast pulses

*20 minutes. You will measure how fast a wheel turns, and see why a loop that reads a pin can miss most of what
happens on it.*

A **slotted optical sensor** is a U-shaped block with a light on one side of the gap and a light sensor on the other.
Put a wheel with slots in the gap and turn it: each slot lets the beam through, each spoke between slots blocks it.
The module's OUT pin is HIGH while the beam is blocked and LOW while it gets through. So a turning wheel makes a
train of **pulses** on OUT, and the number of pulses in a second tells you how fast it turns.

```
python examples/32_wheel_speed.py
```

## Words

| Word | What it means |
|---|---|
| **pulse** | One short change and back: here OUT going LOW while a slot passes, then HIGH again. |
| **polling** | Your loop reads the pin again and again and looks for a change. It only sees the pin when it looks. |
| **interrupt** | The chip itself watches the pin and runs a small function the moment it changes, whatever the loop is doing. |
| **edge** | The moment a pin changes: **falling** is HIGH to LOW, **rising** is LOW to HIGH. |
| **RPM** | Revolutions (turns) per minute. Turns a second × 60. |
| **aliasing** | Looking too seldom at something that repeats, so you see a slower pattern, or none, that is not there. |

## The picture

```
 wheel: 20 slots          OUT  ‾‾‾|_|‾‾‾|_|‾‾‾|_|‾‾‾|_|‾‾‾|_|‾‾‾     one falling edge per slot
   ╭─────╮                          ↓     ↓     ↓     ↓     ↓       an interrupt counts every one
   │ ┼┼┼ │ ── beam ──▶ OUT
   ╰─────╯                polling: ●           ●           ●       reads only here, so it can miss them
```

## Counting with an interrupt

On an Uno (or a Nano) only pins **2 and 3** can start an interrupt. In Arduino code:

```cpp
volatile unsigned long count = 0;
void slot() { count++; }
void setup() { attachInterrupt(digitalPinToInterrupt(2), slot, FALLING); }
```

In the simulator it is one line, and the count is exact however fast the wheel turns:

```python
uno.count_pulses(2, "FALLING")     # or "RISING" or "CHANGE"
uno.advance(1.0)                   # a second goes by
uno.pulses(2)                      # how many came
```

The example turns a 20-slot wheel at three speeds:

```
turning 0.5 turns/s: interrupt counted  10 pulses ->   0.5 turns/s,   30 RPM
turning 2.0 turns/s: interrupt counted  40 pulses ->   2.0 turns/s,  120 RPM
turning 5.0 turns/s: interrupt counted 100 pulses ->   5.0 turns/s,  300 RPM
```

Turns a second = pulses ÷ slots. RPM = that × 60.

## Polling, and what it misses

At 5 turns a second the pulses come 100 times a second, one every 10 ms. A loop that reads the pin and does other
work in between might look 50 times a second:

```
polling   50 times a second saw   0 of 100 pulses
polling   70 times a second saw  30 of 100 pulses
polling  300 times a second saw 100 of 100 pulses
polling 1000 times a second saw 100 of 100 pulses
```

At 50 reads a second the loop looks every 20 ms, exactly two pulses apart, so it finds the pin in the same place
each time and sees **no** pulses at all. That is aliasing. At 70 it sees a slow pattern of 30 that is not the real
speed. Reading much faster than the pulses come works, but then the loop does nothing else. The interrupt is the
honest way.

**Explain:** how many reads a second does a loop need to catch each pulse of a 100-pulses-a-second wheel? (Each
pulse is LOW for about half of its 10 ms.)

## How true is it?

- The edges come from the wheel's position, worked out exactly between steps, so the count is exact even when the
  simulator takes big steps. A real interrupt also counts exactly, up to tens of thousands of pulses a second.
- A real sensor's edges can bounce for a few microseconds as a slot's edge crosses the beam, giving extra counts.
  Here they do not. Modules with a comparator (an LM393) mostly clean that up.
- OUT is HIGH through the module's pull-up when blocked and pulled LOW when the beam gets through. Some modules
  are wired the other way round: check yours with a slow turn and `digital_read`.
- The module needs at least 3 V; below that the simulator says so.

## Try this

- Turn the wheel backwards (`sensor.turns_per_second = -2`). Does the count go down, or up? Why can one sensor not
  tell the direction?
- Count `"CHANGE"` instead of `"FALLING"`. How many a second now, and what does that do to your RPM sum?
- Set `sensor.blocked = False` and `True` by hand, as if you moved a flag through the slot, and count the edges.
- On the bench, drag the wheel's slider and watch the scope trace on D2.

![The bench: the slotted sensor's wheel, its speed slider, and D2 on the scope](../images/bench_slot_sensor.png)

**Done when** you can measure a wheel's RPM with an interrupt, and explain why reading the pin 50 times a second saw
nothing.

## Summary

- A slotted sensor turns a spinning wheel into pulses; pulses a second ÷ slots = turns a second.
- An interrupt (pins 2 and 3) counts every edge; polling sees only the moments it looks.
- Looking too seldom gives wrong or no answers: aliasing.
