# Lesson 13: Is my program right?

*15 minutes. You will write down what a program should do, and let the simulator check it, before it goes near a
board.*

A program can look right and be wrong: a 600 where you meant 500, a `<` where you meant `>`. On a real board you
would stare at the LED and wonder. Here you write **checks**, and the simulator tells you which one failed and
**when**.

```
python examples/13_checking_a_program.py
```

## Blink, checked

```python
def blink(board):
    board.mode(13, "output")
    while True:
        board.write(13, 1)
        yield 0.5              # delay(500)
        board.write(13, 0)
        yield 0.5
```

What should it do? HIGH at a quarter of a second, LOW at three quarters, a change every half second, and the L light
on when the pin is HIGH:

```python
checks.high("D13", at=0.25)
checks.low("D13", at=0.75)
checks.toggles("D13", every=0.5)
checks.lit("L", at=0.25)
checks.dark("L", during=(0.55, 0.95))
```

All five pass. Now the same program with `yield 0.6` in the LOW half, a typo:

```
FAIL  D13 changes every 0.5 s (at 1.100 s): it changed to HIGH 0.600 s after the last change, not 0.5 s (± 0.002 s)
First failure: D13 changes every 0.5 s at 1.100 s. 1 of 5 checks failed (simulated).
```

**Explain:** why did "HIGH at 0.25 s" and "LOW at 0.75 s" still pass? Which check is the one that catches the
typo, and why is the time it gives 1.1 s and not 1.0 s?

## The night light, checked

The night light should stay off at a desk and come on within 10 ms of the room going dark. An **event** darkens the
room at 1 s:

```python
checks.run(uno, night_light, [
    checks.low("D9", during=(0, 0.999)),
    checks.becomes("D9", 1, after=1.0, within=0.01),
    checks.lit("LED1", at=1.5),
], seconds=2, events=[checks.at(1.0, checks.set_lux("LDR1", 2.0))])
```

**Try:** change `< 512` to `> 512` in `night_light` and run it again. Which check fails first, and at what time?

**Done when** you can write a check that fails for a mistake you made on purpose, and read from the report what
the mistake was.

More: [the checks reference](../reference/Checks.md).
