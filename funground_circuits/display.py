"""A four-digit seven-segment display, and what the eye makes of it when it is multiplexed (FC-S-058).

A four-digit display has 32 lights (four digits of eight segments: a to g and the dot, dp) but only twelve pins:

::

         a                each segment pin (a ... dp) joins that segment of all four digits;
       ─────              each digit pin (1 ... 4) joins all eight segments of one digit (their common end).
    f │  g  │ b
       ─────              So one digit at a time shows its own pattern: switch digit 1 on with 1's pattern on the
    e │     │ c           segment pins, then digit 2 with 2's, and so on, round and round. Fast enough, the eye
       ─────  . dp        sees all four at once, each lit a quarter of the time. That is multiplexing.
         d

``FourDigitDisplay(circuit)`` adds the 32 segments (``parts.Segment``, each an LED) between its twelve nets. Join them
to a board as on a breadboard: a resistor from a pin to each segment pin, a pin straight to each digit pin. Then:

- ``display.text()`` is what a person would read on it ("12.34"), from each segment's glow;
- ``display.glow(digit, segment)`` is a segment's current averaged over the last ``DISPLAY["glow_seconds"]``, as a
  share of its rated current: the share of time it is lit is in it;
- ``display.refresh_hertz()`` is how many times a second each digit is lit again, and ``display.flickers()`` says
  whether that is too few for the eye.

The display follows the circuit's own time: the board tells it about every stretch of time it moves on
(``Nano.advance``), and between two writes no time passes. ``checks.run`` with a program that yields its delays, or a
sketch that calls ``board.advance`` between digits, is how a multiplexing program is run.
"""
from __future__ import annotations

from . import parts as P

LETTERS = ("a", "b", "c", "d", "e", "f", "g", "dp")
DIGITS = ("1", "2", "3", "4")

# What the display takes for granted. glow_seconds and flicker_hertz are in each segment's record (parts.Segment).
DISPLAY = {
    "glow_seconds": 0.2,          # assumed: the time a glow is averaged over, long enough to hold a slow refresh
    "flicker_hertz": 60.0,        # typical: a common rule for multiplexed LEDs; people differ, and see more at the edge
    "lit_amps": 20e-6,            # assumed: an average below this is read as dark (a red segment is barely seen)
}

# The segments each character lights, as most code for these displays has them.
PATTERNS = {
    "0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg", "6": "acdefg", "7": "abc",
    "8": "abcdefg", "9": "abcdfg", " ": "", "-": "g", "A": "abcefg", "b": "cdefg", "C": "adef", "d": "bcdeg",
    "E": "adefg", "F": "aefg", "H": "bcefg", "L": "def", "P": "abefg", "o": "cdg", "r": "eg", "U": "bcdef",
    "n": "ceg", "t": "defg",
}
# Other ways of drawing the same character, read back as it.
_ALSO = {"abcfg": "9", "abcf": "7"}


def pattern(char):
    """The segments (as a string of letters, a to g) that show ``char``: ``pattern("4") == "bcfg"``."""
    try:
        return PATTERNS[char]
    except KeyError:
        raise ValueError("a seven-segment digit cannot show %r here: it shows %s" % (char, "".join(PATTERNS)))


def _segments(letters):
    return frozenset(letters)                              # "bc" -> {"b", "c"}


_READ = {_segments(v): k for k, v in PATTERNS.items()}
_READ.update({_segments(v): k for v, k in _ALSO.items() if _segments(v) not in _READ})


class FourDigitDisplay:
    """A four-digit seven-segment display: 32 segments (``parts.Segment``) on twelve nets.

    ``common`` is which end each digit's segments share: "cathode" (a digit pin LOW lets its segments light, a
    segment pin HIGH lights it) or "anode" (a digit pin HIGH, a segment pin LOW). ``pins`` puts any of its pins on a
    net of yours, ``{"1": "D10", ...}``; the rest are nets named "<name> a", "<name> 1" and so on."""

    count = 4                                              # its digits
    what = "four-digit display"

    def __init__(self, circuit, name="display", common="cathode", color="red", pins=None, _add=True):
        self.circuit, self.name, self.common, self.color = circuit, name, common, color
        if common not in ("cathode", "anode"):
            raise ValueError("common is 'cathode' or 'anode' (which end each digit's segments share), not %r" % common)
        given = {self._label(k): v for k, v in (pins or {}).items()}
        digits = DIGITS[:self.count]
        unknown = sorted(set(given) - set(LETTERS + digits))
        if unknown:
            raise ValueError("a %s has no pin %s: its pins are a to g, dp and %s"
                             % (self.what, ", ".join(unknown), self._pin_words()))
        self.nets = {label: given.get(label, "%s %s" % (name, self._pin_name(label))) for label in LETTERS + digits}
        self.order = [(d, s) for d in range(1, self.count + 1) for s in LETTERS]
        if _add:
            for d, s in self.order:
                seg = P.Segment(self._part_name(d, s), color=color, display=name, digit=d, segment=s, common=common)
                ends = (self.nets[s], self.nets[str(d)])
                circuit.add(seg, *(ends if common == "cathode" else ends[::-1]))
        self._history = []                                 # (seconds, amps in self.order), oldest first
        watchers = circuit.__dict__.setdefault("watchers", [])
        watchers.append(self)

    @staticmethod
    def _label(pin):
        return str(pin)

    @staticmethod
    def _pin_name(label):
        return label

    def _pin_words(self):
        return "1 to 4"

    @classmethod
    def find(cls, circuit, name="display"):
        """The display named ``name`` in a circuit loaded from a document (``Circuit.from_dict``): its segments are
        there, and this gives back the object that reads them."""
        segs = [p for p in circuit.parts if isinstance(p, P.Segment) and p.display == name]
        if len(segs) != 8 * cls.count:
            raise KeyError("no %s named %r in this circuit" % (cls.what, name))
        first = segs[0]
        pins = {}
        for p in segs:
            seg_net, digit_net = p.nodes if p.common == "cathode" else p.nodes[::-1]
            pins[p.segment], pins[str(p.digit)] = seg_net, digit_net
        return cls(circuit, name, first.common, first.color, pins, _add=False)

    def _part_name(self, digit, segment):
        return "%s %d%s" % (self.name, digit, segment)

    def segment(self, digit, segment) -> P.Segment:
        """The segment part: ``display.segment(1, "a")``."""
        return self.circuit[self._part_name(digit, segment)]

    @property
    def nodes(self):
        """Its twelve nets (a voltmeter on the bench can reach them)."""
        return tuple(self.nets.values())

    @property
    def segments(self):
        return [self.segment(d, s) for d, s in self.order]

    # --- following the circuit's time -------------------------------------------------------------------------------
    def watch(self, result, seconds):
        """The circuit stayed as ``result`` for ``seconds`` (the board calls this as it moves time on)."""
        if seconds <= 0:
            return
        if result is not None and result.ok:
            amps = tuple(P.report(p, result.solution)["amps"] for p in self.segments)
        else:
            amps = (0.0,) * len(self.order)
        self._history.append((seconds, amps))
        window = DISPLAY["glow_seconds"]
        total = sum(s for s, _ in self._history)
        while self._history and total - self._history[0][0] >= window:
            total -= self._history.pop(0)[0]
        if total > window:                                  # the oldest stretch is cut to fit the window exactly
            s, a = self._history[0]
            self._history[0] = (s - (total - window), a)

    def forget(self):
        """Start the glow again from now (nothing seen yet)."""
        self._history.clear()

    @property
    def seconds_seen(self):
        return sum(s for s, _ in self._history)

    def average_amps(self, digit, segment):
        """A segment's current averaged over the time seen (at most ``DISPLAY["glow_seconds"]``)."""
        seen = self.seconds_seen
        if not seen:
            return 0.0
        k = self.order.index((digit, segment))
        return sum(s * a[k] for s, a in self._history) / seen

    def glow(self, digit, segment):
        """A segment's average current as a share of its rated current: 0 dark, 1 as bright as it is rated for."""
        part = self.segment(digit, segment)
        return max(0.0, self.average_amps(digit, segment)) / part.rating.max_current

    def lit(self, digit):
        """The segments of ``digit`` (1 from the left) that are seen lit, as a string in a-to-dp order."""
        return "".join(s for s in LETTERS if self.average_amps(digit, s) >= DISPLAY["lit_amps"])

    def text(self):
        """What a person reads on it: one character a digit ("?" for a pattern no character has), and a "." after a
        digit whose dot is lit. "    " when it is dark."""
        out = []
        for d in range(1, self.count + 1):
            on = self.lit(d)
            out.append(_READ.get(_segments(on.replace("dp", "")), "?") + ("." if "dp" in on else ""))
        return "".join(out)

    # --- flicker ------------------------------------------------------------------------------------------------------
    def _starts(self, digit):
        """When ``digit`` came on in the time seen, and whether it was ever lit and ever dark."""
        ks = [self.order.index((digit, s)) for s in LETTERS]
        t, was, starts, ever_on, ever_off = 0.0, None, [], False, False
        for s, a in self._history:
            on = any(a[k] >= DISPLAY["lit_amps"] for k in ks)
            if on and was is False:
                starts.append(t)
            ever_on, ever_off = ever_on or on, ever_off or not on
            was, t = on, t + s
        return starts, ever_on, ever_off

    def refresh_hertz(self):
        """How many times a second the slowest lit digit comes on again; None when no digit switches (each lit one is
        held on, or all are dark), so nothing can flicker."""
        rates = []
        for d in range(1, self.count + 1):
            starts, ever_on, ever_off = self._starts(d)
            if not (ever_on and ever_off):
                continue
            if len(starts) >= 2:
                rates.append((len(starts) - 1) / (starts[-1] - starts[0]))
            else:                                           # lit once (or not again) in the whole window
                rates.append(1.0 / max(self.seconds_seen, 1e-12))
        return min(rates) if rates else None

    def flickers(self):
        """Whether some lit digit comes on fewer than ``DISPLAY["flicker_hertz"]`` times a second."""
        hz = self.refresh_hertz()
        return hz is not None and hz < DISPLAY["flicker_hertz"]

    def problems(self, result):
        """The problems in ``result`` about this display's segments."""
        names = {self._part_name(d, s) for d, s in self.order}
        return [q for q in result.problems if q.part in names] if result is not None else []

    def describe(self):
        """A sentence for a learner: what it shows, how bright, and whether it flickers."""
        hz = self.refresh_hertz()
        brightest = max((self.glow(d, s) for d, s in self.order), default=0.0)
        shown = self.text()
        if not shown.strip():
            return "%s is dark." % self.name
        said = "%s shows %r; its brightest segment glows at %d%% of its rated current" % (
            self.name, shown, round(100 * brightest))
        if hz is None:
            return said + ", held on (not multiplexed)."
        if hz < DISPLAY["flicker_hertz"]:
            return said + (", but each digit comes on only %.0f times a second: it flickers (%d is the least the eye "
                           "takes for steady)." % (hz, DISPLAY["flicker_hertz"]))
        return said + ", each digit lit %.0f times a second: steady to the eye." % hz

    def __repr__(self):
        return "%s(%r, common=%r)" % (type(self).__name__, self.name, self.common)


class OneDigitDisplay(FourDigitDisplay):
    """One seven-segment digit: eight segments (a to g and the dot, dp) and their common pin (CIR-14).

    Common cathode: the common pin goes to GND and a segment pin HIGH lights its segment (each through its own
    resistor). Common anode: the common pin to 5V, a segment pin LOW lights it. ``pins`` puts any of its pins on a
    net of yours, ``{"a": "U2 a", "common": "GND"}``. ``text()`` is the character a person reads on it;
    ``number()`` the digit, 0 to 9, counting a 74HC4511's 6 without its top bar and 9 without its bottom one;
    ``art()`` draws it in three lines of text."""
    count = 1
    what = "one-digit display"

    @staticmethod
    def _label(pin):
        return "1" if str(pin) == "common" else str(pin)

    @staticmethod
    def _pin_name(label):
        return "common" if label == "1" else label

    def _pin_words(self):
        return "common"

    def number(self):
        """The digit it shows, 0 to 9, or None when it shows no digit (dark, or a letter)."""
        on = _segments(self.lit(1).replace("dp", ""))
        for n, letters in DIGIT_FORMS:
            if on == _segments(letters):
                return n
        return None

    def art(self):
        """The digit as a person sees it, in three lines: ``_`` and ``|`` for each lit segment."""
        on = self.lit(1).replace("dp", "")
        bar = lambda s, ch: ch if s in on else " "
        return "\n".join((" " + bar("a", "_") + " ",
                          bar("f", "|") + bar("g", "_") + bar("b", "|"),
                          bar("e", "|") + bar("d", "_") + bar("c", "|") + ("." if "dp" in self.lit(1) else "")))


DIGIT_FORMS = [(int(k), v) for k, v in PATTERNS.items() if k.isdigit()] + [(6, "cdefg"), (9, "abcfg"), (7, "abcf")]
