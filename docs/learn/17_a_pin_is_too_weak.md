# Circuits lesson 17: A pin is too weak

*Circuits · 25 minutes*

**You will** light five LEDs from one pin of an Uno: first straight from the pin (it is overloaded), then through an
**NPN transistor**, then through a **MOSFET**. You will see why a small current or a voltage can switch a large
current, and how to pick the resistor that goes with each.

**Open it:** [the example, `18_transistor_switches.py`](../../examples/18_transistor_switches.py)

```
python examples/18_transistor_switches.py
```

The transistor and the MOSFET are solved by Repath, the default engine. Every number below is simulated.

## The problem: five LEDs want 95 mA

Each red LED, behind 150 Ω from 5 V, wants about 19 mA. Five of them want about 95 mA. An Uno's pin should give no
more than **20 mA** (40 mA is its *absolute maximum*: past that, damage is likely).

```
              ┌──150 Ω──▶|── GND
              ├──150 Ω──▶|── GND
   pin D9 ────┼──150 Ω──▶|── GND        five LEDs, straight from the pin
              ├──150 Ω──▶|── GND
              └──150 Ω──▶|── GND
```

The first part of the output:

```
== Five LEDs, switched by the pin itself ==
The five LEDs take 54.5 mA; pin D9 gives 54.45 mA.
pin D9: 3.64 V across, 54.5 mA through. pin D9 carries 54.5 mA, more than the 20 mA it is rated for and its
absolute maximum of 40 mA (the ATmega328P datasheet). A real one would likely be damaged; ...
```

The pin cannot even give the 95 mA: its own 25 Ω inside sags it to 3.64 V, so each LED gets only 11 mA. And the
54.5 mA it does give is past its absolute maximum. **A pin is a signal, not a power supply.**

## The fix: let the pin switch, and 5 V do the work

Move the LEDs so they take their current from the **5V** pin (it can give hundreds of milliamps), and put a switch
between them and GND that the pin controls. The pin then only has to work the switch.

```
   5V ──┬──150 Ω──▶|──┐
        ├──150 Ω──▶|──┤
        ├──150 Ω──▶|──┼── k                 the LEDs' current flows down through k
        ├──150 Ω──▶|──┤    │
        └──150 Ω──▶|──┘    │ collector
                         ┌─┴─┐
   pin D9 ──1 kΩ── b ────┤Q1 │  NPN transistor
                 (base)  └─┬─┘
                           │ emitter
                          GND
```

This is called a **low-side switch**: the switch is on the low side of the load, between it and GND.

## The NPN transistor: a small current switches a large one

An **NPN transistor** has three legs: the **collector**, the **base** and the **emitter**. A small current into the
base, out through the emitter, lets a current up to **β** ("beta", its *gain*) times larger flow from collector to
emitter. For the 2N3904 modelled here, β is about 416.

```python
c.resistor("D9", "b", 1000)        # the base resistor: it sets the base current
c.npn("k", "b", "GND")             # collector, base, emitter
```

The output:

```
== Five LEDs, switched by an NPN transistor ==
The five LEDs take 95.6 mA; pin D9 gives 4.11 mA.
Q1 is switched fully on (saturated) by 4.11 mA into its base (785 mV across base and emitter): 95.6 mA flows from
collector to emitter with only 92.9 mV across it, so the load, not the transistor, sets the current.
```

**The base resistor.** The base and emitter behave like a diode: about 0.7 to 0.8 V across them once current flows.
So the base current is (pin volts − 0.8 V) ÷ base resistor = (4.9 − 0.8) ÷ 1000 ≈ 4.1 mA. Without the resistor,
the pin would push as much as it could into that "diode": the same overload as before.

**Fully on.** β × 4.1 mA would be 1.7 A, far more than the LEDs want. So the transistor does not limit anything: it
is **saturated**, fully on, with less than 0.1 V from collector to emitter. The LEDs' resistors set the current.
That is what you want from a switch. A common rule: give the base about a tenth of the collector current, or more.

### Try: too little base current

The example tries a 100 kΩ base resistor too:

```
== Try: a 100 kΩ base resistor ==
Q1 is part-way on: 42.6 µA into its base (740 mV across base and emitter) lets 18.2 mA flow from collector to
emitter, 426 times the base current, with 2.51 V across it.
```

Now β × base current (18 mA) is less than the LEDs want, so the transistor *does* limit the current, and drops 2.5 V
itself. The LEDs are dim, and the transistor makes heat. A switch should be fully on or fully off; part-way is how a
transistor **amplifies**, a later lesson.

## The MOSFET: a voltage switches it

An **N-channel MOSFET** also has three legs: the **drain**, the **gate** and the **source**. A *voltage* on the gate,
above its **threshold**, opens a path from drain to source. The gate takes no current at all: it is insulated from
the rest.

```
   5V ── five LEDs ── k
                      │ drain
                    ┌─┴─┐
   pin D9 ──────────┤M1 │  N-channel MOSFET (2N7000)
            │ (gate)└─┬─┘
          10 kΩ       │ source
            │        GND
           GND
```

```python
c.nmos("k", "D9", "GND")           # drain, gate, source
c.resistor("D9", "GND", 10000)     # holds the gate LOW while the pin is not driven
```

The output:

```
== Five LEDs, switched by a MOSFET ==
The five LEDs take 93.2 mA; pin D9 gives 0.50 mA.
M1 is on with 4.99 V on its gate (its threshold is 2.1 V): 93.2 mA flows from drain to source with 166 mV across
it, as if it were 1.78 Ω.
```

The 0.50 mA from the pin goes into the 10 kΩ resistor, not the gate. That resistor matters: before your code sets
the pin to an output (and while the Uno starts up), the pin is an input and drives nothing. A gate joined to nothing
**floats**: it picks up charge and the MOSFET can turn on by itself. Take the resistor out and make the pin an input
(`uno.mode(9, "input")`): the solver reports that D9, and so the gate, floats.

**Which one?** For a few hundred milliamps from a 5 V pin, either works. A MOSFET needs no base resistor and takes
no current from the pin. A transistor works from a lower voltage (it needs about 0.8 V, a 2N7000 needs more than its
threshold of 0.8 to 3 V, and fully on only well above it). For a motor or a strip of lights taking amps, you would
choose a bigger MOSFET made to be driven from 5 V (a *logic-level* MOSFET).

## Where the 5 V comes from: a regulator

The last part of the output powers 100 mA of load from a 9 V battery through a **regulator**, the part that makes a
steady 5 V from a higher, changing voltage:

```
U1 takes 105 mA at 9 V and gives 100 mA at 5 V; the difference, 445 mW, becomes heat in it.
```

A linear regulator such as the 7805 burns the difference as heat: (9 − 5) V × 100 mA = 0.4 W, plus its own 5 mA. It
needs its input about **2 V above** its output (its *dropout*); give it 6 V and its output sags, and the solver
reports a `dropout` problem. Its record (printed last) says what the model leaves out: a real 7805 limits its current
and shuts down when hot; this one does not, and the warnings say when it would.

## Bigger loads: a 12 V lamp, a TIP120 and a 1N4007

**Open it:** [the example, `22_big_loads.py`](../../examples/22_big_loads.py)

A 12 V, 12 W lamp wants **1 A at 12 V**: too much for a 2N3904 (200 mA) and the wrong voltage for the board. Give
the lamp its own 12 V supply, join its GND to the Uno's, and let the pin switch it with a **TIP120 Darlington**:

```
  +12V ──┬──────────┐
         │          │
       [LAMP]    1N4007 (stripe to +12V)
         │          │
         k ─────────┘
         │
   D9 ─[1 kΩ]─ b ── TIP120 (collector k, emitter GND)
```

```python
c.battery("12V", "GND", 12)
c.resistor("12V", "k", 12)                    # the lamp: 12 V / 12 Ω = 1 A
c.diode("k", "12V", model="1N4007")           # across the lamp, backwards
c.resistor("D9", "b", 1000)
c.npn("k", "b", "GND", model="TIP120")        # also "2N2222" (600 mA) and "2N3904" (200 mA, the default)
```

```
Q1 is switched fully on by 3.64 mA into its base (1.27 V across base and emitter): 941 mA flows from collector to
emitter, and the load, not the transistor, sets the current. A Darlington keeps about a base-emitter drop across it
even fully on (here 709 mV), so it turns 672 mW into heat.
```

| Word | What it means |
|---|---|
| **Darlington** | Two transistors in one package, the first feeding the second's base. Their gains multiply (about 2500 here), so 3.6 mA from the pin switches nearly an amp. |
| **The price** | It never gets below about 0.7 V across it, where a single transistor gets to 0.1 V. 0.7 V × 1 A is 0.7 W of heat. At 3 A it is over 2 W, more than a TIP120 can lose without a **heatsink**, and the solver says so. |
| **1N4007** | A diode for 1 A, where a 1N4148 manages 0.2 A. |
| **Flyback diode** | A diode across a coil, stripe to the + side. A lamp does not need one; a **motor** or a **relay** does. A coil's current cannot stop at once: switched off, it forces a spike of tens of volts across the transistor. The diode gives that current a way round. |

The diode is backwards while the lamp is on, and that is right: the solver explains it rather than reporting it as
reversed. Try `model="2N2222"` with the same 1 kΩ base resistor: it switches the lamp too, but 985 mA is over its
600 mA rating.

**What the models leave out** (each part's record says so): how hot they get, how fast they switch, the 2N2222's gain
falling at large currents, the 1N4007's slow switching off, and breaking down backwards. The motor driver to come
(CIR-26) builds on these parts.

## Explain

1. Why can the pin not light five LEDs by itself, even if it were allowed to?
2. In the NPN circuit, about how much current goes into the base, and why does the base resistor set it?
3. With the 100 kΩ base resistor, why do the LEDs go dim, and where do the missing volts go?
4. Why does the MOSFET circuit need the 10 kΩ resistor from gate to GND?
5. Why does a TIP120 get warm switching 1 A when a MOSFET or a single transistor would not? Which way round does the
   1N4007 go, and why would a motor need it when a lamp does not?

**Done when** you can draw a low-side switch with either part, and work out its resistor: for an NPN, base current
about a tenth of the load's; for a MOSFET, a pull-down of about 10 kΩ.

More: [the parts and their models](../reference/Parts_and_Models.md) (NPN transistors, the TIP120, the 1N4007,
N-channel MOSFET, regulator).
