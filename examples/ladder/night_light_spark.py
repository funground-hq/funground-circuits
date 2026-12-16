# Learner ladder, 30 minutes (FC-S-018): change ONE number, run, and see what it did.
#
#   python examples/ladder/night_light_spark.py
#
# Change one value in YOURS below (start with the LED's resistor, 220 -> 1000), save, and run it again.
# It prints what the night light does with lesson 4's values and with yours, side by side. Every number is simulated:
# solved by the circuit's models, not measured on a board.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from night_light import ORIGINAL, at, changed, show, switch_on_lux   # noqa: E402

YOURS = {
    "led_ohms": 1000,          # R2, lesson 4 has 220 Ω.  Try 470, 1000 or 100.
    "fixed_ohms": 10_000,      # R1, lesson 4 has 10,000 Ω.  Try 4,700 or 22,000.
    "dark": 512,               # the code's line, lesson 4 has 512.  Try 300 or 700.
    "color": "yellow",         # the LED, lesson 4 has "yellow".  Try "red", "green" or "blue".
}
LUX = 2                        # how dark the room is while you compare (lesson 4's picture: 2 lux)


def lux_text(lux):
    if lux is None:
        return "never (it is never dark enough)"
    if lux == float("inf"):
        return "always (it is always dark enough)"
    return f"below {lux:.1f} lux"


def report(values=YOURS, lux=LUX):
    """The lines this script prints: lesson 4's night light, then yours, then what changed."""
    lines = []
    diff = changed(values)
    if len(diff) > 1:
        lines.append("You changed %d values: %s. Change one at a time, so you know which one did what."
                     % (len(diff), ", ".join(diff)))
    before, after = at(ORIGINAL, lux), at(values, lux)
    on_before, on_after = switch_on_lux(ORIGINAL), switch_on_lux(values)
    lines.append(f"Simulated, with {lux} lux on the light sensor:")
    lines.append(f"{'':24}{'lesson 4':>14}{'yours':>14}")
    rows = [
        ("A0 reads", f"{before['a0_reading']}", f"{after['a0_reading']}"),
        ("so the LED is", "on" if before["on"] else "off", "on" if after["on"] else "off"),
        ("LED current", f"{before['led_milliamps']:.1f} mA", f"{after['led_milliamps']:.1f} mA"),
        ("it comes on", lux_text(on_before).replace("below ", "< "), lux_text(on_after).replace("below ", "< ")),
    ]
    for name, a, b in rows:
        lines.append(f"  {name:22}{a:>14}{b:>14}")
    if not diff:
        lines.append("Nothing changed yet: edit one value in YOURS and run again.")
    for name in diff:
        lines.append(f"You changed {name}: {show(name, ORIGINAL[name])} → {show(name, values[name])}.")
    if after["on"] and before["on"] and "color" in diff:
        lines.append(f"A {values['color']} LED drops {after['led_volts']:.2f} V, a {ORIGINAL['color']} one "
                     f"{before['led_volts']:.2f} V: that leaves {'less' if after['led_milliamps'] < before['led_milliamps'] else 'more'} "
                     "voltage for the resistor, so the current changes. (Brightness across colours is not compared:"
                     " the model only says brighter or dimmer for one LED.)")
    elif after["on"] and before["on"] and after["led_milliamps"] < before["led_milliamps"] * 0.9:
        lines.append("Less current through the LED: it glows dimmer (the model takes brightness to follow current).")
    elif after["on"] and before["on"] and after["led_milliamps"] > before["led_milliamps"] * 1.1:
        lines.append("More current through the LED: it glows brighter (the model takes brightness to follow current).")
    for problem in after["result"].problems:          # the solver's own words: a rating passed, a part left open
        lines.append("! " + problem.message)
    if on_after != on_before:
        lines.append(f"It now comes on {lux_text(on_after)}, not {lux_text(on_before)}.")
    return lines


if __name__ == "__main__":
    print("\n".join(report()))
