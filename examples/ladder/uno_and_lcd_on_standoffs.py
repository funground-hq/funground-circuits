# Learner ladder, 3 weeks (CIR-27): an Uno and a 16×2 LCD, each screwed to printed standoffs, checked for overlaps.
#
#   python examples/ladder/uno_and_lcd_on_standoffs.py
#
# It prints every size it uses with its source: "official drawing" where Arduino's drawing gives it, "typical"
# where no source can be cited (the LCD: makers differ). Then it stands each board on standoffs and lists every pair
# of parts that overlap. A screw biting its own standoff is meant; anything else is a mistake to fix before printing.
# With funground-solid installed (python -m pip install "funground-circuits[case]") it saves the standoffs to print:
#
#   uno_standoffs.3mf        the Uno's floor and four standoffs (M3 screws)
#   lcd1602_standoffs.3mf    the LCD's floor and four standoffs (M2 screws), tall enough for its header pins
#
# Measure your boards with calipers before printing: a standoff more than a quarter of a millimetre off its hole
# shows up below as a screw biting too much.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from funground_circuits import bodies, case   # noqa: E402

TALL = {"uno": 5.0, "lcd1602": 10.0}      # mm: the LCD's soldered header pins hang 8.5 mm under it


def check(name, tall):
    """The board on standoffs: its parts, and the overlaps that are not meant (empty when all is well)."""
    parts = case.on_standoffs(name, tall=tall)
    return parts, case.mistakes(parts, name)


def save(folder="."):
    """Save each board's floor and standoffs, ready for the slicer; returns the paths."""
    paths = []
    for name, tall in TALL.items():
        parts, _ = check(name, tall)
        printed = parts["floor"]
        for n in range(1, len(bodies.board(name).holes) + 1):
            printed = printed + parts[f"standoff {n}"]
        path = os.path.join(folder, f"{name}_standoffs.3mf")
        printed.save(path)
        paths.append(path)
    return paths


if __name__ == "__main__":
    for name, tall in TALL.items():
        b = bodies.board(name)
        print(f"{b.what}, on {tall:g} mm standoffs:")
        for line in b.lines():
            print("  " + line.split(": ", 1)[1])
        try:
            _, found = check(name, tall)
        except ImportError as e:
            print(f"  Not checked: {e}")
            continue
        print(f"  each {b.screw} screw should bite {case.screw_bite(name):.1f} mm³ into its standoff")
        print("  overlaps that are not meant: " + ("none" if not found else "; ".join(w for *_, w in found)))
        print()
    try:
        for path in save():
            print("saved", path)
    except ImportError as e:
        print(f"Not saved: {e}")
