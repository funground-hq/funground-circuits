# 20. A motor kicks back

**The new idea:** a motor is a coil that turns. Turning, it makes its own voltage that pushes back, so it takes a
lot of current to start and little once it runs. Switched off, its coil forces a spike, and a diode is what stops it.

**Open it:** [the example, `23_motor.py`](../../examples/23_motor.py) · **Time:** about 25 minutes ·
**You need:** [lesson 17](17_a_pin_is_too_weak.md), especially *Bigger loads*

## Words for this lesson

| Word | What it means |
|---|---|
| **DC motor** | The small motor in a toy or a fan: two wires and a shaft. More volts, more speed. |
| **winding** | The coil of wire inside it. It has a **resistance** (here 2.5 Ω) and an **inductance** (1 mH): it resists a change in its current. |
| **back-EMF** | The voltage a turning motor makes, like a little generator, pushing against the supply. It grows with speed. (EMF: *electromotive force*, an old name for a voltage a part makes itself.) |
| **stall current** | The current when the shaft is not turning: no back-EMF, so only the winding's resistance limits it. Supply ÷ resistance. Every start begins here. |
| **rpm** | Revolutions per minute: how fast the shaft turns. |
| **flyback** | The spike a coil makes when its current is cut. A **flyback diode** across the coil gives that current a way round. |

## The circuit

A small "130" hobby motor on a 6 V pack of four AA cells, switched by pin D9 through a TIP120 (lesson 17), with a
1N4007 across the motor, stripe to the + side. The pack's GND is joined to the Uno's.

```
   +6V ──┬──────────┐
         │          │
       (M1)      1N4007 (stripe to +6V)
         │          │
         k ─────────┘
         │
   D9 ─[1 kΩ]─ b ── TIP120 (collector k, emitter GND)
```

```python
c.battery("6V", "GND", 6)
c.motor("6V", "k")                            # a 130 motor; also load_torque= and stalled=
c.diode("k", "6V", model="1N4007")            # across the motor, backwards
c.resistor("D9", "b", 1000)
c.npn("k", "b", "GND", model="TIP120")
```

## Starting: a big current that falls

Run the example. It sets D9 HIGH and steps the time on:

```
after     1 ms:    64 rpm, 1.93 A
after    10 ms:   919 rpm, 1.92 A
after   100 ms:  6216 rpm, 0.82 A
after   500 ms:  9589 rpm, 0.14 A
after  1000 ms:  9652 rpm, 0.13 A
```

At first the shaft is still, so there is no back-EMF and the current is nearly the **stall current**. As it speeds
up, its back-EMF grows and the current falls. It settles where the little current left is just enough to beat its
own friction:

```
M1 turns at 9652 rpm. Turning, it makes 5.05 V of back-EMF against the 5.37 V across it, so only 126 mA flows.
Held still it would take 2.15 A (5.37 V / 2.5 Ω), the current it draws at every start.
```

Why 5.37 V and not 6? The TIP120 keeps about 0.6 V for itself (lesson 17's *price*). The speed rises with a time
constant (lesson 6) of about 0.1 s, set by how heavy its spinning part is and how strongly it turns current into
force.

**Hold it still** (`c["M1"].stalled = True`) and it takes 2.1 A for as long as you hold it: about 1.6 W in the TIP120.
That is why the driver is a TIP120 (5 A) and not a 2N2222 (600 mA): try `model="2N2222"` and the solver reports it
over its rating the moment the motor starts.

## Stopping: the kick

Now set D9 LOW. The TIP120 switches off, but the winding's current cannot stop at once: a coil keeps its current
flowing and forces whatever voltage it takes. With nowhere to go, it drives the collector up. Without the diode, the
example prints:

```
Q1's collector reached 874.2 V.
  ! Q1 saw 874 V across it when the current in M1 was cut off. That is what this simplified model computes, with
    nothing in the circuit to stop it: ... A real TIP120 never gets there: at about 60 V it breaks down ...
    A flyback diode across M1 gives that current a way round: this is why the diode is there.
```

With the 1N4007 in place, the same moment reaches **6.8 V**: the 6 V supply plus one diode drop. The coil's current
goes round through the diode and dies away in the winding's own resistance.

This is the collector, sampled every 10 ns from the moment the pin starts to fall:

![Two plots of the TIP120's collector voltage against time over 1.5 microseconds after pin D9 is set LOW. Left, without a diode: the collector stays near 0.6 V for about 0.4 microseconds while the pin falls, then shoots up to a peak of 853 volts, far above a red dashed line at 60 volts where a real TIP120 breaks down, and comes down again within a fraction of a microsecond, briefly dipping just below zero. Right, with the 1N4007: the collector rises to 6.8 volts, just above the 6 volt supply line, and stays there. A shaded band marks the first 250 nanoseconds, while the pin's voltage ramps down.](../images/motor_switch_off.svg)

Read it like this:

- **The shaded band** is the pin falling. The simulator ramps a pin over 250 ns when a coil is in the circuit,
  rather than jumping it at once (see *How true is it?* below).
- **Without the diode** (left), the TIP120 lets go about 0.4 µs after the pin starts to fall, and the collector leaps.
  The picture reaches 853 V where the example said 874 V: the picture samples every 10 ns, and the true top falls
  between two samples.
- **With the diode** (right), the collector stops at 6.8 V. That is the whole job of the diode.

## How true is it?

The motor is **simplified**, and its record says so (`c["M1"].record()`):

- It is a resistance, an inductance and a back-EMF tied to speed, with a spinning weight and a friction. A real
  motor also has brushes that spark, a load that changes, and numbers that differ from one motor to the next. Its
  numbers are **typical** for a 130 motor (about 10800 rpm and 0.14 A free, 2.4 A stalled at 6 V), not one maker's.
- **The spike's height is the model's number, not a real one.** Nothing in the model stops it: no stray
  capacitance, and no breakdown in the TIP120. A real TIP120 breaks down at about 60 V and soaks up the coil's
  energy itself, which can destroy it. So the true lesson is not "874 V" but "far beyond 60 V, so the part fails".
- After the top, the model's collector **rings just below zero**: the coil's current finds the only path left,
  the TIP120's own built-in diode from emitter to collector. A real circuit does much the same, more gently.
- A pin really switches in a few nanoseconds. The 250 ns ramp keeps the solver steady; it changes *when* the spike
  comes, by a fraction of a microsecond, not whether it does.

## Explain

Ask the solver about any part, at any moment:

```python
r = uno.now()
print(r.explain("M1"))     # its speed, back-EMF, current, and its stall current
print(r.explain("Q1"))     # switched on, or what it saw when the coil's current was cut
print(r.explain("D1"))     # a flyback diode, backwards on purpose
```

## Try this

1. Give it a load: `c.motor("6V", "k", load_torque=2e-3)`. It turns slower and takes more current.
2. Take the diode out and switch off. Read the problem the solver reports, then put the diode back the **wrong way
   round** (stripe to `k`). What does it do while the motor is meant to be running?
3. Change the pack to 3 V. How do the free speed and the stall current change?

## Summary

- A turning motor makes a **back-EMF**; starting, it has none, so it takes its **stall current**: supply ÷ resistance.
- Choose a driver that survives the stall current, not the running current.
- Cutting a coil's current makes a **spike**; a **flyback diode** across the motor, stripe to +, clamps it to about
  one diode drop above the supply.
