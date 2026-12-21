"""The night light that runs through the learner ladder (FC-S-018 to FC-S-020): lesson 4's circuit, built from a few
numbers, and the measurements every rung reads from it. Every number here is simulated: solved by the circuit's
models, not measured on a real board.

    5V ──[ LDR1 ]── A0 ──/\\/\\/\\── GND        D9 ──/\\/\\/\\── a ──▶|── GND
         light          R1 fixed_ohms             R2 led_ohms     LED1
"""
from __future__ import annotations

import math

import funground_circuits as circuits

# The values lesson 4 uses. A rung changes one of them and compares.
ORIGINAL = {
    "led_ohms": 220,            # R2: limits the LED's current
    "fixed_ohms": 10_000,       # R1: the divider's fixed half
    "dark": 512,                # the code's line: an A0 reading below it means "dark"
    "color": "yellow",          # the LED's colour sets its forward voltage
}
UNITS = {"led_ohms": "Ω", "fixed_ohms": "Ω", "dark": "", "color": ""}


def build(values=None, lux=2.0):
    """The night light with these values (any left out are lesson 4's), the LDR in ``lux``. Returns (circuit, nano)."""
    v = {**ORIGINAL, **(values or {})}
    c = circuits.Circuit("Night light")
    nano = circuits.Nano(c)
    c.light_sensor("5V", "A0", lux=lux)
    c.resistor("A0", "GND", v["fixed_ohms"])
    c.resistor("D9", "a", v["led_ohms"])
    c.led("a", "GND", color=v["color"])
    return c, nano


def decide(nano, dark):
    """What the sketch does each frame: read A0, light the LED if it is dark. Returns the reading."""
    reading = nano.analog_read("A0")
    nano.write(9, 1 if reading < dark else 0)
    return reading


def fade_level(reading, dark=ORIGINAL["dark"]):
    """The 3-day night light's brightness: 0 (off) at the dark line and above, rising to 255 (full) in pitch dark.
    The value ``analog_write`` takes, so the LED fades in as the room darkens instead of snapping on."""
    if reading >= dark:
        return 0
    return min(255, round((dark - reading) * 255 / dark))


def at(values=None, lux=2.0):
    """The night light at one light level, after the code has decided: what the meters would show (simulated)."""
    v = {**ORIGINAL, **(values or {})}
    c, nano = build(v, lux)
    reading = decide(nano, v["dark"])
    r = nano.now()
    return {
        "lux": lux,
        "ldr_ohms": c["LDR1"].ohms,
        "a0_volts": r.v("A0"),
        "a0_reading": reading,
        "on": reading < v["dark"],
        "led_milliamps": r.amps("LED1") * 1000,
        "led_volts": r.part("LED1")["volts"],
        "result": r,
    }


def switch_on_lux(values=None, low=0.01, high=10_000.0):
    """The light level below which the LED comes on (simulated), found by halving the range on a log scale."""
    v = {**ORIGINAL, **(values or {})}
    if not at(v, low)["on"]:
        return None                                  # never dark enough
    if at(v, high)["on"]:
        return math.inf                              # always on
    for _ in range(40):
        mid = math.sqrt(low * high)
        low, high = (mid, high) if at(v, mid)["on"] else (low, mid)
    return math.sqrt(low * high)


def changed(values):
    """The names whose value differs from lesson 4's."""
    return [k for k in ORIGINAL if k in values and values[k] != ORIGINAL[k]]


def show(name, value):
    return f"{value:,}{' ' + UNITS[name] if UNITS[name] else ''}" if isinstance(value, (int, float)) else str(value)
