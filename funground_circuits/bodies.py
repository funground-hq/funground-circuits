"""The physical size of the parts a case has to hold (FC-S-020): circuits' data, for a case to be sized from.

Every size here is **nominal**: a typical part of that kind, from the outline its source names, not the part in your
hand. Parts vary between makers and batches, so each body says where its numbers come from and how far a real one may
be off, and a case adds clearance on top (its own assumption line says how much). Measure yours with calipers before
printing anything tight.

    for row in bodies.parts_list(circuit):
        print(row["name"], row["what"], row["body"])        # LED1 yellow LED  5.0 mm round, 8.6 mm tall (nominal...)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Body:
    """A part's outside, in millimetres. ``None`` where the source gives no number: measure yours."""
    shape: str                          # "round" (a diameter) or "box" (width x depth)
    across_mm: float                    # diameter for round, width for box
    depth_mm: float | None              # box only
    tall_mm: float | None               # how far it stands up from the board, or its length for a lying part
    tolerance_mm: float                 # how far a real one may be off, either way
    source: str
    needs_hole: bool                    # the case must open over it: a light to see, light to sense, a cable
    lying: bool = False                 # lies along the board: tall_mm is then its length

    def __str__(self):
        size = (f"{self.across_mm:g} mm round" if self.shape == "round"
                else f"{self.across_mm:g} × {self.depth_mm:g} mm")
        if self.tall_mm is None:
            tall = ", height not given: measure yours"
        else:
            tall = f", {self.tall_mm:g} mm {'long, lying down' if self.lying else 'tall'}"
        return f"{size}{tall} (nominal, ±{self.tolerance_mm:g} mm; {self.source})"


NOMINAL = {
    "led": Body("round", 5.0, None, 8.6, 0.2, "the common 5 mm (T-1¾) LED outline; its rim is 5.8 mm", True),
    "light_sensor": Body("round", 5.0, None, None, 0.3, "the GL55-series LDR outline, about 5 mm across", True),
    "resistor": Body("round", 2.3, None, 6.3, 0.5, "a typical ¼ W carbon-film resistor", False, lying=True),
    "nano": Body("box", 45.0, 18.0, None, 0.5, "Arduino Nano's documented 45 × 18 mm board", False),
    "usb": Body("box", 8.0, 4.0, None, 0.5, "a Mini-B USB plug's opening, as on the classic Nano", True),
}


def body(part):
    """The nominal body of one part, or None for a part with no body of its own (a pin, a supply)."""
    return NOMINAL.get(part.kind)


def _what(part):
    if part.kind == "led":
        return f"{part.color} LED"
    if part.kind == "resistor":
        ohms = part.ohms
        return f"{ohms / 1000:g} kΩ resistor" if ohms >= 1000 else f"{ohms:g} Ω resistor"
    if part.kind == "light_sensor":
        return "light sensor (LDR)"
    return part.kind


def parts_list(circuit):
    """What to buy and what the case must hold: one row per part with a body, and the board and its USB socket when the
    circuit is on a Nano. Each row: name, kind, what, and body (a Body, nominal; ``body.needs_hole`` for the case)."""
    rows = []
    if any(getattr(p, "board_part", False) for p in circuit.parts):
        rows.append({"name": "Nano", "kind": "nano", "what": "Arduino Nano", "body": NOMINAL["nano"]})
        rows.append({"name": "USB", "kind": "usb", "what": "its USB socket (power and code)", "body": NOMINAL["usb"]})
    for p in circuit.parts:
        if getattr(p, "board_part", False):
            continue                        # the board's own LED, resistor and pins come with the Nano
        b = body(p)
        if b is not None:
            rows.append({"name": p.name, "kind": p.kind, "what": _what(p), "body": b})
    return rows
