"""The bench: a circuit drawn with funground, live. A simple circuit is drawn as a circuit diagram (diagram.py places the
parts and wires) with a list of its parts and a chart; any other is a card for each part with its meters. LEDs glow with
their computed current; switches click, buttons press, knobs and light sensors slide; the chart (or scope) draws
voltages over time. In the diagram, a voltmeter and a four-digit display are rows of the list.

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
arrows); ``voltmeter=("a", "GND")`` adds a voltmeter (a card, or a row beside the diagram with "+" and "−" marks in
it) whose leads move to the next net when clicked; pointing at
the scope reads every trace at that moment, and a click there leaves a marker to measure time and volts from.
"""
from __future__ import annotations

import math

import funground as f

from . import diagram as D
from . import hd44780
from . import parts as P
from .board import Nano, Pin, Supply
from .chart import ADC_TOP, Chart, counts
from .chart import frame as chart_frame
from .chart import height_for as chart_height
from .circuit import _si
from .display import DISPLAY, LETTERS, FourDigitDisplay
from .instruments import BOARD, Voltmeter, flow, ground_first
from .scope import Scope

CARD_W, CARD_H, GAP = 196, 124, 12
LIST_WIDTH = 250                                        # the parts list's least width beside the diagram
DOTS_MIN_AMPS = 5e-5                                    # under 50 microamps the current is not shown moving
DOT_EDGES, DOT_SPEEDS = (1e-3, 1e-2), (24, 56, 110)     # pixels a second: under 1 mA slow, under 10 mA, then fast
DOT_SPACING, MAX_DOTS = 18, 60
PAPER = (250, 247, 240)
INK = (40, 44, 52)
FAINT = (140, 140, 140)
FLOW = (214, 120, 20)                                   # the current arrows: amber, apart from ink and the problems
PLUS, MINUS = (200, 30, 30), INK                        # a voltmeter's two leads, red and black as on a real meter
METER_SAYS = ("A voltmeter reads the difference in voltage between its two leads, and draws no current. Click the "
              "left half to move the + lead to the next net, the right half to move the − lead.")
TRACE_COLORS = ["#E4572E", "#2E86AB", "#76B041", "#F2A541", "#8E44AD", "#17BEBB"]
LED_COLORS = {"red": (235, 50, 40), "orange": (255, 140, 20), "yellow": (250, 215, 30), "green": (60, 200, 70),
              "blue": (50, 110, 255), "white": (245, 245, 255)}
PROBLEM_COLORS = {"over_rating": (210, 40, 40), "short": (210, 40, 40), "no_ground": (210, 40, 40),
                  "open": (225, 150, 20), "floating": (225, 150, 20), "reversed": (225, 150, 20),
                  "dropout": (225, 150, 20), "logic_not_settling": (225, 150, 20)}


class Bench:
    """Draws ``source`` (a Nano or a Circuit) as a circuit diagram, a list of its parts and a chart (or, for a circuit
    that is not a ladder, as cards and a scope), and lets the mouse work its controls.

    ``scope`` is the nets the chart follows: a list, or a dict of net to limit, ``{"A0": DARK}``, which draws a dashed
    line at the limit in the units of that line (an analog pin in 0 to 1023, any other net in volts)."""

    def __init__(self, source, scope=(), scope_seconds=5.0, x=0, y=0, columns=3, title=None, voltmeter=None,
                 clock=None, scope_time_base=None):
        self.nano = source if isinstance(source, Nano) else None
        self.circuit = source.circuit if self.nano else source
        # scope_time_base: seconds a division, ten across (overrides scope_seconds); with a clock, whole steps of it
        self.scope = (Scope(list(scope), scope_seconds, time_base=scope_time_base, step=clock.h if clock else None)
                      if scope else None)
        self._chart = Chart(self.circuit, scope, self.nano.ANALOG_PINS if self.nano else ()) if scope else None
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
        self._picked = None                             # the part last pointed at: a tall window shows only its row
        self._hits = None                               # what the mouse can point at in the diagram, as drawn
        self._lines = {}                                # a sentence -> its lines, for the parts list
        self._layout, self._layout_revision, self._why = None, None, ""
        self._dragging = None
        self._holding = set()                           # sensors the mouse is holding active (a wave, a clap)
        self._was_pressed = False
        self._was_space = False
        self.result = self.nano.result if self.nano else self.circuit.solve()
        self._revision = self.circuit.revision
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
        """The nets a voltmeter lead can move to: ground first, then every net a card's part touches; beside a diagram,
        only those it draws, so a learner always sees where the lead is."""
        nets = ["GND"]
        for p in self.cards():
            for n in getattr(p, "nodes", ()):
                if n not in nets:
                    nets.append(n)
        layout = self._placed()
        if layout is not None:
            nets = [n for n in nets if _touch(layout, n) is not None]
        return ground_first(nets)

    def _card_box(self, k):
        col, row = k % self.columns, k // self.columns
        return (self.x + 16 + col * (CARD_W + GAP), self.y + 56 + row * (CARD_H + GAP), CARD_W, CARD_H)

    def _placed(self):
        """Where the diagram puts the parts and wires (``diagram.Layout``), made once and kept until the circuit's
        parts change; None when the circuit is not a ladder (then the bench draws cards, and ``_why_cards()`` says
        why)."""
        if self._layout_revision != self.circuit.revision:
            self._layout_revision = self.circuit.revision
            self._why = ""
            try:
                self._layout = D.place(self.circuit, self.nano)
            except D.NotALadder as e:
                self._layout = None
                if D.learner_parts(self.circuit):
                    self._why = "This circuit is too large for a diagram, so its parts are shown as cards."
        return self._layout

    def _why_cards(self):
        """The sentence the bench shows when it draws cards in place of the diagram, or "" when there is no need."""
        self._placed()
        return self._why

    def _instruments(self):
        """What has a row of its own beside the diagram and no symbol in it: the voltmeter and any display."""
        return ([self.voltmeter] if self.voltmeter else []) + self.displays()

    def _targets(self):
        """What the mouse can point at, as (part, (x, y, w, h)): the cards, or the diagram's parts and list rows."""
        if self._hits is not None and self._placed() is not None:
            return self._hits
        return [(p, self._card_box(k)) for k, p in enumerate(self.cards())]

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
        self._sample(self.result)
        return self.result

    def _sample(self, result):
        """The scope takes a reading, and the chart notes which outputs are on at the time of it."""
        if self.scope:
            before = self.scope.last_time
            self.scope.sample(result)
            if self.scope.last_time != before:
                self._chart.sample(self.scope.last_time, self.scope.seconds)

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
        self._sample(result)

    def _mouse(self):
        mx, my, pressed = f.mouse_x, f.mouse_y, f.is_mouse_pressed
        clicked = pressed and not self._was_pressed
        self._was_pressed = pressed
        self.hover = None
        for p, (x, y, w, h) in self._targets():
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
        if self.hover and not isinstance(self.hover, (Voltmeter, FourDigitDisplay)):
            self._picked = self.hover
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
        layout = self._placed()
        if layout is not None:
            self._draw_diagram(layout)
        else:
            self._hits = None
            if self._why:
                f.fill(*FAINT)
                f.text_size(12)
                f.text(self._why, self.x + 16, self.y + 50)
            for k, p in enumerate(self.cards()):
                self._card(p, *self._card_box(k))
            right = self.x + 16 + self.columns * (CARD_W + GAP) + 8
            if self.scope:
                self._scope(right, self.y + 56, f.width - right - 16, 220)
                self._notes(right, self.y + 290, f.width - right - 16)
            else:
                self._notes(right, self.y + 56, f.width - right - 16)
        f.pop()

    # --- the circuit diagram (docs/design/Circuit_Diagram.md in lekhagar) -------------------------------------------
    def _draw_diagram(self, layout):
        """The diagram on the left, the chart under it and the parts list on the right; in a window taller than it is
        wide, the diagram, the chart, and under them only the row of the part pointed at."""
        wide = f.width >= f.height
        left, top = self.x + 16, self.y + 46
        s = min(1.0, (f.width - 32 - (LIST_WIDTH + 16 if wide else 0)) / layout.width)
        self._hits = []
        self._diagram(layout, left, top, s)
        below = top + layout.height * s + 10
        shown = layout.width * s if wide else f.width - 32
        if self.scope:
            height = chart_height(len(self.scope.nets))
            self._scope(left, below, shown, height)
            below += height + 10
        if wide:
            x, w = left + shown + 16, f.width - (left + shown + 16) - 16
            end = self._parts_list(layout, x, top, w)
            if not self.scope:                          # with no chart there is room under the diagram
                self._problem_lines(left, below + 14, shown)
            elif end is not None:
                self._problem_lines(x, end, w)
        else:
            for p in self._instruments():               # a lead can only be moved from a row that is there
                below += self._row(p, left, below, f.width - 32) + 8
            part = self._picked
            if part is None:
                f.no_stroke()
                f.fill(*INK)
                f.text_size(13)
                f.text("Point at a part to see what it is doing, and why.", left, below + 14)
                below += 30
            else:
                below += self._row(part, left, below, f.width - 32) + 8
            self._problem_lines(left, below, f.width - 32)

    def _diagram(self, layout, ox, oy, s):
        """Wires, board, parts, labels and current, in the layout's own pixels scaled by ``s`` from (ox, oy)."""
        colors = {n: TRACE_COLORS[k % len(TRACE_COLORS)] for k, n in enumerate(self.scope.nets)} if self.scope else {}
        pins = {p.nodes[0]: p for p in self.circuit.parts if _is_pin(p)}
        f.push()
        f.translate(ox, oy)
        f.scale(s)
        f.stroke(*INK)
        f.stroke_width(2.5)
        f.no_fill()
        for wire in layout.wires:
            for p, q in wire.segments():
                f.line(p[0], p[1], q[0], q[1])
        b = layout.board
        f.fill(226, 233, 245)
        f.rect(b.x, b.y, b.w, b.h, 12)
        f.no_stroke()
        for item in layout.items:
            self._diagram_item(layout, item, colors, pins, ox, oy, s)
        for j in layout.junctions:
            if j.loose:                                 # an open ring: nothing is joined here
                f.fill(*PAPER)
                f.stroke(*INK)
                f.stroke_width(2)
                f.circle(j.x, j.y, 10)
                f.no_stroke()
            else:
                f.fill(*INK)
                f.circle(j.x, j.y, 9)
        for pin in layout.pins:
            f.fill(colors.get(pin.net, INK))
            f.circle(pin.x, pin.y, 12)
        self._current(layout)
        if self.voltmeter:
            self._probes(layout)
        f.pop()

    def _diagram_item(self, layout, item, colors, pins, ox, oy, s):
        box, kind = item.box, item.kind
        left = item.side == "left"
        if kind == "part":
            self._diagram_part(layout, item, ox, oy, s)
        elif kind == "label":
            p = self.circuit[item.name]
            f.fill(*INK)
            f.text_style("bold")
            f.text_size(12)
            f.text_align("right" if left else "left", "baseline")
            tx = box.right if left else box.x
            f.text(p.name, tx, box.y + 14)
            f.text_style("normal")
            f.fill(*FAINT)
            f.text_size(11)
            plain, value = _plain_name(p), _value_label(p)
            f.text(plain, tx, box.y + 29)
            if value and value != plain:                # "yellow LED" says it already
                f.text(value, tx, box.y + 44)
        elif kind == "volts" and self.result and self.result.ok:
            f.fill(colors.get(item.name, INK))
            f.text_style("bold")
            f.text_size(12)
            f.text_align("left" if left else "right", "baseline")
            f.text(_si(self.result.v(item.name), "V"), box.x if left else box.right, box.bottom - 3)
            f.text_style("normal")
        elif kind == "pin":
            f.fill(*INK)
            f.text_style("bold")
            f.text_size(12)
            f.text_align("left" if left else "right", "baseline")
            f.text(item.name, box.x if left else box.right, box.y + 13)
            f.text_style("normal")
            if item.name in pins:
                self._hits.append((pins[item.name], (ox + s * (box.x - 8), oy + s * (box.y - 4), s * (box.w + 16),
                                                     s * (box.h + 8))))
        elif kind == "note" and self.result and self.result.ok:
            f.fill(*FAINT)
            f.text_size(11)
            f.text_align("left" if left else "right", "baseline")
            f.text("reads %d" % counts(self.result.v(item.name)), box.x if left else box.right, box.y + 12)
        elif kind == "loose":
            f.fill(*PROBLEM_COLORS["open"])
            f.text_style("bold")
            f.text_size(12)
            f.text_align("left" if not left else "right", "baseline")
            f.text("not joined", box.right if left else box.x, box.y + 12)
            f.text_style("normal")
        elif kind == "title":
            f.fill(*INK)
            f.text_style("bold")
            f.text_size(16)
            f.text_align("center", "baseline")
            f.text(item.name, box.x + box.w / 2, box.y + 18)
            f.text_style("normal")
            f.fill(*FAINT)
            f.text_size(11)
            source = self.circuit[layout.source] if layout.source else None
            f.text("%s battery" % _si(source.volts, "V") if source else "runs your code", box.x + box.w / 2,
                   box.y + 34)
        elif kind == "light" and self._shows_board_light():
            self._board_light(box)
        f.text_align("left", "baseline")

    def _shows_board_light(self):
        """The board's own LED is drawn when the sketch uses pin 13 (it is wired to it)."""
        if "L" not in {p.name for p in self.circuit.parts}:
            return False
        d13 = next((p for p in self.circuit.parts if _is_pin(p) and p.nodes[0] == "D13"), None)
        return (d13 is not None and d13.mode == "output") or any(
            "D13" in p.nodes for p in D.learner_parts(self.circuit))

    def _board_light(self, box):
        light = self.circuit["L"]
        glow = min(1.0, light.brightness(self.result.solution)) if self.result and self.result.ok else 0.0
        f.stroke(*INK)
        f.stroke_width(1.5)
        f.fill(*(round(off + (on - off) * glow) for off, on in zip((200, 200, 205), LED_COLORS["orange"])))
        f.circle(box.x + 8, box.y + 10, 12)
        f.no_stroke()
        f.fill(*INK)
        f.text_size(11)
        f.text("L", box.x + 20, box.y + 14)

    def _diagram_part(self, layout, item, ox, oy, s):
        """One part's symbol, turned so its first end is where the column's net is; boxed when pointed at."""
        p = self.circuit[item.name]
        column = next(c for c in layout.columns if p.name in c.parts)
        k = column.parts.index(p.name)
        box = item.box
        cx, cy = box.x + box.w / 2, box.y + box.h / 2
        problems = self._problems_for(p)
        self._hits.append((p, (ox + s * box.x, oy + s * box.y, s * box.w, s * box.h)))
        if p is self.hover or problems:
            f.stroke_width(3)
            f.stroke(*(PROBLEM_COLORS.get(problems[0].kind, FAINT) if problems else (230, 180, 0)))
            f.fill(255, 215, 0, 40)
            f.rect(box.x, box.y, box.w, box.h, 10)
        f.push()
        f.translate(cx, cy)
        f.rotate(90 if p.nodes[0] == column.nets[k] else -90)
        f.stroke(*INK)
        f.stroke_width(2)
        reach = 16 if isinstance(p, (P.LightSensor, P.SoilProbe)) else 24
        for end in (-1, 1):
            f.line(end * 28, 0, end * reach, 0)       # the wire, to the symbol's own leads
        self._symbol(p, 0, 0)
        f.pop()
        if isinstance(p, P.Potentiometer):              # its wiper, an arrow in from the side nearest the board
            toward = -1 if column.side == "right" else 1
            f.stroke(*INK)
            f.stroke_width(2)
            f.line(cx + toward * 28, cy, cx + toward * 8, cy)
            f.line(cx + toward * 8, cy, cx + toward * 14, cy - 4)
            f.line(cx + toward * 8, cy, cx + toward * 14, cy + 4)
        f.no_stroke()

    # --- the current, moving along the wires (FC-D-024) ---------------------------------------------------------
    def _current(self, layout):
        if not (self.arrows and self.result and self.result.ok):
            return
        paths = []
        for column in layout.columns:
            fl = flow(self.circuit[column.parts[0]], self.result.solution)
            if fl.amps < DOTS_MIN_AMPS:
                continue
            down = fl.source == column.nets[0]
            paths.append((column.path if down else column.path[::-1], fl.amps))
        if not paths:
            return
        f.no_stroke()
        f.fill(*FLOW)
        total = sum(_length(path) for path, _ in paths)
        spacing = max(DOT_SPACING, total / MAX_DOTS)
        boxes = [i.box for i in layout.items if i.kind == "part"]
        for path, amps in paths:
            speed = DOT_SPEEDS[sum(amps >= edge for edge in DOT_EDGES)]
            along = (self.circuit.time * speed) % spacing
            for x, y in _along(path, spacing, along):
                if not any(box.holds(x, y) for box in boxes):          # dots run along wires, not through parts
                    f.circle(x, y, 7)

    # --- the voltmeter's leads, marked where they touch -----------------------------------------------------------
    def _probes(self, layout):
        taken = []
        for net, color in ((self.voltmeter.plus, PLUS), (self.voltmeter.minus, MINUS)):
            touch = _touch(layout, net)
            if touch is None:
                continue
            x, y, toward = touch
            cx = x + 17 * toward
            while (cx, y) in taken:                     # both leads on one net: side by side
                cx += 19 * toward
            taken.append((cx, y))
            f.stroke(*color)
            f.stroke_width(2)
            f.line(x, y, cx, y)
            f.no_stroke()
            f.fill(*color)
            f.circle(cx, y, 18)
            f.stroke(255)
            f.stroke_width(2.5)
            f.line(cx - 4, y, cx + 4, y)
            if color == PLUS:
                f.line(cx, y - 4, cx, y + 4)
            f.no_stroke()

    # --- the parts list: one row for each part and each pin that is used ----------------------------------------
    def _parts_list(self, layout, x, y, w):
        """The rows, from (x, y) down; returns where the next thing may go, or None if not every row fitted."""
        for p in self._instruments():                   # first, so they are never the rows left out
            y += self._row(p, x, y, w) + 6
        used = {pin.net for pin in layout.pins}
        rows = [self.circuit[n] for n in layout.part_names()]
        rows += [p for p in self.circuit.parts if _is_pin(p) and p.nodes[0] in used]
        shown = self._shown(rows)
        for p in rows:
            h = self._row(p, x, y, w, p is shown, limit=f.height - 12)
            if h is None:
                return None
            y += h + 6
        return y

    def _shown(self, rows):
        """The part whose row says what it is doing: the one pointed at, else the one last pointed at, else the first
        LED (or the first part). Every row's sentence would be a screenful of text a frame, which Play draws slowly
        (S-506, measured in docs/developer/Instruments.md)."""
        for p in (self.hover, self._picked):
            if p in rows:
                return p
        return next((p for p in rows if isinstance(p, P.LED)), rows[0])

    def _connects(self, p):
        """Where a part's ends are, in words."""
        ends = " to ".join(dict.fromkeys((p.nodes[0], p.nodes[-1]))) if not _is_pin(p) else ""
        if isinstance(p, P.Potentiometer):
            ends += ", wiper to " + p.nodes[1]
        if _is_pin(p):
            mine = [q.name for q in D.learner_parts(self.circuit) if p.nodes[0] in q.nodes]
            ends = "joins the board to " + (", ".join(mine) if mine else "nothing")
        else:
            ends = "connects " + ends
        return ends

    def _row(self, p, x, y, w, shown=True, limit=None):
        """A part's row; returns its height (None, and nothing drawn, if it would pass ``limit``). Pointing at it marks
        the part in the diagram too. The row of the ``shown`` part says what it is doing, and its volts, current and
        power."""
        if isinstance(p, Voltmeter):
            return self._meter_row(p, x, y, w)
        if isinstance(p, FourDigitDisplay):
            return self._display_row(p, x, y, w)
        ends = self._connects(p)
        said = self._wrapped(self.result.explain(p.name) if self.result and self.result.ok else "Not solved.",
                             w - 20) if shown else []
        control = self._control(p)
        h = 42 + (15 * len(said) + 22 if shown else 0) + (32 if control or isinstance(p, P.Switch) else 0)
        if limit is not None and y + h > limit:
            return None
        problems = self._problems_for(p)
        self._row_frame(p, x, y, w, h, problems[0].kind if problems else None)
        f.fill(*INK)
        f.text_style("bold")
        f.text_size(13)
        f.text(p.name, x + 10, y + 18)
        name_end = x + 10 + f.text_width(p.name)
        f.text_style("normal")
        f.fill(*FAINT)
        f.text_size(11)
        if not _is_pin(p):                              # "pin A0" is plain already
            f.text(_plain_name(p), name_end + 8, y + 18)
        f.text(ends, x + 10, y + 32)
        f.fill(*INK)
        f.text_size(12)
        for k, line in enumerate(said):
            f.text(line, x + 10, y + 52 + 15 * k)
        if shown and self.result and self.result.ok:
            r = P.report(p, self.result.solution)
            volts, amps = r.get("volts", 0.0), r.get("amps", 0.0)
            f.fill(90, 90, 90)
            f.text("%s · %s · %s" % (_si(volts, "V"), _si(amps, "A"), _si(r.get("watts", volts * amps), "W")),
                   x + 10, y + 52 + 15 * len(said))
        if control:
            self._slider(x, y, w, h, *control)
        elif isinstance(p, P.Switch):
            f.fill(*FAINT)
            f.text_size(10)
            f.text("hold to press" if p.momentary else "click to switch", x + 10, y + h - 8)
        return h

    def _row_frame(self, p, x, y, w, h, problem=None):
        """A row's box, marked when pointed at or when something is wrong (``problem`` its kind); the mouse can point
        at it."""
        f.stroke_width(2 if problem or p is self.hover else 1)
        f.stroke(*(PROBLEM_COLORS.get(problem, FAINT) if problem else (230, 180, 0) if p is self.hover
                   else (205, 200, 190)))
        f.fill(*((255, 245, 205) if p is self.hover else (255, 255, 255)))
        f.rect(x, y, w, h, 8)
        f.no_stroke()
        self._hits.append((p, (x, y, w, h)))

    def _meter_row(self, meter, x, y, w):
        said = self._wrapped(METER_SAYS, w - 20) if meter is self.hover else []
        volts, wrong = self._meter_reading(meter)
        h = 82 + (14 if wrong else 0) + 15 * len(said)
        self._row_frame(meter, x, y, w, h)
        f.fill(*INK)
        f.text_style("bold")
        f.text_size(13)
        f.text("voltmeter", x + 10, y + 18)
        at = x + 10
        for sign, net, color in (("+", meter.plus, PLUS), ("−", meter.minus, MINUS)):
            text = "%s %s" % (sign, net)
            if _touch(self._layout, net) is None:       # a net inside the board or a display
                text += " (not drawn)"
            f.fill(*color)
            f.text(text, at, y + 34)
            at += f.text_width(text) + 14
        f.text_style("normal")
        f.fill(*INK)
        f.text_size(22)
        f.text(volts, x + 10, y + 60)
        f.fill(*PROBLEM_COLORS["floating"])
        f.text_size(11)
        if wrong:
            f.text(wrong, x + 10, y + 74)
        f.fill(*INK)
        f.text_size(12)
        for k, line in enumerate(said):
            f.text(line, x + 10, y + 70 + (14 if wrong else 0) + 15 * k)
        f.fill(*FAINT)
        f.text_size(10)
        f.text("click left: move +   ·   right: move −", x + 10, y + h - 8)
        return h

    def _display_row(self, d, x, y, w):
        h = 124
        self._row_frame(d, x, y, w, h, self._display_problem(d))
        f.fill(*INK)
        f.text_style("bold")
        f.text_size(13)
        f.text(d.name, x + 10, y + 18)
        f.text_style("normal")
        f.fill(*FAINT)
        f.text_size(11)
        f.text("4 digits · common %s" % d.common, x + 10, y + 34)
        self._display_face(d, x, y, w, h)
        return h

    def _wrapped(self, text, width):
        """``text`` broken into lines no wider than ``width`` at size 12. A sentence is measured once and kept: the
        words are measured one by one, which costs more than drawing the line."""
        key = (text, round(width))
        lines = self._lines.get(key)
        if lines is None:
            if len(self._lines) > 200:
                self._lines.clear()
            f.text_size(12)
            lines, line = [], ""
            for word in text.split():
                if line and f.text_width(line + " " + word) > width:
                    lines.append(line)
                    line = word
                else:
                    line = (line + " " + word).strip()
            self._lines[key] = lines = lines + [line]
        return lines

    def _problem_lines(self, x, y, w):
        if not (self.result and self.result.problems):
            return
        f.no_stroke()
        f.fill(*PROBLEM_COLORS["over_rating"])
        f.text_size(12)
        for q in self.result.problems:
            if y > f.height - 30:
                break
            text = "• " + str(q)
            f.text_box(text, x, y, w, f.height - y - 10)
            y += 16 * max(1, round(f.text_width(text) / w + 0.5)) + 8

    def _title(self):
        f.no_stroke()
        f.fill(*INK)
        f.text_size(20)
        f.text_align("left", "baseline")
        f.text(self.title, self.x + 16, self.y + 34)
        room = f.width - 16 - (self.x + 16 + f.text_width(self.title)) - 12
        f.text_size(13)
        f.fill(*FAINT)
        said = "circuit time %.2f s" % self.circuit.time
        state = said + "   ·   " + ("paused (Space)" if self.paused else "running (Space pauses)")
        f.text_align("right", "baseline")
        f.text(state if f.text_width(state) <= room else said, f.width - 16, self.y + 34)   # a phone has no Space key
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
        control = self._control(p)
        if control:
            self._slider(x, y, w, h, *control)
        elif isinstance(p, (P.MotionSensor, P.SoundSensor)):
            f.fill(*FAINT)
            f.text_size(10)
            f.text("hold to wave" if isinstance(p, P.MotionSensor) else "hold to clap", x + 12, y + h - 8)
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

    def _control(self, p):
        """The slider a part has on its card or its row, as (how far along it is, 0 to 1, and its label), or None."""
        if isinstance(p, P.Potentiometer):
            return p.turn, "turn %d%%" % round(100 * p.turn)
        if isinstance(p, P.LightSensor):
            return math.log10(max(p.lux, 1)) / 4, "%g lux" % p.lux
        if isinstance(p, P.SoilProbe):
            return p.moisture, "moisture %d%%" % round(100 * p.moisture)
        if isinstance(p, P.HumiditySensor):
            return min(1.0, max(0.0, p.celsius / 50)), "%g °C" % p.celsius
        if isinstance(p, P.SlotSensor):
            return min(1.0, max(0.0, p.turns_per_second / 10)), "%g turns/s" % p.turns_per_second
        if isinstance(p, P.LineSensor):
            return p.reflectance, "%d%% reflected" % round(100 * p.reflectance)
        if isinstance(p, P.TemperatureProbe):
            return min(1.0, max(0.0, (p.celsius + 20) / 80)), "feels %g °C" % p.celsius
        return None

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
        problem = self._display_problem(d)
        f.stroke_width(2 if problem or d is self.hover else 1)
        if problem:
            f.stroke(*PROBLEM_COLORS.get(problem, FAINT))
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
        self._display_face(d, x, y, w, h)

    def _display_problem(self, d):
        """The kind of thing wrong with a display, flickering counted as floating is coloured, or None."""
        problems = d.problems(self.result)
        if problems:
            return problems[0].kind
        hz = d.refresh_hertz()
        return "floating" if hz is not None and hz < DISPLAY["flicker_hertz"] else None

    def _display_face(self, d, x, y, w, h):
        """The four digits on their dark face and the line under them, for a card or a row ``w`` by ``h``."""
        hz = d.refresh_hertz()
        f.fill(30, 30, 34)
        f.rect(x + 10, y + 42, w - 20, 58, 4)
        rgb = LED_COLORS.get(d.color, LED_COLORS["red"])
        for k in range(4):
            self._digit(d, k + 1, x + 20 + k * 43, y + 48, rgb)
        f.text_size(11)
        if hz is None:
            line, color = ("held on, not multiplexed" if d.text().strip() else "dark"), FAINT
        elif hz < DISPLAY["flicker_hertz"]:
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
        volts, wrong = self._meter_reading(meter)
        f.fill(*INK)
        f.text_size(24)
        f.text(volts, x + 12, y + 72)
        if wrong:
            f.fill(*PROBLEM_COLORS["floating"])
            f.text_size(11)
            f.text(wrong, x + 12, y + 90)
        f.fill(*FAINT)
        f.text_size(10)
        f.text("click left: move +   ·   right: move −", x + 12, y + h - 8)

    def _meter_reading(self, meter):
        """What the voltmeter shows, and why it shows no number (or "")."""
        volts = meter.read(self.result)
        if volts is not None:
            avg = " avg" if hasattr(self.result.solution, "pieces") else ""
            return _si(volts, "V") + avg, ""
        solved = self.result is not None and self.result.ok
        return "—", "a lead is on a floating net" if solved else "not solved"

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
        """The chart: a line for each net in the units it is named in, its limit dashed, and the time each output pin
        was on shaded behind them (FC-D-023)."""
        self._scope_box = (x, y, w, h)
        f.stroke(205, 200, 190)
        f.stroke_width(1)
        f.fill(24, 28, 34)
        f.rect(x, y, w, h, 8)
        lines = self._chart.lines()
        frame = chart_frame(x, y, w, h, len(lines))
        plot = frame.plot
        top = max([5.0] + [v for ln in lines if not ln.analog for _, v in self.scope.trace(ln.net)]
                  + [ln.limit for ln in lines if not ln.analog and ln.limit is not None])

        def height(line, value):                        # how far up the chart a value is, 0 to 1
            return value / (ADC_TOP if line.analog else top)

        f.stroke(55, 62, 72)
        for k in range(1, 5):
            f.line(plot.x, plot.y + plot.h * k / 5, plot.right, plot.y + plot.h * k / 5)
        for t in self.scope.divisions():                # the time base's grid: fixed times, scrolling left
            gx = self._scope_x(t, x, w)
            f.line(gx, plot.y, gx, plot.bottom)
        self._on_times(x, w, frame)
        for k, line in enumerate(lines):
            color = TRACE_COLORS[k % len(TRACE_COLORS)]
            if line.limit is not None:
                self._dashed(color, plot.x, plot.right, plot.bottom - plot.h * height(line, line.limit))
            trace = self.scope.trace(line.net)
            text = "%s  %s" % (line.name, self._reading(line, trace[-1][1])) if trace else line.name
            if line.limit is not None:
                text += "   (limit %s)" % self._worded(line, line.limit)
            f.no_stroke()
            f.fill(color)
            f.text_size(12)
            f.text(text, frame.legend[k].x + 4, frame.legend[k].bottom - 4)
            if len(trace) < 2:
                continue
            end = trace[-1][0]
            f.stroke(color)
            f.stroke_width(2)
            f.no_fill()
            f.begin_shape()
            for t, v in trace:
                f.vertex(plot.x + plot.w * (1 - (end - t) / self.scope.seconds),
                         plot.bottom - plot.h * height(line, self._chart.value(line, v)))
            f.end_shape()
        f.no_stroke()
        f.fill(150, 155, 165)
        f.text_size(10)
        f.text_align("right", "baseline")
        ranges = (["0 to %d" % ADC_TOP] if any(ln.analog for ln in lines) else []) + (
            ["%g V top" % top] if any(not ln.analog for ln in lines) else [])
        f.text("%s · %s" % (" · ".join(ranges), self.scope.label()), frame.scale.right - 2, frame.scale.bottom - 3)
        f.text_align("left", "baseline")
        self._scope_cursors(x, y, w, h)

    def _reading(self, line, volts):
        """A voltage as the chart names it: a whole number for an analog pin, volts for any other net."""
        return self._worded(line, self._chart.value(line, volts))

    @staticmethod
    def _worded(line, value):
        return "%d" % value if line.analog else _si(value, "V")

    def _dashed(self, color, x0, x1, y):
        f.stroke(color)
        f.stroke_width(1.5)
        for x in range(int(x0), int(x1) - 6, 12):
            f.line(x, y, x + 6, y)

    def _on_times(self, x, w, frame):
        """Behind the lines, a band for each stretch an output pin was on, named after what it drives; its name goes in
        the strip above the plot, at the band's own x."""
        plot, strip = frame.plot, frame.band
        last = self.scope.last_time
        if last is None:
            return
        f.no_stroke()
        for net, runs in self._chart.on_runs(last).items():
            driven = self._chart.driven(net)
            part = next((p for p in self.circuit.parts if p.name == driven), None)
            rgb = LED_COLORS.get(getattr(part, "color", None), (255, 215, 0))
            for a, b in runs:
                x0, x1 = max(plot.x, self._scope_x(a, x, w)), min(plot.right, self._scope_x(b, x, w))
                if x1 <= x0:
                    continue
                f.fill(*rgb, 70)
                f.rect(x0, plot.y, x1 - x0, plot.h)
                if x1 - x0 > 60:
                    f.fill(*rgb)
                    f.text_size(11)
                    f.text_align("center", "baseline")
                    f.text("%s on" % driven, (x0 + x1) / 2, strip.bottom - 3)
                    f.text_align("left", "baseline")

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
        for ln in self._chart.lines():
            here = self.scope.at(ln.net, self.cursor)
            if here is None:
                continue
            line = "%s  %s" % (ln.net, self._reading(ln, here[1]))
            there = self.scope.at(ln.net, self.marker) if self.marker is not None else None
            if there is not None:
                line += "   Δ%s %s" % ("" if ln.analog else "V", self._worded(ln, self._chart.value(ln, here[1]) - self._chart.value(ln, there[1])))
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


def _touch(layout, net):
    """Where a voltmeter's lead touches ``net`` in the diagram, and which way (-1 left, 1 right) its mark stands from
    there, clear of the labels; None when the net is not drawn. A dot or loose end in a column is chosen before a pin
    on the board's edge."""
    middle = layout.board.x + layout.board.w / 2
    for j in layout.junctions:
        if j.net == net and (j.labelled or j.loose):
            away = 1 if j.x > middle else -1            # the side of its column away from the board
            return j.x, j.y, -away if j.loose else away  # "not joined" is written on the away side
    for pin in layout.pins:
        if pin.net == net:
            return pin.x, pin.y, 1 if pin.side == "right" else -1
    return None


def _length(path):
    return sum(math.dist(p, q) for p, q in zip(path, path[1:]))


def _along(path, spacing, offset):
    """Points on a path of corners, ``spacing`` apart, the first ``offset`` from its start."""
    found, walked, d = [], 0.0, offset
    for p, q in zip(path, path[1:]):
        size = math.dist(p, q)
        while d < walked + size:
            t = (d - walked) / size
            found.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
            d += spacing
        walked += size
    return found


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


def _plain_name(p):
    """What a part is, in plain words, for a learner who sees only its code name ("R1"): "resistor", "yellow LED",
    "light sensor". A part kind with no words of its own is called by its kind."""
    if isinstance(p, P.LED):
        return "%s LED" % p.color
    if isinstance(p, P.Resistor):
        return "resistor"
    if isinstance(p, P.Potentiometer):
        return "knob"
    if isinstance(p, P.LightSensor):
        return "light sensor"
    if isinstance(p, P.Switch):
        return "push button" if p.momentary else "switch"
    if isinstance(p, P.Capacitor):
        return "capacitor"
    if isinstance(p, P.VoltageSource):
        return "battery"
    return _kind_label(p)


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
