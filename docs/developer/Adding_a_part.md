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

## A logic chip (CIR-14)

A 74HC chip whose outputs follow a rule of its inputs (a gate, a flip-flop, a counter, a decoder) subclasses
`parts._LogicChip`. The base class does the electrical side: each output a switch to VCC or GND behind
`output_ohms`, each input a 1 pS leak, its report (`source_amps`, `sink_amps`), the thresholds (0.7 and 0.3 of VCC,
kept in between) and the 2 V below which it drives nothing. A subclass gives only its logic:

```python
@dataclass
class Counter(_LogicChip):
    kind = "74hc393"
    inputs = ("1cp", "1mr", "2cp", "2mr")
    outputs = ("1q0", "1q1", "1q2", "1q3", "2q0", "2q1", "2q2", "2q3")
    outputs_may_be_unused = outputs
    terminals = ("vcc", "gnd") + inputs + outputs

    def power_up(self, noise):             # what it holds when first powered: anything, fixed by its name
        return (noise.getrandbits(4), noise.getrandbits(4))

    def step(self, levels, last, state):   # its next memory, from its inputs now (levels) and at the last solve
        ...                                # an edge is levels[x] != last[x]; at the first solve last is levels

    def drive(self, state, levels):        # {output: True HIGH, False LOW, None let go}
        ...
```

How it runs: `Circuit._logic`, after each solve, calls `begin()` on every chip once, then each round `sense(sol)` on
all of them (each works out its next memory from that one answer) and then `commit()` on all (they act together), and
solves again until no output changes, or `LOGIC_ROUNDS` solves have all changed something ("logic_not_settling").
Its memory is `part.memory`; `part.bit(output)` and `part.lines` read its outputs. Name the memory anything but
`state`: `Part.state()` is a method the circuit's signature calls.

A gate chip keeps its memories in this settling (`_seen`) so it can tell a race: outputs about to go back to what
they were two solves ago. Then only its fastest changing gate changes (`_order`, fixed by its name), as in a real
chip. The resistors' suffixes are `<output>h`, `<output>l` and `in_<input>`: the `in_` stops an input named like an
output and a side (the 74HC4511's `bl`, blank) clashing with output `b`'s LOW switch in Repath's netlist.

Then, as for any part: a helper in `circuit.py`, `KINDS`, the `isinstance` lists in `repath_engine.py` and
`ngspice.py` (they take `resistors()`; `_LogicChip` covers every subclass), `_explain_logic` in `circuit.py`, a
label in `bench.py`, a row in each reference, and a test in `tests/test_logic.py`.
