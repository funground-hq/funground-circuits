# Adding a part

A worked example: a **thermistor** (a resistor that changes with temperature). The checklist at the end applies to
any part.

## 1. The model, with its source

Decide the equation and where its numbers come from before writing code. An NTC thermistor:
R = R25 × e^(B × (1/T − 1/298.15)), with R25 = 10 kΩ and B = 3950 K (a common "10k 3950" bead; cite the datasheet you
used). Decide its fidelity (`typical`) and write its assumptions in one sentence: what it leaves out (self-heating,
tolerance, time to follow the temperature).

## 2. The class (`parts.py`)

```python
@dataclass
class Thermistor(Part):
    """An NTC thermistor: warmer means less resistance. R = R25 x e^(B (1/T - 1/298.15)), T in kelvin."""
    celsius: float = 25.0
    r25: float = 10000.0
    beta: float = 3950.0
    kind = "thermistor"
    terminals = ("a", "b")
    fidelity = "typical"
    assumptions = "A 10k 3950 NTC bead: the B-parameter equation; no self-heating; follows temperature at once."
    rating: Rating = field(default_factory=lambda: Rating(max_power=0.1, source="a 10k 3950 bead's datasheet",
                                                         label="datasheet"))
    units = {"celsius": ("°C", "temperature"), "r25": ("Ω", "resistance at 25 °C"), "beta": ("K", "B constant")}
    sources = {"celsius": ("typical", "funground's default: a room"),
               "r25": ("datasheet", "a 10k 3950 bead's datasheet"), "beta": ("datasheet", "a 10k 3950 bead's datasheet")}
    model_values = (("beta", 3950, "K", 3950.0),)     # the 3950 in assumptions ("10k" is a name, not a number)
    unknowns = ("Its tolerance is not known: the model takes its curve as exact.",)

    def params(self):
        return {"celsius": self.celsius, "r25": self.r25, "beta": self.beta}

    @property
    def ohms(self):
        t = self.celsius + 273.15
        return self.r25 * math.exp(self.beta * (1 / t - 1 / 298.15))

    def stamp(self, s, x, t):
        s.conductance(self.nodes[0], self.nodes[1], 1.0 / self.ohms)

    def dc_paths(self):
        return [self.nodes]

    def report(self, sol):
        v = sol.v(self.nodes[0]) - sol.v(self.nodes[1])
        return {"volts": v, "amps": v / self.ohms, "watts": v * v / self.ohms, "ohms": self.ohms}
```

What each method is for:

| Member | Used by |
|---|---|
| `kind`, `terminals`, `params()` | the document (`to_dict`, `from_dict`); add the class to `KINDS` |
| `stamp(s, x, t)` | the solver. Use only `s.conductance`, `s.current`, `s.source_branch` (with `branches = 1`), `s.limited_junction` (for an exponential), `s.step` (None in a steady state) |
| `nonlinear = True` | when the stamp depends on `x` (the guess): the solver then iterates |
| `accept(sol)` | when the part remembers something between time steps (a capacitor's voltage) |
| `dc_paths()` | finding floating nets: the pairs of nets this part joins for direct current |
| `report(sol)` | meters, explanations and ratings: return `volts`, `amps`, `watts` at least |
| `rating`, `fidelity`, `assumptions` | the problems list and `Result.assumptions()` |
| `units`, `sources`, `model_values`, `unknowns` | the part's record, `part.record()` ([Part_Records.md](Part_Records.md)) |

## 3. Everywhere else it must appear

- `Circuit.thermistor(a, b, celsius=25.0, name=None)` helper in `circuit.py`.
- `Result.explain`: a sentence for it, built only from its numbers.
- `ngspice.py`: its SPICE form (here a plain `R` with the computed ohms), so the oracle test covers it.
- `bench.py`: a symbol in `_symbol`, a value label in `_value_label`, a slider if the learner should change it.
- `__init__.py`: export the class.
- Docs: a row in [API.md](../reference/API.md), a section in [Parts_and_Models.md](../reference/Parts_and_Models.md),
  a row in [Circuit_Document.md](../reference/Circuit_Document.md); a lesson if learners will use it.

## 4. Tests

- A test against a number worked out by hand (at 25 °C exactly 10 kΩ; at 0 °C, 33.6 kΩ by the formula).
- A divider with it, against ngspice (`tests/test_ngspice.py`).
- A round trip through the document.
- If it can be over-driven, a test that the `over_rating` message cites the computed value and the limit.

## Checklist

- [ ] The equation and every number have a source, written in the class docstring or `rating.source`
- [ ] `fidelity` and `assumptions` are honest
- [ ] Its record: `units` for every parameter, `sources` for each default a learner can leave out, `model_values`
      for every number in `assumptions`, and at least one `unknowns` sentence (`tests/test_part_records.py` checks)
- [ ] Helper, `KINDS`, export, explanation, ngspice form, bench symbol
- [ ] Hand-worked test, ngspice test, round-trip test
- [ ] API, models and document references updated
