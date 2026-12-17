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


# --- whole boards, for a case to hold (CIR-27) -----------------------------------------------------------------------
#
# A board a case screws down: its outline, its mounting holes and the tall parts on it, in millimetres. Each number
# carries its label: "official drawing" or "datasheet" when a published drawing gives it, "typical" when no source
# can be cited and the number is what common parts measure. Typical numbers differ between makers: measure yours.
#
# The frame: the board's corner at the origin, x along its length, y across it, seen from above with the parts up.
# The board's underside is z = 0 and its top is z = thick. A block with z below 0 hangs under the board.

LABELS = ("official drawing", "datasheet", "typical")


@dataclass(frozen=True)
class Block:
    """A part on (or under) a board, as a box: what a case or a standoff must keep clear of."""
    name: str
    x_mm: float                         # its corner nearest the origin, in the board's frame
    y_mm: float
    z_mm: float
    length_mm: float                    # along x
    width_mm: float                     # along y
    tall_mm: float                      # along z
    label: str
    source: str


@dataclass(frozen=True)
class Board:
    """A board with mounting holes. ``holes`` are centres in the board's frame; every number names its source."""
    name: str
    what: str
    length_mm: float
    width_mm: float
    outline_label: str
    outline_source: str
    thick_mm: float
    thick_label: str
    thick_source: str
    holes: tuple                        # ((x, y), ...) mm
    holes_label: str
    holes_source: str
    hole_mm: float                      # the holes' diameter
    hole_label: str
    hole_source: str
    screw: str                          # the screw that fits the holes, e.g. "M3"
    screw_mm: float                     # its thread, across
    pilot_mm: float                     # a self-tapping pilot hole for it in a printed standoff
    pilot_label: str
    pilot_source: str
    blocks: tuple = ()

    def lines(self):
        """One sentence per number, with its label and source: the board's assumption lines."""
        out = [f"{self.what}: {self.length_mm:g} × {self.width_mm:g} mm ({self.outline_label}: {self.outline_source})",
               f"{self.what}: board {self.thick_mm:g} mm thick ({self.thick_label}: {self.thick_source})",
               f"{self.what}: {len(self.holes)} holes at "
               + ", ".join(f"({x:g}, {y:g})" for x, y in self.holes)
               + f" mm from its corner ({self.holes_label}: {self.holes_source})",
               f"{self.what}: holes {self.hole_mm:g} mm across, for {self.screw} ({self.hole_label}: {self.hole_source})",
               f"{self.what}: a {self.pilot_mm:g} mm pilot hole for {self.screw} in a printed standoff "
               f"({self.pilot_label}: {self.pilot_source})"]
        for b in self.blocks:
            out.append(f"{self.what}: {b.name}, {b.length_mm:g} × {b.width_mm:g} × {b.tall_mm:g} mm at "
                       f"({b.x_mm:g}, {b.y_mm:g}, {b.z_mm:g}) ({b.label}: {b.source})")
        return out


_MIL = 0.0254                           # mm in a thousandth of an inch: the Uno's drawing is in mils
_UNO_DRAWING = "Arduino UNO R3 reference design, board outline and holes in mils (CC BY-SA)"
_PILOT = "a self-tapping screw's pilot, smaller than its thread so the screw cuts its own; printers differ"
_1602 = "common 1602A module drawings; makers differ by a few tenths, some by more"

BOARDS = {
    "uno": Board(
        "uno", "Arduino Uno R3",
        round(2700 * _MIL, 2), round(2100 * _MIL, 2), "official drawing", f"{_UNO_DRAWING}: 2700 × 2100 mil",
        1.6, "typical", "the usual FR-4 board",
        tuple((round(x * _MIL, 2), round(y * _MIL, 2)) for x, y in ((550, 100), (600, 2000), (2600, 300), (2600, 1400))),
        "official drawing", f"{_UNO_DRAWING}: (550, 100), (600, 2000), (2600, 300), (2600, 1400) mil",
        3.2, "typical", "an M3 clearance hole, as Unos are drilled",
        "M3", 3.0, 2.5, "typical", _PILOT,
        (Block("USB-B socket", -6.3, 31.7, 1.6, 16.2, 12.0, 10.9, "typical",
               "a through-hole USB-B socket, standing 6.3 mm past the board's end"),
         Block("power jack", -1.8, 3.3, 1.6, 13.7, 9.0, 11.0, "typical",
               "a 2.1 mm barrel jack, standing 1.8 mm past the board's end")),
    ),
    "lcd1602": Board(
        "lcd1602", "16×2 LCD module (1602)",
        80.0, 36.0, "typical", _1602,
        1.6, "typical", _1602,
        ((2.5, 2.5), (77.5, 2.5), (2.5, 33.5), (77.5, 33.5)), "typical", f"{_1602}: 75 × 31 mm apart, 2.5 mm in",
        2.5, "typical", _1602,
        "M2", 2.0, 1.6, "typical", _PILOT,
        (Block("display", 4.5, 5.0, 1.6, 71.0, 26.0, 7.0, "typical", f"the metal frame round the glass; {_1602}"),
         Block("header pins", 6.73, 32.23, -8.5, 40.64, 2.54, 8.5, "typical",
               "16 pins at 2.54 mm, pin 1 8 mm in, soldered with the pins down: 2.5 mm of plastic and 6 mm of pin")),
    ),
}


def board(name):
    """One of :data:`BOARDS` by name ("uno", "lcd1602"), or a ValueError that lists them."""
    if name not in BOARDS:
        raise ValueError(f"no board {name!r}: try one of {', '.join(sorted(BOARDS))}")
    return BOARDS[name]
