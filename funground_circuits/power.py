"""How long a battery lasts (CIR-13): its capacity, the current the circuit draws from it, and what that assumes.

::

    >>> print(result.battery_life("B1"))
    B1 gives 14.8 mA. At that draw, 80 % of its 550 mAh lasts about 29.6 hours.
      model (simplified): it gives 14.8 mA all the time
      model (simplified): 80 % of its capacity is usable before its voltage falls too far
      model (simplified): it loses no charge by itself, sitting unused
      model (typical): its capacity is 550 mAh: a 9 V (PP3) alkaline battery, at a low steady draw

Hours = capacity (mAh) x usable share / draw (mA). The simulation itself never runs a battery down: its voltage is
steady. Every sentence is made of funground's honest model (``records.honest()``), with every number traced.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import parts as P
from .records import _shown, honest

USABLE = 0.8          # the share of its capacity a battery gives before its voltage is too low (alkaline, to 0.9 V a
                      # cell); an estimate for a hobby circuit, not a datasheet number
NO_DRAW = 1e-9        # amps: below a nanoamp, the circuit is not running the battery down


@dataclass(frozen=True)
class BatteryLife:
    """How long ``battery`` lasts at the draw in one result. ``hours`` is None when it cannot be worked out (the
    capacity is not known) or does not apply (nothing is drawn)."""
    battery: str
    amps: float
    mah: float | None
    usable: float
    hours: float | None
    explanation: object = None          # an honest Explanation: kind "result", or "unknown"
    assumptions: tuple = ()             # honest Assumptions, each labelled

    def __str__(self):
        lines = [self.explanation.text]
        lines += ["  %s (%s): %s" % (a.about, a.label, a.text) for a in self.assumptions]
        return "\n".join(lines)


def _batteries(circuit):
    return [p for p in circuit.parts if isinstance(p, P.VoltageSource) and p.kind == "battery"]


def battery_life(result, name=None) -> BatteryLife:
    """How long the battery ``name`` lasts at the draw in ``result`` (the only battery when ``name`` is None)."""
    h = honest()
    batteries = _batteries(result.circuit)
    if name is None:
        if len(batteries) != 1:
            raise ValueError("this circuit has %s batteries: say which one, battery_life(name)"
                             % ("no" if not batteries else len(batteries)))
        battery = batteries[0]
    else:
        battery = result.circuit[name]
        if battery not in batteries:
            raise ValueError("%s is not a battery" % name)
    if not result.ok:
        raise ValueError("the circuit was not solved, so its draw is not known: %s"
                         % "; ".join(str(q) for q in result.problems))
    n = battery.name
    amps = P.report(battery, result.solution)["amps"]
    mah = battery.capacity_mah
    draw = h.Value("%s.amps" % n, *_shown(abs(amps), "A"), source="this result", si=amps)
    usable = h.Value("usable", round(USABLE * 100), "%", source="funground's estimate", si=USABLE)
    draw_text = "%g %s" % (draw.value, draw.unit)

    if amps <= NO_DRAW:
        said = ("%s gives no current here, so this circuit does not run it down." % n if amps >= -NO_DRAW else
                "Current flows into %s here (%s), so this circuit does not run it down." % (n, draw_text))
        return BatteryLife(n, amps, mah, USABLE, None, h.Explanation("result", said, [draw], subject=n))

    averaged = " (the average: a pin is switching)" if getattr(result.solution, "pieces", None) else ""
    lines = [h.Assumption("model", "simplified", "it gives %s all the time%s" % (draw_text, averaged), [draw],
                          subject=n)]
    if mah is None:
        said = ("%s gives %s, but its capacity is not known, so how long it lasts cannot be worked out. Give it one: "
                "circuit.battery(..., mah=...)." % (n, draw_text))
        return BatteryLife(n, amps, None, USABLE, None, h.Explanation("unknown", said, [draw], subject=n),
                           tuple(lines))

    typical = battery.typical() if battery.mah is None else None
    where = "%s, at a low steady draw" % typical[0] if typical else "set in this circuit"
    capacity = h.Value("%s.mah" % n, float("%.4g" % mah), "mAh", source=where, si=mah * 3.6)    # coulombs
    hours = mah * USABLE / (amps * 1000.0)
    if hours >= 48:
        span = h.Value("%s.days" % n, float("%.3g" % (hours / 24)), "days", source="worked out", si=hours * 3600)
    else:
        span = h.Value("%s.hours" % n, float("%.3g" % hours), "hours", source="worked out", si=hours * 3600)
    said = ("%s gives %s. At that draw, %g %% of its %g mAh lasts about %g %s."
            % (n, draw_text, usable.value, capacity.value, span.value, span.unit))
    lines.append(h.Assumption("model", "simplified", "%g %% of its capacity is usable before its voltage falls too "
                              "far" % usable.value, [usable], subject=n))
    lines.append(h.Assumption("model", "simplified", "it loses no charge by itself, sitting unused", subject=n))
    if typical:
        lines.append(h.Assumption("model", "typical", "its capacity is %g mAh: %s" % (capacity.value, where),
                                  [capacity], subject=n))
    return BatteryLife(n, amps, mah, USABLE, hours,
                       h.Explanation("result", said, [draw, usable, capacity, span], subject=n), tuple(lines))
