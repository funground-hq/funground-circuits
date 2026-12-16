# Learner ladder, 3 days, day 1 (FC-S-020): what the night light is made of, and how big each part is.
#
#   python examples/ladder/night_light_parts.py
#
# The list to buy from, and the sizes the case (day 2) is made from. Every size is NOMINAL: a typical part of that
# kind, from the outline named beside it, not the one in your hand. Measure yours before printing anything tight.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from night_light import build   # noqa: E402
from funground_circuits import bodies   # noqa: E402


def report(circuit=None):
    circuit = circuit or build()[0]
    lines = ["The night light's parts. Sizes are nominal: typical parts, not yours. Measure before printing.", ""]
    for row in bodies.parts_list(circuit):
        hole = "  ← the case opens here" if row["body"].needs_hole else ""
        lines.append(f"{row['name']:6} {row['what']:32} {row['body']}{hole}")
    return lines


if __name__ == "__main__":
    print("\n".join(report()))
