"""Find the fault (CIR-10): broken circuits to diagnose with the instruments, and a log of what the learner decided.

::

    from funground_circuits import faults

    case = faults.case("dark LED")            # a story, and a broken circuit to measure
    print(case.story)
    probe = case.probe                        # meters only: volts, amps, flow; no problem list to peek at
    probe.volts("a", "GND")
    probe.amps("LED1")
    answer = case.answer("LED1", "backwards", "LED1 has -7.03 V across it and carries 0 A")
    print(answer)                             # right or not, and whether the why quotes a real reading
    print(case.explain())                     # after a right answer: what the solver itself says

A case is answered with a part, a fault (one of ``FAULTS``) and a **why**: a sentence that should quote a reading.
The why is not graded as prose; it is checked for a number that one of the meters shows (to the figures written), so
the learner says what they measured, not what they guessed. Every answer goes into a ``Log`` that can be printed or
saved as JSON for a teacher.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field

from . import parts as P
from .circuit import Circuit, _si

FAULTS = {
    "backwards": "a part that only works one way round is in the wrong way round",
    "open": "a connection is missing, so no current can flow round the loop (a broken wire, an open circuit)",
    "wrong value": "a part has the wrong value, so the circuit works, but not as it should",
    "short": "two points are joined that should not be, so current skips a part",
}


@dataclass(frozen=True)
class Case:
    """One broken circuit: its ``story`` (what the learner sees go wrong), how to build it, and its answer."""
    name: str
    story: str
    build: object                         # () -> Circuit
    parts: tuple                          # the part (or parts) the fault can be blamed on
    fault: str
    because: str                          # the explanation, given once the learner has answered rightly
    hints: tuple = ()


class Probe:
    """What a learner may use on a case: the meters, and the list of parts and nets. No problems, no explanations."""

    def __init__(self, result):
        self._result = result
        self.parts = [p.name for p in result.circuit.parts]
        self.nets = result.circuit.nets

    def volts(self, a, b="GND"):
        """A voltmeter between two nets."""
        return self._result.volts(a, b)

    def amps(self, name):
        """An ammeter in series with a part."""
        return self._result.amps(name)

    def flow(self, name):
        """Which way the current through a part goes, and how much."""
        return self._result.flow(name)

    def readings(self):
        """Every reading the meters can give, as {name: (kind, value)}: each part's volts across and amps through,
        then each net's voltage from GND."""
        found = {}
        for name in self.parts:
            r = self._result.part(name)
            found["%s volts" % name] = ("volts", r["volts"])
            found["%s amps" % name] = ("amps", r["amps"])
        found.update({"V(%s)" % n: ("volts", self._result.v(n)) for n in self.nets})
        return found

    def table(self):
        """Every part's volts and amps as text, as a meter shows them, without the problems the solver found."""
        def shown(value, kind):
            return _si(value if abs(value) >= NOTHING[kind] else 0.0, "V" if kind == "volts" else "A")
        rows = [(name, shown(self._result.part(name)["volts"], "volts"), shown(self._result.part(name)["amps"],
                                                                               "amps")) for name in self.parts]
        width = max(len(r[0]) for r in rows)
        return "\n".join("%s  %s across, %s through" % (n.ljust(width), v, a) for n, v, a in rows)


@dataclass(frozen=True)
class Answer:
    """What the learner said about a case, and what was found."""
    case: str
    part: str
    fault: str
    why: str
    right: bool                           # the right part and the right fault
    backed: bool                          # the why quotes a reading the meters show
    feedback: str
    quoted: tuple = ()                    # the readings the why quotes
    when: float = field(default_factory=time.time)

    def __str__(self):
        return self.feedback


_PREFIX = {"": 1.0, "k": 1e3, "M": 1e6, "m": 1e-3, "µ": 1e-6, "u": 1e-6, "n": 1e-9}
_QUANTITY = re.compile(r"(?<![\w.])([-−]?\d+(?:\.\d+)?)\s*(k|M|m|µ|u|n)?(V|A|Ω|ohms?|volts?|amps?)?(?![\w])")
NOTHING = {"volts": 1e-6, "amps": 1e-9}       # below these, a meter shows 0: what is left is the model's tiny leaks


def _quantities(text):
    """(as written, number, scale, kind, where) for each number in ``text``: kind "volts", "amps" or None (no unit);
    scale the prefix's factor; where its place in the text. Numbers glued to letters (R1, D9, 3D) are names, and are
    left out, and so are resistances (a part's value, not a reading)."""
    found = []
    for m in _QUANTITY.finditer(text):
        token, prefix, unit = m.group(1).replace("−", "-"), m.group(2) or "", m.group(3) or ""
        if (prefix and not unit) or unit[:1] in ("Ω", "o"):
            continue
        kind = "volts" if unit[:1] in ("V", "v") else "amps" if unit[:1] in ("A", "a") else None
        found.append((m.group(0).strip(), float(token), _PREFIX[prefix], kind, m.start()))
    return found


def _quotes(why, readings):
    """The readings that ``why`` quotes: a number in it that a meter shows, in the unit written, to the figures
    written. With no unit, the number is compared as the meter shows it (146 for 146 µA). 0 quotes "nothing". When
    a part or net is named, only the nearest one's readings count: the one named just before the number, or else
    just after it."""
    quoted = []
    mentions = {key: [m.end() for m in re.finditer(r"(?<!\w)%s(?!\w)" % re.escape(key.split()[0]), why)]
                for key in readings}
    for written, number, scale, kind, where in _quantities(why):
        token = written.split()[0] if " " in written else re.match(r"[-−]?[\d.]+", written).group(0)
        decimals = len(token.split(".")[1]) if "." in token else 0

        def nearness(key):                     # the part or net named just before the number, else just after
            before = [where - end for end in mentions[key] if end <= where]
            after = [end - where for end in mentions[key] if end > where]
            return min(before) if before else len(why) + min(after) if after else 3 * len(why)

        closest = min(map(nearness, readings))
        candidates = [k for k in readings if nearness(k) == closest]   # the part or net named just before it;
        for name in candidates:                                         # none named: any reading
            what, value = readings[name]
            if kind is not None and kind != what:
                continue
            if number == 0:
                hit = abs(value) < NOTHING[what]
            elif kind is None:
                shown = float(_si(value, "").split()[0]) if abs(value) >= NOTHING[what] else 0.0
                hit = round(shown, decimals) == number or round(value, decimals) == number
            else:
                hit = abs(value) >= NOTHING[what] and round(value / scale, decimals) == number
            if hit:
                quoted.append("%s = %s" % (name, written))
                break
    return tuple(dict.fromkeys(quoted))


class Log:
    """Every answer a learner gave, in order: print it, or save it for a teacher."""

    def __init__(self, learner=""):
        self.learner = learner
        self.answers: list[Answer] = []

    def add(self, answer):
        self.answers.append(answer)
        return answer

    def solved(self):
        """The cases answered rightly, with a why that quotes a reading."""
        return sorted({a.case for a in self.answers if a.right and a.backed})

    def to_dict(self):
        return {"learner": self.learner, "answers": [asdict(a) for a in self.answers]}

    def save(self, path):
        with open(path, "w", encoding="utf-8") as out:
            json.dump(self.to_dict(), out, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as src:
            data = json.load(src)
        log = cls(data.get("learner", ""))
        log.answers = [Answer(**{**a, "quoted": tuple(a.get("quoted", ()))}) for a in data["answers"]]
        return log

    def __str__(self):
        lines = ["%s: %d of %d cases found and explained" % (self.learner or "Find the fault", len(self.solved()),
                                                          len(CASES))]
        for a in self.answers:
            mark = "✓" if a.right and a.backed else ("~" if a.right else "✗")
            lines.append("%s %s: %s, %s. Why: %s" % (mark, a.case, a.part, a.fault, a.why))
        return "\n".join(lines)


class Exercise:
    """A case being worked on: its broken circuit, solved; the probe to measure it with; and the answers so far."""

    def __init__(self, case, log=None):
        self.case = case
        self.circuit = case.build()
        self.result = self.circuit.solve()
        self.probe = Probe(self.result)
        self.log = log if log is not None else Log()
        self._hints = 0

    @property
    def story(self):
        return self.case.story

    def hint(self):
        """The next hint, or the last one again."""
        if not self.case.hints:
            return "Measure the voltage across each part, and the current through it."
        said = self.case.hints[min(self._hints, len(self.case.hints) - 1)]
        self._hints += 1
        return said

    def answer(self, part, fault, why):
        """Say which part is at fault, which kind of fault (one of ``FAULTS``), and why: quote what you measured."""
        if fault not in FAULTS:
            raise ValueError("fault is one of %s" % ", ".join(repr(k) for k in FAULTS))
        if part not in self.probe.parts:
            raise ValueError("there is no part called %r here: the parts are %s" % (part, ", ".join(self.probe.parts)))
        right = part in self.case.parts and fault == self.case.fault
        quoted = _quotes(why, self.probe.readings())
        if right and quoted:
            said = "Right: %s, %s. Your why quotes %s. %s" % (part, fault, "; ".join(quoted), self.case.because)
        elif right:
            said = ("Right part and fault: %s, %s. Your why quotes no reading the meters show: add the measurement "
                    "that shows it (a voltage or a current, as the meter gives it)." % (part, fault))
        elif part in self.case.parts:
            said = "Right part, %s, but not %s. Look again at what it measures." % (part, fault)
        elif fault == self.case.fault:
            said = "It is a fault of that kind (%s), but not in %s. Measure its neighbours." % (fault, part)
        else:
            said = "Not %s, %s. %s" % (part, fault, self.hint())
        return self.log.add(Answer(self.case.name, part, fault, why, right, bool(quoted), said, quoted))

    def explain(self):
        """What the solver says about the circuit: its problems and each part's explanation. Only after a right
        answer, so it is a check of the learner's reasoning, not a shortcut."""
        if not any(a.case == self.case.name and a.right for a in self.log.answers):
            return "Find the fault first: answer(part, fault, why). Then this shows what the solver says."
        lines = ["! %s" % q for q in self.result.problems]
        lines += [self.result.explain(name) for name in self.probe.parts]
        return "\n".join(lines)


# --- the cases ---------------------------------------------------------------------------------------------------------

def _dark_led():
    c = Circuit("dark LED")
    c.battery("plus", "GND", volts=9)
    c.resistor("plus", "a", ohms=470)
    c.led("GND", "a", color="red")                   # cathode to the resistor: the wrong way round
    return c


def _broken_wire():
    c = Circuit("broken wire")
    c.battery("plus", "GND", volts=5)
    c.resistor("plus", "a", ohms=220)
    c.led("b", "GND", color="green")                 # a to b was never joined
    return c


def _dim_led():
    c = Circuit("dim LED")
    c.battery("plus", "GND", volts=5)
    c.resistor("plus", "a", ohms=22000)              # meant to be 220 Ω: red, red, brown; this is red, red, orange
    c.led("a", "GND", color="red")
    return c


CASES = {
    "dark LED": Case(
        "dark LED", "A 9 V battery, a 470 Ω resistor and a red LED. The LED should glow. It stays dark.",
        _dark_led, ("LED1",), "backwards",
        "An LED conducts only from its anode (+, the long leg) to its cathode (−). Turned round, it blocks: the whole "
        "9 V sits across it, the wrong way, and no current flows, so it cannot light.",
        ("Measure the current through LED1. Is any flowing?",
         "Now measure the voltage across LED1. Which side is higher?")),
    "broken wire": Case(
        "broken wire", "A 5 V battery, a 220 Ω resistor and a green LED in a loop. The LED stays dark, and nothing "
        "seems to be wrong with any part.",
        _broken_wire, ("R1", "LED1"), "open",
        "Current needs an unbroken loop. The resistor's far end and the LED's anode were never joined, so no current "
        "can flow anywhere: the resistor's end sits at the full 5 V and the LED at 0 V.",
        ("Measure the current through R1 and through LED1.",
         "Measure the voltage at each net. Where does 5 V stop?")),
    "dim LED": Case(
        "dim LED", "A 5 V battery, a resistor and a red LED. The LED is lit, but only just. It should be bright.",
        _dim_led, ("R1",), "wrong value",
        "Nothing is broken: the loop is whole and the LED is the right way round. But R1 is 22 kΩ where 220 Ω was "
        "meant (red, red, orange instead of red, red, brown), so only about a hundredth of the current flows.",
        ("Measure the current through LED1. How much does a red LED need to glow brightly (about 10 to 20 mA)?",
         "Ohm's law: with about 3 V across R1, what resistance lets only that current through?")),
}


def case(name, log=None) -> Exercise:
    """Start working on the case called ``name`` (one of ``CASES``). Answers go into ``log`` when given."""
    if name not in CASES:
        raise ValueError("the cases are %s" % ", ".join(repr(k) for k in CASES))
    return Exercise(CASES[name], log)
