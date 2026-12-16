# Learner ladder, 3 hours (FC-S-019): predict by hand, run, and explain every difference.
#
#   python examples/ladder/night_light_predict.py
#
# Work out each prediction on paper first, with the formula in its row (lesson 4 has them all), and write your
# answers in MINE. Then run this. It prints your prediction, the textbook formula's, the simulated value, and why they
# differ, in the words of the circuit's own models (result.assumptions()). Every measured number is simulated.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from night_light import ORIGINAL, at, switch_on_lux   # noqa: E402

MINE = {                       # your predictions: put a number in place of None
    "A0 volts at 2 lux": None,
    "A0 reads at 2 lux": None,
    "A0 volts at 100 lux": None,
    "LED current, LED on": None,
    "comes on below (lux)": None,
}

SUPPLY = 5.0                   # volts at the 5V pin and at a HIGH output, as a textbook takes them
LED_DROP = 2.0                 # the rule of thumb for a yellow LED's forward voltage


def ldr_ohms(lux):
    """The light sensor's formula, as lesson 4 gives it: 10 kΩ at 10 lux, ten times the light, a fifth the ohms."""
    return 10_000 * (lux / 10) ** -0.7


def divider(lux):
    return SUPPLY * ORIGINAL["fixed_ohms"] / (ldr_ohms(lux) + ORIGINAL["fixed_ohms"])


# Each row: what is predicted, its formula in words, the formula's value, the simulated value, its unit, and what
# explains the difference: (kind of part, the words of its assumption line that matter here).
LEAK = ("pin", "an input leaks 1e8 ohms to GND")
ROUNDED = ("pin", "an analogue input reads volts x 1024 / 5, rounded down")
OUTPUT = ("pin", "an output is 5 V or 0 V behind 25 ohms")
LED_CURVE = ("led", "fitted so the LED drops its colour's typical forward voltage at 10 mA")
def rows():
    two, hundred = at(lux=2), at(lux=100)
    return [
        ("A0 volts at 2 lux", "5 V × R1 ÷ (LDR + R1)", divider(2), two["a0_volts"], "V", [LEAK]),
        ("A0 reads at 2 lux", "volts × 1024 ÷ 5", divider(2) * 1024 / 5, two["a0_reading"], "", [ROUNDED]),
        ("A0 volts at 100 lux", "5 V × R1 ÷ (LDR + R1)", divider(100), hundred["a0_volts"], "V", [LEAK]),
        ("LED current, LED on", "(5 V − 2 V) ÷ 220 Ω", (SUPPLY - LED_DROP) / ORIGINAL["led_ohms"] * 1000,
         two["led_milliamps"], "mA", [LED_CURVE, OUTPUT]),
        ("comes on below (lux)", "LDR = R1 = 10 kΩ, at 10 lux", 10.0, switch_on_lux(), "lux", [LEAK]),
    ]


def why(reasons, result):
    """Each reason as the solver words it: the part's kind, and the clause of its own assumption line. A clause that is
    not in the line raises, so a reason can never be prose made up beside the model."""
    lines = result.assumptions()
    out = []
    for kind, clause in reasons:
        (line,) = [line for line in lines if line.startswith(kind + " (")]
        if clause not in line:
            raise ValueError(f"{clause!r} is not in the {kind} model's assumptions: {line!r}")
        out.append(f'{kind}: "...{clause}..."')
    return out


def report(mine=MINE):
    result = at(lux=2)["result"]
    out = ["Every 'simulated' number is solved by the circuit's models, not measured on a board.", ""]
    for name, formula, textbook, simulated, unit, kinds in rows():
        out.append(f"{name}")
        out.append(f"  yours          {_n(mine.get(name), unit)}")
        out.append(f"  textbook       {_n(textbook, unit)}   ({formula})")
        out.append(f"  simulated      {_n(simulated, unit)}")
        out.append(f"  difference     {_n(simulated - textbook, unit, signed=True)} from the textbook"
                   + (f", {_n(simulated - mine[name], unit, signed=True)} from yours" if mine.get(name) is not None
                      else ""))
        for line in why(kinds, result):          # kinds: the reasons, (kind, clause)
            out.append(f"  why: {line}")
        out.append("")
    return out


def _n(value, unit, signed=False):
    if value is None:
        return "(not yet predicted)"
    text = f"{value:+.3g}" if signed else f"{value:.6g}"
    return f"{text} {unit}".rstrip()


if __name__ == "__main__":
    print("\n".join(report()))
