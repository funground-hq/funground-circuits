"""Where the parts and wires of a circuit diagram go (S-506, docs/design/Circuit_Diagram.md in lekhagar).

This module only decides places: it knows nothing about drawing, so a test can check that nothing overlaps. The bench
draws what it places (bench.py).

The layout is a **ladder** centred on the board, which is how a learner draws a circuit by hand. Every learner part
that has two ends (a knob counts as one, with its wiper tapped sideways) lies in a **column**: a chain of parts from a
supply or a pin at the top to GND at the bottom, standing one above the other. Where a pin or net is met in the middle
of a chain, it is joined to the board by a level wire. Columns stand on the side of the board where their pins are:
supply and analog pins on the left edge, digital pins on the right. A circuit with no board puts its battery in the
board's place.

            top wire                     A column, from a pin or a supply to GND::
        +---------------+
        |   [5V]--------+---+                       rail ---+            rail: the wire along the top of a
        |               |  [part]                           |                  column, level with its pin
        |   [A0]--------+---o   <- a pin met in the            [part 1]
        |               |  [part]  middle is a level wire       o--------- tap (a level wire to its pin)
        |   [GND]-------+---+                              [part 2]
        +---------------+                                      |
                                                            rail ---+

A net of the learner's own that only one part touches is a loose end: its column stops there, with a short wire to a
ring marked "not joined", so the mistake can be seen.

Anything that is not a ladder (a part with more than two ends, a net three parts meet at, a net joined to a part that
is not drawn, two columns on one side that both need a level wire, more columns on a side than fit) is refused with
``NotALadder``, and the bench draws cards.

Every number below is in pixels of the diagram's own picture; the origin is its top left corner.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import parts as P
from .board import DIGITAL, Pin, Supply
from .solver import GROUND_NAMES

PART = 56            # a part's box, square: its symbol, centred, with its leads
HALF = PART // 2
GAP = 28             # the wire between two parts of a column, and from a rail to the first part
RAIL = 24            # distance between two rails above or below the columns, so two pin labels clear each other
TAP = 100            # from the board's edge to the first column's wire
PITCH = 240          # from one column's wire to the next one out on the same side
BOARD_W = 176        # the board's width: a pin label on each edge and its name between
SOURCE_W = 148       # the battery's, where a circuit has no board
LABEL_W, LABEL_H = 100, 48     # the name, what it is and its value beside a part, on the side away from the board
LABEL_GAP = 8
VOLT_W, VOLT_H = 58, 16        # a voltage label beside a junction
PIN_W, PIN_H = 36, 18          # a pin's name inside the board
NOTE_W, NOTE_H = 66, 16        # what a pin reads, under its name
TITLE_W, TITLE_H = 88, 40      # the board's name, at the bottom
EDGE = 20            # the board's margin beyond its outermost rail
STUB = 14            # the wire from a part to a loose end
LOOSE_W, LOOSE_H = 66, 16      # the words "not joined" beside a loose end
LOOSE_GAP = 9
PAD = 6
MAX_SIDE_COLUMNS = 3


class NotALadder(Exception):
    """The circuit does not fit the ladder. ``reason`` says why, for a reader of the code; the learner is told only
    that the circuit is too large for a diagram."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h

    def overlaps(self, other):
        """True when the two share some area (touching edges is not overlapping)."""
        return (self.x < other.right - 1e-6 and other.x < self.right - 1e-6
                and self.y < other.bottom - 1e-6 and other.y < self.bottom - 1e-6)

    def holds(self, px, py):
        return self.x <= px <= self.right and self.y <= py <= self.bottom

    def shifted(self, dx, dy):
        return Box(self.x + dx, self.y + dy, self.w, self.h)


@dataclass(frozen=True)
class Item:
    """Something with a box: a ``part`` symbol, a ``label`` beside it (its name and value), a ``volts`` label by a
    junction, the ``loose`` words by a loose end, the ``board`` and what is written ``inside`` it (a ``pin`` name, a ``note`` under it, its ``title``, the
    ``light`` that is the board's own LED)."""
    kind: str
    name: str                  # a part's name, a net, or the board's title
    box: Box
    inside: str | None = None  # the kind of item whose box this one is meant to lie within
    side: str | None = None    # the side of the board its column (or its pin) is on


@dataclass(frozen=True)
class Wire:
    """A line of the diagram, level or upright, between points; it carries ``net``."""
    net: str
    points: tuple

    def segments(self):
        return list(zip(self.points, self.points[1:]))


@dataclass(frozen=True)
class Junction:
    """A dot, where wires of one net meet. ``labelled`` ones carry a voltage label; a ``loose`` one is the ring at the
    end of a wire that goes nowhere."""
    net: str
    x: float
    y: float
    labelled: bool = False
    loose: bool = False


@dataclass(frozen=True)
class PinPoint:
    """Where a wire meets the board's edge: the pin's net, its side, the point, its name's box and, for a pin that is
    read, the box of what it reads."""
    net: str
    side: str
    x: float
    y: float
    label: Box
    note: Box | None = None


@dataclass(frozen=True)
class Column:
    """One chain of parts, top to bottom, with the wire the current takes along it (``path``, top pin first)."""
    side: str
    x: float
    parts: tuple               # names, top to bottom
    nets: tuple                # the net above the first part, between each two, below the last
    centres: tuple             # the y of each part's centre
    path: tuple                # points from the top pin, round the rails, down the column, to the bottom pin


@dataclass
class Layout:
    width: float = 0
    height: float = 0
    board: Box = None
    board_title: str = ""
    items: list = field(default_factory=list)
    wires: list = field(default_factory=list)
    junctions: list = field(default_factory=list)
    pins: list = field(default_factory=list)
    columns: list = field(default_factory=list)
    source: str | None = None          # the battery that stands where the board would, when there is no board

    def part_names(self):
        """The learner's parts, the battery first if it stands for the board, then left to right and top to bottom."""
        return ([self.source] if self.source else []) + [n for c in sorted(self.columns, key=lambda c: c.x)
                                                          for n in c.parts]

    def box_of(self, name):
        return next(i.box for i in self.items if i.kind == "part" and i.name == name)

    def clashes(self):
        """What is wrong with the picture, in words: two boxes that overlap, a wire through a box, wires of different
        nets that touch, or wires of one net that cross where there is no dot. An empty list is a clean drawing."""
        found = []
        items = self.items
        for k, a in enumerate(items):
            for b in items[k + 1:]:
                if a.inside == b.kind or b.inside == a.kind:
                    continue
                if a.box.overlaps(b.box):
                    found.append("%s %s overlaps %s %s" % (a.kind, a.name, b.kind, b.name))
        for wire in self.wires:
            for p, q in wire.segments():
                for i in items:
                    if _segment_in_box(p, q, i.box):
                        found.append("wire %s goes through %s %s" % (wire.net, i.kind, i.name))
        dots = {(round(j.x, 3), round(j.y, 3)) for j in self.junctions}
        segments = [(w, p, q) for w in self.wires for p, q in w.segments()]
        for k, (wa, p, q) in enumerate(segments):
            for wb, r, s in segments[k + 1:]:
                if wa is wb:
                    continue
                where = _meet(p, q, r, s)
                if where is None:
                    continue
                if wa.net != wb.net:
                    found.append("wire %s meets wire %s at %s" % (wa.net, wb.net, where))
                elif where == "along":
                    found.append("two wires of %s run on one another" % wa.net)
                elif (round(where[0], 3), round(where[1], 3)) not in dots and not (
                        where in (p, q) and where in (r, s)):
                    found.append("wires of %s cross at %s with no dot" % (wa.net, where))
        return found


def _segment_in_box(p, q, box):
    """Whether the level or upright segment p-q passes through the inside of ``box`` (touching its edge is not)."""
    lo_x, hi_x = sorted((p[0], q[0]))
    lo_y, hi_y = sorted((p[1], q[1]))
    return (lo_x < box.right - 1e-6 and hi_x > box.x + 1e-6 and lo_y < box.bottom - 1e-6 and hi_y > box.y + 1e-6)


def _meet(p, q, r, s):
    """Where two level or upright segments touch: a point, "along" when they share a stretch, or None."""
    ax0, ax1 = sorted((p[0], q[0]))
    ay0, ay1 = sorted((p[1], q[1]))
    bx0, bx1 = sorted((r[0], s[0]))
    by0, by1 = sorted((r[1], s[1]))
    x0, x1, y0, y1 = max(ax0, bx0), min(ax1, bx1), max(ay0, by0), min(ay1, by1)
    if x0 > x1 + 1e-6 or y0 > y1 + 1e-6:
        return None
    if x1 - x0 > 1e-6 or y1 - y0 > 1e-6:
        return "along"
    return (x0, y0)


# --- which parts are the learner's, and what each net is -------------------------------------------------------------
def learner_parts(circuit):
    """The parts the learner added: not the board's pins, supplies and own light, not a display's segments."""
    return [p for p in circuit.parts if not (isinstance(p, (Pin, Supply, P.Segment)) or getattr(p, "board_part", False))]


def _role(net, board, source):
    """What a net is to the board: "ground", "supply", "analog", "digital", or None (a net of the learner's own)."""
    if source is not None:
        if net == source.nodes[0]:
            return "supply"
        return "ground" if net == source.nodes[1] else None
    if net in GROUND_NAMES:
        return "ground"
    if net in ("5V", "3V3"):
        return "supply"
    if net in board.ANALOG_PINS:
        return "analog"
    return "digital" if net in DIGITAL else None


def _side(role):
    return "left" if role in ("supply", "analog") else "right"


def _net_order(net):
    """Pins in the order of their numbers, D2 before D10, then the learner's own nets by name."""
    return (0, net[0], int(net[1:])) if net[0] in "AD" and net[1:].isdigit() else (1, net, 0)


@dataclass
class _Chain:
    parts: list
    nets: list                 # the net above the first part ... below the last one
    taps: dict = field(default_factory=dict)   # net -> name of the knob it is the wiper of ({} for any other chain)
    loose: set = field(default_factory=set)    # those of its two end nets that go nowhere

    def flip(self):
        self.parts.reverse()
        self.nets.reverse()


def _chains(parts, board, source, hidden):
    """Walk the parts into chains that end at the board's nets or at loose ends, taking each part once; NotALadder if
    they do not. ``hidden`` are the nets of parts the diagram does not draw (a display's segments)."""
    incident = {}                                       # net -> [(part, other end, which terminal)]
    for p in parts:
        if len(p.nodes) == 3 and isinstance(p, P.Potentiometer):
            ends = (p.nodes[0], p.nodes[2])
        elif len(p.nodes) == 2:
            ends = p.nodes
        else:
            raise NotALadder("%s has %d ends" % (p.name, len(p.nodes)))
        if ends[0] == ends[1]:
            raise NotALadder("%s has both ends on one net" % p.name)
        incident.setdefault(ends[0], []).append((p, ends[1]))
        incident.setdefault(ends[1], []).append((p, ends[0]))
    wipers = {p.nodes[1] for p in parts if isinstance(p, P.Potentiometer)}
    for net in incident:
        role = _role(net, board, source)
        if role is None and net in hidden:
            raise NotALadder("net %s joins a part that is not drawn" % net)
        if role is None and len(incident[net]) > 2:
            raise NotALadder("net %s has %d part ends and nothing holds it" % (net, len(incident[net])))
        if role in ("analog", "digital") and len(incident[net]) > 2:
            raise NotALadder("pin %s has %d part ends" % (net, len(incident[net])))
    for net in wipers:
        if _role(net, board, source) not in ("analog", "digital") or net in incident:
            raise NotALadder("a knob's wiper goes to something other than a pin of its own")

    def through(net):
        return len(incident[net]) == 2 and _role(net, board, source) in (None, "analog", "digital")

    chains, seen = [], set()
    for p in parts:
        if p.name in seen:
            continue
        ends = (p.nodes[0], p.nodes[-1])
        start = next((n for n in ends if not through(n)), None)
        if start is None:                               # every end passes on: look from this part's own end
            continue
        part, net, chain = p, start, _Chain([], [start])
        while True:
            seen.add(part.name)
            chain.parts.append(part)
            other = part.nodes[-1] if net == part.nodes[0] else part.nodes[0]
            chain.nets.append(other)
            net = other
            if not through(net):
                break
            part = next(q for q, _ in incident[net] if q.name not in seen)
        chains.append(chain)
    if len(seen) != len(parts):
        raise NotALadder("parts that go round in a loop: %s" % ", ".join(p.name for p in parts if p.name not in seen))
    for chain in chains:
        chain.loose = {n for n in (chain.nets[0], chain.nets[-1])
                       if _role(n, board, source) is None and len(incident[n]) == 1}
        for part in chain.parts:
            if isinstance(part, P.Potentiometer):
                chain.taps[part.nodes[1]] = part.name
    return chains


def _top_first(chain, board, source):
    """Turn a chain so its supply (or lower pin) is at the top and its ground at the bottom."""
    ends = [chain.nets[0], chain.nets[-1]]
    roles = [_role(n, board, source) for n in ends]
    if ends[0] == ends[1]:
        raise NotALadder("a chain that starts and ends on %s" % ends[0])
    if roles == ["ground", "ground"]:
        raise NotALadder("a chain from ground to ground")

    def rank(k):
        return (0 if roles[k] == "supply" else 2 if roles[k] == "ground" else 1, _net_order(ends[k]))

    if rank(1) < rank(0):
        chain.flip()


# --- the placing ---------------------------------------------------------------------------------------------------
def place(circuit, board=None):
    """The diagram's places for ``circuit`` (wired to ``board``, a Nano or Uno, or with none: then its battery stands
    where the board would). Raises ``NotALadder`` when the circuit does not fit."""
    parts = learner_parts(circuit)
    hidden = {n for p in circuit.parts if p not in parts and not isinstance(p, (Pin, Supply)) for n in p.nodes}
    source = None
    if board is None:
        sources = [p for p in parts if isinstance(p, P.VoltageSource)]
        if len(sources) != 1:
            raise NotALadder("a circuit with no board needs one battery, this has %d" % len(sources))
        source = sources[0]
        parts = [p for p in parts if p is not source]
    if not parts:
        raise NotALadder("no parts to draw")
    chains = _chains(parts, board, source, hidden)
    for chain in chains:
        _top_first(chain, board, source)

    columns = {"left": [], "right": []}
    for chain in chains:
        pins = [n for n in chain.nets[1:-1] if _role(n, board, source) in ("analog", "digital")] + list(chain.taps)
        sides = {_side(_role(n, board, source)) for n in pins}
        if len(sides) > 1:
            raise NotALadder("a chain with pins on both edges of the board")
        side = sides.pop() if sides else "right" if source is not None else _side(_role(chain.nets[0], board, source))
        chain.tapped = bool(pins)
        columns[side].append(chain)
    for side, chain_list in columns.items():
        if len(chain_list) > MAX_SIDE_COLUMNS:
            raise NotALadder("%d columns on the %s" % (len(chain_list), side))
        if sum(c.tapped for c in chain_list) > 1:
            raise NotALadder("two columns on the %s that both need a level wire" % side)
        chain_list.sort(key=lambda c: (not c.tapped, _net_order(c.nets[0]), _net_order(c.nets[-1])))
    return _build(circuit, board, source, columns)


def _rails(chain_list, end):
    """For one side: net -> rank of its rail, the rail of the net whose columns reach furthest out going highest
    (at the top) or lowest (at the bottom), so no column's wire is crossed by a rail on its way to a column further out."""
    reach = {}
    for k, chain in enumerate(chain_list):
        net = chain.nets[end]
        if net not in chain.loose:                      # a loose end has no rail
            reach[net] = max(reach.get(net, 0), k)
    return {net: rank for rank, net in enumerate(sorted(reach, key=lambda n: (reach[n], n)))}


def _build(circuit, board, source, columns):
    top_rank = {s: _rails(c, 0) for s, c in columns.items()}
    bottom_rank = {s: _rails(c, -1) for s, c in columns.items()}
    tall = max(len(ch.parts) for c in columns.values() for ch in c)
    kt = max([len(r) for r in top_rank.values()] + [1])
    kb = max([len(r) for r in bottom_rank.values()] + [1])
    parts_h = tall * PART + (tall - 1) * GAP
    board_top = PAD
    parts_top = board_top + EDGE + RAIL * (kt - 1) + GAP
    parts_bottom = parts_top + parts_h
    rail0_top, rail0_bottom = parts_top - GAP, parts_bottom + GAP
    board_bottom = max(rail0_bottom + RAIL * (kb - 1) + EDGE, board_top + 150)
    board_w = SOURCE_W if source is not None else BOARD_W
    reach = {s: (TAP + (len(c) - 1) * PITCH + LABEL_GAP + HALF + LABEL_W) if c else 0 for s, c in columns.items()}
    bx = PAD + reach["left"]
    board_box = Box(bx, board_top, board_w, board_bottom - board_top)
    edge = {"left": bx, "right": bx + board_w}

    layout = Layout(width=bx + board_w + reach["right"] + PAD, height=board_bottom + PAD, board=board_box)
    layout.source = source.name if source is not None else None
    layout.board_title = source.name if source is not None else board.TITLE
    layout.items.append(Item("board", layout.board_title, board_box))
    title_w = min(TITLE_W, board_w - 2 * (PIN_W + 8))
    layout.items.append(Item("title", layout.board_title,
                             Box(bx + (board_w - title_w) / 2, board_bottom - 6 - TITLE_H, title_w, TITLE_H), "board"))
    if board is not None:
        layout.items.append(Item("light", "L", Box(bx + board_w / 2 - 16, board_top + 4, 32, 20), "board"))

    pin_points = {}                                     # (side, net, y) -> PinPoint, one dot a wire

    def pin(side, net, y, reads=False):
        key = (side, net, round(y, 3))
        if key not in pin_points:
            x = edge[side]
            lx = x + 8 if side == "left" else x - 8 - PIN_W
            label = Box(lx, y - PIN_H / 2, PIN_W, PIN_H)
            note = Box(x + 8 if side == "left" else x - 8 - NOTE_W, y + PIN_H / 2, NOTE_W, NOTE_H) if reads else None
            pin_points[key] = PinPoint(net, side, x, y, label, note)
            layout.items.append(Item("pin", net, label, "board", side))
            if note:
                layout.items.append(Item("note", net, note, "board", side))
        return pin_points[key]

    for side, chain_list in columns.items():
        sign = 1 if side == "right" else -1
        for k, chain in enumerate(chain_list):
            n = len(chain.parts)
            height = n * PART + (n - 1) * GAP
            top = parts_top + (parts_h - height) / 2
            cx = edge[side] + sign * (TAP + k * PITCH)
            centres = tuple(top + PART / 2 + i * (PART + GAP) for i in range(n))
            tops = [c - PART / 2 for c in centres]
            bottoms = [c + PART / 2 for c in centres]
            for i, part in enumerate(chain.parts):
                layout.items.append(Item("part", part.name, Box(cx - PART / 2, tops[i], PART, PART)))
                away = cx + HALF + LABEL_GAP if side == "right" else cx - HALF - LABEL_GAP - LABEL_W
                layout.items.append(Item("label", part.name, Box(away, centres[i] - LABEL_H / 2, LABEL_W, LABEL_H),
                                         side=side))
            ends = []                                   # the current's way to the top of the column, and from its foot
            for end, ranks, rail0, part_y, outward in ((0, top_rank, rail0_top, tops[0], -1),
                                                       (-1, bottom_rank, rail0_bottom, bottoms[-1], 1)):
                net = chain.nets[end]
                if net in chain.loose:
                    y = part_y + outward * STUB
                    _loose_end(layout, net, cx, part_y, y, side)
                    ends.append([(cx, y)])
                else:
                    rail_y = rail0 + outward * RAIL * ranks[side][net]
                    pin(side, net, rail_y)
                    _rail(layout, chain_list, k, end, rail_y, sign, edge[side])
                    layout.wires.append(Wire(net, ((cx, part_y), (cx, rail_y))))
                    ends.append([(edge[side], rail_y), (cx, rail_y)])
            volts_x = cx - sign * 34 - (VOLT_W if sign > 0 else 0)
            for i in range(n - 1):                      # the nets between two parts of the column
                net, y = chain.nets[i + 1], (bottoms[i] + tops[i + 1]) / 2
                layout.wires.append(Wire(net, ((cx, bottoms[i]), (cx, tops[i + 1]))))
                tapped = net in chain.taps or _role(net, board, source) in ("analog", "digital")
                layout.junctions.append(Junction(net, cx, y, labelled=True))
                if tapped:
                    p = pin(side, net, y, reads=_role(net, board, source) == "analog")
                    layout.wires.append(Wire(net, ((cx, y), (p.x, y))))
                    layout.items.append(Item("volts", net, Box(volts_x, y - VOLT_H - 6, VOLT_W, VOLT_H), side=side))
                else:
                    layout.items.append(Item("volts", net, Box(volts_x, y - VOLT_H / 2, VOLT_W, VOLT_H), side=side))
            for net, name in chain.taps.items():        # a knob's wiper, out of the side of its box
                i = chain.parts.index(next(q for q in chain.parts if q.name == name))
                p = pin(side, net, centres[i], reads=_role(net, board, source) == "analog")
                layout.wires.append(Wire(net, ((cx - sign * PART / 2, centres[i]), (p.x, centres[i]))))
                layout.items.append(Item("volts", net, Box(volts_x, centres[i] - VOLT_H - 6, VOLT_W, VOLT_H),
                                         side=side))
            path = ends[0] + ends[1][::-1]
            layout.columns.append(Column(side, cx, tuple(p.name for p in chain.parts), tuple(chain.nets), centres,
                                         tuple(path)))
    layout.pins = list(pin_points.values())
    return layout


def _loose_end(layout, net, x, part_y, y, side):
    """A short wire from a part to a ring that nothing else joins, and room for the words that say so beside it, on the
    side away from the board."""
    layout.wires.append(Wire(net, ((x, part_y), (x, y))))
    layout.junctions.append(Junction(net, x, y, loose=True))
    left = x + LOOSE_GAP if side == "right" else x - LOOSE_GAP - LOOSE_W
    layout.items.append(Item("loose", net, Box(left, y - LOOSE_H / 2, LOOSE_W, LOOSE_H), side=side))


def _rail(layout, chain_list, k, end, y, sign, edge_x):
    """The wire along the top (``end`` 0) or bottom (-1) of the columns of column ``k``'s net, from its pin to the
    furthest of them, with a dot at each other column that drops from it."""
    net = chain_list[k].nets[end]
    mine = [i for i, c in enumerate(chain_list) if c.nets[end] == net]
    if k != min(mine):                                  # the net's first column draws the whole rail
        return
    far = edge_x + sign * (TAP + max(mine) * PITCH)
    layout.wires.append(Wire(net, ((edge_x, y), (far, y))))
    for i in mine:
        x = edge_x + sign * (TAP + i * PITCH)
        if x != far:
            layout.junctions.append(Junction(net, x, y))
