"""The bench: a circuit drawn with funground, live. Every part is a card with its meters; LEDs glow with their
computed current; switches click, buttons press, knobs and light sensors slide; a scope draws voltages over time.

    import funground as f
    import funground_circuits as circuits

    c = circuits.Circuit("night light")
    nano = circuits.Nano(c)
    ...
    bench = circuits.Bench(nano, scope=["A0"])

    def setup():
        f.size(960, 600)

    def draw():
        bench.update()        # the circuit's time moves on by f.delta_time; the mouse works the controls
        bench.draw()

    f.run()

The bench only draws and reads the mouse; every number on it comes from the solver. Space pauses the circuit's time.

Instruments (docs/developer/Instruments.md): an arrow under each part shows which way its current flows (A hides the
arrows); ``voltmeter=("a", "GND")`` adds a voltmeter card whose leads move to the next net when clicked; pointing at
the scope reads every trace at that moment, and a click there leaves a marker to measure time and volts from.

Breadboard (FC-S-004b, docs/reference/Breadboard.md): ``breadboard=layout`` (a ``breadboard.Layout`` of this circuit)
draws the parts where they sit on a breadboard instead of as cards, from the same live answer: LEDs glow by the cards'
formula and a voltmeter panel reads every row in use, each frame. Point at a part on the breadboard and its card, with
its meters and controls, appears under the board. B switches between the breadboard and the cards.
"""
from __future__ import annotations

import math

import funground as f

from . import breadboard as BB
from . import parts as P
from .board import Nano, Pin, Supply
from .circuit import _si
from .instruments import BOARD, Voltmeter, flow, ground_first
from .scope import Scope

CARD_W, CARD_H, GAP = 196, 124, 12
PAPER = (250, 247, 240)
INK = (40, 44, 52)
FAINT = (140, 140, 140)
FLOW = (214, 120, 20)                                   # the current arrows: amber, apart from ink and the problems
TRACE_COLORS = ["#E4572E", "#2E86AB", "#76B041", "#F2A541", "#8E44AD", "#17BEBB"]
LED_COLORS = {"red": (235, 50, 40), "orange": (255, 140, 20), "yellow": (250, 215, 30), "green": (60, 200, 70),
              "blue": (50, 110, 255), "white": (245, 245, 255)}
PROBLEM_COLORS = {"over_rating": (210, 40, 40), "short": (210, 40, 40), "no_ground": (210, 40, 40),
                  "open": (225, 150, 20), "floating": (225, 150, 20), "reversed": (225, 150, 20)}


class Bench:
    """Draws ``source`` (a Nano or a Circuit) as cards and a scope, and lets the mouse work its controls."""

    def __init__(self, source, scope=(), scope_seconds=5.0, x=0, y=0, columns=3, title=None, voltmeter=None,
                 clock=None, breadboard=None):
        self.nano = source if isinstance(source, Nano) else None
        self.circuit = source.circuit if self.nano else source
        self.scope = Scope(scope, scope_seconds) if scope else None
        self.x, self.y, self.columns = x, y, columns
        self.title = title or self.circuit.name
        self.voltmeter = Voltmeter(*voltmeter) if voltmeter else None
        self.arrows = True                              # A shows or hides which way each current flows
        self.cursor = None                              # the circuit time the mouse points at on the scope
        self.marker = None                              # a circuit time clicked on the scope, to measure from
        self._scope_box = None
        self._was_arrows_key = False
        self._paused = False
        self.frame_seconds = None                       # None: real time (f.delta_time); a number: that much a frame
        self.hover = None
        self._dragging = None
        self._was_pressed = False
        self._was_space = False
        self.result = self.nano.result if self.nano else self.circuit.solve()
        # The breadboard view (FC-S-004b): positions from a layout kept beside the document; nothing in the circuit
        # changes. B switches views; the part last pointed at on the breadboard shows its card under the board.
        if breadboard is not None:
            if breadboard.circuit is not self.circuit:
                raise ValueError("the breadboard layout is for circuit %r, not this bench's %r"
                                 % (breadboard.circuit.name, self.circuit.name))
            breadboard.check()
        self.breadboard = breadboard
        self.view = "breadboard" if breadboard is not None else "cards"
        self.selected = None
        self._was_view_key = False
        # The shared simulation clock (FC-S-017, ADR-P2), if one is given: it decides how many fixed steps run each
        # frame, and the bench's circuit is one of its domains. Without one, the bench moves on by each frame's time.
        self.clock = clock
        self.domain = None
        if clock is not None:
            from .domain import CircuitDomain
            self.domain = CircuitDomain(self.nano or self.circuit, on_step=self._stepped)
            clock.add(self.domain)

    # --- which parts get a card ----------------------------------------------------------------------------------
    def cards(self):
        """Your parts first, then the pins they use, then the board's own light; the voltmeter, if any, last."""
        parts = [p for p in self.circuit.parts if not (isinstance(p, Supply) or p.name == "L resistor")]
        mine = [p for p in parts if not getattr(p, "board_part", False)]
        pins = sorted((p for p in parts if _is_pin(p)), key=lambda p: (p.nodes[0][0], int(p.nodes[0][1:])))
        board = [p for p in parts if getattr(p, "board_part", False) and not _is_pin(p)]
        return mine + pins + board + ([self.voltmeter] if self.voltmeter else [])

    def meter_nets(self):
        """The nets a voltmeter lead can move to: ground first, then every net a card's part touches."""
        nets = ["GND"]
        for p in self.cards():
            for n in getattr(p, "nodes", ()):
                if n not in nets:
                    nets.append(n)
        return ground_first(nets)

    def shown(self):
        """The cards on screen, with their boxes: every card in the cards view; on the breadboard, the selected
        part's card and the voltmeter's, under the board."""
        if self.view != "breadboard":
            return [(p, self._card_box(k)) for k, p in enumerate(self.cards())]
        x, y = self.x + 16, self._pane_bottom() + 10
        out = []
        if self.selected is not None:
            out.append((self.selected, (x, y, CARD_W, CARD_H)))
        if self.voltmeter:
            out.append((self.voltmeter, (x + CARD_W + GAP, y, CARD_W, CARD_H)))
        return out

    def _card_box(self, k):
        col, row = k % self.columns, k // self.columns
        return (self.x + 16 + col * (CARD_W + GAP), self.y + 56 + row * (CARD_H + GAP), CARD_W, CARD_H)

    # --- time and the mouse ----------------------------------------------------------------------------------------
    def update(self, seconds=None):
        """Work the controls with the mouse, then move the circuit on by ``seconds`` (default: the last frame's)."""
        self._mouse()
        space = f.key_down(" ")
        if space and not self._was_space:
            self.paused = not self.paused               # with a clock, this pauses or resumes the clock itself
        self._was_space = space
        arrows_key = f.key_down("a")
        if arrows_key and not self._was_arrows_key:
            self.arrows = not self.arrows
        self._was_arrows_key = arrows_key
        view_key = f.key_down("b")
        if view_key and not self._was_view_key and self.breadboard is not None:
            self.view = "cards" if self.view == "breadboard" else "breadboard"
        self._was_view_key = view_key
        if self.clock is not None:
            return self._tick(seconds)
        if self.paused:
            return self.result
        dt = seconds if seconds is not None else self.frame_seconds if self.frame_seconds else f.delta_time
        dt = min(max(dt, 0.0), 0.1)                     # a long pause (a window dragged) is not a long jump
        if self.nano:
            self.nano.advance(dt) if dt > 0 else self.nano.now()
            self.result = self.nano.result
        else:
            self.result = self.circuit.run(dt) if dt > 0 else self.circuit.solve()
        if self.scope:
            self.scope.sample(self.result)
        return self.result

    @property
    def paused(self):
        """Whether the circuit's time stands still. With a clock it is the clock's own state: the clock is shared, so
        physics or a step button may pause it too, and the bench shows what the clock does."""
        return self.clock.paused if self.clock is not None else self._paused

    @paused.setter
    def paused(self, value):
        if self.clock is None:
            self._paused = bool(value)
        elif value != self.clock.paused:
            self.clock.pause() if value else self.clock.resume()

    def _tick(self, seconds):
        """With the shared clock: the frame's time goes to the clock, which runs 0 to 8 fixed steps of the circuit
        (ADR-P2 § 2). Meters show the last step's values; the scope has sampled every step on the way."""
        dt = seconds if seconds is not None else self.frame_seconds if self.frame_seconds else f.delta_time
        self.clock.tick(max(dt, 0.0))                   # the clock caps a long frame, and says what it dropped
        self.result = self.domain.result
        return self.result

    def step(self):
        """One step of the shared clock, paused or not (ADR-P2 § 3): the bench's step button."""
        if self.clock is None:
            raise ValueError("step() needs the shared clock: give the bench one, Bench(..., clock=clock)")
        self.clock.step()
        self.result = self.domain.result
        return self.result

    def _stepped(self, result):
        if self.scope:
            self.scope.sample(result)

    def _mouse(self):
        mx, my, pressed = f.mouse_x, f.mouse_y, f.is_mouse_pressed
        clicked = pressed and not self._was_pressed
        self._was_pressed = pressed
        self.hover = None
        if self.view == "breadboard":
            name = self._pane_part_at(mx, my)
            if name is not None:
                self.hover = self.selected = self.circuit[name]
                p = self.hover
                if isinstance(p, P.Switch):                # a switch works on the breadboard too
                    if p.momentary:
                        p.closed = pressed
                    elif clicked:
                        p.closed = not p.closed
        for p, (x, y, w, h) in self.shown():
            if x <= mx <= x + w and y <= my <= y + h:
                self.hover = p
                slider = y + h - 18 <= my <= y + h - 2
                if isinstance(p, Voltmeter):
                    if clicked:                         # the left half moves the plus lead, the right half the minus
                        p.move("plus" if mx < x + w / 2 else "minus", self.meter_nets())
                elif isinstance(p, P.Switch):
                    if p.momentary:
                        p.closed = pressed
                    elif clicked:
                        p.closed = not p.closed
                elif isinstance(p, (P.Potentiometer, P.LightSensor)) and clicked and slider:
                    self._dragging = (p, x, w)
        self._scope_mouse(mx, my, clicked)
        for p in self.cards():                          # a button let go of outside its card opens again
            if isinstance(p, P.Switch) and p.momentary and p is not self.hover:
                p.closed = False
        if self._dragging:
            if not pressed:
                self._dragging = None
            else:
                p, x, w = self._dragging
                t = min(1.0, max(0.0, (mx - x - 10) / (w - 20)))
                if isinstance(p, P.Potentiometer):
                    p.turn = round(t, 3)
                else:
                    p.lux = round(10 ** (t * 4), 1)          # 1 to 10,000 lux, on a log scale

    def _scope_mouse(self, mx, my, clicked):
        """Pointing at the scope sets the cursor's time; a click there leaves the marker (or takes it away)."""
        self.cursor = None
        if not self.scope or not self._scope_box or self.scope.last_time is None:
            return
        x, y, w, h = self._scope_box
        if not (x + 8 <= mx <= x + w - 8 and y <= my <= y + h):
            return
        self.cursor = self.scope.last_time - self.scope.seconds * (1 - (mx - x - 8) / (w - 16))
        if clicked:
            self.marker = None if self.marker is not None else self.cursor

    # --- drawing -------------------------------------------------------------------------------------------------
    def draw(self):
        f.push()
        f.background(*PAPER)
        f.text_style("normal")
        self._title()
        if self.view == "breadboard":
            self._breadboard_pane()
        for p, box in self.shown():
            self._card(p, *box)
        right = self.x + 16 + self.columns * (CARD_W + GAP) + 8
        if self.scope:
            self._scope(right, self.y + 56, f.width - right - 16, 220)
            self._notes(right, self.y + 290, f.width - right - 16)
        else:
            self._notes(right, self.y + 56, f.width - right - 16)
        f.pop()

    # --- the breadboard pane (FC-S-004b) --------------------------------------------------------------------------
    # breadboard.py's drawing units (those of its SVG), scaled to fit the cards' width, and shifted to the bench's
    # corner. The SVG and this pane share body_xy, glow_of, meters, channel_labels and led_lines, so they agree.
    def _pane_bounds(self):
        if getattr(self, "_bounds_key", None) != (self.breadboard.circuit.revision, tuple(self.breadboard.wires)):
            self._bounds_key = (self.breadboard.circuit.revision, tuple(self.breadboard.wires))
            self._bounds = BB.bounds(self.breadboard)
        return self._bounds

    def _pane_scale(self):
        x_min, _y, x_max, _y_max = self._pane_bounds()
        return (self.columns * (CARD_W + GAP) - GAP) / (x_max - x_min)

    def _pane_xy(self, x, y):
        k, x_min = self._pane_scale(), self._pane_bounds()[0]
        return self.x + 16 + (x - x_min) * k, self.y + 56 + (y - BB.TOP + 6) * k

    def _pane_bottom(self):
        return self._pane_xy(0, self._pane_bounds()[3])[1]

    def _pane_part_at(self, mx, my):
        """The part whose body is under the mouse on the breadboard, or None."""
        k, x_min = self._pane_scale(), self._pane_bounds()[0]
        x = (mx - self.x - 16) / k + x_min
        y = (my - self.y - 56) / k + BB.TOP - 6
        return BB.part_at(self.breadboard, x, y)

    def _breadboard_pane(self):
        layout, k = self.breadboard, self._pane_scale()
        xy = self._pane_xy
        sol = self.result.solution if self.result is not None and self.result.ok else None
        # the board: body, centre channel, rails, holes
        x0, y0 = xy(BB.LEFT, BB.TOP)
        x1, y1 = xy(BB.LEFT + (BB.COLUMNS + 1) * BB.PITCH, BB.TOP + 18 * BB.PITCH)
        f.stroke(201, 194, 178)
        f.stroke_width(1)
        f.fill(244, 241, 234)
        f.rect(x0, y0, x1 - x0, y1 - y0, 8)
        f.no_stroke()
        f.fill(226, 221, 209)
        f.rect(x0, xy(0, BB.TOP + 8.6 * BB.PITCH)[1], x1 - x0, 0.8 * BB.PITCH * k)
        for rail in BB.RAILS:
            ry = xy(0, BB.hole_xy(rail + "1")[1] + (-0.55 if rail[1] == "+" else 0.55) * BB.PITCH)[1]
            f.stroke(*((211, 47, 47) if rail[1] == "+" else (21, 101, 192)))
            f.line(x0 + 6, ry, x1 - 6, ry)
        f.no_stroke()
        f.fill(154, 147, 132)
        for row in BB.ROW_Y:
            for col in range(1, BB.COLUMNS + 1):
                hx, hy = xy(*BB.hole_xy("%s%d" % (row, col)))
                f.rect(hx - 2, hy - 2, 4, 4)
        f.text_size(9)
        f.fill(*FAINT)
        for col in (1, 10, 20, 30):
            hx, hy = xy(*BB.hole_xy("a%d" % col))
            f.text_align("center", "baseline")
            f.text(str(col), hx, hy - 6)
        f.text_align("left", "baseline")
        # the board (the Nano as a strip of the pins the wires use; the Uno with every header pin where the R3 has
        # it), then the wires
        picture = BB.board_picture(layout)
        if picture is not None:
            bx, by, bw, bh = picture["outline"]
            px, py = xy(bx, by)
            f.no_stroke()
            f.fill(27, 127, 142)
            f.rect(px, py, bw * k, bh * k, 6)
            for ex, ey, ew, eh, _label in picture["extras"]:
                f.fill(201, 206, 210)
                f.rect(*xy(ex, ey), ew * k, eh * k)
            f.fill(255, 255, 255)
            f.text_size(11)
            f.text(self.nano.TITLE if self.nano else "board", px + 8, py + bh * k - 8 if picture["extras"] else py + 14)
            for ex, ey, label, _net, end in picture["pins"]:
                ex, ey = xy(ex, ey)
                f.fill(*((255, 212, 0) if end else (17, 17, 17)))
                f.rect(ex - 3, ey - 3, 6, 6)
                if end:
                    f.fill(255, 255, 255)
                    f.text_size(10)
                    left = not picture["extras"] or ex > px + bw * k / 2
                    f.text_align("right" if left else "left", "center")
                    f.text(label, ex - 7 if left else ex + 7, ey)
                    f.text_align("left", "baseline")
        colours = [(46, 125, 50), (239, 108, 0), (106, 27, 154), (0, 131, 143), (93, 64, 55), (194, 24, 91)]
        f.stroke_width(3)
        for n, (a, b) in enumerate(layout.wires):
            (ax, ay), (bx, by) = xy(*BB.end_xy(layout, a)), xy(*BB.end_xy(layout, b))
            f.stroke(*colours[n % len(colours)])
            f.line(ax, ay, bx, by)
        # parts: legs, then the body; a part with a problem is ringed in the cards' problem colour
        for name, holes in layout.parts.items():
            p = self.circuit[name]
            cx, cy = xy(*BB.body_xy(layout, name))
            f.stroke(141, 141, 141)
            f.stroke_width(2)
            for hole in holes.values():
                f.line(*xy(*BB.hole_xy(hole)), cx, cy)
            self._pane_body(p, cx, cy, sol)
            problems = self._problems_for(p)
            if problems or p is self.hover:
                f.no_fill()
                f.stroke_width(2)
                f.stroke(*(PROBLEM_COLORS.get(problems[0].kind, FAINT) if problems else (90, 120, 200)))
                f.circle(cx, cy, 30)
        # live readings: each strip's net in the channel, and the voltmeter panel under the board
        if sol is None:
            return
        f.no_stroke()
        f.fill(107, 95, 69)
        f.text_size(8)
        f.text_align("center", "center")
        for hx, hy, net in BB.channel_labels(layout):
            f.text(net, *xy(hx, hy - 2))
        f.text_align("left", "baseline")
        avg = " avg" if hasattr(sol, "pieces") else ""
        x = self.x + 16 + (CARD_W + GAP) * (2 if self.voltmeter else 1)
        y = self._pane_bottom() + 24
        f.fill(*INK)
        f.text_size(12)
        f.text("Voltmeter, from GND", x, y)
        for net, volts, places in BB.meters(layout, sol):
            y += 18
            if y > f.height - 40:
                break
            f.fill(34, 34, 34)
            f.rect(x, y - 13, 110, 17, 3)
            f.fill(159, 245, 159)
            f.text(net + " " + _si(volts, "V") + avg, x + 6, y)
            f.fill(*FAINT)
            f.text_size(10)
            f.text(", ".join(places[:2]), x + 118, y)
            f.text_size(12)
        f.fill(*INK)
        for line in BB.led_lines(layout, sol):
            y += 18
            f.text(line + avg, x, y)

    def _pane_body(self, p, cx, cy, sol):
        """A part's body on the breadboard: an LED glows exactly as on its card (``breadboard.glow_of``)."""
        f.stroke(85, 85, 85)
        f.stroke_width(1)
        if isinstance(p, P.LED):
            rgb = LED_COLORS.get(p.color, (235, 50, 40))
            if sol is not None:
                glow = BB.glow_of(p, sol)
                f.no_stroke()
                for n in range(4, 0, -1):
                    f.fill(*rgb, int(255 * glow * (0.18 + 0.2 * (4 - n))))
                    f.circle(cx, cy, 14 + 9 * n * (0.4 + glow))
                f.stroke(85, 85, 85)
            f.fill(*rgb)
            f.circle(cx, cy, 13)
        elif isinstance(p, P.Resistor):
            f.fill(216, 185, 138)
            f.rect(cx - 12, cy - 4, 24, 8, 4)
        elif isinstance(p, P.Potentiometer):
            f.fill(30, 90, 168)
            f.rect(cx - 15, cy - 11, 30, 19, 3)
            f.fill(232, 232, 232)
            f.circle(cx, cy - 2, 12)
        elif isinstance(p, P.LightSensor):
            f.fill(242, 227, 179)
            f.circle(cx, cy, 15)
        elif isinstance(p, P.VoltageSource):
            f.fill(51, 51, 51)
            f.rect(cx - 18, cy - 26, 36, 18, 3)
        elif isinstance(p, P.Switch):
            f.fill(*((90, 120, 200) if p.closed else (200, 200, 200)))
            f.rect(cx - 9, cy - 9, 18, 18, 3)
        else:
            f.fill(119, 119, 119)
            f.rect(cx - 11, cy - 7, 22, 14, 3)
        f.no_stroke()
        f.fill(*INK)
        f.text_size(10)
        f.text_align("center", "baseline")
        f.text(p.name, cx, cy - 14)
        f.text_align("left", "baseline")

    def _title(self):
        f.no_stroke()
        f.fill(*INK)
        f.text_size(20)
        f.text_align("left", "baseline")
        f.text(self.title, self.x + 16, self.y + 34)
        f.text_size(13)
        f.fill(*FAINT)
        state = "paused (Space)" if self.paused else "running (Space pauses)"
        f.text_align("right", "baseline")
        f.text("circuit time %.2f s   ·   %s" % (self.circuit.time, state), f.width - 16, self.y + 34)
        f.text_align("left", "baseline")

    def _problems_for(self, part):
        if not self.result:
            return []
        return [q for q in self.result.problems if q.part == part.name or q.part in part.nodes]

    def _card(self, p, x, y, w, h):
        if isinstance(p, Voltmeter):
            return self._meter_card(p, x, y, w, h)
        problems = self._problems_for(p)
        f.stroke_width(2 if problems or p is self.hover else 1)
        if problems:
            f.stroke(*PROBLEM_COLORS.get(problems[0].kind, FAINT))
        else:
            f.stroke(*((90, 120, 200) if p is self.hover else (205, 200, 190)))
        f.fill(255, 255, 255)
        f.rect(x, y, w, h, 10)
        f.no_stroke()
        f.fill(*INK)
        f.text_size(14)
        f.text(p.name, x + 12, y + 20)
        f.fill(*FAINT)
        f.text_size(11)
        f.text(_kind_label(p, self.nano.TITLE if self.nano else "board"), x + 12, y + 35)
        self._symbol(p, x + 40, y + 74)
        if self.arrows:
            self._arrow(p, x + 40, y + 98)
        lines = self._readings(p)
        f.text_size(12)
        for k, line in enumerate(lines):
            f.fill(*(INK if k else (90, 90, 90)))
            f.text(line, x + 84, y + 54 + 16 * k)
        if isinstance(p, P.Potentiometer):
            self._slider(x, y, w, h, p.turn, "turn %d%%" % round(100 * p.turn))
        elif isinstance(p, P.LightSensor):
            self._slider(x, y, w, h, math.log10(max(p.lux, 1)) / 4, "%g lux" % p.lux)
        elif isinstance(p, P.Switch):
            f.fill(*FAINT)
            f.text_size(10)
            f.text("hold to press" if p.momentary else "click to switch", x + 12, y + h - 8)

    def _readings(self, p):
        if not self.result or not self.result.ok:
            return [_value_label(p), "not solved"]
        r = P.report(p, self.result.solution)
        lines = [_value_label(p), "V  " + _si(r["volts"], "V"), "I  " + _si(r["amps"], "A")]
        if isinstance(p, Pin):
            if p.nodes[0].startswith("A"):
                lines[0] = "%s · reads %d" % (p.mode.replace("_", " "), self.nano.analog_read(p.nodes[0]))
            elif p.mode == "output" and p.duty is not None:
                lines[0] = "output · PWM %d %%" % round(100 * p.duty)
            else:
                lines[0] = "%s · %s" % (p.mode.replace("_", " "), ("HIGH" if p.level else "LOW") if p.mode ==
                                        "output" else "reads %d" % self.nano._last_read.get(p.nodes[0], 0))
        else:
            lines.append("P  " + _si(r["watts"], "W"))
        if hasattr(self.result.solution, "pieces"):   # a pin is doing PWM: every meter shows the average, as a real one
            lines[1:] = [line + " avg" for line in lines[1:]]
        return lines

    def _arrow(self, p, cx, cy):
        """Under the symbol: an arrow the way the current flows through it, left to right meaning from its first net.

        A part's first net is on the symbol's left (a battery's plus, the board's side of a pin), so the arrow points
        right when the current goes from that net towards the other: through a battery it points left, minus to
        plus, as the current runs inside one. Nothing is drawn when no current flows.
        """
        if not self.result or not self.result.ok:
            return
        fl = flow(p, self.result.solution)
        if fl.still:
            return
        left = BOARD if isinstance(p, Pin) else p.nodes[0]
        sign = 1 if fl.source == left else -1
        f.stroke(*FLOW)
        f.stroke_width(2)
        f.line(cx - 16, cy, cx + 16, cy)
        f.no_stroke()
        f.fill(*FLOW)
        tip = cx + 18 * sign
        f.triangle(tip, cy, tip - 8 * sign, cy - 5, tip - 8 * sign, cy + 5)

    def _meter_card(self, meter, x, y, w, h):
        hovered = meter is self.hover
        f.stroke_width(2 if hovered else 1)
        f.stroke(*((90, 120, 200) if hovered else (205, 200, 190)))
        f.fill(255, 255, 255)
        f.rect(x, y, w, h, 10)
        f.no_stroke()
        f.fill(*INK)
        f.text_size(14)
        f.text("voltmeter", x + 12, y + 20)
        f.fill(*FAINT)
        f.text_size(11)
        f.text("+ %s   − %s" % (meter.plus, meter.minus), x + 12, y + 35)
        volts = meter.read(self.result)
        f.fill(*INK)
        f.text_size(24)
        if volts is not None:
            avg = " avg" if self.result and hasattr(self.result.solution, "pieces") else ""
            f.text(_si(volts, "V") + avg, x + 12, y + 72)
        else:
            f.text("—", x + 12, y + 72)
            f.fill(*PROBLEM_COLORS["floating"])
            f.text_size(11)
            solved = self.result is not None and self.result.ok
            f.text("a lead is on a floating net" if solved else "not solved", x + 12, y + 90)
        f.fill(*FAINT)
        f.text_size(10)
        f.text("click left: move +   ·   right: move −", x + 12, y + h - 8)

    def _slider(self, x, y, w, h, t, label):
        f.stroke(210, 205, 195)
        f.stroke_width(4)
        f.line(x + 10, y + h - 10, x + w - 10, y + h - 10)
        f.no_stroke()
        f.fill(90, 120, 200)
        f.circle(x + 10 + t * (w - 20), y + h - 10, 14)
        f.fill(*FAINT)
        f.text_size(10)
        f.text(label, x + 12, y + h - 20)              # under the symbol, clear of the readings

    def _symbol(self, p, cx, cy):
        """A small schematic symbol, centred on (cx, cy)."""
        f.stroke(*INK)
        f.stroke_width(2)
        f.no_fill()
        if isinstance(p, P.LED):
            if self.result and self.result.ok:
                glow = min(1.0, p.brightness(self.result.solution))
                rgb = LED_COLORS.get(p.color, (235, 50, 40))
                f.no_stroke()
                for k in range(4, 0, -1):
                    f.fill(*rgb, int(255 * glow * (0.18 + 0.2 * (4 - k))))
                    f.circle(cx, cy, 14 + 9 * k * (0.4 + glow))
                f.stroke(*INK)
                f.no_fill()
            _diode(cx, cy)
            f.line(cx + 6, cy - 14, cx + 14, cy - 22)
            f.line(cx + 12, cy - 10, cx + 20, cy - 18)
        elif isinstance(p, P.Diode):
            _diode(cx, cy)
        elif isinstance(p, P.LightSensor):
            f.rect(cx - 16, cy - 7, 32, 14)
            f.line(cx - 22, cy - 24, cx - 10, cy - 12)
            f.line(cx - 12, cy - 26, cx, cy - 14)
        elif isinstance(p, P.Potentiometer):
            _zigzag(cx, cy)
            f.line(cx, cy + 16, cx, cy + 6)
            f.line(cx - 4, cy + 10, cx, cy + 6)
            f.line(cx + 4, cy + 10, cx, cy + 6)
        elif isinstance(p, P.Resistor):
            _zigzag(cx, cy)
        elif isinstance(p, P.Capacitor):
            f.line(cx - 4, cy - 14, cx - 4, cy + 14)
            f.line(cx + 4, cy - 14, cx + 4, cy + 14)
            f.line(cx - 24, cy, cx - 4, cy)
            f.line(cx + 4, cy, cx + 24, cy)
        elif isinstance(p, P.Switch):
            f.line(cx - 24, cy, cx - 10, cy)
            f.line(cx + 10, cy, cx + 24, cy)
            f.circle(cx - 10, cy, 4)
            f.circle(cx + 10, cy, 4)
            f.line(cx - 10, cy, cx + 10, cy - (0 if p.closed else 14))
        elif isinstance(p, P.VoltageSource):
            f.line(cx - 4, cy - 16, cx - 4, cy + 16)
            f.stroke_width(5)
            f.line(cx + 4, cy - 8, cx + 4, cy + 8)
        elif isinstance(p, Pin):
            f.rect(cx - 16, cy - 16, 32, 32, 4)
            f.no_stroke()
            f.fill(*INK)
            f.text_size(11)
            f.text_align("center", "center")
            f.text(p.nodes[0], cx, cy)
            f.text_align("left", "baseline")

    def _scope(self, x, y, w, h):
        self._scope_box = (x, y, w, h)
        f.stroke(205, 200, 190)
        f.stroke_width(1)
        f.fill(24, 28, 34)
        f.rect(x, y, w, h, 8)
        top = 5.0
        for n in self.scope.nets:
            for _, v in self.scope.trace(n):
                top = max(top, v)
        f.stroke(55, 62, 72)
        for k in range(1, 5):
            f.line(x + 8, y + h * k / 5, x + w - 8, y + h * k / 5)
        for k, n in enumerate(self.scope.nets):
            trace = self.scope.trace(n)
            if len(trace) < 2:
                continue
            end = trace[-1][0]
            f.stroke(TRACE_COLORS[k % len(TRACE_COLORS)])
            f.stroke_width(2)
            f.no_fill()
            f.begin_shape()
            for t, v in trace:
                f.vertex(x + 8 + (w - 16) * (1 - (end - t) / self.scope.seconds), y + h - 10 - (h - 20) * v / top)
            f.end_shape()
            f.no_stroke()
            f.fill(TRACE_COLORS[k % len(TRACE_COLORS)])
            f.text_size(12)
            f.text("%s  %s" % (n, _si(trace[-1][1], "V")), x + 12, y + 18 + 16 * k)
        f.fill(150, 155, 165)
        f.text_size(10)
        f.text_align("right", "baseline")
        f.text("%g V top · last %g s" % (top, self.scope.seconds), x + w - 10, y + h - 6)
        f.text_align("left", "baseline")
        self._scope_cursors(x, y, w, h)

    def _scope_x(self, t, x, w):
        return x + 8 + (w - 16) * (1 - (self.scope.last_time - t) / self.scope.seconds)

    def _scope_cursors(self, x, y, w, h):
        """The marker and the cursor: a line each, and the readings at the cursor (and from the marker)."""
        last = self.scope.last_time
        if last is None:
            return
        if self.marker is not None and self.marker < last - self.scope.seconds:
            self.marker = None                          # it has scrolled off the left edge
        f.stroke_width(1)
        if self.marker is not None:
            f.stroke(150, 155, 165)
            mx = self._scope_x(self.marker, x, w)
            f.line(mx, y + 6, mx, y + h - 16)
        if self.cursor is None:
            return
        f.stroke(235, 235, 240)
        cx = self._scope_x(self.cursor, x, w)
        f.line(cx, y + 6, cx, y + h - 16)
        f.no_stroke()
        f.fill(235, 235, 240)
        f.text_size(11)
        f.text_align("right", "top")
        lines = ["%s s ago" % _short(last - self.cursor)]
        if self.marker is not None:
            lines[0] += "   Δt %s s" % _short(self.cursor - self.marker)
        for n in self.scope.nets:
            here = self.scope.at(n, self.cursor)
            if here is None:
                continue
            line = "%s  %s" % (n, _si(here[1], "V"))
            there = self.scope.at(n, self.marker) if self.marker is not None else None
            if there is not None:
                line += "   ΔV %s" % _si(here[1] - there[1], "V")
            lines.append(line)
        wide = max(f.text_width(line) for line in lines)
        f.fill(24, 28, 34, 230)                         # the scope's own colour, so the readings sit clear of traces
        f.rect(x + w - 16 - wide, y + 4, wide + 12, 15 * len(lines) + 6, 4)
        f.fill(235, 235, 240)
        for k, line in enumerate(lines):
            f.text(line, x + w - 10, y + 8 + 15 * k)
        f.text_align("left", "baseline")

    def _notes(self, x, y, w):
        f.no_stroke()
        f.fill(*INK)
        f.text_size(13)
        if self.result is None:
            return
        if isinstance(self.hover, Voltmeter):
            text = ("A voltmeter reads the difference in voltage between its two leads, and draws no current. "
                    "Click the left of its card to move the + lead to the next net, the right to move the − lead.")
        elif self.hover is not None and self.result.ok:
            text = self.result.explain(self.hover.name)
            fl = flow(self.hover, self.result.solution)
            if not fl.still:
                text += " " + str(fl)
            said = self.result.circuit.model_note(self.hover)
            if said:
                text += "  Model: " + said
        else:
            text = "Point at a part to see what it is doing, and why."
            if self.breadboard is not None:
                text += " B switches between the breadboard and the cards."
        rest = f.text_box(text, x, y, w, 150)
        y += 160
        problems = [str(q) for q in self.result.problems]
        if problems:
            f.fill(*PROBLEM_COLORS["over_rating"])
            f.text_size(12)
            for q in problems:
                if y > f.height - 30:
                    break
                left = f.text_box("• " + q, x, y, w, f.height - y - 10)
                lines = max(1, round(f.text_width("• " + q) / w + 0.5))
                y += 16 * lines + 8
        return rest


def _short(seconds):
    """A time on the scope, to three figures: 0.123, 1.23, 12.3."""
    return "%.3g" % seconds


def _diode(cx, cy):
    f.line(cx - 24, cy, cx + 24, cy)
    f.fill(*INK)
    f.triangle(cx - 8, cy - 10, cx - 8, cy + 10, cx + 8, cy)
    f.no_fill()
    f.line(cx + 8, cy - 10, cx + 8, cy + 10)


def _zigzag(cx, cy):
    f.begin_shape()
    f.vertex(cx - 24, cy)
    for k in range(7):
        f.vertex(cx - 18 + 6 * k, cy + (-7 if k % 2 == 0 else 7))
    f.vertex(cx + 24, cy)
    f.end_shape()


def _is_pin(p):
    """One of the board's own pins (not the Uno's L buffer, which is built like one)."""
    return isinstance(p, Pin) and p.kind == "pin"


def _kind_label(p, board="Nano"):
    if _is_pin(p):
        return "%s pin" % board
    if getattr(p, "board_part", False):
        return "on the board"
    if isinstance(p, P.Switch) and p.momentary:
        return "push button"
    return {"led": "LED", "light_sensor": "light sensor (LDR)"}.get(p.kind, p.kind.replace("_", " "))


def _value_label(p):
    if isinstance(p, P.LED):
        return "%s LED" % p.color
    if isinstance(p, P.LightSensor):
        return _si(p.ohms, "Ω")
    if isinstance(p, (P.Resistor, P.Potentiometer)):
        return _si(p.ohms, "Ω")
    if isinstance(p, P.Capacitor):
        return _si(p.farads, "F")
    if isinstance(p, P.VoltageSource):
        return _si(p.volts, "V")
    if isinstance(p, P.Switch):
        return "closed" if p.closed else "open"
    return ""
