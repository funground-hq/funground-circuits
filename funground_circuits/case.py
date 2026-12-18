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


def screw(x, y, head, across=3.0, long=SCREW_LONG_MM, up=False):
    """A screw's thread as a plain rod, its head (not drawn) resting at height ``head``. It reaches ``long`` below the
    head, or above it with ``up=True``: a screw put in from underneath, as the LCD's are into the lid's posts."""
    rod = _solid().cylinder(long, across)
    return rod.translate(x, y, head) if up else rod.translate(x, y, head - long)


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


def mistakes(parts, name=None, long=SCREW_LONG_MM, within=0.05, bites=None):
    """The overlaps in ``parts`` that are not meant, as (name, name, mm³, why).

    Meant: a screw biting its own standoff by its expected bite, give or take ``within`` (5 %: the solids' round holes
    are many-sided). For parts from :func:`on_standoffs`, give the board's ``name``: screw n bites standoff n by
    :func:`screw_bite`. For anything else, give ``bites``: ``{(part, part): mm³}``, in either order (a case's plan
    gives them: :meth:`BoardCase.bites`). A bigger bite means the standoff is off its hole and the screw cuts the
    post's wall. A screw can be up to the gap between pilot and thread off, (thread − pilot) / 2, before it shows."""
    if bites is None:
        if name is None:
            raise ValueError("mistakes() needs the board's name or a table of bites")
        bites = {(f"standoff {n}", f"screw {n}"): screw_bite(name, long)
                 for n in range(1, len(bodies.board(name).holes) + 1)}
    out = []
    for a, b, overlap in clashes(parts):
        expected = bites.get((a, b), bites.get((b, a)))
        if expected is not None and abs(overlap - expected) <= within * expected:
            continue
        why = (f"the screw bites {overlap:.1f} mm³, not {expected:.1f}: the standoff is off its hole"
               if expected is not None else f"{a} and {b} overlap by {overlap:.1f} mm³")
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


# --- a case for an Uno with a 16×2 LCD in its lid (CIR-28) ----------------------------------------------------------
#
# Two printed parts: a base the Uno screws to, on standoffs, with openings in its end wall for the USB-B socket and
# the power jack; and a lid with a window the LCD's display stands up through, the LCD screwed to posts under it.
# board_case_plan() is plain numbers, sized from bodies.BOARDS; make_board_case() turns it into solids.
#
# Side view (x along the case, the Uno's sockets at the left end wall):
#
#        window                                   lid top = the display's top (flush)
#   ┌────┐▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓┌──────┐    lid, its lip inside the walls, posts down to the LCD
#   │    │      LCD display        │      │
#   │    ╞═════ LCD board ═════════╡      │    screws up from under the LCD into the posts
#   │    │  ║ header pins ║        │      │
#   │    │      room for wires             │    jumper wires plugged into the Uno's headers
#   ▢USB ▬▬▬▬▬▬▬ Uno board ▬▬▬▬▬▬▬▬▬▬     │    screws down into standoffs
#   │    ┃                         ┃      │
#   └──────────────────────────────────────┘    floor

MIN_WALL_MM = 1.6           # the thinnest a printed wall should be: four lines of a 0.4 mm nozzle
BOARD_CASE_CLEARANCE_MM = 0.2   # the gap round every part and opening, each side, as funground-solid's fit test
UNO_STANDOFF_MM = 5.0       # the Uno above the floor: room for its solder joints under it
HEADER_MM = 8.5             # a female header on the Uno, tall (typical)
WIRES_MM = 14.0             # a jumper wire's plug, standing in that header (typical: a Dupont housing)
AIR_MM = 1.0                # between the tallest thing on the Uno and the tips of the LCD's pins
PLUGS = {                   # what goes into each opening: the opening takes the bigger of plug and socket
    "USB-B socket": (16.0, 11.0, "typical: a USB-B plug's moulding, about 16 × 11 mm"),
    "power jack": (10.0, 10.0, "typical: a 2.1 mm barrel plug's moulding, about 10 mm across"),
}


@dataclass(frozen=True)
class Opening:
    """A hole through the end wall at x = 0, in the case's frame: y and z of its middle, its width and height."""
    name: str
    y_mm: float
    z_mm: float
    width_mm: float
    height_mm: float
    why: str

    @property
    def bottom(self):
        return self.z_mm - self.height_mm / 2

    @property
    def top(self):
        return self.z_mm + self.height_mm / 2

    @property
    def low(self):
        return self.y_mm - self.width_mm / 2

    @property
    def high(self):
        return self.y_mm + self.width_mm / 2


@dataclass(frozen=True)
class BoardCase:
    """A case for an Uno with an LCD in its lid, as plain numbers in mm.

    The frame: the base's outside corner at the origin, x along the case (the end wall with the openings at x = 0),
    z up from the bed. A board's place is its own frame's origin (its corner, its underside) in the case's frame."""
    clearance_mm: float
    wall_mm: float
    inside: tuple                       # (length, width, height) of the base's inside, floor to rim
    outside: tuple                      # the base's outside: (length, width, height)
    uno_at: tuple                       # (x, y, z)
    lcd_at: tuple
    post_mm: float                      # the lid's posts, from its underside down to the LCD's board
    lip_mm: float
    window: tuple                       # (x, y, length, width): the hole in the lid over the display
    openings: tuple                     # Opening, ...
    lines: tuple                        # every choice, one sentence each

    @property
    def closed_mm(self):
        """The case closed: the base plus the lid."""
        return self.outside[2] + self.wall_mm

    def bites(self, long=SCREW_LONG_MM):
        """The overlaps that are meant: each screw into its own standoff or post, in mm³ (for :func:`mistakes`)."""
        out = {}
        for name, post in (("uno", "standoff"), ("lcd1602", "post")):
            for n in range(1, len(bodies.board(name).holes) + 1):
                out[(f"{name} {post} {n}", f"{name} screw {n}")] = screw_bite(name, long)
        return out

    def thinnest(self):
        """Every wall and web of plastic the plan makes, as (where, mm), thinnest first. Each should be at least
        :data:`MIN_WALL_MM`."""
        w = self.wall_mm
        L, W, H = self.outside
        out = [("the walls", w), ("the floor", w), ("the lid", w), ("the lid's lip", w)]
        for o in self.openings:
            out.append((f"under the {o.name} opening", o.bottom - w))
            out.append((f"over the {o.name} opening", H - o.top))
            out.append((f"beside the {o.name} opening", min(o.low, W - o.high)))
        ops = sorted(self.openings, key=lambda o: o.low)
        for one, other in zip(ops, ops[1:]):
            if one.top > other.bottom and other.top > one.bottom:
                out.append((f"between the {one.name} and {other.name} openings", other.low - one.high))
        return sorted(((where, round(mm, 3)) for where, mm in out), key=lambda t: t[1])

    def describe(self):
        L, W, H = self.outside
        out = [f"The base is {L:.1f} × {W:.1f} × {H:.1f} mm outside; closed, the case is {self.closed_mm:.1f} mm tall.",
               f"The Uno sits {self.uno_at[2] - self.wall_mm:g} mm above the floor; the LCD hangs from the lid on "
               f"{self.post_mm:g} mm posts, its display flush with the lid's top.",
               f"The window is {self.window[2]:.1f} × {self.window[3]:.1f} mm."]
        for o in self.openings:
            out.append(f"The {o.name} opening is {o.width_mm:.1f} × {o.height_mm:.1f} mm: {o.why}.")
        where, mm = self.thinnest()[0]
        out.append(f"The thinnest plastic is {where}, {mm:g} mm (at least {MIN_WALL_MM:g} mm wanted).")
        return out + list(self.lines)


def board_case_plan(clearance=BOARD_CASE_CLEARANCE_MM, wall=WALL_MM, standoff_mm=UNO_STANDOFF_MM, wires=WIRES_MM):
    """A two-part case for an Uno with a 16×2 LCD in its lid, sized from :data:`bodies.BOARDS`. Plain numbers.

    ``clearance`` is the gap round every part, opening and fit, each side (default 0.2 mm, as funground-solid's fit
    test); ``wall`` is the walls, floor and lid; ``standoff_mm`` how high the Uno stands; ``wires`` the room for
    jumper wires plugged into the Uno's headers."""
    for label, v in (("clearance", clearance), ("standoff_mm", standoff_mm), ("wires", wires)):
        if not v >= 0:
            raise ValueError(f"{label} must be 0 mm or more, not {v!r}")
    if not wall > 0:
        raise ValueError(f"wall must be more than 0 mm, not {wall!r}")
    uno, lcd = bodies.board("uno"), bodies.board("lcd1602")
    c, w = clearance, wall

    # how far the Uno reaches, round its own corner: its sockets stand past its end, its standoffs past its edges
    r = standoff_across("uno") / 2
    over = -min(0.0, *(k.x_mm for k in uno.blocks))
    x_hi = max(uno.length_mm, *(x + r for x, _y in uno.holes))
    y_lo = min(0.0, *(y - r for _x, y in uno.holes), *(k.y_mm for k in uno.blocks))
    y_hi = max(uno.width_mm, *(y + r for _x, y in uno.holes), *(k.y_mm + k.width_mm for k in uno.blocks))

    # the inside: the Uno with its sockets a clearance from the end wall, and the LCD inside the lid's lip
    lip_room = 2 * (c + w + c)
    L = max(c + over + x_hi + c, lcd.length_mm + lip_room)
    W = max(c + (y_hi - y_lo) + c, lcd.width_mm + lip_room)

    # heights, from the floor up: the Uno, the wires on it, the LCD's pin tips above them, the display flush on top
    zu = w + standoff_mm
    uno_top = zu + max(k.z_mm + k.tall_mm for k in uno.blocks)
    wired = zu + uno.thick_mm + HEADER_MM + wires
    tips = max(uno_top, wired) + AIR_MM
    zl = tips - min(k.z_mm for k in lcd.blocks)
    display = next(k for k in lcd.blocks if k.name == "display")
    lid_top = zl + display.z_mm + display.tall_mm
    H = lid_top - w                    # the base's rim, where the lid sits
    post = H - (zl + lcd.thick_mm)
    if post < SCREW_LONG_MM - lcd.thick_mm:
        raise ValueError(f"the lid's posts would be {post:.1f} mm: too short for a {SCREW_LONG_MM:g} mm screw")

    uno_at = (w + c + over, w + (W - (y_hi - y_lo)) / 2 - y_lo, zu)
    lcd_at = (w + (L - lcd.length_mm) / 2, w + (W - lcd.width_mm) / 2, zl)
    window = (lcd_at[0] + display.x_mm - c, lcd_at[1] + display.y_mm - c, display.length_mm + 2 * c,
              display.width_mm + 2 * c)

    openings = []
    for k in uno.blocks:
        if k.x_mm >= 0:
            continue
        plug_w, plug_h, plug_why = PLUGS[k.name]
        width, height = max(k.width_mm, plug_w) + 2 * c, max(k.tall_mm, plug_h) + 2 * c
        openings.append(Opening(k.name, uno_at[1] + k.y_mm + k.width_mm / 2, zu + k.z_mm + k.tall_mm / 2, width,
                                height, f"the bigger of the socket and its plug ({plug_why}), plus {c:g} mm each side"))

    lines = (
        f"Every gap and opening has {c:g} mm of clearance each side (funground-solid's fit test uses 0.2 mm; "
        "printers differ: print its coupon first).",
        f"The walls, floor and lid are {w:g} mm; nothing printed is thinner than {MIN_WALL_MM:g} mm (four lines of a "
        "0.4 mm nozzle).",
        f"The Uno stands on {standoff_mm:g} mm standoffs, M3 screws down into them; the LCD hangs from {post:g} mm "
        "posts under the lid, M2 screws up into them from beneath.",
        f"Above the Uno: {HEADER_MM:g} mm of header and {wires:g} mm of jumper-wire plug (typical), then "
        f"{AIR_MM:g} mm of air to the LCD's pin tips.",
        "The display stands up through the window, its top flush with the lid's (its frame: "
        f"{display.length_mm:g} × {display.width_mm:g} × {display.tall_mm:g} mm, {display.label}).",
        *(f"The {k.name} opening: {PLUGS[k.name][2]}." for k in uno.blocks if k.x_mm < 0),
        *uno.lines(), *lcd.lines(),
    )
    return BoardCase(c, w, (L, W, H - w), (L + 2 * w, W + 2 * w, H), uno_at, lcd_at, post, LIP_MM, window,
                     tuple(openings), lines)


def make_board_case(p):
    """The case as solids. Returns ``{"base", "lid", "parts"}``:

    * ``base``: the base with the Uno's standoffs, as it prints;
    * ``lid``: the lid with the LCD's posts, turned over to print on its top, beside the base;
    * ``parts``: everything in place, the case closed, each piece named, for :func:`mistakes` with
      ``bites=p.bites()``: "base", "uno standoff 1".., the Uno's parts, "uno screw 1".., "lid", "lcd1602 post 1"..,
      the LCD's parts, "lcd1602 screw 1"...
    """
    solid = _solid()
    uno, lcd = bodies.board("uno"), bodies.board("lcd1602")
    w, c = p.wall_mm, p.clearance_mm
    oL, oW, H = p.outside

    base = solid.box(oL, oW, H) - solid.box(oL - 2 * w, oW - 2 * w, H).translate(w, w, w)
    for o in p.openings:
        base = base - solid.box(w + 2, o.width_mm, o.height_mm).translate(-1, o.low, o.bottom)

    ux, uy, uz = p.uno_at
    parts = {"base": base}
    for n, (x, y) in enumerate(uno.holes, 1):
        parts[f"uno standoff {n}"] = standoff(ux + x, uy + y, uz - w, standoff_across("uno"), uno.pilot_mm, w)
    for k, s in board_parts("uno").items():
        parts[k] = s.translate(ux, uy, uz)
    for n, (x, y) in enumerate(uno.holes, 1):
        parts[f"uno screw {n}"] = screw(ux + x, uy + y, uz + uno.thick_mm, uno.screw_mm)

    # the lid, in place: a plate on the rim, a lip inside the walls with a clearance, and the window
    L, W = oL - 2 * w, oW - 2 * w
    lid = (solid.box(oL, oW, w).translate(0, 0, H)
           + (solid.box(L - 2 * c, W - 2 * c, p.lip_mm) - solid.box(L - 2 * c - 2 * w, W - 2 * c - 2 * w, p.lip_mm + 2)
              .translate(w, w, -1)).translate(w + c, w + c, H - p.lip_mm))
    wx, wy, wl, ww = p.window
    lid = lid - solid.box(wl, ww, w + 2).translate(wx, wy, H - 1)
    parts["lid"] = lid
    lx, ly, lz = p.lcd_at
    for n, (x, y) in enumerate(lcd.holes, 1):
        parts[f"lcd1602 post {n}"] = standoff(lx + x, ly + y, p.post_mm, standoff_across("lcd1602"), lcd.pilot_mm,
                                              H - p.post_mm)
    for k, s in board_parts("lcd1602").items():
        parts[k] = s.translate(lx, ly, lz)
    for n, (x, y) in enumerate(lcd.holes, 1):
        parts[f"lcd1602 screw {n}"] = screw(lx + x, ly + y, lz, lcd.screw_mm, up=True)

    printed_base = base
    for n in range(1, len(uno.holes) + 1):
        printed_base = printed_base + parts[f"uno standoff {n}"]
    printed_lid = lid
    for n in range(1, len(lcd.holes) + 1):
        printed_lid = printed_lid + parts[f"lcd1602 post {n}"]
    # turned over about the x axis and set on the bed (its top at z = 0), beside the base
    printed_lid = printed_lid.rotate(x=180).translate(0, 2 * oW + 10, H + w)
    return {"base": printed_base, "lid": printed_lid, "parts": parts}
