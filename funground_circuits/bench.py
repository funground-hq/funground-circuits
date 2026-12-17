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
from . import hd44780
from . import parts as P
from .board import Nano, Pin, Supply
from .circuit import _si
from .display import DISPLAY, LETTERS, FourDigitDisplay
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
                  "open": (225, 150, 20), "floating": (225, 150, 20), "reversed": (225, 150, 20),
                  "dropout": (225, 150, 20), "logic_not_settling": (225, 150, 20)}


class Bench:
    """Draws ``source`` (a Nano or a Circuit) as cards and a scope, and lets the mouse work its controls."""

    def __init__(self, source, scope=(), scope_seconds=5.0, x=0, y=0, columns=3, title=None, voltmeter=None,
                 clock=None, scope_time_base=None, breadboard=None):
        self.nano = source if isinstance(source, Nano) else None
        self.circuit = source.circuit if self.nano else source
        # scope_time_base: seconds a division, ten across (overrides scope_seconds); with a clock, whole steps of it
        self.scope = (Scope(scope, scope_seconds, time_base=scope_time_base, step=clock.h if clock else None)
                      if scope else None)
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
        self._holding = set()                           # sensors the mouse is holding active (a wave, a clap)
        self._was_pressed = False
        self._was_space = False
        self.result = self.nano.result if self.nano else self.circuit.solve()
        self._revision = self.circuit.revision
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
        parts = [p for p in self.circuit.parts if not (isinstance(p, (Supply, P.Segment)) or p.name == "L resistor")]
        mine = [p for p in parts if not getattr(p, "board_part", False)]
        mine += self.displays()                         # a display is one card, not its 32 segments
        pins = sorted((p for p in parts if _is_pin(p)), key=lambda p: (p.nodes[0][0], int(p.nodes[0][1:])))
        board = [p for p in parts if getattr(p, "board_part", False) and not _is_pin(p)]
        return mine + pins + board + ([self.voltmeter] if self.voltmeter else [])

    def displays(self):
        """The circuit's four-digit displays (``display.FourDigitDisplay``)."""
        return [w for w in getattr(self.circuit, "watchers", ()) if isinstance(w, FourDigitDisplay)]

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

    def _catch_up(self):
        """Take the answer for the circuit as it is now, if the sketch changed it after ``update()``: a pin written for
        the first time adds a part, and the answer ``update()`` kept has no net for it (FC-S-057). The board's own
        answer is fresh (each write solves again); a circuit with no board is solved for now, keeping its charges."""
        if self.nano is not None:
            if self.nano.result is not self.result:
                self.result = self.nano.result
        elif self.result is not None and self._revision != self.circuit.revision:
            self.result = self.circuit.now()
        self._revision = self.circuit.revision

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
        self._revision = self.circuit.revision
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
                elif isinstance(p, (P.MotionSensor, P.SoundSensor)) and pressed:   # held: motion, or a sound
                    setattr(p, "motion" if isinstance(p, P.MotionSensor) else "loud", True)
                    self._holding.add(p.name)
                elif isinstance(p, P.RotaryEncoder):
                    if clicked and slider:              # the left half turns it back a click, the right half on
                        p.turn(-1 if mx < x + w / 2 else 1)
                    elif clicked:
                        p.pressed = True                # the rest of its card pushes the knob, while held
                        self._pressing = p
                elif isinstance(p, P.TouchPlate):
                    p.touched = pressed                 # a finger on the foil while the mouse is held on its card
                elif isinstance(p, P.CardReader) and clicked:   # no card, then each card it knows in turn
                    p.present = p.present + 1 if p.present + 1 < len(p.cards) else -1
                elif isinstance(p, P.IRReceiver) and clicked and p.remote is not None:
                    p.remote.press_next()
                elif isinstance(p, (P.Potentiometer, P.LightSensor, P.SoilProbe, P.HumiditySensor, P.SlotSensor,
                                    P.LineSensor, P.TemperatureProbe)) and clicked and slider:
                    self._dragging = (p, x, w)
        self._scope_mouse(mx, my, clicked)
        knob = getattr(self, "_pressing", None)         # a knob the bench pushed is let go with the mouse
        if knob is not None and (not pressed or knob is not self.hover):
            knob.pressed, self._pressing = False, None
        for p in self.cards():                          # a button let go of outside its card opens again
            if isinstance(p, P.Switch) and p.momentary and p is not self.hover:
                p.closed = False
            elif getattr(p, "name", None) in self._holding and (not pressed or p is not self.hover):   # let go: only what it set
                setattr(p, "motion" if isinstance(p, P.MotionSensor) else "loud", False)
                self._holding.discard(p.name)
            if isinstance(p, P.TouchPlate) and p is not self.hover:
                p.touched = False
        if self._dragging:
            if not pressed:
                self._dragging = None
            else:
                p, x, w = self._dragging
                t = min(1.0, max(0.0, (mx - x - 10) / (w - 20)))
                if isinstance(p, P.Potentiometer):
                    p.turn = round(t, 3)
                elif isinstance(p, P.SoilProbe):
                    p.moisture = round(t, 3)
                elif isinstance(p, P.HumiditySensor):
                    p.celsius = round(50 * t, 1)              # its range: 0 to 50 °C
                elif isinstance(p, P.SlotSensor):
                    p.turns_per_second = round(10 * t, 1)     # 0 to 10 turns a second
                elif isinstance(p, P.LineSensor):
                    p.reflectance = round(t, 2)               # black tape at the left, white paper at the right
                elif isinstance(p, P.TemperatureProbe):
                    p.celsius = round(80 * t - 20, 1)          # -20 to 60 °C: a freezer to a hot day in the sun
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
        self._catch_up()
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
        if isinstance(p, FourDigitDisplay):
            return self._display_card(p, x, y, w, h)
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
        if isinstance(p, P.OledDisplay):
            return self._oled(p, x, y, w, h)
        if isinstance(p, P.LcdBackpack):
            return self._backpack_card(p, x, y, w, h)
        if isinstance(p, P.CharacterLcd):
            return self._lcd_card(p, x, y, w, h)
        if isinstance(p, P.I2cLcd):                    # its screen across the card, and one line of readings
            return self._i2c_lcd_card(p, x, y, w, h)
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
        elif isinstance(p, P.SoilProbe):
            self._slider(x, y, w, h, p.moisture, "moisture %d%%" % round(100 * p.moisture))
        elif isinstance(p, (P.MotionSensor, P.SoundSensor)):
            f.fill(*FAINT)
            f.text_size(10)
            f.text("hold to wave" if isinstance(p, P.MotionSensor) else "hold to clap", x + 12, y + h - 8)
        elif isinstance(p, P.HumiditySensor):
            self._slider(x, y, w, h, min(1.0, max(0.0, p.celsius / 50)), "%g °C" % p.celsius)
        elif isinstance(p, P.SlotSensor):
            self._slider(x, y, w, h, min(1.0, max(0.0, p.turns_per_second / 10)), "%g turns/s" % p.turns_per_second)
        elif isinstance(p, P.LineSensor):
            self._slider(x, y, w, h, p.reflectance, "%d%% reflected" % round(100 * p.reflectance))
        elif isinstance(p, P.TemperatureProbe):
            self._slider(x, y, w, h, min(1.0, max(0.0, (p.celsius + 20) / 80)), "feels %g °C" % p.celsius)
        elif isinstance(p, P.Switch):
            f.fill(*FAINT)
            f.text_size(10)
            f.text("hold to press" if p.momentary else "click to switch", x + 12, y + h - 8)
        elif isinstance(p, P.RotaryEncoder):
            f.fill(*FAINT)
            f.text_size(10)
            f.text("◀ click a click back · on ▶ · hold above to press", x + 12, y + h - 8)
        elif isinstance(p, P.TouchPlate):
            f.fill(*FAINT)
            f.text_size(10)
            f.text("hold to touch", x + 12, y + h - 8)
        elif isinstance(p, P.CardReader):
            f.fill(*FAINT)
            f.text_size(10)
            f.text("click to hold the next card", x + 12, y + h - 8)
        elif isinstance(p, P.IRReceiver) and p.remote is not None:
            f.fill(*FAINT)
            f.text_size(10)
            f.text("click: the next button", x + 12, y + h - 8)

    def _oled(self, p, x, y, w, h):
        """Its screen, a pixel a pixel, black with its lit pixels pale blue; under it, why it is dark if it is."""
        sx, sy = x + (w - P.OLED_WIDTH) // 2, y + 44
        f.fill(10, 12, 16)
        f.rect(sx - 2, sy - 2, P.OLED_WIDTH + 4, P.OLED_HEIGHT + 4, 3)
        f.fill(170, 215, 255)
        for row, line in enumerate(p.pixels()):
            start = None
            for col, on in enumerate(line + [False]):   # draw each run of lit pixels in a row as one rectangle
                if on and start is None:
                    start = col
                elif not on and start is not None:
                    f.rect(sx + start, sy + row, col - start, 1)
                    start = None
        f.fill(*FAINT)
        f.text_size(10)
        f.text("dark: display off" if not p.on else "dark: charge pump off" if not p.pump else _value_label(p),
               x + 12, y + h - 8)

    def _backpack_card(self, p, x, y, w, h):
        """The LCD's glass as it looks: white dots on its blue backlight (dark with the backlight off)."""
        r = P.report(p, self.result.solution) if self.result and self.result.ok else None
        shade = p.shade(r["volts"]) if r else 0.0
        back = (40, 90, 220) if p.backlight and r and r["volts"] >= p.min_volts else (25, 30, 45)
        f.no_stroke()
        f.fill(*back)
        f.rect(x + 10, y + 42, w - 20, 50, 4)
        screen = p.screen()
        for cell, rows in enumerate(screen.cells):
            line, column = divmod(cell, 16)
            rows = list(rows)
            if cell == screen.cursor:
                rows[7] = 0x1F
            left, top = x + 15 + column * 10.5, y + 48 + line * 19
            for row in range(8):
                for dot in range(5):
                    on = rows[row] >> (4 - dot) & 1 or (screen.overdriven and line == 0 and row < 7)
                    if on and shade > 0:
                        f.fill(*(round(c + (245 - c) * shade) for c in back))
                        f.rect(left + dot * 1.8, top + row * 1.8, 1.5, 1.5)
        f.fill(*INK)
        f.text_size(12)
        f.text("0x%02X   V  %s   I  %s" % (p.address, _si(r["volts"], "V"), _si(r["amps"], "A")) if r else
               "not solved", x + 12, y + 110)

    def _lcd_card(self, p, x, y, w, h):
        """The LCD's glass, as it looks: white dots on its blue backlight, as dark or faint as VDD - VO makes them."""
        lit, unlit = p.contrast()
        light = 0.0
        backlight = next((q for q in self.circuit.parts if q.name == p.name + " backlight"), None)
        if backlight is not None and self.result and self.result.ok:
            light = min(1.0, max(0.0, P.report(backlight, self.result.solution)["amps"] / 0.015))
        back = tuple(round(25 + (c - 25) * light) for c in (40, 90, 220))
        f.no_stroke()
        f.fill(*back)
        f.rect(x + 10, y + 42, w - 20, 50, 4)
        screen = p.screen()
        blink_on = int(self.circuit.time / hd44780.BLINK_INTERVAL) % 2 == 0
        pitch, size = 1.8, 1.5
        for cell, rows in enumerate(screen.cells):
            line, column = divmod(cell, 16)
            rows = list(rows)
            if cell == screen.cursor:
                rows[7] = 0x1F
            if cell == screen.blink and blink_on:
                rows = [0x1F] * 8
            left, top = x + 15 + column * 10.5, y + 48 + line * 19
            for r in range(8):
                for d in range(5):
                    on = rows[r] >> (4 - d) & 1
                    share = lit if on or (screen.overdriven and line == 0 and r < 7) else unlit
                    if share <= 0:
                        continue
                    f.fill(*(round(c + (245 - c) * share) for c in back))
                    f.rect(left + d * pitch, top + r * pitch, size, size)
        r = P.report(p, self.result.solution) if self.result and self.result.ok else None
        f.fill(*INK)
        f.text_size(12)
        f.text("V  %s   I  %s" % (_si(r["volts"], "V"), _si(r["amps"], "A")) if r else "not solved", x + 12, y + 110)
    def _i2c_lcd_card(self, p, x, y, w, h):
        """A 16x2 display drawn from its dots, as the last sketch run left them; before any run, or if the sketch
        never reached it, its first line is a row of blocks, as a real one shows at power-on."""
        state = p.shown
        lit = state is None or state.get("backlight", False)
        blocks = state is None or state.get("overdriven", False)
        pitch = 1.8                                    # a dot and its gap; a character is 5 dots and a 1-dot gap
        left, top = x + 12, y + 46
        f.fill(*((120, 190, 60) if lit else (55, 75, 50)))
        f.rect(left - 4, top - 4, 16 * 6 * pitch + 6, 2 * 9 * pitch + 6, 3)
        on = (25, 45, 25) if lit else (20, 30, 20)
        for cell in range(32):
            row, col = divmod(cell, 16)
            cx, cy = left + col * 6 * pitch, top + row * 9 * pitch
            if blocks and row == 0:
                f.fill(*on)
                f.rect(cx, cy, 5 * pitch, 8 * pitch)
                continue
            if state is None:
                continue
            f.fill(*on)
            for r, bits in enumerate(state["cells"][cell]):
                for d in range(5):
                    if bits >> (4 - d) & 1:
                        f.rect(cx + d * pitch, cy + r * pitch, pitch * 0.9, pitch * 0.9)
        f.fill(*INK)
        f.text_size(12)
        line = "0x%02X" % p.address
        if self.result and self.result.ok:
            r = P.report(p, self.result.solution)
            line += " · %s · %s" % (_si(r["volts"], "V"), _si(r["amps"], "A"))
        f.text(line, x + 12, y + h - 26)
        f.fill(*FAINT)
        f.text_size(10)
        f.text("run a sketch to fill it" if state is None else "as the last sketch left it", x + 12, y + h - 8)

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
        elif isinstance(p, P.Motor):
            lines.append("%d rpm" % round(r["rpm"]))
        elif isinstance(p, P.Relay):
            lines.append("COM to " + ("NO" if r["energised"] else "NC"))
        elif isinstance(p, P._Module):
            lines.append("OUT " + _si(r["out"], "V"))
        elif isinstance(p, P.RealTimeClock):
            lines.append(p.now(self.circuit.time)[0].strftime("%Y-%m-%d %H:%M:%S"))
        elif isinstance(p, P.MotionSensor6050):
            lines.append("asleep" if p.asleep else "pitch %g° roll %g°" % (p.pitch, p.roll))
        elif isinstance(p, P.HumiditySensor):
            lines.append("%g °C · %g %%" % (p.celsius, p.humidity))
        elif isinstance(p, P.SlotSensor):
            lines.append("%s · %g/s" % ("blocked" if p.blocked else "open", abs(p.rate)))
        elif isinstance(p, P.LineSensor):
            lines.append("DO %s" % ("LOW" if p.sees_white else "HIGH"))

        elif isinstance(p, P.ShiftRegister):
            lines.append("out " + p.outputs)
        elif isinstance(p, P.MotorDriver):
            lines.append("Y1-4 " + " ".join(p.outputs()))

        elif isinstance(p, P.DarlingtonArray):
            lines.append("on " + ("".join(str(k + 1) for k, v in enumerate(p.on()) if v) or "-"))
        elif isinstance(p, P.Stepper):
            lines[1:] = ["I  " + _si(r["amps"], "A"), "%d half steps" % p.position, "shaft %.1f°" % p.degrees]
            if p.missed:
                lines[0] = "missed %d steps" % p.missed
        elif isinstance(p, P.RotaryEncoder):
            a, b_ = p.contacts
            lines.append("%+d clicks · A %s B %s" % (p.clicks, "on" if a else "off", "on" if b_ else "off"))
        elif isinstance(p, P.TemperatureProbe):
            lines.append("last %g °C · %d bits" % (p.converted, p.bits))
        elif isinstance(p, P.TouchPlate):
            lines.append("%s · %s" % ("touched" if p.touched else "not touched", _si(p.farads, "F")))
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

    def _display_card(self, d, x, y, w, h):
        """A four-digit display: each segment drawn as bright as its glow (its average current, the share of time it
        is lit included), and under it the refresh rate, or that it flickers."""
        problems = d.problems(self.result)
        hz = d.refresh_hertz()
        flickers = hz is not None and hz < DISPLAY["flicker_hertz"]
        f.stroke_width(2 if problems or flickers or d is self.hover else 1)
        if problems:
            f.stroke(*PROBLEM_COLORS.get(problems[0].kind, FAINT))
        elif flickers:
            f.stroke(*PROBLEM_COLORS["floating"])
        else:
            f.stroke(*((90, 120, 200) if d is self.hover else (205, 200, 190)))
        f.fill(255, 255, 255)
        f.rect(x, y, w, h, 10)
        f.no_stroke()
        f.fill(*INK)
        f.text_size(14)
        f.text(d.name, x + 12, y + 20)
        f.fill(*FAINT)
        f.text_size(11)
        f.text("4 digits · common %s" % d.common, x + 12, y + 35)
        f.fill(30, 30, 34)
        f.rect(x + 10, y + 42, w - 20, 58, 4)
        rgb = LED_COLORS.get(d.color, LED_COLORS["red"])
        for k in range(4):
            self._digit(d, k + 1, x + 20 + k * 43, y + 48, rgb)
        f.text_size(11)
        if hz is None:
            line, color = ("held on, not multiplexed" if d.text().strip() else "dark"), FAINT
        elif flickers:
            line, color = "flickers: %.0f Hz (under %d)" % (hz, DISPLAY["flicker_hertz"]), PROBLEM_COLORS["floating"]
        else:
            line, color = "each digit %.0f times a second" % hz, FAINT
        f.fill(*color)
        f.text(line, x + 12, y + h - 8)

    def _digit(self, d, digit, x0, y0, rgb, w=22, h=44, t=4):
        """One digit's eight segments, a box of w x h from (x0, y0); a lit one in its colour, as bright as it glows."""
        half = h / 2
        boxes = {"a": (x0 + t, y0, w - 2 * t, t), "b": (x0 + w - t, y0 + t, t, half - 1.5 * t),
                 "c": (x0 + w - t, y0 + half + 0.5 * t, t, half - 1.5 * t), "d": (x0 + t, y0 + h - t, w - 2 * t, t),
                 "e": (x0, y0 + half + 0.5 * t, t, half - 1.5 * t), "f": (x0, y0 + t, t, half - 1.5 * t),
                 "g": (x0 + t, y0 + half - t / 2, w - 2 * t, t)}
        lit = d.lit(digit)
        for s in LETTERS:
            if s in lit:
                k = min(1.0, 0.3 + 0.7 * math.sqrt(min(1.0, d.glow(digit, s) / 0.25)))
                f.fill(*(round(55 + (c - 55) * k) for c in rgb))
            else:
                f.fill(55, 52, 52)
            if s == "dp":
                f.circle(x0 + w + 5, y0 + h - 2, 5)
            else:
                f.rect(*boxes[s])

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
        elif isinstance(p, P.RotaryEncoder):             # its knob, its pointer turned as it is: 20 clicks a turn
            f.circle(cx, cy, 30)
            turn = 2 * math.pi * p.steps / (P.ENCODER["steps_per_click"] * P.ENCODER["clicks_per_turn"]) - math.pi / 2
            f.line(cx, cy, cx + 13 * math.cos(turn), cy + 13 * math.sin(turn))
            if p.pressed:
                f.circle(cx, cy, 22)
        elif isinstance(p, P.TemperatureProbe):           # its TO-92 body, flat face forward, and three legs
            f.arc(cx, cy - 4, 26, 26, 180, 360, "chord")
            for k in (-7, 0, 7):
                f.line(cx + k, cy - 4, cx + k, cy + 16)
        elif isinstance(p, P.Diode):
            _diode(cx, cy)
        elif isinstance(p, P.HumiditySensor):            # its grille
            f.rect(cx - 12, cy - 16, 24, 32, 3)
            for k in range(-10, 12, 5):
                f.line(cx - 8, cy + k, cx + 8, cy + k)
        elif isinstance(p, P.SlotSensor):                # its wheel, turned as it is: a spoke for each slot's edge
            f.circle(cx, cy, 30)
            for k in range(min(p.slots, 24)):
                turn = 2 * math.pi * (k + p.phase) / min(p.slots, 24)
                f.line(cx + 6 * math.cos(turn), cy + 6 * math.sin(turn), cx + 14 * math.cos(turn),
                       cy + 14 * math.sin(turn))
            f.fill(*((235, 50, 40) if not p.blocked else (215, 210, 200)))
            f.no_stroke()
            f.circle(cx + 20, cy, 6)                     # its light: red while the beam gets through
            f.stroke(*INK)
            f.no_fill()
        elif isinstance(p, P.LineSensor):                # the floor under it, as grey as it is, and its two eyes
            shade = int(30 + 210 * min(1.0, max(0.0, p.reflectance)))
            f.fill(shade)
            f.rect(cx - 26, cy + 8, 52, 10)
            f.fill(*((235, 50, 40) if p.sees_white else (215, 210, 200)))
            f.circle(cx - 8, cy - 6, 9)                  # its indicator: lit while DO is LOW
            f.no_fill()
            f.circle(cx + 8, cy - 6, 9)
            f.stroke(*INK)
            f.no_fill()
        elif isinstance(p, P.ShiftRegister):             # the chip, and a dot for each output, Q7 on the left
            f.rect(cx - 30, cy - 12, 60, 24, 3)
            f.no_stroke()
            for k, bit in enumerate(p.outputs):
                f.fill(*((235, 50, 40) if bit == "1" else (215, 210, 200)))
                f.circle(cx - 24.5 + 7 * k, cy, 6)
            f.stroke(*INK)
            f.no_fill()
        elif isinstance(p, P.MotorDriver):               # the chip, and its four outputs: H red, L blue, let go grey
            f.rect(cx - 26, cy - 12, 52, 24, 3)
            f.no_stroke()
            for k, state in enumerate(p.outputs()):
                f.fill(*{"H": (235, 50, 40), "L": (60, 110, 220)}.get(state, (215, 210, 200)))
                f.circle(cx - 15 + 10 * k, cy, 7)
            f.stroke(*INK)
            f.no_fill()

        elif isinstance(p, P.DarlingtonArray):            # the chip, and its board's LEDs for OUT1 to OUT4
            f.rect(cx - 26, cy - 12, 52, 24, 3)
            f.no_stroke()
            for k, on in enumerate(p.on()[:4]):
                f.fill(*((235, 50, 40) if on else (215, 210, 200)))
                f.circle(cx - 15 + 10 * k, cy, 7)
            f.stroke(*INK)
            f.no_fill()
        elif isinstance(p, P.Stepper):                    # its rotor, inside the gears: 5.625° a half step
            f.circle(cx, cy, 30)
            turn = math.radians(p.position * 360.0 / 64)
            f.line(cx, cy, cx + 13 * math.cos(turn - math.pi / 2), cy + 13 * math.sin(turn - math.pi / 2))
        elif isinstance(p, P.PixelRing):                # each pixel a dot round a circle, in the colour it latched
            f.no_stroke()
            f.fill(30, 30, 34)                          # the ring's dark board, so white pixels show
            f.circle(cx, cy - 4, 46)
            n = p.count
            for k, rgb in enumerate(p.pixels):
                angle = 2 * math.pi * k / n - math.pi / 2
                x, y = cx + 17 * math.cos(angle), cy - 4 + 17 * math.sin(angle)
                lit = any(rgb)
                # drawn on a rough eye curve (a quarter of full looks about half as bright); only the picture
                f.fill(*(tuple(round(40 + 215 * (c / 255) ** 0.45) for c in rgb) if lit else (60, 58, 58)))
                f.circle(x, y, max(3, min(7, 90 / n)))
        elif isinstance(p, P.CardReader):               # the antenna's coil, and a card on it if one is held
            f.rect(cx - 18, cy - 14, 36, 28, 3)
            f.rect(cx - 12, cy - 8, 24, 16, 2)
            if p.card is not None:
                f.no_stroke()
                f.fill(90, 120, 200, 200)
                f.rect(cx - 8, cy - 20, 30, 20, 3)
        elif isinstance(p, P.IRReceiver):               # its dome, glowing while a burst arrives
            f.rect(cx - 14, cy - 6, 28, 18, 2)
            if p.hearing():
                f.fill(200, 60, 60)
            f.circle(cx, cy - 6, 16)
            f.no_fill()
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
        elif isinstance(p, P.Piezo):                   # a disc between two plates, with sound coming off it
            f.rect(cx - 14, cy - 6, 20, 12)
            f.line(cx - 24, cy, cx - 14, cy)
            f.line(cx + 6, cy, cx + 14, cy)
            for k in (1, 2):
                f.arc(cx + 10, cy, 10 * k + 6, 10 * k + 6, -40, 40)    # degrees, as funground takes them
        elif isinstance(p, P.Servo):                   # a box with its arm, where it has turned to (FC-S-060)
            f.rect(cx - 18, cy - 10, 36, 22, 3)
            f.circle(cx + 6, cy - 2, 8)
            turn = math.radians(180 - p.angle)
            f.line(cx + 6, cy - 2, cx + 6 + 16 * math.cos(turn), cy - 2 - 16 * math.sin(turn))
        elif isinstance(p, P.Ultrasonic):              # its board, with the two round transducers on the front
            f.rect(cx - 24, cy - 12, 48, 24, 3)
            f.circle(cx - 11, cy, 16)
            f.circle(cx + 11, cy, 16)
        elif isinstance(p, P.TMP36):                   # the TO-92 package: a flat front, three legs
            f.arc(cx, cy - 2, 24, 24, 180, 360)
            f.line(cx - 12, cy - 2, cx + 12, cy - 2)
            for x in (-7, 0, 7):
                f.line(cx + x, cy - 2, cx + x, cy + 14)
        elif isinstance(p, P.Motor):                   # a circle with M in it, its leads either side
            f.circle(cx, cy, 30)
            f.line(cx - 24, cy, cx - 15, cy)
            f.line(cx + 15, cy, cx + 24, cy)
            f.no_stroke()
            f.fill(*INK)
            f.text_size(13)
            f.text("M", cx - 5, cy + 5)
            f.no_fill()
            f.stroke(*INK)
        elif isinstance(p, P.Relay):                   # a coil's box, and the contact it throws beside it
            f.rect(cx - 24, cy - 10, 18, 20)
            f.line(cx - 24, cy + 10, cx - 6, cy - 10)
            f.circle(cx + 4, cy + 8, 4)
            f.circle(cx + 22, cy + 8, 4)
            f.line(cx + 4, cy + 8, cx + 22, cy + (8 if p.energised else -6))
            f.line(cx - 6, cy, cx + 12, cy)
        elif isinstance(p, P._Module):                 # a small board with its three pins below
            f.rect(cx - 22, cy - 14, 44, 24)
            for k in (-12, 0, 12):
                f.line(cx + k, cy + 10, cx + k, cy + 18)
            f.no_stroke()
            f.fill(*INK)
            f.text_size(10)
            f.text("PIR" if isinstance(p, P.MotionSensor) else "MIC", cx - 10, cy + 3)
            f.no_fill()
            f.stroke(*INK)
        elif isinstance(p, P.SoilProbe):               # two prongs
            f.rect(cx - 12, cy - 16, 24, 8)
            f.line(cx - 6, cy - 8, cx - 6, cy + 16)
            f.line(cx + 6, cy - 8, cx + 6, cy + 16)
        elif isinstance(p, P.Inductor):                # a coil: four loops on a line
            f.line(cx - 24, cy, cx - 16, cy)
            f.line(cx + 16, cy, cx + 24, cy)
            for k in range(4):
                f.arc(cx - 12 + 8 * k, cy, 8, 10, 180, 360)
        elif isinstance(p, P.TouchPlate):                # a square of foil, and a fingertip on it when touched
            f.rect(cx - 14, cy - 10, 28, 20, 2)
            f.line(cx, cy + 10, cx, cy + 20)
            if p.touched:
                f.fill(230, 190, 160)
                f.circle(cx + 4, cy - 2, 14)
                f.no_fill()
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
        elif isinstance(p, (P.NPN, P.Darlington, P.NMOS)):
            f.circle(cx, cy, 36)                       # base or gate in from the left; collector up, emitter down
            f.line(cx - 22, cy, cx - 6, cy)
            f.line(cx + 10, cy - 22, cx + 10, cy - 10)
            f.line(cx + 10, cy + 10, cx + 10, cy + 22)
            if isinstance(p, (P.NPN, P.Darlington)):
                f.stroke_width(3)
                f.line(cx - 6, cy - 10, cx - 6, cy + 10)
                f.stroke_width(2)
                f.line(cx - 6, cy - 4, cx + 10, cy - 10)
                f.line(cx - 6, cy + 4, cx + 10, cy + 10)
                f.line(cx + 10, cy + 10, cx + 3, cy + 10)   # the emitter's arrow, pointing out
                f.line(cx + 10, cy + 10, cx + 6, cy + 4)
            else:
                f.line(cx - 6, cy - 10, cx - 6, cy + 10)    # the gate, apart from the channel: it takes no current
                f.line(cx - 1, cy - 12, cx - 1, cy + 12)
                f.line(cx - 1, cy - 10, cx + 10, cy - 10)
                f.line(cx - 1, cy + 10, cx + 10, cy + 10)
        elif isinstance(p, P.Regulator):
            f.rect(cx - 20, cy - 12, 40, 24, 3)
            f.no_stroke()
            f.fill(*INK)
            f.text_size(10)
            f.text_align("center", "center")
            f.text("%g V" % p.volts, cx, cy)
            f.text_align("left", "baseline")
        elif isinstance(p, Pin):
            f.rect(cx - 16, cy - 16, 32, 32, 4)
            f.no_stroke()
            f.fill(*INK)
            f.text_size(11)
            f.text_align("center", "center")
            f.text(p.nodes[0], cx, cy)
            f.text_align("left", "baseline")

    def _signal_pin(self, servo):
        return next((q for q in self.circuit.parts if q.kind == "pin" and q.nodes[0] == servo.nodes[2]), None)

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
        for t in self.scope.divisions():                # the time base's grid: fixed times, scrolling left
            gx = self._scope_x(t, x, w)
            f.line(gx, y + 6, gx, y + h - 6)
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
        f.text("%g V top · %s" % (top, self.scope.label()), x + w - 10, y + h - 6)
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
    return {"led": "LED", "light_sensor": "light sensor (LDR)", "npn": "NPN transistor", "nmos": "N-channel MOSFET",
            "piezo": "piezo buzzer", "tmp36": "temperature sensor", "hcsr04": "distance sensor",
            "2n2222": "NPN transistor", "tip120": "Darlington transistor", "1n4007": "rectifier diode",
            "inductor": "inductor (coil)", "dc_motor": "DC motor", "relay": "relay", "pir": "PIR motion sensor",
            "sound_sensor": "sound sensor", "soil_probe": "soil moisture probe", "ds3231": "clock (DS3231, I2C)",
            "mpu6050": "motion sensor (MPU-6050, I2C)", "ssd1306": "OLED display (SSD1306, I2C)",
            "lcd_i2c": "16x2 LCD, I2C backpack", "dht11": "temperature + humidity (DHT11)",
            "slot_sensor": "slotted optical sensor", "line_sensor": "line sensor",
            "74hc595": "shift register (74HC595)", "l293d": "motor driver (L293D)", "uln2003": "driver (ULN2003)",
            "28byj48": "stepper (28BYJ-48)", "lcd1602": "16x2 LCD", "i2c_lcd": "16x2 display (I2C)",
            "ds18b20": "temperature (DS18B20)",
            "touch_plate": "touch plate (foil)",
            "pixel_ring": "WS2812B pixel ring",
            "rc522": "RC522 card reader",
            "vs1838b": "infrared receiver"}.get(p.kind, p.kind.replace("_", " "))


def _value_label(p):
    if isinstance(p, P.LED):
        return "%s LED" % p.color
    if isinstance(p, P.LightSensor):
        return _si(p.ohms, "Ω")
    if isinstance(p, P.RealTimeClock):
        return "DS3231 · 0x68"
    if isinstance(p, P.MotionSensor6050):
        return "MPU-6050 · 0x%02X" % p.address
    if isinstance(p, P.OledDisplay):
        return "SSD1306 · 0x%02X" % p.address
    if isinstance(p, (P.Resistor, P.Potentiometer)):
        return _si(p.ohms, "Ω")
    if isinstance(p, P.Piezo):
        return "piezo %s" % _si(p.farads, "F")
    if isinstance(p, P.Servo):
        return "SG90 · %s · arm %.0f°" % (p.load, p.angle)
    if isinstance(p, P.TMP36):
        return "TMP36 · %g °C" % p.celsius
    if isinstance(p, P.Ultrasonic):
        return "HC-SR04 · %s" % ("nothing" if p.distance_cm is None else "%g cm" % p.distance_cm)

    if isinstance(p, P.Inductor):
        return _si(p.henries, "H")
    if isinstance(p, P.Motor):
        return "130 motor" + (" · stalled" if p.stalled else "")
    if isinstance(p, P.Relay):
        return "5 V relay"
    if isinstance(p, P.MotionSensor):
        return "HC-SR501 · " + ("motion" if p.motion else "still")
    if isinstance(p, P.SoundSensor):
        return "LM393 · " + ("loud" if p.loud else "quiet")
    if isinstance(p, P.SoilProbe):
        return _si(p.ohms, "Ω")
    if isinstance(p, P.I2cLcd):
        return "LCD 0x%02X" % p.address
    if isinstance(p, P.Capacitor):
        return _si(p.farads, "F")
    if isinstance(p, P.VoltageSource):
        return _si(p.volts, "V")
    if isinstance(p, P.Switch):
        return "closed" if p.closed else "open"
    if isinstance(p, P.NPN):
        return "NPN 2N2222" if isinstance(p, P.NPN2N2222) else "NPN 2N3904"
    if isinstance(p, P.Darlington):
        return "TIP120 Darlington"
    if isinstance(p, P.Rectifier):
        return "1N4007"
    if isinstance(p, P.NMOS):
        return "MOSFET 2N7000"
    if isinstance(p, P.Regulator):
        return "%s regulator" % _si(p.volts, "V")

    if isinstance(p, P.HumiditySensor):
        return "DHT11 · %s" % p.nodes[1]

    if isinstance(p, P.SlotSensor):
        return "%d slots" % p.slots

    if isinstance(p, P.LineSensor):
        return "sees %s" % p.over

    if isinstance(p, P.ShiftRegister):
        return "shift " + format(p.shift, "08b")
    if isinstance(p, P.MotorDriver):
        return "L293D"

    if isinstance(p, P.DarlingtonArray):
        return "ULN2003"
    if isinstance(p, P.Stepper):
        return "28BYJ-48"
    if isinstance(p, P.PixelRing):
        return "%d pixels" % p.count
    if isinstance(p, P.CardReader):
        return ("card %s" % p.card.hex().upper()) if p.card is not None else "no card"
    if isinstance(p, P.IRReceiver):
        if p.remote is None or not p.remote.pressed:
            return "nothing sent yet"
        return "last sent: %s" % p.remote.pressed[-1][0]
    return ""
