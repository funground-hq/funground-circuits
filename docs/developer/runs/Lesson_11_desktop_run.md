# Lesson 11, a recorded desktop run

Written by `tools/lesson11_run.py` (CIR-9): the lesson's sketch, `examples/06_capacitor_scope.py`, driven as a learner would, with every reading the lesson promises checked on the bench.

| | |
|---|---|
| where | Windows AMD64, Python 3.14.7, headless window (SDL dummy driver) |
| funground | 0.3.0.dev0 |
| funground-circuits | 0.1.0.dev0, engine: repath |
| frames | 60 a second of circuit time |

| Step | The lesson says | The bench showed | |
|---|---|---|---|
| 1 s in, D9 HIGH: the way R1's current flows | from D9 to A0 | from D9 to A0 | pass |
| 1 s in: the voltmeter, + on D9, − on A0 | 1.84 V | 1.84 V | pass |
| 0.5 s after D9 went LOW (at 2.017 s): the way R1's current flows | from A0 to D9, 262 µA | from A0 to D9, 262 µA | pass |
| 0.65 s after D9 went LOW: the voltmeter (the lesson's picture, at 2.65 s) | −2.25 V | -2.26 V | pass |
| Your turn: click the halves of the voltmeter's row to put + on A0, − on GND | the voltmeter reads A0's voltage | + A0, − GND: 1.98 V (A0 is 1.98 V) | pass |
| Marker where A0 starts to rise, cursor at Δt about 1 s | Δt 1 s; A0 has climbed 63 % of the way | Δt 1.00 s; A0 3.35 V, ΔV 2.75 V: 62 % of the way | pass |
| Point at C1 | No rating is known for C1 ... | No rating is known for C1, so nothing here will warn you if ... | pass |

7 of 7 steps pass.

**1 s in: the voltmeter, + on D9, − on A0**

![1 s in: the voltmeter, + on D9, − on A0: 1.84 V](../../images/lesson11_run_1_high.png)

**0.65 s after D9 went LOW: the voltmeter (the lesson's picture, at 2.65 s)**

![0.65 s after D9 went LOW: the voltmeter (the lesson's picture, at 2.65 s): -2.26 V](../../images/lesson11_run_2_low.png)

**Marker where A0 starts to rise, cursor at Δt about 1 s**

![Marker where A0 starts to rise, cursor at Δt about 1 s: Δt 1.00 s; A0 3.35 V, ΔV 2.75 V: 62 % of the way](../../images/lesson11_run_3_cursor.png)

Not covered here: lesson 11 in a real browser, in funground Play. That needs circuits in Play (CIR-1, FC-S-002), which is blocked. The same checks without the drawing run in Pyodide under Node (`tests/test_lesson_11.py`, `tools/pyodide/run_tests.mjs`).
