"""Draw lesson 20's trace: a motor switched off by a TIP120, without and with a flyback diode (FC-S-041).

    python tools/lessons/motor_trace.py [out.svg]      # default: docs/images/motor_switch_off.svg

The circuit is the lesson's own: a 6 V battery, the motor, a TIP120 from pin D9 through 1 kΩ, and (on the right) a
1N4007 across the motor. The motor runs for a second, then D9 is written LOW and the collector is captured every 10 ns
for 1.5 µs, finely enough to see the pin's 250 ns edge. Every number is simulated by Repath.
"""
import sys
from pathlib import Path

import funground_circuits as circuits
from funground_circuits.instruments import capture

ROOT = Path(__file__).resolve().parents[2]
STEP, SPAN = 10e-9, 1.5e-6


def switch_off(flyback):
    c = circuits.Circuit("motor")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("6V", "GND", 6, name="B1")
    c.motor("6V", "k", name="M1")
    if flyback:
        c.diode("k", "6V", model="1N4007", name="D1")
    c.resistor("D9", "b", 1000, name="RB")
    c.npn("k", "b", "GND", model="TIP120", name="Q1")
    uno.write(9, 1)
    uno.advance(1.0)                                   # up to speed
    start = c.time
    first = uno.now().v("k")
    uno.write(9, 0)
    times, volts = capture(c, SPAN, ["k", "D9"], STEP)
    return [0.0] + [t - start for t in times], [first] + volts["k"], [5.0] + volts["D9"], c["Q1"].peak_volts


def panel(x0, title, times, k, pin, top, lines, note):
    w, h, left, bottom = 330, 220, x0 + 50, 260
    sx = lambda t: left + t / SPAN * w
    sy = lambda v: bottom - max(-0.05 * top, min(v, top * 1.04)) / top * h
    out = ['<text x="%g" y="28" class="title">%s</text>' % (left, title),
           '<rect x="%g" y="%g" width="%g" height="%g" class="edge"/>' % (sx(0), bottom - h, sx(250e-9) - sx(0), h),
           '<text x="%g" y="%g" class="small">pin D9 falls: 250 ns</text>' % (sx(0) + 4, bottom - h + 14),
           '<line x1="%g" y1="%g" x2="%g" y2="%g" class="axis"/>' % (left, bottom, left + w, bottom),
           '<line x1="%g" y1="%g" x2="%g" y2="%g" class="axis"/>' % (left, bottom, left, bottom - h)]
    for v in (0, top / 2, top):
        out.append('<text x="%g" y="%g" class="small" text-anchor="end">%g V</text>' % (left - 6, sy(v) + 4, v))
    for t in (0, 0.5e-6, 1e-6, 1.5e-6):
        out.append('<text x="%g" y="%g" class="small" text-anchor="middle">%g µs</text>' % (sx(t), bottom + 16, t * 1e6))
    for v, label, cls in lines:
        out.append('<line x1="%g" y1="%g" x2="%g" y2="%g" class="%s"/>' % (left, sy(v), left + w, sy(v), cls))
        out.append('<text x="%g" y="%g" class="small %s-label" text-anchor="end">%s</text>' % (left + w - 4, sy(v) - 5,
                                                                                                cls, label))
    pts = " ".join("%.1f,%.1f" % (sx(t), sy(v)) for t, v in zip(times, k))
    out.append('<polyline points="%s" class="trace"/>' % pts)
    if pin:
        out.append('<polyline points="%s" class="pin"/>' % " ".join("%.1f,%.1f" % (sx(t), sy(v))
                                                                    for t, v in zip(times, pin)))
    out.append('<text x="%g" y="%g" class="small">%s</text>' % (left, bottom + 36, note))
    return out


def svg():
    t0, k0, pin0, peak0 = switch_off(flyback=False)
    t1, k1, pin1, peak1 = switch_off(flyback=True)
    body = panel(0, "No diode: the collector of Q1", t0, k0, None, 900,
                 [(60, "a real TIP120 breaks down at 60 V", "limit")],
                 "Peak %.0f V in the model. The coil's current has nowhere else to go." % peak0)
    body += panel(400, "A 1N4007 across the motor", t1, k1, pin1, 10,
                  [(6, "the 6 V supply", "supply")],
                  "Peak %.1f V: the supply and one diode drop. Dashed: pin D9." % peak1)
    style = ("<style>.title{font:600 14px sans-serif;fill:#222}.small{font:11px sans-serif;fill:#555}"
             ".axis{stroke:#999}.trace{fill:none;stroke:#1f5fbf;stroke-width:2}.pin{fill:none;stroke:#888;"
             "stroke-dasharray:4 3}.edge{fill:#f2e9d8}.limit{stroke:#c0392b;stroke-dasharray:5 3}"
             ".limit-label{fill:#c0392b}.supply{stroke:#2e7d32;stroke-dasharray:5 3}.supply-label{fill:#2e7d32}"
             "</style>")
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="810" height="310" viewBox="0 0 810 310">'
            '<rect width="810" height="310" fill="#fffdf8"/>' + style + "".join(body) + "</svg>\n")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "images" / "motor_switch_off.svg"
    out.write_text(svg(), encoding="utf-8")
    print("wrote", out)
