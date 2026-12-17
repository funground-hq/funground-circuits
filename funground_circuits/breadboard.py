"""A breadboard view of a circuit (FC-S-004, slice 1): where each part's legs go on a breadboard, kept in a file of its
own beside the circuit document, checked against the document, and drawn as SVG with the LEDs glowing and a voltage
on every row in use.

The circuit document (``Circuit.to_dict``, schema ``funground-circuits/1``) says what is joined to what. It says
nothing about where anything sits, and this module does not change that: positions live in a **layout**, keyed by
part name, saved as ``<name>.breadboard.json`` next to ``<name>.json``. Moving a part changes the layout only. The
document, and so every answer the solver gives, stays the same.

    from funground_circuits import breadboard

    board = breadboard.Layout(circuit)
    board.place("R1", "a5", "a9")                 # R1's ends, in the order R1.terminals gives them
    board.place("LED1", anode="e9", cathode="e10")
    board.wire("T+1", "a3")                       # a jumper wire between two holes
    board.wire("pin:D9", "c5")                    # from a board pin (the Nano's D9) to a hole
    board.save(breadboard.beside("night_light.json"))
    svg = breadboard.svg(board, result)           # LEDs glow and rows show volts from ``result``

On the bench (FC-S-004b), ``Bench(nano, breadboard=layout)`` draws the same layout live, from the bench's own answer
each frame; the readings it shows come from the same functions as the SVG's (``meters``, ``glow_of``, ``led_lines``).

**The one rule it enforces.** On a breadboard every hole in a strip is joined: a column's a–e, a column's f–j, and
each power rail along its length. Two legs in one strip are wired together whether you meant it or not. So a
placement that puts two legs in joined holes when the circuit does *not* join their nets is refused with
``PlacementError``, and the layout is left as it was. That is the classic breadboard mistake (an LED with both legs
in one row, a resistor across the centre line the wrong way) caught before anything is drawn.

What it does not refuse: a leg not yet placed, or two legs on the same net in strips not yet joined. A half-built
breadboard is normal; ``unplaced()`` and ``gaps()`` list what is still to do.

**How true it is:** a half-size breadboard (30 columns, rows a–j, a centre channel, two rails a side, 0.1 inch
apart), the layout most kits have. Rails are taken as running the whole length (some long boards split them in the
middle; this one does not). A leg can go in any free hole: it does not know how far a real resistor's legs bend.
The drawing is a map for wiring, not a picture of the parts.
"""
from __future__ import annotations

import json
import os
from xml.sax.saxutils import escape

from . import parts as P
from .solver import GROUND_NAMES

SCHEMA = "funground-circuits-breadboard/1"
COLUMNS = 30
ROWS_TOP = "abcde"
ROWS_BOTTOM = "fghij"
RAILS = ("T+", "T-", "B+", "B-")                # top + and -, bottom + and -
PIN = "pin:"                                    # a wire end on a board's pin: "pin:D9", "pin:5V", "pin:GND"


class PlacementError(ValueError):
    """A placement the breadboard cannot take: a hole that does not exist or is taken, a part the circuit does not
    have, or two legs joined by the breadboard that the circuit does not join."""


# --- holes and strips ---------------------------------------------------------------------------------------------
def _parse(hole):
    """A hole's name as (strip, column, row) or raise. "a5" is column 5, row a; "T+5" is the top + rail at column 5."""
    if not isinstance(hole, str):
        raise PlacementError("a hole is named like 'a5' or 'T+5', not %r" % (hole,))
    rail = hole[:2]
    if rail in RAILS:
        col = hole[2:]
        row = rail
        strip = ("rail", rail)
    else:
        row, col = hole[:1], hole[1:]
        if row not in ROWS_TOP + ROWS_BOTTOM:
            raise PlacementError("there is no hole %r: rows are a to j, rails T+, T-, B+ and B- (like 'c7' or 'T+3')"
                                 % hole)
        strip = ("column", col, "top" if row in ROWS_TOP else "bottom")
    if not col.isdigit() or not 1 <= int(col) <= COLUMNS:
        raise PlacementError("there is no hole %r: columns are 1 to %d" % (hole, COLUMNS))
    if strip[0] == "column":
        strip = ("column", int(col), strip[2])
    return strip, int(col), row


def strip_of(hole):
    """The strip a hole belongs to: every hole in one strip is joined by the breadboard's metal clip."""
    return _parse(hole)[0]


def describe(strip):
    """A strip in words: "column 9, a–e", "the top + rail", "the Nano's D9"."""
    if strip[0] == "column":
        return "column %d, %s" % (strip[1], "a–e" if strip[2] == "top" else "f–j")
    if strip[0] == "rail":
        return "the %s %s rail" % ("top" if strip[1][0] == "T" else "bottom", strip[1][1])
    return "the board's %s pin" % strip[1]


def beside(document_path):
    """Where a circuit document's layout lives: ``lesson.json`` → ``lesson.breadboard.json``, in the same folder."""
    root, ext = os.path.splitext(document_path)
    return root + ".breadboard.json"


def _same_net(a, b):
    return a == b or (a in GROUND_NAMES and b in GROUND_NAMES)


# --- the layout ---------------------------------------------------------------------------------------------------
class Layout:
    """Where each of a circuit's parts sits on one breadboard, and the jumper wires. Keyed by part name; the circuit
    is read, never changed."""

    def __init__(self, circuit, name=None):
        self.circuit = circuit
        self.name = name or circuit.name
        self.parts = {}                 # part name -> {terminal: hole}
        self.wires = []                 # [(end, end)]: each end a hole or "pin:<net>"
        self.on_purpose = set()         # part names and wires (as frozensets of their ends) placed as mistakes

    # --- changing it (each change is checked, and refused whole) ----------------------------------------------------
    def place(self, name, *holes, on_purpose=False, **by_terminal):
        """Put a part's legs in holes: in the order of the part's ``terminals``, or by terminal name. Placing a part
        again moves it. Raises ``PlacementError`` and changes nothing if the breadboard would join what the circuit
        does not.

        ``on_purpose=True`` (FC-S-004j) makes that join anyway, as a mistake made on purpose (lesson 7): an LED turned
        round, a resistor with both legs in one strip. It is kept in the file, and ``build`` runs it, so its
        consequence shows (the LED reversed, a short). A hole that does not exist or is taken is still refused.
        Placing the part again without it checks it as usual."""
        part = self._part(name)
        if holes and by_terminal:
            raise PlacementError("give %s's holes in order or by name, not both" % name)
        if holes:
            if len(holes) != len(part.terminals):
                raise PlacementError("%s has %d legs (%s): give %d holes, not %d"
                                     % (name, len(part.terminals), ", ".join(part.terminals), len(part.terminals),
                                        len(holes)))
            legs = dict(zip(part.terminals, holes))
        else:
            unknown = set(by_terminal) - set(part.terminals)
            if unknown:
                raise PlacementError("%s has no leg called %s: its legs are %s"
                                     % (name, ", ".join(sorted(unknown)), ", ".join(part.terminals)))
            legs = {t: by_terminal[t] for t in part.terminals if t in by_terminal}
        for hole in legs.values():
            _parse(hole)

        def change(trial):
            trial.parts[name] = legs
            (trial.on_purpose.add if on_purpose else trial.on_purpose.discard)(name)
        self._try(change)
        return self

    move = place

    def lift(self, name):
        """Take a part off the breadboard (it stays in the circuit)."""
        self.parts.pop(name, None)
        self.on_purpose.discard(name)
        return self

    def wire(self, a, b, on_purpose=False):
        """A jumper wire between two holes, or from a board pin ("pin:D9") to a hole. Checked as ``place`` is;
        ``on_purpose=True`` makes a join the circuit does not have, as a mistake (a wire across the rails: a short)."""
        for end in (a, b):
            self._end(end)
        if a == b:
            raise PlacementError("a wire from %s to itself joins nothing" % a)

        def change(trial):
            trial.wires.append((a, b))
            if on_purpose:
                trial.on_purpose.add(frozenset((a, b)))
        self._try(change)
        return self

    def unwire(self, a, b):
        """Take out the wire between a and b (either way round)."""
        self.wires = [w for w in self.wires if set(w) != {a, b}]
        self.on_purpose.discard(frozenset((a, b)))
        return self

    def mistakes(self):
        """The joins the circuit does not make that were made on purpose (``on_purpose=True``), in words."""
        return [reason for reason, meant in self._clash_list() if meant]

    def _try(self, change):
        trial = self.copy()
        change(trial)
        refused = trial._clashes(meant=False)
        if refused:
            raise PlacementError(refused[0])
        self.parts, self.wires, self.on_purpose = trial.parts, trial.wires, trial.on_purpose

    def copy(self):
        other = Layout(self.circuit, self.name)
        other.parts = {k: dict(v) for k, v in self.parts.items()}
        other.wires = list(self.wires)
        other.on_purpose = set(self.on_purpose)
        return other

    # --- reading the circuit --------------------------------------------------------------------------------------
    def _part(self, name):
        try:
            part = self.circuit[name]
        except KeyError:
            raise PlacementError("the circuit has no part called %r" % name) from None
        if getattr(part, "board_part", False):
            raise PlacementError("%s is part of the board itself; it does not go on the breadboard" % name)
        return part

    def _board_nets(self):
        """The nets a wire can reach on the board: its pins as printed (D2..D13, its analogue pins, 5V, 3V3, GND)."""
        board = self.circuit.board
        if board is None:
            return set()
        from .board import DIGITAL                   # here, not at the top: board imports circuit, as this does
        return set(DIGITAL) | set(board.ANALOG_PINS) | {"5V", "3V3", "GND"}

    def _end(self, end):
        """A wire end's strip: a hole's, or the board pin's own."""
        if isinstance(end, str) and end.startswith(PIN):
            net = end[len(PIN):]
            if self.circuit.board is None:
                raise PlacementError("%s: this circuit has no board to wire to" % end)
            if net not in self._board_nets():
                raise PlacementError("%s: the %s has no pin %r in this circuit"
                                     % (end, type(self.circuit.board).__name__, net))
            return ("pin", net)
        return strip_of(end)

    def legs(self):
        """Every placed leg: (part name, terminal, hole, the net the circuit gives it)."""
        out = []
        for name, holes in self.parts.items():
            try:
                part = self.circuit[name]
            except KeyError:
                continue
            nets = dict(zip(part.terminals, part.nodes))
            for terminal, hole in holes.items():
                out.append((name, terminal, hole, nets.get(terminal)))
        return out

    def groups(self):
        """The breadboard's joined sets: strips joined by their own metal and by wires, as {root strip: set of
        strips}. Each set is one electrical node on the breadboard."""
        parent = {}

        def find(s):
            parent.setdefault(s, s)
            while parent[s] != s:
                parent[s] = parent[parent[s]]
                s = parent[s]
            return s

        for _n, _t, hole, _net in self.legs():
            find(strip_of(hole))
        for a, b in self.wires:
            ra, rb = find(self._end(a)), find(self._end(b))
            if ra != rb:
                parent[ra] = rb
        out = {}
        for s in list(parent):
            out.setdefault(find(s), set()).add(s)
        return out

    def _group_of(self):
        return {s: root for root, members in self.groups().items() for s in members}

    def _clashes(self, meant=True):
        """Reasons the breadboard is wrong (not merely unfinished), in words. Empty when it is right so far. With
        ``meant=False``, only those not made on purpose."""
        return [reason for reason, on_purpose in self._clash_list() if meant or not on_purpose]

    def _clash_list(self):
        """Every reason the breadboard is wrong, each with whether it was made on purpose: a join is, when a part
        or wire placed on purpose is in the strips it joins."""
        reasons = []
        for name in self.parts:
            if name not in {p.name for p in self.circuit.parts}:
                reasons.append(("%s is on the breadboard but not in the circuit" % name, False))
        taken = {}
        ends = [("%s's %s leg" % (n, t), hole) for n, t, hole, _net in self.legs()]
        ends += [("a wire", e) for w in self.wires for e in w if not e.startswith(PIN)]
        for who, hole in ends:
            if hole in taken:
                reasons.append(("hole %s already holds %s, so %s cannot go there too" % (hole, taken[hole], who),
                                False))
            taken[hole] = who
        group = self._group_of()
        meant_groups = {group[strip_of(hole)] for n, _t, hole, _net in self.legs() if n in self.on_purpose}
        meant_groups |= {group[self._end(e)] for w in self.wires if frozenset(w) in self.on_purpose for e in w}
        seen = {}                                     # group -> (net, who brought it, where)
        for root_strip in sorted(group, key=str):
            if root_strip[0] == "pin":
                g = group[root_strip]
                seen.setdefault(g, (root_strip[1], "the board's %s pin" % root_strip[1], root_strip))
        for name, terminal, hole, net in sorted(self.legs(), key=lambda x: (x[0], x[1])):
            g = group[strip_of(hole)]
            who = "%s's %s leg (%s)" % (name, terminal, hole)
            if g not in seen:
                seen[g] = (net, who, strip_of(hole))
                continue
            other_net, other_who, other_strip = seen[g]
            if not _same_net(net, other_net):
                where = describe(strip_of(hole))
                how = ("" if other_strip == strip_of(hole) else " (through wires)" if other_strip[0] == "pin"
                       else " (joined by wires to %s)" % describe(other_strip))
                meant = g in meant_groups
                reasons.append(("%s and %s are joined on the breadboard, in %s%s, but the circuit has them on "
                                "different nets (%s and %s). %s"
                                % (other_who, who, where, how, other_net, net,
                                   "Made on purpose." if meant else "Move one of them to a strip of its own."),
                                meant))
        pins = {}                                     # two of the board's pins in one set of strips: a short
        for strip, g in group.items():
            if strip[0] == "pin":
                pins.setdefault(g, []).append(strip[1])
        for g, nets in pins.items():
            nets = sorted(set(nets), key=lambda n: (n not in GROUND_NAMES, n))
            distinct = [n for k, n in enumerate(nets) if not any(_same_net(n, m) for m in nets[:k])]
            if len(distinct) > 1:
                meant = g in meant_groups
                reasons.append(("the board's %s pins are joined on the breadboard (through wires): a short. %s"
                                % (" and ".join(distinct), "Made on purpose." if meant else
                                   "Take out the wire that joins them."), meant))
        return reasons

    # --- what is left to do ---------------------------------------------------------------------------------------
    def check(self):
        """Raise ``PlacementError`` if the breadboard joins what the circuit does not (for a layout read from a file,
        or after the circuit changed under it), unless that join was made on purpose."""
        reasons = self._clashes(meant=False)
        if reasons:
            raise PlacementError("; ".join(reasons))
        return self

    def unplaced(self):
        """The circuit's parts (not the board's own) with a leg not on the breadboard yet."""
        out = []
        for p in self.circuit.parts:
            if getattr(p, "board_part", False):
                continue
            if set(self.parts.get(p.name, {})) != set(p.terminals):
                out.append(p.name)
        return out

    def gaps(self):
        """Joins the circuit makes that the breadboard does not yet: (net, [where its legs are, by separate strip]).

        A net reached through a board pin counts the pin as one of its places."""
        group = self._group_of()
        by_net = {}
        for name, terminal, hole, net in self.legs():
            key = "GND" if net in GROUND_NAMES else net
            by_net.setdefault(key, {}).setdefault(group[strip_of(hole)], []).append("%s %s" % (name, terminal))
        board_nets = self._board_nets() if self.circuit.board is not None else set()
        out = []
        for net, places in by_net.items():
            pinned = {g for s, g in group.items() if s[0] == "pin" and _same_net(s[1], net)}
            if net in board_nets and not pinned:
                places.setdefault(("pin", net), []).append("the board's %s pin" % net)
            for g in pinned:                          # the pin's own wires reach a strip with none of these legs
                if g not in places:
                    places[g] = ["the board's %s pin" % net]
            if len(places) > 1:
                out.append((net, [", ".join(v) for v in places.values()]))
        return out

    # --- the file -------------------------------------------------------------------------------------------------
    def to_dict(self):
        data = {"schema": SCHEMA, "circuit": self.circuit.name, "breadboard": "half-size",
                "parts": {name: dict(holes) for name, holes in self.parts.items()},
                "wires": [list(w) for w in self.wires]}
        if self.on_purpose:                           # only a layout with a mistake made on purpose has this
            data["on_purpose"] = {"parts": sorted(n for n in self.on_purpose if isinstance(n, str)),
                                  "wires": [list(w) for w in self.wires if frozenset(w) in self.on_purpose]}
        return data

    @classmethod
    def from_dict(cls, data, circuit):
        """A layout read back, for ``circuit``, and checked: a file that joins what the circuit does not is refused."""
        if data.get("schema") != SCHEMA:
            raise ValueError("not a %s layout: %r" % (SCHEMA, data.get("schema")))
        layout = cls(circuit)
        for name, holes in data.get("parts", {}).items():
            part = layout._part(name)
            unknown = set(holes) - set(part.terminals)
            if unknown:
                raise PlacementError("%s has no leg called %s" % (name, ", ".join(sorted(unknown))))
            for hole in holes.values():
                _parse(hole)
            layout.parts[name] = dict(holes)
        for a, b in data.get("wires", []):
            layout._end(a), layout._end(b)
            layout.wires.append((a, b))
        meant = data.get("on_purpose", {})
        layout.on_purpose = {n for n in meant.get("parts", []) if n in layout.parts}
        layout.on_purpose |= {frozenset(w) for w in meant.get("wires", []) if tuple(w) in layout.wires
                              or tuple(reversed(w)) in layout.wires}
        return layout.check()

    def to_json(self):
        """The file's text: one line a part and one a wire, so a moved part is a one-line change in a diff."""
        d = self.to_dict()
        parts = ",\n".join("    %s: %s" % (json.dumps(k), json.dumps(v)) for k, v in d["parts"].items())
        wires = ",\n".join("    " + json.dumps(w) for w in d["wires"])
        head = ",\n".join("  %s: %s" % (json.dumps(k), json.dumps(d[k])) for k in ("schema", "circuit", "breadboard"))
        meant = ',\n  "on_purpose": %s' % json.dumps(d["on_purpose"]) if "on_purpose" in d else ""
        return ("{\n%s,\n  \"parts\": {\n%s\n  },\n  \"wires\": [\n%s\n  ]%s\n}\n"
                % (head, parts, wires, meant))

    def save(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.to_json())
        return path

    @classmethod
    def load(cls, path, circuit):
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh), circuit)


# --- the circuit the breadboard builds (FC-S-004i) -----------------------------------------------------------------
JOIN_OHMS = 0.001                            # a strip or wire joining two of the board's nets, taken as 1 mΩ (assumed)


class Built:
    """What ``build`` made: ``circuit`` (with its own board, if the layout's circuit has one), and how it differs
    from the document: ``left_out`` (parts with no leg on the breadboard), ``off_board`` ((part, terminal) legs not
    placed), ``split`` (document net -> the nets its legs are really on, when the breadboard does not join them all),
    ``joined`` (net -> the document nets a strip or wire really joins into it) and ``renamed`` (document net -> the
    net its legs are on, when only that changed)."""

    def __init__(self, circuit):
        self.circuit = circuit
        self.left_out, self.off_board = [], []
        self.split, self.joined, self.renamed = {}, {}, {}
        self.joined_at = {}                          # net -> where the breadboard joins its document nets

    @property
    def same(self):
        """True when the breadboard builds just the document's circuit: the same parts on the same nets."""
        return not (self.left_out or self.off_board or self.split or self.joined or self.renamed)

    def differences(self):
        """How the built circuit differs from the document, one line each, in words."""
        out = ["%s is not on the breadboard, so it is not in the circuit" % name for name in self.left_out]
        out += ["%s's %s leg is not on the breadboard, so it is joined to nothing" % leg for leg in self.off_board]
        for net, pieces in sorted(self.split.items()):
            out.append("net %s is in %d pieces the breadboard does not join: %s" % (net, len(pieces),
                                                                                  "; ".join(pieces)))
        out += [self.joined_at[net] for net in sorted(self.joined)]
        for net, built in sorted(self.renamed.items()):
            out.append("net %s is not joined to the board's %s pin: its legs are on a strip of their own (%s)"
                       % (net, net, built))
        return out


def build(layout):
    """The circuit the breadboard really builds, as a ``Built``: each set of joined strips (``groups``) is one net,
    whatever the document says. A part with no leg on the breadboard is left out; a leg not placed is joined to
    nothing. A layout that matches the document, with every part placed and every join made, builds the document's
    circuit exactly: the same parts, in the same order, on the same nets, with the board's pins as they are now. So a
    program run on it gives the same answers, and one run on a wrongly built breadboard shows the real mistake (an
    LED whose leg is in the wrong column stays dark)."""
    from .circuit import Circuit                     # here, not at the top: circuit imports nothing of this
    doc = layout.circuit
    group = layout._group_of()
    board_nets = layout._board_nets() if doc.board is not None else set()
    order = {p.name: k for k, p in enumerate(doc.parts)}
    legs = sorted(layout.legs(), key=lambda leg: (order.get(leg[0], 0), doc[leg[0]].terminals.index(leg[1])))
    members = {}                                     # group -> [(part, terminal, hole, document net)]
    for leg in legs:
        members.setdefault(group[strip_of(leg[2])], []).append(leg)
    pins = {}                                        # group -> board nets whose pins are wired into it
    for strip, g in group.items():
        if strip[0] == "pin":
            pins.setdefault(g, []).append(strip[1])

    def where(g):
        return describe(strip_of(members[g][0][2])) if g in members else describe(sorted(
            (s for s, h in group.items() if h == g), key=str)[0])

    # each group's net: a pin's, else its first leg's (a board net's own name is kept for its pin)
    name, claims = {}, {}
    for g in list(members) + [g for g in pins if g not in members]:
        if g in pins:                                # two pins here: the one its legs' net names, else GND first
            mine = {leg[3] for leg in members.get(g, ())}
            name[g] = sorted(pins[g], key=lambda n: (n not in mine, n not in GROUND_NAMES, n))[0]
            continue
        net = members[g][0][3]
        if net in board_nets or (doc.board is not None and net in GROUND_NAMES):
            name[g] = "%s at %s" % (net, where(g))
        else:
            claims.setdefault(net, []).append(g)
    for net, gs in claims.items():
        keep = max(gs, key=lambda g: len(members[g])) if len(gs) > 1 else gs[0]
        for g in gs:
            name[g] = net if g == keep else "%s at %s" % (net, where(g))

    out = Built(None)
    nets_of = {}                                     # document net -> the built nets its legs are on
    for g, legs_here in members.items():
        doc_nets = sorted({leg[3] for leg in legs_here} | set(pins.get(g, ())), key=str)
        distinct = []
        for n in doc_nets:
            if not any(_same_net(n, m) for m in distinct):
                distinct.append(n)
        if len(distinct) > 1:                        # a join the document does not have: said once, here
            out.joined[name[g]] = distinct
            pinned = {n for n in pins.get(g, ()) if not _same_net(n, name[g])}
            stray = [leg for leg in legs_here if not _same_net(leg[3], name[g])]
            together = " and ".join(distinct)
            out.joined_at[name[g]] = (
                "wires join the board's %s and %s pins on the breadboard: a short (legs the document has on %s are "
                "on one net, %s)" % (name[g], " and ".join(sorted(pinned)), together, name[g]) if pinned else
                "in %s, the breadboard puts legs the document has on %s together, on one net (%s)"
                % (describe(strip_of(stray[0][2])), together, name[g]))
            continue
        for _part, _terminal, _hole, net in legs_here:
            nets_of.setdefault(net, set()).add(name[g])
    for net, built_nets in nets_of.items():
        if len(built_nets) > 1:                      # where each piece is, and whose legs it holds
            out.split[net] = ["%s (%s)" % (where(g), ", ".join(
                "%s %s" % (leg[0], leg[1]) for leg in members[g] if leg[3] == net))
                for g in members if name[g] in built_nets]
        elif next(iter(built_nets)).startswith("%s at " % net):   # a board net's legs, not wired to its pin
            out.renamed[net] = next(iter(built_nets))
    hole_net = {(leg[0], leg[1]): name[group[strip_of(leg[2])]] for leg in legs}

    data = doc.to_dict()
    kept = []
    for d in data["parts"]:
        placed = [t for t in d["nodes"] if (d["name"], t) in hole_net]
        if not placed:
            out.left_out.append(d["name"])
            continue
        for t in d["nodes"]:
            if (d["name"], t) in hole_net:
                d["nodes"][t] = hole_net[(d["name"], t)]
            else:
                d["nodes"][t] = "%s %s, off the breadboard" % (d["name"], t)
                out.off_board.append((d["name"], t))
        kept.append(d)
    data["parts"] = kept
    data["name"] = doc.name
    circuit = Circuit.from_dict(data)
    for g, nets in pins.items():                     # two of the board's nets joined on the breadboard: a short
        for k, extra in enumerate(sorted(n for n in nets if n != name[g])):
            circuit.add(P.Resistor("breadboard join %s-%s" % (name[g], extra), ohms=JOIN_OHMS,
                                   rating=P.Rating(source="a breadboard's strip and wires: not rated here")),
                        name[g], extra)
            out.joined.setdefault(name[g], sorted(set(nets), key=str))
            out.joined_at.setdefault(name[g], "wires join the board's %s pins on the breadboard: a short"
                                     % " and ".join(sorted(set(nets), key=str)))
    circuit.parts.sort(key=lambda p: order.get(p.name, len(order)))   # the document's order: the same equations
    circuit.time = doc.time
    for p in circuit.parts:                          # what each part holds now (a capacitor's charge)
        twin = order.get(p.name)
        if twin is not None and hasattr(p, "accept"):
            p.volts, p.amps = doc.parts[twin].volts, doc.parts[twin].amps
    circuit.revision += 1
    if circuit.board is not None:
        circuit.board._solve()
    circuit.built_from = layout
    out.circuit = circuit
    return out


# --- the drawing --------------------------------------------------------------------------------------------------
PITCH = 18.0                                 # px between holes (0.1 inch)
LEFT = 120.0                                 # room for the board's pins on the left
TOP = 84.0
ROW_Y = {"T+": 0, "T-": 1, **{r: 3 + k for k, r in enumerate(ROWS_TOP)},
         **{r: 9 + k for k, r in enumerate(ROWS_BOTTOM)}, "B+": 15, "B-": 16}
LED_RGB = {"red": (235, 50, 40), "orange": (255, 140, 20), "yellow": (250, 215, 30), "green": (60, 200, 70),
           "blue": (50, 110, 255), "white": (245, 245, 255)}      # as the bench's
WIRE_COLORS = ("#2e7d32", "#ef6c00", "#6a1b9a", "#00838f", "#5d4037", "#c2185b")


def hole_xy(hole):
    _strip, col, row = _parse(hole)
    return LEFT + (col - 1) * PITCH + PITCH, TOP + ROW_Y[row] * PITCH + PITCH


def _si(value, unit):
    """3 significant figures with a prefix: 2.07 V, 12.2 mA, 10 kΩ."""
    a = abs(value)
    if a < 1e-9:
        return "0 " + unit
    for scale, prefix in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ")):
        if a >= scale or scale == 1e-6:
            return "%.3g %s%s" % (value / scale, prefix, unit)


# --- what the SVG and the bench's breadboard pane both draw (FC-S-004b): one source, so they cannot disagree ---------
def body_xy(layout, name):
    """Where a placed part's body is drawn: over the middle of its placed legs. None if no leg is placed."""
    holes = layout.parts.get(name, {})
    pts = [hole_xy(h) for h in holes.values()]
    if not pts:
        return None
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def part_at(layout, x, y, reach=0.8 * PITCH):
    """The placed part whose body is nearest (x, y), within ``reach`` (drawing units), or None."""
    best, best_d = None, reach
    for name in layout.parts:
        xy = body_xy(layout, name)
        if xy is None or name not in {p.name for p in layout.circuit.parts}:
            continue
        d = ((xy[0] - x) ** 2 + (xy[1] - y) ** 2) ** 0.5
        if d <= best_d:
            best, best_d = name, d
    return best


def pin_ends(layout):
    """The board pins the wires use ("pin:D9" ...), in the order the wires first use them."""
    pins = []
    for a, b in layout.wires:
        for end in (a, b):
            if end.startswith(PIN) and end not in pins:
                pins.append(end)
    return pins


def pin_xy(k):
    """Where the k-th used board pin is drawn, in the board's strip left of the breadboard."""
    return 72.0, TOP + 34 + 22 * k


# The Uno (FC-S-004e): drawn at the breadboard's own scale (0.1 inch = PITCH) and turned a quarter clockwise, so its
# USB socket is at the top and its digital header faces the breadboard. Every header pin is where the R3 has it
# (uno_picture.pin_positions, the shield grid), so a wire to "pin:D9" lands on the real ~9 hole.
MM = PITCH / 2.54                               # drawing units a millimetre
UNO_X0 = LEFT - 2 * PITCH - 53.3 * MM           # where the board's bottom edge (y = 0 mm) is drawn
UNO_Y0 = TOP + 8 + 6.2 * MM                     # where its left edge (x = 0 mm, by the USB socket) is drawn
UNO_ORDER = ("power", "analog", "digital high", "digital low")   # where a net on several pins (GND) is wired


def uno_xy(x_mm, y_mm):
    """A point on the Uno (mm from its bottom-left corner, USB on the left, as uno_picture counts) in drawing units."""
    return UNO_X0 + y_mm * MM, UNO_Y0 + x_mm * MM


def _is_uno(layout):
    board = layout.circuit.board
    return board is not None and getattr(board, "TYPE", None) == "uno"


def board_picture(layout):
    """What to draw for the circuit's board, the same for the SVG and the bench: None with no board, else a dict:

    ``title``; ``outline`` (x, y, w, h); ``extras`` [(x, y, w, h, label)] (the Uno's USB socket and power jack);
    ``pins`` [(x, y, label, net, end)] with ``end`` the wire end ("pin:D9") when a wire uses that pin, else None.

    The Nano is a strip of the pins the wires use, in the order they first use them (its real pinout is a later
    story). The Uno is the R3 itself: every header pin where the board has it."""
    board = layout.circuit.board
    if board is None:
        return None
    used = pin_ends(layout)
    if not _is_uno(layout):
        pins = [(*pin_xy(k), end[len(PIN):], end[len(PIN):], end) for k, end in enumerate(used)]
        return {"title": board.TITLE, "outline": (16.0, TOP, 62.0, 22.0 * len(used) + 26), "extras": [],
                "pins": pins}
    from .board import header_net                 # here, not at the top: board imports circuit, as this does
    from .uno_picture import BOARD_MM, JACK_MM, USB_MM, pin_positions
    positions = pin_positions()
    wanted = {end[len(PIN):]: end for end in used}
    pins, taken = [], set()
    for header in UNO_ORDER:
        for label, x, y in positions[header]:
            net = header_net(label)
            end = wanted.get(net) if net not in taken else None
            if end is not None:
                taken.add(net)
            pins.append((*uno_xy(x, y), label, net, end))
    pins.sort(key=lambda p: (p[1], p[0]))
    w, h = BOARD_MM

    def rect(x, y, rw, rh, label):
        x0, y0 = uno_xy(x, y)
        return (x0, y0, rh * MM, rw * MM, label)

    x0, y0 = uno_xy(0, 0)
    return {"title": "Uno R3, turned: USB at the top", "outline": (x0, y0, h * MM, w * MM),
            "extras": [rect(*USB_MM, "USB"), rect(*JACK_MM, "power jack")], "pins": pins}


def board_pin_xy(layout):
    """{wire end: (x, y)} for every board pin a wire uses."""
    picture = board_picture(layout)
    return {} if picture is None else {end: (x, y) for x, y, _l, _n, end in picture["pins"] if end}


def end_xy(layout, end):
    """Where a wire's end is drawn: its hole, or its board pin."""
    if end.startswith(PIN):
        return board_pin_xy(layout)[end]
    return hole_xy(end)


def bounds(layout):
    """(x_min, y_min, x_max, y_max) of the board and the breadboard, in drawing units (the Uno lies left of x = 0)."""
    x_min, y_min = 0.0, 0.0
    x_max, y_max = LEFT + (COLUMNS + 1) * PITCH, TOP + 18 * PITCH
    picture = board_picture(layout)
    if picture is not None:
        x, y, w, h = picture["outline"]
        for ex, ey, ew, eh, _label in picture["extras"]:
            y = min(y, ey)
        x_min, y_max = min(x_min, x - 16), max(y_max, y + h + 8, picture["outline"][1] + h)
    return x_min, y_min, x_max, y_max


def glow_of(part, sol):
    """An LED's glow, 0 to 1: its brightness (current over rated current), as the bench's cards glow."""
    return min(1.0, max(0.0, part.brightness(sol)))


def meters(layout, sol):
    """The voltmeter panel: for each joined set in use, (net, volts from GND, where it is on the breadboard)."""
    group = layout._group_of()
    seen, out = set(), []
    for _name, _terminal, hole, net in sorted(layout.legs(), key=lambda x: hole_xy(x[2])):
        g = group[strip_of(hole)]
        if net is None or g in seen:
            continue
        seen.add(g)
        places = sorted({describe(st) for st, gg in group.items() if gg == g}, key=_place_order)
        out.append((net, sol.v(net), places))
    return out


def channel_labels(layout):
    """(x, y, net) for each column strip in use: the net's name in the centre channel beside it."""
    group = layout._group_of()
    net_of = {}
    for _name, _terminal, hole, net in layout.legs():
        if net is not None:
            net_of.setdefault(group[strip_of(hole)], net)
    out = []
    for st, g in sorted(group.items(), key=lambda item: str(item[0])):
        if st[0] == "column" and g in net_of:
            hx, _ = hole_xy("a%d" % st[1])
            out.append((hx, TOP + (8.9 if st[2] == "top" else 9.75) * PITCH + PITCH, net_of[g]))
    return out


def led_lines(layout, sol):
    """"LED1: 11.8 mA, 59% of rated" for each LED on the breadboard."""
    out = []
    for p in layout.circuit.parts:
        if isinstance(p, P.LED) and p.name in layout.parts:
            amps = P.report(p, sol)["amps"]
            out.append("%s: %s, %d%% of rated" % (p.name, _si(amps, "A"), round(100 * amps / p.rating.max_current)))
    return out


def status(layout, solved=False):
    """What is left to do, in words, or that nothing is."""
    notes = []
    if layout.unplaced():
        notes.append("Not placed yet: " + ", ".join(layout.unplaced()) + ".")
    for net, places in layout.gaps():
        notes.append("Net %s is in more than one place not yet joined: %s." % (net, "; ".join(places)))
    if not notes:
        notes.append("Every part placed and every join made." + (" Volts from GND, as solved." if solved else ""))
    return notes


def svg(layout, result=None, title=None):
    """The breadboard with its parts, wires and the board's pins. With a solved ``result`` (``circuit.solve()`` or a
    board's ``result``), each LED glows as on the bench (its brightness: current over rated current) and each strip in
    use is labelled with its voltage, as a voltmeter from GND would read it. Refuses a layout that does not check."""
    layout.check()
    sol = result.solution if result is not None and getattr(result, "ok", False) else None
    x_min, _y_min, x_max, y_max = bounds(layout)
    width = x_max - x_min + PITCH + 230
    out = [f'<text x="{x_min + 16:.0f}" y="26" font-size="16" fill="#222">'
           f'{escape(title or layout.name + ": on a breadboard")}</text>']
    # the board: body, channel, rails, holes
    x0, y0 = LEFT, TOP
    bw, bh = (COLUMNS + 1) * PITCH, 18 * PITCH
    out.append(f'<rect x="{x0:.0f}" y="{y0:.0f}" width="{bw:.0f}" height="{bh:.0f}" rx="8" fill="#f4f1ea" '
               f'stroke="#c9c2b2"/>')
    out.append(f'<rect x="{x0:.0f}" y="{y0 + 8.6 * PITCH:.0f}" width="{bw:.0f}" height="{0.8 * PITCH:.0f}" '
               f'fill="#e2ddd1"/>')
    for rail, colour in (("T+", "#d32f2f"), ("T-", "#1565c0"), ("B+", "#d32f2f"), ("B-", "#1565c0")):
        y = TOP + ROW_Y[rail] * PITCH + PITCH + (-0.55 if rail in ("T+", "B+") else 0.55) * PITCH
        out.append(f'<line x1="{x0 + 6:.0f}" y1="{y:.1f}" x2="{x0 + bw - 6:.0f}" y2="{y:.1f}" stroke="{colour}" '
                   f'stroke-width="1.5"/>')
        out.append(f'<text x="{x0 - 6:.0f}" y="{y + 4:.1f}" font-size="10" text-anchor="end" fill="{colour}">'
                   f'{rail[1]}</text>')
    for row in list(ROW_Y):
        for col in range(1, COLUMNS + 1):
            hx, hy = hole_xy("%s%d" % (row, col))
            out.append(f'<rect x="{hx - 2.5:.1f}" y="{hy - 2.5:.1f}" width="5" height="5" fill="#9a9384"/>')
    for col in (1, 5, 10, 15, 20, 25, 30):
        hx, _ = hole_xy("a%d" % col)
        out.append(f'<text x="{hx:.1f}" y="{TOP + 3.35 * PITCH:.1f}" font-size="8" text-anchor="middle" '
                   f'fill="#777">{col}</text>')
    for row in ROWS_TOP + ROWS_BOTTOM:
        _, hy = hole_xy(row + "1")
        out.append(f'<text x="{x0 + 6:.0f}" y="{hy + 3:.1f}" font-size="8" fill="#777">{row}</text>')

    # the board: the Nano as a strip of the pins the wires use; the Uno with every header pin where the R3 has it
    picture = board_picture(layout)
    if picture is not None:
        x, y, w, h = picture["outline"]
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="6" fill="#1b7f8e"/>')
        for ex, ey, ew, eh, label in picture["extras"]:
            out.append(f'<rect x="{ex:.1f}" y="{ey:.1f}" width="{ew:.1f}" height="{eh:.1f}" fill="#c9ced2" '
                       f'stroke="#7a8288"/><text x="{ex + ew / 2:.1f}" y="{ey + eh / 2 + 4:.1f}" font-size="9" '
                       f'text-anchor="middle" fill="#333">{escape(label)}</text>')
        ty = y + 16 if not _is_uno(layout) else y + h - 12            # the Uno's USB socket is at its top
        out.append(f'<text x="{x + w / 2:.1f}" y="{ty:.1f}" font-size="11" fill="white" text-anchor="middle">'
                   f'{escape(picture["title"])}</text>')
        uno = _is_uno(layout)
        for px, py, label, _net, end in picture["pins"]:
            fill = "#ffd400" if end else "#111"
            out.append(f'<rect x="{px - 4:.1f}" y="{py - 4:.1f}" width="8" height="8" fill="{fill}"/>')
            if end or uno:
                right = uno and px > x + w / 2           # the digital header: labels inside, to its left
                tx = px - 8 if (right or not uno) else px + 8
                anchor = "end" if (right or not uno) else "start"
                out.append(f'<text x="{tx:.1f}" y="{py + 3:.1f}" font-size="{10 if end else 7}" fill="white" '
                           f'text-anchor="{anchor}">{escape(label)}</text>')
    pin_at = board_pin_xy(layout)

    # wires
    for k, (a, b) in enumerate(layout.wires):
        (ax, ay), (bx, by) = [pin_at[e] if e.startswith(PIN) else hole_xy(e) for e in (a, b)]
        colour = WIRE_COLORS[k % len(WIRE_COLORS)]
        lift = -0.45 * PITCH if not (a.startswith(PIN) or b.startswith(PIN)) else 0
        mid = f"{(ax + bx) / 2:.1f},{min(ay, by) + lift:.1f}"
        out.append(f'<path d="M{ax:.1f},{ay:.1f} Q{mid} {bx:.1f},{by:.1f}" fill="none" stroke="{colour}" '
                   f'stroke-width="3" stroke-linecap="round" opacity="0.9"/>')

    # parts: legs from each hole to the body, the body over the middle of its legs
    for name, holes in layout.parts.items():
        part = layout.circuit[name]
        pts = [hole_xy(holes[t]) for t in part.terminals if t in holes]
        if not pts:
            continue
        cx, cy = body_xy(layout, name)
        for px, py in pts:
            out.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{cx:.1f}" y2="{cy:.1f}" stroke="#8d8d8d" '
                       f'stroke-width="1.6"/>')
        out.extend(_body(part, cx, cy, sol))

    # meters: one voltmeter reading (from GND) for each joined set in use, in a panel on the right, and the net's
    # name in the centre channel under (or over) each column strip it is on
    panel_bottom = 0
    if sol is not None:
        for hx, hy, net in channel_labels(layout):
            out.append(f'<text x="{hx:.1f}" y="{hy:.1f}" font-size="7" text-anchor="middle" fill="#6b5f45">'
                       f'{escape(net)}</text>')
        px = LEFT + bw + 24
        out.append(f'<text x="{px:.0f}" y="{TOP + 12:.0f}" font-size="12" fill="#222">Voltmeter, from GND</text>')
        y = TOP + 32
        for net, volts, places in meters(layout, sol):
            out.append(f'<rect x="{px:.0f}" y="{y - 12:.0f}" width="96" height="17" rx="3" fill="#222"/>'
                       f'<text x="{px + 6:.0f}" y="{y + 1:.0f}" font-size="11" fill="#9ff59f" '
                       f'font-family="Menlo, monospace">{escape(net)} {escape(_si(volts, "V"))}</text>')
            for k, place in enumerate(places[:3]):
                out.append(f'<text x="{px + 4:.0f}" y="{y + 16 + 11 * k:.0f}" font-size="9" fill="#666">'
                           f'{escape(place)}</text>')
            y += 26 + 11 * min(len(places), 3)
        for line in led_lines(layout, sol):
            out.append(f'<text x="{px:.0f}" y="{y + 4:.0f}" font-size="11" fill="#222">{escape(line)}</text>')
            y += 16
        panel_bottom = y

    height = y_max + 70
    notes = status(layout, sol is not None)
    for k, line in enumerate(notes):
        out.append(f'<text x="{x_min + 16:.0f}" y="{y_max + 30 + 16 * k:.0f}" font-size="11" fill="#555">'
                   f'{escape(line)}</text>')
    height = max(height + 16 * len(notes), panel_bottom + 20)
    head = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
            f'viewBox="{x_min:.0f} 0 {width:.0f} {height:.0f}" font-family="Helvetica, Arial, sans-serif">',
            f'<rect x="{x_min:.0f}" width="{width:.0f}" height="{height:.0f}" fill="white"/>']
    return "\n".join(head + out + ["</svg>"])


def _place_order(text):
    return (0 if text.startswith("the board") else 1 if "rail" in text else 2, text)


def _body(part, cx, cy, sol):
    """A part's body, as a small picture at (cx, cy): enough to tell which part is which."""
    label = escape(part.name)
    out = []
    if isinstance(part, P.LED):
        rgb = LED_RGB.get(part.color, (235, 50, 40))
        if sol is not None:
            glow = glow_of(part, sol)
            for k in range(4, 0, -1):
                alpha = glow * (0.18 + 0.2 * (4 - k))
                out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{(14 + 9 * k * (0.4 + glow)) / 2:.1f}" '
                           f'fill="rgb{rgb}" opacity="{alpha:.3f}"/>')
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="7" fill="rgb{rgb}" stroke="#555"/>')
    elif isinstance(part, P.Resistor):
        out.append(f'<rect x="{cx - 13:.1f}" y="{cy - 4.5:.1f}" width="26" height="9" rx="4" fill="#d8b98a" '
                   f'stroke="#8a6d45"/>')
        label += " " + escape(_si(part.ohms, "Ω"))
    elif isinstance(part, P.Potentiometer):
        out.append(f'<rect x="{cx - 16:.1f}" y="{cy - 12:.1f}" width="32" height="20" rx="3" fill="#1e5aa8"/>'
                   f'<circle cx="{cx:.1f}" cy="{cy - 2:.1f}" r="7" fill="#e8e8e8" stroke="#555"/>')
    elif isinstance(part, P.LightSensor):
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="8" fill="#f2e3b3" stroke="#8a6d45"/>'
                   f'<path d="M{cx - 5:.1f},{cy - 3:.1f} h3 v6 h3 v-6 h3" fill="none" stroke="#b5452b"/>')
    elif isinstance(part, P.VoltageSource):
        out.append(f'<rect x="{cx - 20:.1f}" y="{cy - 30:.1f}" width="40" height="22" rx="3" fill="#333"/>'
                   f'<text x="{cx:.1f}" y="{cy - 15:.1f}" font-size="10" fill="white" text-anchor="middle">'
                   f'{escape(_si(part.volts, "V"))}</text>')
    else:
        out.append(f'<rect x="{cx - 12:.1f}" y="{cy - 8:.1f}" width="24" height="16" rx="3" fill="#777"/>')
    out.append(f'<text x="{cx:.1f}" y="{cy - 12:.1f}" font-size="10" text-anchor="middle" fill="#222">'
               f'{label}</text>')
    return out
