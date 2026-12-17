"""Lay out on a breadboard every lesson example that has no hand-made layout yet (FC-S-004e, for the lessons that
reached main after it was written).

For each example it runs the example, keeps the biggest circuit it built, writes that circuit's document to
examples/breadboard/NAME.json and a layout beside it, NAME.breadboard.json, made by rule, not by hand:

- each net gets a strip of its own (a column's five holes, a–e or f–j); a net with more legs than a strip holds goes
  on in the next strip, joined by a wire;
- GND goes on the top − rail, 5 V on the top +, 3.3 V on the bottom + (the bottom − joined to the top −);
- a net that is one of the board's pins gets a wire from that pin.

So every layout passes ``check()``, places every part and makes every join; it is tidy enough to read, not a picture
of how a person would build it. Hand-made layouts (lessons 1 to 13) are never touched.

    python tools/make_breadboard_layouts.py            # every example without a layout
    python tools/make_breadboard_layouts.py 23_motor   # just these
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import runpy
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from funground_circuits import breadboard as BB      # noqa: E402
from funground_circuits import circuit as C          # noqa: E402
from funground_circuits.solver import GROUND_NAMES   # noqa: E402

EXAMPLES = ROOT / "examples"
FOLDER = EXAMPLES / "breadboard"
RAIL_OF = {"GND": "T-", "5V": "T+", "3V3": "B+"}


def circuits_of(example):
    """The circuits an example builds, in the order it builds them (it runs headless, its output thrown away)."""
    made = []
    original = C.Circuit.__init__

    def keep(self, *args, **kw):
        original(self, *args, **kw)
        made.append(self)

    C.Circuit.__init__ = keep
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ["FUNGROUND_HEADLESS"] = "1"
    try:
        try:
            import funground
            from funground import api
            namespace = {"__name__": "__sketch__", "__file__": str(example)}
            saved = funground.run
            funground.run = lambda **_: api.active_sketch().run_namespace(namespace, fps=1000, max_frames=5)
        except ImportError:
            funground, saved, namespace = None, None, None
        cwd = os.getcwd()
        scratch = tempfile.TemporaryDirectory()             # an example may save a file where it runs
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                os.chdir(scratch.name)
                if namespace is not None and "funground" in example.read_text(encoding="utf-8"):
                    exec(compile(example.read_text(encoding="utf-8"), str(example), "exec"), namespace)
                else:
                    runpy.run_path(str(example), run_name="__main__")
            except SystemExit:
                pass
            finally:
                os.chdir(cwd)
                scratch.cleanup()
                if funground is not None:
                    funground.run = saved
    finally:
        C.Circuit.__init__ = original
    return made


def lesson_circuit(example):
    """The example's circuit: the biggest it built (the first of the biggest), as a document."""
    made = [c for c in circuits_of(example) if [p for p in c.parts if not getattr(p, "board_part", False)]]
    if not made:
        return None
    best = max(made, key=lambda c: len([p for p in c.parts if not getattr(p, "board_part", False)]))
    return best.to_dict()


def _net(net):
    return "GND" if net in GROUND_NAMES else net


def lay_out(circuit):
    """A layout of ``circuit`` by the rule in this file's docstring."""
    layout = BB.Layout(circuit)
    board_nets = layout._board_nets()
    legs = {}                                            # net -> [(part, terminal)]
    for p in circuit.parts:
        if getattr(p, "board_part", False):
            continue
        for terminal, net in zip(p.terminals, p.nodes):
            legs.setdefault(_net(net), []).append((p.name, terminal))
    holes = {}                                           # part -> {terminal: hole}
    wires = []
    rails = {net: RAIL_OF[net] for net in legs if net in RAIL_OF}
    if circuit.board is not None:                        # the board's supplies on their rails, used or not
        rails.setdefault("GND", "T-")
        rails.setdefault("5V", "T+")
    used = {r: 1 for r in ("T+", "T-", "B+", "B-")}      # column 1 of each rail is for the board's wire

    def rail_hole(rail):
        used[rail] += 1
        if used[rail] > BB.COLUMNS:
            raise BB.PlacementError("the %s rail is full" % rail)
        return "%s%d" % (rail, used[rail])

    for net, rail in rails.items():
        for name, terminal in legs.get(net, []):
            holes.setdefault(name, {})[terminal] = rail_hole(rail)
        if circuit.board is not None and net in board_nets:
            wires.append(("pin:" + net, "%s1" % rail))
    if "B+" in rails.values() or any(h.startswith("B-") for v in holes.values() for h in v.values()):
        wires.append(("T-%d" % BB.COLUMNS, "B-%d" % BB.COLUMNS))
    strips = [(col, rows) for rows in (BB.ROWS_TOP, BB.ROWS_BOTTOM) for col in range(1, BB.COLUMNS + 1)]
    free = iter(strips)
    for net in sorted((n for n in legs if n not in rails), key=lambda n: (-len(legs[n]), n)):
        ends = list(legs[net])
        if circuit.board is not None and net in board_nets:
            ends.insert(0, "pin")
        before = None                                    # the last strip's hole a chain wire leaves from
        while ends:
            try:
                col, rows = next(free)
            except StopIteration:
                raise BB.PlacementError("%s needs more than a half-size breadboard's 60 strips" % circuit.name)
            room = list(rows)
            if before is not None:
                hole = "%s%d" % (room.pop(0), col)
                wires.append((before, hole))
            last = len(ends) <= len(room)
            take = ends[:len(room) if last else len(room) - 1]
            ends = ends[len(take):]
            for end in take:
                hole = "%s%d" % (room.pop(0), col)
                if end == "pin":
                    wires.append(("pin:" + net, hole))
                else:
                    holes.setdefault(end[0], {})[end[1]] = hole
            before = None if last else "%s%d" % (room.pop(0), col)
    for name, by_terminal in holes.items():
        layout.place(name, **by_terminal)
    for a, b in wires:
        layout.wire(a, b)
    return layout.check()


def main(stems=None):
    done = {p.name.replace(".breadboard.json", "") for p in FOLDER.glob("*.breadboard.json")}
    examples = sorted(EXAMPLES.glob("[0-9]*.py"))
    for example in examples:
        stem = example.stem
        if (stems and stem not in stems) or (not stems and stem in done):
            continue
        document = lesson_circuit(example)
        if document is None:
            print("%s: no circuit" % stem)
            continue
        circuit = C.Circuit.from_dict(document)
        layout = lay_out(circuit)
        (FOLDER / (stem + ".json")).write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n",
                                               encoding="utf-8")
        layout.save(str(FOLDER / (stem + ".breadboard.json")))
        print("%s: %d parts, %d wires" % (stem, len(layout.parts), len(layout.wires)))


if __name__ == "__main__":
    main(sys.argv[1:] or None)
