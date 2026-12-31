"""What the bench's chart draws, apart from the drawing (S-506, FC-D-023 in lekhagar's Decision_Log).

The chart shows the scope's nets. For each net it works out, whatever the circuit:

- a **name** from the parts on the net ("A0: LDR1 and R1"); a net with no learner part keeps its own name;
- the **units** the line is drawn in: an analog input pin in what the code reads, 0 to 1023; any other net in volts;
- its **limit**, if the sketch gave one (``Bench(..., scope={"A0": DARK})``), in those same units;
- the **on-time** of every output pin the sketch drives: the stretches of circuit time it was on, named after the
  part it drives.

Nothing here draws; ``Bench`` does. A test can read a ``Chart`` directly.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import parts as P
from .board import PIN_MODEL, Pin
from .diagram import Box, learner_parts
from .solver import GROUND_NAMES

ADC_TOP = 2 ** PIN_MODEL["adc_bits"] - 1          # what an analog pin reads at most: 1023


@dataclass(frozen=True)
class Line:
    net: str
    name: str
    analog: bool               # drawn in the code's 0 to 1023, not in volts
    limit: float | None        # in the line's own units

    @property
    def unit(self):
        return "" if self.analog else "V"


LEGEND_ROW, BAND_ROW, SCALE_ROW, MARGIN, PLOT_MIN = 16, 14, 16, 8, 70      # pixels of the panel's parts


@dataclass(frozen=True)
class Frame:
    """Where the chart's parts go in its panel, so no text sits on a line: a row for the name of each line at the top,
    a strip for the shaded time's label, the ``plot`` where the lines and the shading are drawn, and a row under it
    for the scale."""
    legend: tuple
    band: Box
    plot: Box
    scale: Box

    def boxes(self):
        return [*self.legend, self.band, self.plot, self.scale]


def height_for(lines, plot=80):
    """The panel's height for ``lines`` lines and a plot ``plot`` high."""
    return MARGIN + LEGEND_ROW * lines + BAND_ROW + plot + SCALE_ROW + MARGIN // 2


def frame(x, y, w, h, lines):
    """The ``Frame`` of a panel of w x h at (x, y) for ``lines`` lines (at least one row, whatever the circuit)."""
    inner = w - 2 * MARGIN
    legend = tuple(Box(x + MARGIN, y + MARGIN + LEGEND_ROW * k, inner, LEGEND_ROW) for k in range(max(1, lines)))
    band_top = legend[-1].bottom
    plot_top = band_top + BAND_ROW
    scale_top = y + h - MARGIN // 2 - SCALE_ROW
    return Frame(legend, Box(x + MARGIN, band_top, inner, BAND_ROW),
                 Box(x + MARGIN, plot_top, inner, max(PLOT_MIN, scale_top - plot_top)),
                 Box(x + MARGIN, scale_top, inner, SCALE_ROW))


def counts(volts):
    """What ``analog_read`` gives for a voltage: 0 to 1023, rounded down, as the board's converter does."""
    return min(ADC_TOP, max(0, int(volts * 2 ** PIN_MODEL["adc_bits"] / PIN_MODEL["supply_volts"])))


def _names(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class Chart:
    """The lines of a scope, their limits, and when each output pin was on. ``scope`` is what ``Bench`` was given: a
    list of nets, or a dict of net to limit (None for no limit)."""

    def __init__(self, circuit, scope, analog_pins=()):
        self.circuit = circuit
        self.nets = list(scope)
        self.limits = dict(scope) if isinstance(scope, dict) else {}
        self.analog_pins = tuple(analog_pins)
        self._on = {}                                  # net -> [[from, to], ...] in circuit time, oldest first
        for net, limit in self.limits.items():
            if limit is not None and not isinstance(limit, (int, float)):
                raise ValueError("the limit for %s must be a number or None, not %r" % (net, limit))

    def lines(self):
        """One ``Line`` for each net, in the order the sketch gave them."""
        mine = learner_parts(self.circuit)
        found = []
        for net in self.nets:
            on_it = [p.name for p in mine if net in p.nodes]
            found.append(Line(net, "%s: %s" % (net, _names(on_it)) if on_it else net, net in self.analog_pins,
                              self.limits.get(net)))
        return found

    def value(self, line, volts):
        """A voltage in the line's units."""
        return counts(volts) if line.analog else volts

    # --- when the outputs were on ----------------------------------------------------------------------------------
    def sample(self, now, seconds):
        """Note which output pins are on at circuit time ``now``, and forget what is older than ``seconds``."""
        for p in self.circuit.parts:
            if not (isinstance(p, Pin) and p.kind == "pin" and p.mode == "output"):
                continue
            net = p.nodes[0]
            runs = self._on.setdefault(net, [])
            on = p.duty > 0 if p.duty is not None else bool(p.level)
            if on and runs and runs[-1][1] is None:
                continue
            if on:
                runs.append([now, None])                # open: still on
            elif runs and runs[-1][1] is None:
                runs[-1][1] = now
        for runs in self._on.values():
            while runs and runs[0][1] is not None and runs[0][1] < now - seconds:
                runs.pop(0)

    def on_runs(self, now):
        """``{net: [(from, to), ...]}`` for every pin that has been on, an open run ending at ``now``."""
        return {net: [(a, now if b is None else b) for a, b in runs] for net, runs in self._on.items() if runs}

    def driven(self, net):
        """The name of what an output pin drives: the LED on the way from it to ground if there is one, else the first
        part on its net."""
        mine = learner_parts(self.circuit)
        here, seen = [p for p in mine if net in p.nodes], {net, *GROUND_NAMES, "5V", "3V3"}
        first = here[0].name if here else net
        while here:
            led = next((p for p in here if isinstance(p, P.LED)), None)
            if led:
                return led.name
            ahead = {n for p in here for n in p.nodes} - seen
            seen |= ahead
            here = [p for p in mine if ahead & set(p.nodes)]
        return first

    def clear(self):
        self._on.clear()
