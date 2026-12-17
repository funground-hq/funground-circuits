# Learner ladder, 3 weeks (CIR-28): a two-part case for an Uno with a 16×2 LCD in its lid.
#
#   python examples/ladder/uno_lcd_case.py
#
# It prints the plan: the case's size, the window, the openings for the USB-B socket and the power jack, the thinnest
# plastic, and every size it used with its source ("official drawing" or "typical"). Then it puts the case together
# with both boards and their screws, and lists every overlap that is not a screw biting its own post. With
# funground-solid installed (python -m pip install "funground-circuits[case]") it saves the two parts to print:
#
#   uno_lcd_case_base.3mf   the base, with the Uno's four standoffs (M3 screws, 6 mm)
#   uno_lcd_case_lid.3mf    the lid, upside down as it prints, with the LCD's four posts (M2 screws, 6 mm)
#
# The LCD's sizes are typical: measure yours with calipers, and print funground-solid's fit test first to choose the
# clearance your printer needs.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from funground_circuits import case   # noqa: E402

CLEARANCE = 0.2         # mm each side: what the fit test's tightest good fit was on your printer
WIRES = 14.0            # mm above the Uno's headers for the jumper wires' plugs


def save(p, folder="."):
    """Save the base and the lid as 3MF files; returns the paths."""
    made = case.make_board_case(p)
    paths = [os.path.join(folder, f"uno_lcd_case_{name}.3mf") for name in ("base", "lid")]
    made["base"].save(paths[0])
    made["lid"].save(paths[1])
    return paths


if __name__ == "__main__":
    p = case.board_case_plan(clearance=CLEARANCE, wires=WIRES)
    print("\n".join(p.describe()))
    print()
    try:
        made = case.make_board_case(p)
    except ImportError as e:
        print(f"Not checked or saved: {e}")
        raise SystemExit
    found = case.mistakes(made["parts"], bites=p.bites())
    print(f"{len(p.bites())} screws bite their posts as they should; overlaps that are not meant: "
          + ("none" if not found else "; ".join(w for *_, w in found)))
    for path in save(p):
        print("saved", path)
