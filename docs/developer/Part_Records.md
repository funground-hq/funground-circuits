# Part records (FC-S-030, CIR-6)

Every part can say what it is made of: each value, where that value came from, how true its model is, and what is
not known about the real part. This note is how that works, and how to keep it true when you change a part.

```
  part (parts.py, board.py)                 records.py                            what the learner sees
  ─────────────────────────                 ──────────                            ─────────────────────
  params()        ──┐                       record(part) ─► Record                c.card()
  units, sources  ──┼─► one Value each  ──►   .values    every number, SI too     R1 (resistor, ideal)
  model_values    ──┼─► cited by ...    ──►   .lines     Assumption, labelled       resistance: 220 Ω, set in ...
  assumptions     ──┤                         .unknowns  Explanation "unknown"      model (typical): rated ...
  rating (+label) ──┤                         .shown     for printing              ? Its tolerance is not known ...
  unknowns        ──┘                         .untraced()  == []  (ADR-014 § 4)
```

## What a record holds

| Field | Made from | Made of |
|---|---|---|
| `values` | each parameter (`params()`), each number in `assumptions` (`model_values`), each known rating limit | honest `Value`: name; value and unit **as shown** (220 Ω, 2.52 nA); `source`; `si` (the SI number) |
| `lines` | a default the learner left out (a parameter in `sources` whose value is unchanged); the model sentence; the rating | honest `Assumption(about="model", label=...)` |
| `unknowns` | a missing rating; each sentence in `unknowns` | honest `Explanation(kind="unknown")` |
| `shown` | each parameter with its words and source | for `str(record)` only |

**Where a value came from**, in order:

1. it is a default listed in `sources` and unchanged: that source and its label ("a common 10 kΩ knob", `typical`);
2. the part belongs to a board: "set by the board or its program";
3. otherwise: "set in this circuit". A value a helper always asks for (a resistor's ohms) is never a default.

A value **set in the circuit is not an assumption**, so it has no labelled line. A default is: funground chose it.

**Labels** come from ADR-014's closed list. The model line uses the part's `fidelity`; a rating uses
`Rating.label` (`typical` for a common part, `datasheet` for that part's datasheet); a default uses its `sources`
label.

## Honest means traced

ADR-014 § 4: every number in a sentence is one of its values, rounded as shown. `record.untraced()` runs funground's
`untraced()` on every line. To keep it `[]`:

- every number in `assumptions` needs a `model_values` entry `(name, value as written, unit as written, si)`. The
  parameter lines cite these too, since a parameter's words can name one ("forward voltage at 10 mA");
- an `unknowns` sentence has no numbers at all (the test checks): say what is not known, not a guess at it;
- a source string may hold numbers ("8 to 20 kΩ at 10 lux"): a value's source counts as cited.

`tests/test_part_records.py` builds a part of every kind, and both boards with an output, a PWM pin, a pull-up and an
analogue pin, and checks every record.

## funground's module, or a copy

The record is made of funground's honest model (`funground/core_contracts/honest.py`, S-462). funground-circuits
needs funground only for the bench, so `records.honest()` imports funground's module when funground is installed and
ships it, and falls back to `_honest.py`, a copy of it, otherwise. A test checks that the copy's names, fields and
lists equal funground's whenever funground's is there (it is skipped until funground ships `core_contracts`).

funground is imported only when a record is asked for: building and solving a circuit never import it (tested), so
the browser build and a bare `pip install funground-circuits` are unchanged.

When funground-circuits requires a funground with `core_contracts`, delete `_honest.py` and the fallback.

## What it does not do yet

- The bench does not show records; `Result.explain` and the bench's `Model:` line are unchanged.
- `Result.assumptions()` is still one plain line per kind; records are per part.
- Problems (`over_rating` and the rest) are not yet honest `Explanation`s of kind `diagnostic`.
