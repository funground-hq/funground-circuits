"""A case for a circuit, sized from its parts (FC-S-020, days 2 and 3): a tray that holds the board, a lid with a hole
over each part the room must see, and a slot for the USB cable.

Two halves, kept apart on purpose:

* :func:`plan` is plain numbers. It reads the circuit's parts list (:mod:`funground_circuits.bodies`), adds a
  clearance, and says where every hole goes and why. It needs nothing but this package, so it runs everywhere,
  Play included.
* :func:`make_solids` turns a plan into solids to print, and :func:`board_parts`, :func:`standoff`, :func:`screw` and
  :func:`on_standoffs` make a whole board (an Uno, a 16×2 LCD: :data:`bodies.BOARDS`) and the posts it screws to
  (CIR-27). Only these call funground-solid, all through :func:`_solid`. They need the optional extra:
  ``python -m pip install "funground-circuits[case]"``.

Every size is **nominal** (a typical part, see :mod:`bodies`) unless you give your own measurement. Every hole is the
part plus its tolerance plus the clearance, on each side, so that the biggest part the source allows still fits with
room to spare. ``plan.assumptions()`` says each of these choices in one sentence. Nothing here is simulated: these are
sizes, not circuit values.

    from funground_circuits import case
    p = case.plan(circuit, measured={"led": 5.1})
    for line in p.describe():
        print(line)
    parts = case.make_solids(p)            # {"tray", "lid", "coupon", "closed"}
    parts["lid"].save("lid.3mf")
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import bodies

CLEARANCE_MM = 0.3          # the gap a printed hole needs round a part, each side; printers differ: 0.2 to 0.4
WALL_MM = 2.0               # the case's walls, floor and lid
CALIPER_MM = 0.05           # how far a caliper reading may be off: the tolerance of a size you measured yourself
NANO_ON_PINS_MM = 8.5       # the Nano's board above the floor when it stands on its header pins (2.5 plastic + 6 pin)
BOARD_MM = 1.6              # a Nano's circuit board, thick
INSIDE_TALL_MM = 20.0       # room inside: the Nano on its pins, the USB socket on top, and the wires
PARTS_BAY_MM = 14.0         # room beside the Nano for the resistors, lying down, and the wiring
LIP_MM = 4.0                # how far the lid's lip reaches down inside the tray
COUPON_STEPS_MM = (-0.1, 0.0, 0.1)   # the test coupon's clearances, as steps from the plan's


@dataclass(frozen=True)
class Hole:
    """One opening in the case. Sizes and places are millimetres in the case's own frame (below)."""
    name: str               # the part it serves: "LED1", "LDR1", "USB"
    kind: str               # the part's kind, as in bodies.NOMINAL
    face: str               # "lid" (seen from above) or "end" (the tray's wall at x = 0)
    shape: str              # "round" or "slot"
    width_mm: float         # the diameter, or the slot's width
    height_mm: float | None  # the slot's height; None for round
    x_mm: float             # lid: across the case; end wall: unused (0)
    y_mm: float             # lid and end wall: along the case's depth, the middle of the hole
    z_mm: float = 0.0       # end wall only: the bottom of the slot above the tray's floor
    why: str = ""

    def __str__(self):
        size = (f"{self.width_mm:.1f} mm round" if self.shape == "round"
                else f"{self.width_mm:.1f} × {self.height_mm:.1f} mm slot")
        if self.face == "lid":
            where = f"in the lid at ({self.x_mm:.1f}, {self.y_mm:.1f}) mm"
        else:
            where = f"in the end wall, {self.z_mm:.1f} mm above the inside floor"
        return f"{self.name:5} {size}, {where}: {self.why}"


@dataclass(frozen=True)
class Plan:
    """The case, as numbers. The frame: x along the Nano's length from the USB end, y across, z up, (0, 0, 0) at the
    tray's outside corner, the lid in place on top. :func:`make_solids` turns the lid over to print it."""
    inside: tuple[float, float, float]      # length, width, height inside the tray
    outside: tuple[float, float, float]     # the tray's outside, without the lid
    wall_mm: float
    clearance_mm: float
    holes: tuple[Hole, ...]
    sizes: dict = field(default_factory=dict)       # kind -> (across, tolerance, "nominal" or "measured")
    _assumptions: tuple[str, ...] = ()

    def hole(self, name):
        for h in self.holes:
            if h.name == name:
                return h
        raise KeyError(f"no hole for {name!r}: the holes are {', '.join(h.name for h in self.holes)}")

    def assumptions(self):
        """One sentence for each choice the case makes that is not in the circuit."""
        return list(self._assumptions)

    def describe(self):
        """The plan as lines to print: the box, each hole with its reason, then the assumptions."""
        L, W, H = self.inside
        oL, oW, oH = self.outside
        lines = [f"Inside {L:.1f} × {W:.1f} × {H:.1f} mm; outside {oL:.1f} × {oW:.1f} × {oH + self.wall_mm:.1f} mm "
                 f"with the lid; walls {self.wall_mm:g} mm.", ""]
        lines += [str(h) for h in self.holes]
        lines += ["", "Assumptions:"] + [f"- {a}" for a in self._assumptions]
        return lines


def _size(kind, measured):
    """A part's width across and its tolerance, and where they come from: your measurement or the nominal outline."""
    nominal = bodies.NOMINAL[kind]
    if kind in measured:
        value = float(measured[kind])
        if value <= 0:
            raise ValueError(f"measured[{kind!r}] must be a size in mm, more than 0 (it is {measured[kind]!r})")
        return value, CALIPER_MM, "measured"
    return nominal.across_mm, nominal.tolerance_mm, "nominal"


def plan(circuit, clearance=CLEARANCE_MM, measured=None, wall=WALL_MM):
    """Work out a case for *circuit* (on a Nano) from its parts list.

    Arguments:
        circuit: a circuit on a Nano, such as the night light's.
        clearance: the gap, each side, between a part and its hole, in mm. Print the test coupon to find yours.
        measured: your caliper readings, by kind: {"led": 5.1, "light_sensor": 4.9, "usb": 7.6}. A measured size
            replaces the nominal one, and its tolerance becomes the caliper's (0.05 mm).
        wall: the thickness of the walls, floor and lid, in mm.

    Returns:
        A Plan: the box, each hole with its reason, and plan.assumptions().
    """
    measured = dict(measured or {})
    unknown = set(measured) - {"led", "light_sensor", "usb"}
    if unknown:
        raise ValueError(f"measured takes 'led', 'light_sensor' and 'usb', not {', '.join(sorted(unknown))}")
    if not 0 <= clearance <= 2:
        raise ValueError(f"clearance must be between 0 and 2 mm (it is {clearance!r})")
    if not 0.8 <= wall <= 6:
        raise ValueError(f"wall must be between 0.8 and 6 mm (it is {wall!r})")
    rows = bodies.parts_list(circuit)
    kinds = {r["kind"]: r for r in rows}
    if "nano" not in kinds:
        raise ValueError("the case is sized round a Nano: build the circuit on a Nano (its pins as parts)")

    nano = bodies.NOMINAL["nano"]
    room = nano.tolerance_mm + clearance
    L = nano.across_mm + 2 * room
    W = nano.depth_mm + 2 * room + PARTS_BAY_MM
    H = INSIDE_TALL_MM
    inside = (round(L, 3), round(W, 3), H)
    outside = (round(L + 2 * wall, 3), round(W + 2 * wall, 3), H + wall)

    sizes, holes = {}, []
    usb_across, usb_tol, usb_from = _size("usb", measured)
    usb_tall = bodies.NOMINAL["usb"].depth_mm
    sizes["usb"] = (usb_across, usb_tol, usb_from)
    nano_middle_y = wall + room + nano.depth_mm / 2
    holes.append(Hole(
        "USB", "usb", "end", "slot", round(usb_across + 2 * (usb_tol + clearance), 3),
        round(usb_tall + 2 * (bodies.NOMINAL["usb"].tolerance_mm + clearance), 3), 0.0, round(nano_middle_y, 3),
        round(max(0.0, NANO_ON_PINS_MM + BOARD_MM - bodies.NOMINAL["usb"].tolerance_mm - clearance), 3),
        f"the USB socket ({usb_from}, {usb_across:g} mm) plus {usb_tol:g} mm tolerance and {clearance:g} mm clearance "
        "each side, in line with the Nano's middle"))

    bay_y = wall + 2 * room + nano.depth_mm + PARTS_BAY_MM / 2      # the middle of the bay beside the Nano
    sensor_x = wall + room + 6.0                                    # near the USB end
    led_x = wall + L - room - 6.0                                   # at the far end
    for name_kind, x, purpose in (("light_sensor", sensor_x, "so it sees the room's light"),
                                  ("led", led_x, "so its light is seen")):
        if name_kind not in kinds:
            continue
        across, tol, origin = _size(name_kind, measured)
        sizes[name_kind] = (across, tol, origin)
        holes.append(Hole(
            kinds[name_kind]["name"], name_kind, "lid", "round", round(across + 2 * (tol + clearance), 3), None,
            round(x, 3), round(bay_y, 3), 0.0,
            f"{purpose}: {across:g} mm ({origin}) plus {tol:g} mm tolerance and {clearance:g} mm clearance each side"))

    assumptions = [
        f"Every size not measured is nominal: a typical part from the outline named in its parts-list row, "
        f"not yours. Measured sizes: {', '.join(sorted(measured)) or 'none'}.",
        f"Each hole is the part plus its tolerance plus a {clearance:g} mm clearance on each side, so the biggest part "
        "the source allows still fits; the clearance is a printer's, and the test coupon finds yours.",
        f"The Nano stands on its header pins, its board {NANO_ON_PINS_MM:g} mm above the floor and {BOARD_MM:g} mm "
        "thick, with the USB socket on top; the slot's bottom follows from that.",
        f"Inside height {INSIDE_TALL_MM:g} mm is room for the Nano on its pins, the socket and the wires; "
        "the parts list gives no heights for these.",
        f"A {PARTS_BAY_MM:g} mm bay beside the Nano holds the two resistors lying down and the wiring; the LED and the "
        "light sensor stand in the bay on their leads, pushed up into their holes from below.",
        _rim_sentence(holes),
        "The LED and the light sensor are at opposite ends of the lid, so the LED's own light reaches the sensor as "
        "little as possible; the case is printed in an opaque colour.",
        f"Walls, floor and lid are {wall:g} mm thick; the lid's lip reaches {LIP_MM:g} mm down inside the tray, with "
        f"the same {clearance:g} mm clearance.",
    ]
    return Plan(inside, outside, wall, clearance, tuple(holes), sizes, tuple(assumptions))


LED_RIM_MM = 5.8           # the common 5 mm LED's rim, at its base


def _rim_sentence(holes):
    """Whether the LED's hole holds it by its rim, said from the numbers."""
    led = [h for h in holes if h.kind == "led"]
    if not led:
        return "There is no LED, so no hole has to hold one."
    d = led[0].width_mm
    if d > LED_RIM_MM:
        return (f"The LED's rim ({LED_RIM_MM:g} mm) is narrower than its {d:.1f} mm hole, so the hole does not hold "
                "it: bent leads, or a drop of glue, keep it in place.")
    return (f"The LED's rim ({LED_RIM_MM:g} mm) is at least as wide as its {d:.1f} mm hole, so the LED pushes up "
            "until its rim stops it.")


def coupon_clearances(p):
    """The clearances the test coupon tries, in mm: one step tighter than the plan's, the plan's, one looser."""
    return tuple(round(max(0.0, p.clearance_mm + step), 3) for step in COUPON_STEPS_MM)


def _coupon_holes(p):
    """The coupon's round holes, as (kind, clearance, diameter, x, y) in mm: each lid hole at each coupon clearance,
    tightest on the left, in a row per part. Plain numbers, so the test can check them without funground-solid."""
    out = []
    lid = [h for h in p.holes if h.face == "lid"]
    for row, h in enumerate(lid):
        across, tol, _origin = p.sizes[h.kind]
        for col, c in enumerate(coupon_clearances(p)):
            out.append((h.kind, c, round(across + 2 * (tol + c), 3), 6.0 + col * 10.0, 6.0 + row * 10.0))
    return out


def _solid():
    """funground-solid, or an ImportError that says how to install it. The only place this package imports it."""
    try:
        from funground import solid
    except ImportError as e:
        raise ImportError('the case needs funground-solid: python -m pip install "funground-circuits[case]"') from e
    return solid


def make_solids(p):
    """Turn a plan into solids to print: the tray, the lid (turned over, ready for the bed) and a test coupon.

    It needs funground-solid (the optional ``case`` extra). The coupon is a thin plate
    with each lid hole at three clearances, tightest on the left, and a notch at its left end to tell which way
    round it is: print it first (ten minutes) and choose the clearance whose hole the part fits.

    Returns:
        {"tray": Solid, "lid": Solid, "coupon": Solid, "closed": Solid}, sizes in mm. The first three stand on the
        bed, side by side, ready to print; "closed" is the tray with the lid on, to look at, not to print.
    """
    solid = _solid()
    w, c = p.wall_mm, p.clearance_mm
    L, W, H = p.inside
    oL, oW, oH = p.outside

    # the tray: a box with the inside taken out, open at the top, and the USB slot through the end wall at x = 0
    tray = solid.box(oL, oW, oH) - solid.box(L, W, H + 1).translate(w, w, w)
    for h in p.holes:
        if h.face == "end":
            tray = tray - solid.box(w + 2, h.width_mm, h.height_mm).translate(-1, h.y_mm - h.width_mm / 2, w + h.z_mm)

    # the lid, made upside down as it prints: its top on the bed, the lip standing up. Turned over about the x axis,
    # a point at y on the case is at oW - y on the bed.
    gap = c
    lid = (solid.box(oL, oW, w)
           + (solid.box(L - 2 * gap, W - 2 * gap, LIP_MM).translate(w + gap, w + gap, w)
              - solid.box(L - 2 * gap - 2 * w, W - 2 * gap - 2 * w, LIP_MM + 1).translate(2 * w + gap, 2 * w + gap, w)))
    for h in p.holes:
        if h.face == "lid":
            lid = lid - solid.cylinder(w + LIP_MM + 2, h.width_mm).translate(h.x_mm, oW - h.y_mm, -1)

    # the coupon: one row per lid hole, three clearances, and a notch on the left
    holes = _coupon_holes(p)
    rows = max((1 + int((y - 6.0) / 10.0) for _k, _c, _d, _x, y in holes), default=1)
    coupon = solid.box(36.0, 2.0 + rows * 10.0, 2.0) - solid.box(3.0, 3.0, 4.0).translate(-1.5, -1.5, -1)
    for _kind, _clearance, d, x, y in holes:
        coupon = coupon - solid.cylinder(4.0, d).translate(x, y, -1)

    # the case put together, to look at: the lid turned back over (y becomes -y, z becomes -z) and set on the tray
    closed = tray + lid.rotate(x=180).translate(0, oW, oH + w)

    return {"tray": tray, "lid": lid.translate(0, oW + 10, 0), "coupon": coupon.translate(oL + 10, 0, 0),
            "closed": closed}


# --- whole boards on standoffs (CIR-27) -----------------------------------------------------------------------------
#
# The same two helpers as funground-solid's board_tray example (funground #58), with D-222's names: a standoff is a
# post with a pilot hole smaller than its screw, and clashes() lists every pair of parts that overlap. A screw must
# bite into its own standoff; any other overlap is a mistake to fix before printing.

SCREW_LONG_MM = 6.0         # the screws: 6 mm long, the head on the board (typical)
FLOOR_MM = 2.0              # the floor the standoffs stand on
MARGIN_MM = 3.0             # how far the floor reaches past the board, so a standoff by an edge still stands on it


def board_parts(name):
    """A board from :data:`bodies.BOARDS` as solids, in the board's own frame (its corner at the origin, its underside
    at z = 0): ``{"<name> board": the board with its holes, "<name> <block>": each tall part, ...}``.

    Move them together to place the board: ``{k: s.translate(x, y, z) for k, s in board_parts("uno").items()}``."""
    solid = _solid()
    b = bodies.board(name)
    pcb = solid.box(b.length_mm, b.width_mm, b.thick_mm)
    for x, y in b.holes:
        pcb = pcb - solid.cylinder(b.thick_mm + 2, b.hole_mm).translate(x, y, -1)
    parts = {f"{name} board": pcb}
    for k in b.blocks:
        parts[f"{name} {k.name}"] = solid.box(k.length_mm, k.width_mm, k.tall_mm).translate(k.x_mm, k.y_mm, k.z_mm)
    return parts


def standoff(x, y, tall=5.0, across=6.0, pilot=2.5, floor=FLOOR_MM):
    """A post standing on the floor at (x, y), with a pilot hole down its middle that stops at the floor."""
    solid = _solid()
    post = solid.cylinder(tall, across).translate(x, y, floor)
    hole = solid.cylinder(tall + 1, pilot).translate(x, y, floor)
    return post - hole


def screw(x, y, top, across=3.0, long=SCREW_LONG_MM):
    """A screw's thread as a plain rod, its head (not drawn) resting at height ``top``: it reaches ``long`` below."""
    return _solid().cylinder(long, across).translate(x, y, top - long)


def clashes(parts):
    """Every pair of parts that overlap, as (name, name, mm³), largest first. Parts that only touch do not count."""
    import itertools
    found = []
    for (a, one), (b, other) in itertools.combinations(parts.items(), 2):
        overlap = (one & other).volume
        if overlap > 0.001:
            found.append((a, b, overlap))
    return sorted(found, key=lambda c: (-round(c[2], 1), c[0], c[1]))


def screw_bite(name, long=SCREW_LONG_MM):
    """How much one screw should overlap its standoff, in mm³: the ring between thread and pilot, over the length below
    the board. Plain numbers: what :func:`clashes` should report for each screw and nothing more."""
    import math
    b = bodies.board(name)
    return math.pi / 4 * (b.screw_mm ** 2 - b.pilot_mm ** 2) * (long - b.thick_mm)


def mistakes(parts, name, long=SCREW_LONG_MM, within=0.05):
    """The overlaps in ``parts`` (from :func:`on_standoffs`) that are not meant, as (name, name, mm³, why).

    Meant: screw n biting standoff n by :func:`screw_bite`, give or take ``within`` (5 %: the solids' round holes are
    many-sided). A bigger bite means the standoff is off its hole and the screw cuts the post's wall. A screw can be
    up to the gap between pilot and thread off, (thread − pilot) / 2, before it shows."""
    expected = screw_bite(name, long)
    out = []
    for a, b, overlap in clashes(parts):
        own = a.startswith("standoff ") and b.startswith("screw ") and a.split()[-1] == b.split()[-1]
        if own and abs(overlap - expected) <= within * expected:
            continue
        why = (f"the screw bites {overlap:.1f} mm³, not {expected:.1f}: the standoff is off its hole" if own
               else f"{a} and {b} overlap by {overlap:.1f} mm³")
        out.append((a, b, overlap, why))
    return out


def standoff_across(name):
    """A standoff wide enough round its screw: the thread plus 1.5 mm of wall each side, to the nearest half mm."""
    return round((bodies.board(name).screw_mm + 3.0) * 2) / 2


def on_standoffs(name, tall=5.0, floor=FLOOR_MM):
    """A board screwed to printed standoffs on a floor, every piece named, ready for :func:`clashes`:
    ``"floor"``, ``"standoff 1"``..., the board's parts (:func:`board_parts`), ``"screw 1"``....

    The floor's corner is the origin; the board sits ``MARGIN_MM`` in from it, ``floor + tall`` up."""
    solid = _solid()
    b = bodies.board(name)
    m = MARGIN_MM
    parts = {"floor": solid.box(b.length_mm + 2 * m, b.width_mm + 2 * m, floor)}
    across = standoff_across(name)
    for n, (x, y) in enumerate(b.holes, 1):
        parts[f"standoff {n}"] = standoff(m + x, m + y, tall, across, b.pilot_mm, floor)
    up = floor + tall
    for k, s in board_parts(name).items():
        parts[k] = s.translate(m, m, up)
    for n, (x, y) in enumerate(b.holes, 1):
        parts[f"screw {n}"] = screw(m + x, m + y, up + b.thick_mm, b.screw_mm)
    return parts
