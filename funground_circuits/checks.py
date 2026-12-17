"""Check a program against the simulated board before you flash it (FC-S-022, CIR-25).

You say what the board should do, as a list of checks; the runner runs your program on the simulated Nano or Uno,
in the circuit's own time, and says which check failed first and at what time.

    from funground_circuits import checks

    def blink(board):                  # a program: yield is delay(), in seconds
        board.mode(13, "output")
        while True:
            board.write(13, 1)
            yield 0.5
            board.write(13, 0)
            yield 0.5

    report = checks.run(uno, blink, [
        checks.high("D13", at=0.25),
        checks.toggles("D13", every=0.5),
        checks.lit("L", at=0.25),
    ], seconds=3)
    print(report)                      # every check, and the first failure: its name and the time

**A program** is either a generator function (each ``yield seconds`` is Arduino's ``delay``) or a plain function
``loop(board, t)`` the runner calls every step, with ``t`` the circuit's time in seconds (Arduino's ``millis()`` /
1000). **Events** change the world at a time: ``checks.at(1.0, checks.set_lux("LDR1", 0.5))`` darkens the room.

**A level** is what a pin is at a moment: an output's written level, or, for anything else, what ``digital_read``
would give (HIGH above 3.0 V, LOW below 1.5 V). A pin doing PWM has no level; check its ``duty`` instead.

**The breadboard** (FC-S-004f): ``checks.matches_circuit(layout)`` and ``checks.all_placed(layout)`` (both at once:
``*checks.breadboard(layout)``) judge a ``breadboard.Layout`` against the board's circuit at the end of the run. A
layout that does not match, or is not finished, is a failed check with its reasons as ``explain()`` lines, never an
exception.

**Time** is the circuit's, in steps of ``step`` seconds (1 ms by default). Timings are checked to within ``slack``
(two steps by default), and every time the report gives is a step's time. Every number is simulated.
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field

from . import parts as P
from .board import PIN_MODEL, Pin, _pin_name

STEP = 0.001


# --- what was seen --------------------------------------------------------------------------------------------------

@dataclass
class Trace:
    """Everything the runner saw, one sample a step: ``times``, and for each pin and part watched its values."""
    times: list = field(default_factory=list)
    levels: dict = field(default_factory=dict)        # net -> [1, 0 or None (PWM, or in between with no history)]
    duties: dict = field(default_factory=dict)        # net -> [duty or None]
    amps: dict = field(default_factory=dict)          # part name -> [amps]
    board: object = None                              # the board the run used (the breadboard checks read its circuit)

    def edges(self, net):
        """(time, new level) each time a pin's level changed, the first sample included as an edge from nothing."""
        out, last = [], object()
        for t, level in zip(self.times, self.levels[net]):
            if level is not None and level != last:
                out.append((t, level))
                last = level
        return out


@dataclass
class Outcome:
    check: "Check"
    passed: bool
    time: float | None             # when it failed (or, for a pass, when it was decided)
    detail: str
    lines: list = field(default_factory=list)      # the reasons, one a line (the breadboard checks give them)

    def __str__(self):
        mark = "PASS" if self.passed else "FAIL"
        when = "" if self.time is None else f" (at {self.time:.3f} s)"
        return f"{mark}  {self.check.name}{when}: {self.detail}"

    def explain(self):
        """The outcome's line, then each reason on a line of its own, indented."""
        return "\n".join([str(self)] + ["      - " + line for line in self.lines])


@dataclass
class Report:
    outcomes: list
    seconds: float
    step: float
    built: object = None           # a breadboard.Built when the run was on the circuit a breadboard builds

    @property
    def passed(self):
        return all(o.passed for o in self.outcomes)

    @property
    def failures(self):
        """The failed checks, earliest failure first."""
        return sorted((o for o in self.outcomes if not o.passed),
                      key=lambda o: (float("inf") if o.time is None else o.time))

    @property
    def first_failure(self):
        f = self.failures
        return f[0] if f else None

    def __str__(self):
        lines = [o.explain() for o in self.outcomes]
        if self.built is not None:
            head = ("Run on the circuit the breadboard builds: " + ("the same as the document's." if self.built.same
                                                                     else "not the document's:"))
            lines = [head] + ["      - " + d for d in self.built.differences()] + lines
        first = self.first_failure
        if first is None:
            lines.append(f"All {len(self.outcomes)} checks passed over {self.seconds:g} s of simulated time "
                         f"(steps of {self.step * 1000:g} ms).")
        else:
            when = "" if first.time is None else f" at {first.time:.3f} s"
            lines.append(f"First failure: {first.check.name}{when}. "
                         f"{len(self.failures)} of {len(self.outcomes)} checks failed (simulated).")
        return "\n".join(lines)


# --- checks ---------------------------------------------------------------------------------------------------------

class Check:
    name = "check"
    nets: tuple = ()
    parts: tuple = ()

    def judge(self, trace: Trace, slack: float) -> Outcome:          # pragma: no cover - each kind has its own
        raise NotImplementedError


def _word(level):
    return {1: "HIGH", 0: "LOW", None: "neither (PWM, or between the thresholds)"}[level]


def _index(times, t):
    """The sample at or just after ``t``."""
    for k, when in enumerate(times):
        if when >= t - 1e-12:
            return k
    return None


class _Level(Check):
    def __init__(self, net, level, at=None, during=None):
        if (at is None) == (during is None):
            raise ValueError("give at= (one moment) or during=(start, end), not both and not neither")
        self.net, self.level, self.at, self.during = _pin_name(net), level, at, during
        self.nets = (self.net,)
        when = f"at {at:g} s" if at is not None else f"from {during[0]:g} s to {during[1]:g} s"
        self.name = f"{self.net} is {_word(level)} {when}"

    def judge(self, trace, slack):
        levels, times = trace.levels[self.net], trace.times
        if self.at is not None:
            k = _index(times, self.at)
            if k is None:
                return Outcome(self, False, self.at, "the run ended before then: give run() more seconds")
            seen = levels[k]
            ok = seen == self.level
            return Outcome(self, ok, times[k], f"it is {_word(seen)}" if not ok else "yes")
        start, end = self.during
        for t, seen in zip(times, levels):
            if start - 1e-12 <= t <= end + 1e-12 and seen != self.level:
                return Outcome(self, False, t, f"it was {_word(seen)}")
        if not times or times[-1] < end - 1e-12:
            return Outcome(self, False, end, "the run ended before then: give run() more seconds")
        return Outcome(self, True, end, "yes, throughout")


def high(net, at=None, during=None):
    """The pin is HIGH at a moment (``at=``) or throughout a stretch (``during=(start, end)``), in seconds."""
    return _Level(net, 1, at, during)


def low(net, at=None, during=None):
    """The pin is LOW at a moment or throughout a stretch."""
    return _Level(net, 0, at, during)


class _Toggles(Check):
    def __init__(self, net, every, start=0.0, until=None):
        if every <= 0:
            raise ValueError("every must be a time in seconds, more than 0")
        self.net, self.every, self.start, self.until = _pin_name(net), every, start, until
        self.nets = (self.net,)
        self.name = f"{self.net} changes every {every:g} s" + (f" from {start:g} s" if start else "")

    def judge(self, trace, slack):
        end = trace.times[-1] if self.until is None else min(self.until, trace.times[-1])
        edges = [(t, lv) for t, lv in trace.edges(self.net) if t <= end + 1e-12]
        before = [e for e in edges if e[0] < self.start - 1e-12]
        edges = before[-1:] + [e for e in edges if e[0] >= self.start - 1e-12]   # the level it had at the start
        if not edges:
            return Outcome(self, False, self.start, "it never had a level")
        prev = max(edges[0][0], self.start)
        changes = edges[1:]
        for k, (t, level) in enumerate(changes):
            gap = t - prev
            if k == 0 and gap <= self.every + slack:
                pass                                         # the first change may come any time up to `every`
            elif k == 0:
                return Outcome(self, False, t, f"its first change came {gap:.3f} s in, later than {self.every:g} s")
            elif abs(gap - self.every) > slack:
                return Outcome(self, False, t, f"it changed to {_word(level)} {gap:.3f} s after the last change, "
                                               f"not {self.every:g} s (± {slack:g} s)")
            prev = t
        due = prev + self.every + slack
        if due <= end + 1e-12:
            level = trace.levels[self.net][_index(trace.times, due)]
            return Outcome(self, False, due, f"it stayed {_word(level)}: the change due at "
                                             f"{prev + self.every:.3f} s never came")
        if not changes:
            return Outcome(self, False, end, "the run was too short to see a change: give run() more seconds")
        return Outcome(self, True, end, f"{len(changes)} changes, each {self.every:g} s (± {slack:g} s) apart")


def toggles(net, every, start=0.0, until=None):
    """The pin changes level every ``every`` seconds (a blink: HIGH for ``every``, LOW for ``every``), from ``start``
    to ``until`` (the end of the run if None)."""
    return _Toggles(net, every, start, until)


class _Becomes(Check):
    def __init__(self, net, level, after=0.0, within=None):
        self.net, self.level, self.after, self.within = _pin_name(net), level, after, within
        self.nets = (self.net,)
        limit = f" within {within:g} s" if within is not None else ""
        self.name = f"{self.net} becomes {_word(level)} after {after:g} s{limit}"

    def judge(self, trace, slack):
        deadline = None if self.within is None else self.after + self.within + slack
        for t, seen in zip(trace.times, trace.levels[self.net]):
            if t < self.after - 1e-12:
                continue
            if deadline is not None and t > deadline + 1e-12:
                break
            if seen == self.level:
                return Outcome(self, True, t, f"it did at {t:.3f} s")
        when = trace.times[-1] if deadline is None else min(deadline, trace.times[-1])
        k = _index(trace.times, when)
        return Outcome(self, False, when, f"it was still {_word(trace.levels[self.net][-1 if k is None else k])}")


def becomes(net, level, after=0.0, within=None):
    """The pin reaches ``level`` (1 or 0) some time after ``after`` seconds; with ``within``, no later than that many
    seconds after it. For "the light comes on within 0.1 s of the room going dark"."""
    return _Becomes(net, 1 if level else 0, after, within)


class _Duty(Check):
    def __init__(self, net, duty, at, tolerance=0.01):
        self.net, self.duty, self.at, self.tolerance = _pin_name(net), duty, at, tolerance
        self.nets = (self.net,)
        self.name = f"{self.net} does PWM at {100 * duty:g} % at {at:g} s"

    def judge(self, trace, slack):
        k = _index(trace.times, self.at)
        if k is None:
            return Outcome(self, False, self.at, "the run ended before then: give run() more seconds")
        seen = trace.duties[self.net][k]
        if seen is None:
            return Outcome(self, False, trace.times[k], f"it is not doing PWM: it is {_word(trace.levels[self.net][k])}")
        ok = abs(seen - self.duty) <= self.tolerance
        return Outcome(self, ok, trace.times[k], f"it is at {100 * seen:.1f} %")


def duty(net, value, at, tolerance=0.01):
    """The pin is doing PWM with this duty (0 to 1; ``analog_write(pin, v)`` gives v / 255) at a moment."""
    return _Duty(net, value, at, tolerance)


class _Amps(Check):
    def __init__(self, part, low, high, at=None, during=None, words=None):
        if (at is None) == (during is None):
            raise ValueError("give at= (one moment) or during=(start, end), not both and not neither")
        self.part, self.low, self.high, self.at, self.during = part, low, high, at, during
        self.parts = (part,)
        when = f"at {at:g} s" if at is not None else f"from {during[0]:g} s to {during[1]:g} s"
        self.name = f"{part} {words or 'carries %s' % _range(low, high)} {when}"

    def _ok(self, amps):
        return (self.low is None or amps >= self.low) and (self.high is None or amps <= self.high)

    def judge(self, trace, slack):
        values, times = trace.amps[self.part], trace.times
        if self.at is not None:
            k = _index(times, self.at)
            if k is None:
                return Outcome(self, False, self.at, "the run ended before then: give run() more seconds")
            return Outcome(self, self._ok(values[k]), times[k], f"it carries {_milliamps(values[k])}")
        start, end = self.during
        for t, a in zip(times, values):
            if start - 1e-12 <= t <= end + 1e-12 and not self._ok(a):
                return Outcome(self, False, t, f"it carried {_milliamps(a)}")
        return Outcome(self, True, end, "yes, throughout")


def _milliamps(amps):
    """Amps as milliamps to two places, with no "-0.00" for a reverse leak too small to show."""
    text = f"{amps * 1000:.2f}"
    return ("0.00" if text == "-0.00" else text) + " mA"


def _range(low, high):
    if low is not None and high is not None:
        return f"{low * 1000:g} to {high * 1000:g} mA"
    return f"at least {low * 1000:g} mA" if low is not None else f"at most {high * 1000:g} mA"


LIT_AMPS = 0.5e-3          # an LED is "lit" from half a milliamp: dim, but you can see it in a dark room


def lit(part, at=None, during=None):
    """An LED is lit (at least 0.5 mA through it, simulated) at a moment or throughout a stretch."""
    return _Amps(part, LIT_AMPS, None, at, during, words="is lit")


def dark(part, at=None, during=None):
    """An LED is off (under 0.5 mA) at a moment or throughout a stretch."""
    return _Amps(part, None, LIT_AMPS, at, during, words="is dark")


def amps(part, low=None, high=None, at=None, during=None):
    """A part's current is between ``low`` and ``high`` amps (either may be None) at a moment or over a stretch."""
    return _Amps(part, low, high, at, during)


# --- events ----------------------------------------------------------------------------------------------------------

@dataclass
class Event:
    time: float
    action: object          # a function taking the board
    name: str = ""


def at(time, action, name=""):
    """Do ``action(board)`` when the circuit's time reaches ``time`` seconds."""
    return Event(time, action, name or getattr(action, "__name__", "event"))


def set_lux(part, lux):
    """An action: the light on a light sensor becomes ``lux``."""
    def action(board):
        board.circuit[part].lux = lux
    action.__name__ = f"{part} at {lux:g} lux"
    return action


def press(part, pressed=True):
    """An action: a switch or button closes (``pressed``) or opens."""
    def action(board):
        board.circuit[part].closed = pressed
    action.__name__ = f"{part} {'pressed' if pressed else 'let go'}"
    return action


# --- the breadboard (FC-S-004f) --------------------------------------------------------------------------------------

class _Breadboard(Check):
    """A check on a breadboard layout, judged once, after the run, against the board's circuit as it then is."""

    def __init__(self, layout):
        self.layout = layout

    def judge(self, trace, slack):
        circuit = getattr(trace.board, "circuit", None)
        if circuit is not None and self.layout.circuit is not circuit and getattr(circuit, "built_from",
                                                                                   None) is not self.layout:
            return Outcome(self, False, None, "the layout is for another circuit",
                           [f"it was made for {self.layout.circuit.name!r}; the board runs {circuit.name!r}"])
        try:
            passed, detail, lines = self._judge()
        except ValueError as problem:                 # PlacementError is one: a layout too broken to read
            passed, detail, lines = False, "the layout cannot be read", [str(problem)]
        return Outcome(self, passed, None, detail, lines)


class _Matches(_Breadboard):
    name = "the breadboard matches the circuit"

    def _judge(self):
        reasons = self.layout._clashes()
        if not reasons:
            return True, "yes: no strip or wire joins two nets the circuit keeps apart", []
        n, meant = len(reasons), len(self.layout.mistakes())
        why = f" ({'all' if meant == n else meant} made on purpose)" if meant else ""
        return (False, f"{n} place{'s' if n > 1 else ''} where the breadboard joins what the circuit does not{why}",
                reasons)


class _Placed(_Breadboard):
    name = "every part is on the breadboard and every join is made"

    def _judge(self):
        lines = []
        missing = self.layout.unplaced()
        if missing:
            lines.append("not placed yet: " + ", ".join(missing))
        for net, places in self.layout.gaps():
            lines.append(f"net {net} is in places not joined yet: " + "; ".join(places))
        if not lines:
            return True, "yes", []
        return False, "the breadboard is not finished", lines


def matches_circuit(layout):
    """Passes when no strip or wire of ``layout`` joins two legs the circuit keeps apart (an LED in the wrong way
    round on the board fails this: its anode's strip holds another net). Unfinished is not a failure here."""
    return _Matches(layout)


def all_placed(layout):
    """Passes when every part of the circuit is on the breadboard and every join the circuit makes is made."""
    return _Placed(layout)


def breadboard(layout):
    """Both breadboard checks: ``[*checks.breadboard(layout), checks.lit("LED1", at=1.0)]``."""
    return [matches_circuit(layout), all_placed(layout)]


# --- the runner -----------------------------------------------------------------------------------------------------

class _Program:
    """Runs a generator program (yield = delay) or calls a loop(board, t) every step."""

    def __init__(self, program, board, step):
        self.board, self.step = board, step
        if inspect.isgeneratorfunction(program):
            self.gen, self.loop, self.wake = program(board), None, 0.0
        elif callable(program):
            self.gen, self.loop = None, program
        else:
            raise TypeError("a program is a generator function (yield = delay) or a function loop(board, t)")

    def at(self, t):
        if self.loop is not None:
            self.loop(self.board, t)
            return
        while self.gen is not None and t >= self.wake - 1e-12:
            try:
                delay = next(self.gen)
            except StopIteration:
                self.gen = None
                return
            delay = 0.0 if delay is None else float(delay)
            if delay < 0:
                raise ValueError("a program yielded %r: a delay is 0 seconds or more" % delay)
            # delay() counts from when it was called, so a blink keeps time; yield 0 waits for the next step
            self.wake = max(self.wake, t) + delay if delay > 0 else t + self.step / 2


def _level(board, net):
    try:
        pin = board.circuit["pin " + net]
    except KeyError:
        pin = None
    if isinstance(pin, Pin) and pin.mode == "output":
        return None if pin.duty is not None else pin.level
    v = board.result.v(net) if board.result.ok else 0.0
    if v >= PIN_MODEL["high_above"]:
        return 1
    if v <= PIN_MODEL["low_below"]:
        return 0
    return None


def _duty(board, net):
    try:
        pin = board.circuit["pin " + net]
    except KeyError:
        return None
    return pin.duty if isinstance(pin, Pin) and pin.mode == "output" else None


def run(board, program, expect, seconds, step=STEP, events=(), slack=None, as_built=None):
    """Run ``program`` on ``board`` for ``seconds`` of simulated time, in steps of ``step``, and judge every check.

    Returns a Report: ``report.passed``, ``report.first_failure`` (its ``check.name`` and ``time``), and ``str(report)``
    for every check's line. Events in ``events`` happen at their times, before the program's step at that time.

    ``as_built=layout`` (FC-S-004i) runs it instead on the circuit the breadboard ``layout`` really builds
    (``breadboard.build``): its own board, set as ``board`` is now, wired as the strips and wires join the legs. The
    program, the events and the checks are given that board. ``report.built`` says how it differs from the document,
    and ``str(report)`` starts with that. A breadboard that matches the document gives the same report as without."""
    if step <= 0 or seconds <= 0:
        raise ValueError("seconds and step must be more than 0")
    built = None
    if as_built is not None:
        from .breadboard import build              # here, not at the top: breadboard imports the circuit
        if as_built.circuit is not board.circuit:
            raise ValueError("the layout is for %r; the board runs %r" % (as_built.circuit.name, board.circuit.name))
        built = build(as_built)
        if built.circuit.board is None:
            raise ValueError("the layout's circuit has no board to run a program on")
        board = built.circuit.board
    slack = 2 * step if slack is None else slack
    expect = list(expect)
    nets = sorted({n for c in expect for n in c.nets})
    names = sorted({p for c in expect for p in c.parts})
    for net in nets:
        board.pin(net)                                     # an unwired pin becomes an input, so it has a level
    for name in names:
        board.circuit[name]                                # a KeyError now, not after the run, for a typo
    trace = Trace(levels={n: [] for n in nets}, duties={n: [] for n in nets}, amps={p: [] for p in names},
                  board=board)
    pending = sorted(events, key=lambda e: e.time)
    prog = _Program(program, board, step)
    count = int(round(seconds / step))
    for k in range(count + 1):
        t = k * step
        while pending and pending[0].time <= t + 1e-12:
            pending.pop(0).action(board)
        prog.at(t)
        result = board.now()
        trace.times.append(t)
        for net in nets:
            trace.levels[net].append(_level(board, net))
            trace.duties[net].append(_duty(board, net))
        for name in names:
            trace.amps[name].append(P.report(board.circuit[name], result.solution)["amps"] if result.ok else 0.0)
        if k < count:
            board.advance(step)
    return Report([c.judge(trace, slack) for c in expect], seconds, step, built)
