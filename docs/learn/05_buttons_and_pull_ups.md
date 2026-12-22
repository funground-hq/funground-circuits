# Circuits lesson 5: Buttons and pull-ups

*Circuits · 20 minutes*

**You will** read a push button on pin 2, learn why an input needs a pull-up, and count presses.

**Open it:** [the example, `05_button_counter.py`](../../examples/05_button_counter.py)

## Run it

```
python examples/05_button_counter.py
```

Hold the mouse button down on **BTN1**, in the diagram or in its row, then let go. Do it a few times.

## What you see

![The bench titled "Counting presses". A diagram shows a push button, BTN1, marked "open", on a wire from pin D2 of the Uno to GND. The BTN1 row says 5 V, 5 pA and "hold to press"; under it is a row for pin D2. In large text below: "presses: 0".](../images/button.png)

While you hold the button, its symbol closes and dots move round the wire, because current now flows. Pin D2 drops
to 0 V and reads 0. When you let go, it goes back to 5 V and reads 1. Each time you press, the count goes up by one,
however long you hold.

## The circuit

```
              inside the Uno
           ┌──────────────────┐
           │   5 V            │
           │    │             │
           │    █ 35 kΩ       │
           │    █ pull-up     │
           │    │             │
           │    ●─────────────│── D2 ───o   o─── GND
           │    │             │        BTN1
           │  [reads 1 or 0]  │     (push button)
           └──────────────────┘
```

```python
c.button("D2", "GND")
uno.mode(2, "input_pullup")
```

## How it works: inputs that float

A pin set as an **input** measures; it does not push. Inside, it is almost a gap: the model gives it 100 million
ohms to GND. Now think about the button on its own, with a plain input:

```
   D2 ───o   o─── GND
```

Pressed, D2 is joined to GND: 0 V. Let go, D2 is joined to **nothing**. Nothing decides its voltage. We call that
**floating**. A real floating pin picks up stray electricity from the air and from your hand, and reads 1 or 0 at
random. The solver says so as a problem:

```
D2 is not joined to anything that sets its voltage (an open circuit). A meter there reads whatever it picks up.
```

(The simulation cannot copy the randomness. It just reads 0 V there. A real pin would not be so tidy.)

## How it works: the pull-up

The cure is a resistor from the pin **up** to 5 V: a **pull-up resistor**. The Uno has one inside every pin. You
switch it on with `uno.mode(2, "input_pullup")`, the same as `pinMode(2, INPUT_PULLUP)` on a real board. In the
model it is 35 kΩ (the chip's datasheet says somewhere from 20 to 50 kΩ).

| Button | What decides D2 | D2 voltage | `digital_read(2)` |
|---|---|---|---|
| let go | the pull-up, to 5 V (almost no current flows) | 5 V | 1 (HIGH) |
| held | the button, straight to GND | almost 0 V | 0 (LOW) |

When the button is held, current goes from 5 V through the pull-up and the button to GND. Ohm's law says how much:
5 V ÷ 35,000 Ω = 0.000143 A, which is **143 µA**. Point at BTN1 while you hold it:

```
BTN1 is closed: 143 µA flows through it.
```

That is tiny, so nothing gets warm. The pull-up is big enough to waste almost nothing, and small enough to beat the
stray electricity.

## How it works: LOW means pressed

With a pull-up, the button reads **backwards**: 0 when pressed, 1 when not. So the sketch says:

```python
down = uno.digital_read(2) == 0           # LOW means pressed
```

How does the pin decide 1 or 0? Above 3.0 V it reads 1. Below 1.5 V it reads 0. In between, it keeps whatever it
read last. That gap stops a voltage near the middle from flicking between the two.

## How it works: counting edges

If the sketch added 1 every frame the button was down, one press would count 30 or more. Instead it counts the
**edge**: the moment the button goes from up to down.

```
   frame:      1   2   3   4   5   6   7   8
   down:       no  YES YES YES no  no  YES no
   was_down:   no  no  YES YES YES no  no  YES
   count +1?       ✓                   ✓          → 2 presses
```

```python
if down and not was_down:
    count += 1
was_down = down
```

`was_down` remembers the frame before, so only the first frame of each press counts.

## Change it

1. **Take the pull-up away.** Change `"input_pullup"` to `"input"`. BTN1 and pin D2 get orange boxes. The count jumps
   to 1 straight away and then never moves: the simulated floating pin always reads 0, so it looks pressed all the
   time.
2. **Wire it the other way.** Use `c.button("5V", "D2")`, add `c.resistor("D2", "GND", 10_000)` (a **pull-down**),
   and set the mode to `"input"`. Now pressed reads 1, and D2 is 5 V when held. Change `== 0` to `== 1`.
3. **Fight the pull-up.** Replace the button with `c.resistor("D2", "GND", 10_000)`. The pull-up (35 kΩ) and the
   10 kΩ make a divider: D2 sits at 1.11 V, below 1.5 V, so it reads 0.

## When nothing happens

- **The count never goes up.** Hold the mouse on BTN1 itself. Moving the mouse off it opens the button.
- **It counts when you let go, not when you press.** Check the `== 0`: with a pull-up, pressed is 0.
- **On a real board, one press counts two or three times.** Real buttons **bounce**: the metal touches and springs
  apart a few times in a few thousandths of a second. The model's buttons never bounce, so you will not see it here.

## Your turn

Light an LED on pin 9 (with a 220 Ω resistor, as in lesson 2) every time the count is an even number.

## Next

**[Circuits lesson 6: Capacitors take time →](06_capacitors_take_time.md)**
