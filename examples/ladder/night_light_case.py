# Learner ladder, 3 days, days 2 and 3 (FC-S-020): a case for the night light, sized from its parts.
#
#   python examples/ladder/night_light_case.py
#
# It prints the plan: the box, every hole and why it is that size, and the assumptions. With funground-solid
# installed (python -m pip install "funground-circuits[case]") it also saves three files to print and a picture:
#
#   night_light_coupon.3mf   print this first: each hole at three clearances, to find the one your printer needs
#   night_light_case.3mf     the tray and the lid, side by side, ready for the slicer
#   night_light_case.png     the case closed, and the parts as they print
#
# Every size is NOMINAL until you put your own caliper readings in MEASURED below.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from night_light import build   # noqa: E402
from funground_circuits import case   # noqa: E402

MEASURED = {}           # your caliper readings in mm, e.g. {"led": 5.1, "light_sensor": 4.9, "usb": 7.6}
CLEARANCE = 0.3         # mm each side; after the coupon, the clearance of the tightest hole your part went into


def night_light_plan(measured=None, clearance=CLEARANCE):
    return case.plan(build()[0], clearance=clearance, measured=MEASURED if measured is None else measured)


def save(p, folder="."):
    """Save the coupon, the case and its picture; returns the paths."""
    parts = case.make_solids(p)            # says how to install funground-solid if it is missing
    import funground as f
    from funground import solid

    paths = [os.path.join(folder, name) for name in
             ("night_light_coupon.3mf", "night_light_case.3mf", "night_light_case.png")]
    parts["coupon"].save(paths[0])
    (parts["tray"] + parts["lid"]).save(paths[1])
    f.size(640, 320)
    picture = solid.render([parts["closed"].translate(0, -80, 0), parts["tray"], parts["lid"]], 640, 320,
                           turn=-120, color=["dimgray", "dimgray", "darkorange"], background="white")
    picture.save(paths[2])
    return paths


if __name__ == "__main__":
    p = night_light_plan()
    print("The night light's case. Sizes are nominal unless measured; every hole says why it is that size.")
    print()
    print("\n".join(p.describe()))
    print()
    print(f"The coupon tries clearances of {', '.join(f'{c:g}' for c in case.coupon_clearances(p))} mm, "
          "tightest on the left.")
    try:
        for path in save(p):
            print("saved", path)
    except ImportError as e:
        print(f"Not saved: {e}")
