"""Every part's record (CIR-6): its values, where each came from, how true its model is, and what is not known.

::

    >>> print(circuit["R1"].record())
    R1 (resistor, ideal)
      resistance: 220 Ω, set in this circuit
      model (typical): rated at most 0.25 W (a common 1/4 W resistor)
      ? Its tolerance is not known: the model takes the resistance as exact.
      ? It does not warm up: its resistance stays the same however much heat it makes.

A record is made of funground's honest model (ADR-014): every number is a ``Value`` with its unit and source; what the
model takes for granted is an ``Assumption`` line labelled ideal, simplified, typical or datasheet; what it does not
know is an ``Explanation`` of kind "unknown". Every number in every line is one of the line's values
(``untraced(line) == []``), which ``tests/test_part_records.py`` checks for every kind of part.

funground's own module is used when funground is installed (``funground.core_contracts.honest``); otherwise a copy
(``_honest.py``), since funground-circuits needs funground only for the bench. funground is imported only when a
record is asked for, never when a circuit is built or solved.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass

_HONEST = None


def honest():
    """The honest-model module: funground's when funground ships it, else the copy in this package."""
    global _HONEST
    if _HONEST is None:
        try:
            from funground.core_contracts import honest as module
        except ImportError:
            from . import _honest as module
        _HONEST = module
    return _HONEST


_PREFIXES = ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"))
_NO_PREFIX = ("", "lux", "%", "Hz", "W", "mAh")     # 0.25 W, as a resistor is sold; 2500 mAh, as a cell is


def _shown(si, unit):
    """(value, unit) as the record shows them: three figures with a prefix (220 Ω, 2.52 nA, 1 µF); a few units keep
    the plain number (300 lux, 490 Hz)."""
    if unit in _NO_PREFIX or si == 0:
        return float("%.4g" % si), unit
    for factor, prefix in _PREFIXES:
        if abs(si) >= factor * 0.9995:
            return float("%.3g" % (si / factor)), prefix + unit
    return float("%.3g" % (si / 1e-12)), "p" + unit


def _text(value, unit):
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, str):
        return value
    number = "%g" % value
    return number + (" " + unit if unit else "")


def _value(name, raw, unit, source):
    if isinstance(raw, (bool, str)) or raw is None:
        return honest().Value(name, raw, "", source=source)
    shown, unit = _shown(float(raw), unit)
    return honest().Value(name, shown, unit, source=source, si=float(raw))


def defaults(part) -> dict:
    """What each parameter of ``part`` would be had nobody set it."""
    found = {}
    for f in dataclasses.fields(part):
        if f.default is not dataclasses.MISSING:
            found[f.name] = f.default
        elif f.default_factory is not dataclasses.MISSING:
            found[f.name] = f.default_factory()
    if part.kind in ("led", "segment"):                        # its forward voltage comes from its colour
        from .parts import LED_FORWARD_VOLTS
        found["forward_volts"] = LED_FORWARD_VOLTS.get(part.color, 2.0)
    if part.kind == "battery" and part.typical():              # its capacity comes from its voltage
        found["mah"] = part.typical()[1]
    return found


def _source(part, key, value, default):
    """(label or None, where ``value`` came from)."""
    label, said = part.source_of(key)
    if said is not None and value == default and (key != "mah" or part.mah is None):
        return label, said
    if getattr(part, "board_part", False):
        return None, "set by the board or its program"
    return None, "set in this circuit"


_LIMITS = (("max_current", "A", "at most %s for long"), ("absolute_current", "A", "damage likely beyond %s"),
           ("max_volts", "V", "breaks down beyond %s"),
           ("max_power", "W", "at most %s"))


@dataclass(frozen=True)
class Record:
    """One part's record. ``values`` holds every number in it; ``lines`` what the model assumes, each labelled;
    ``unknowns`` what it does not know."""
    name: str
    kind: str
    fidelity: str
    values: tuple = ()
    lines: tuple = ()
    unknowns: tuple = ()
    shown: tuple = ()             # (value, where it came from, label or None) for each parameter, for printing

    def untraced(self):
        """Every line's numbers that none of its values backs (ADR-014 § 4): [] for an honest record."""
        check = honest().untraced
        return [(line.text, missing) for line in self.lines + self.unknowns for missing in [check(line)] if missing]

    def __str__(self):
        out = ["%s (%s, %s)" % (self.name, self.kind, self.fidelity)]
        for v, said, label in self.shown:
            out.append("  %s: %s, %s%s" % (v.name, _text(v.value, v.unit), said, " (%s)" % label if label else ""))
        defaulted = sum(1 for _, _, label in self.shown if label)
        for line in self.lines[defaulted:]:                     # a default's own line is printed with it, above
            out.append("  %s (%s): %s" % (line.about, line.label, line.text))
        for line in self.unknowns:
            out.append("  ? " + line.text)
        return "\n".join(out)


def record(part) -> Record:
    """The record of ``part``: see this module's notes."""
    h = honest()
    name = part.name
    values, lines, unknowns, shown = [], [], [], []
    base = defaults(part)
    model = [h.Value(n, shown_value, unit, source="the model", si=si) for n, shown_value, unit, si in part.model_values]
    for key, raw in part.record_params().items():
        unit, words = part.units.get(key, ("", key))
        label, said = _source(part, key, raw, base.get(key))
        v = _value(key, raw, unit, said)
        values.append(v)
        shown.append((dataclasses.replace(v, name=words), said, label))
        if label is not None:                                   # a default nobody set is an assumption, so labelled
            lines.append(h.Assumption("model", label, "%s is %s: %s" % (words, _text(v.value, v.unit), said),
                                      [v] + model, subject=name))      # the model's numbers name some parameters

    if part.assumptions:
        values += model
        lines.append(h.Assumption("model", part.fidelity, part.assumptions, model, subject=name))

    r = part.rating
    limits = [(attr, getattr(r, attr), unit, words) for attr, unit, words in _LIMITS if getattr(r, attr) is not None]
    if limits:
        cited = [_value("rating." + attr, x, unit, r.source) for attr, x, unit, _ in limits]
        values += cited
        said = "; ".join(words % _text(v.value, v.unit) for (_, _, _, words), v in zip(limits, cited))
        lines.append(h.Assumption("model", r.label, "rated %s (%s)" % (said, r.source), cited, subject=name))
    elif not getattr(part, "board_part", False):
        unknowns.append(h.Explanation("unknown", "No rating is known for it, so nothing here warns if it is pushed "
                                      "too far; check its datasheet.", subject=name))
    unknowns += [h.Explanation("unknown", text, subject=name) for text in part.record_unknowns()]
    return Record(name, part.kind, part.fidelity, tuple(values), tuple(lines), tuple(unknowns), tuple(shown))


def card(parts) -> str:
    """The records of ``parts`` one after another, for printing."""
    return "\n\n".join(str(record(p)) for p in parts)
