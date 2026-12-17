"""I2C: the checks on a bus's wires, and an LCD's screen as text (FC-S-038; design note docs/developer/I2C.md).

Repath runs the bus itself, inside its simulated ATmega328P, one whole transaction at a time: an address, its
acknowledgement, the bytes. It leaves out the wires, and assumes every module brings its own pull-ups. The two mistakes
a learner makes with the wires (too few pull-ups, too many) are checked here instead, on the analogue side, with the
numbers from NXP's I2C specification (UM10204):

- standard mode (100 kHz) allows a line 1 µs to rise from 30 % to 70 % of the supply, which through a pull-up R and
  the bus's capacitance C takes 0.8473 R C;
- a device must hold a line at 0.4 V or less while sinking 3 mA, so the pull-ups together must be at least
  (supply - 0.4 V) / 3 mA, 1.53 kΩ at 5 V.

Repath's rule for who is on the bus is used as it is: SDA and SCL must be the chip's PC4 and PC5, an Uno's A4 and A5.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from . import parts as P
from .lcd_font import GLYPHS

# From UM10204 (NXP's I2C-bus specification), standard mode.
RISE_LIMIT = 1e-6            # seconds: the longest rise time allowed at 100 kHz
RISE_FACTOR = 0.8473         # rise time from 30 % to 70 % of the supply = RISE_FACTOR x R x C
SINK_AMPS = 3e-3             # amps a device must sink while holding a line LOW
LOW_VOLTS = 0.4              # volts: the LOW it must hold at that current
SUGGESTED_OHMS = 4700.0      # ohms: the pull-up to suggest, as on most modules

BUS_PINS = {"sda": "A4", "scl": "A5"}       # an Uno's (and a Nano's) SDA and SCL: the chip's PC4 and PC5
COLUMNS, ROWS = 16, 2


def rise_seconds(ohms, farads=None):
    """How long a line takes to rise from 30 % to 70 % of the supply through ``ohms`` (UM10204's 0.8473 R C)."""
    return RISE_FACTOR * ohms * (P.I2C_LCD["bus_farads"] if farads is None else farads)


def min_pullup_ohms(supply_volts=5.0):
    """The smallest the pull-ups together may be: a device holding the line at 0.4 V sinks at most 3 mA."""
    return (supply_volts - LOW_VOLTS) / SINK_AMPS


def _si(value, unit):
    from .circuit import _si as si
    return si(value, unit)


def _pullups(circuit, line, supply):
    """Every pull-up on ``line`` to ``supply``: (name, ohms) for each module's own and each resistor between them."""
    found = []
    for p in circuit.parts:
        if isinstance(p, P.I2cLcd) and p.pullups and line in p.nodes[2:] and p.nodes[0] == supply:
            found.append(("%s's own" % p.name, P.I2C_LCD["pullup_ohms"]))
        elif type(p) is P.Resistor and set(p.nodes) == {line, supply}:
            found.append((p.name, p.ohms))
    return found


def bus_problems(circuit, solution):
    """The I2C checks for every display in ``circuit``: not on the bus, pull-ups too weak, pull-ups too strong.
    Each is a circuit.Problem; the kinds are "i2c_not_on_bus", "i2c_weak_pullups" and "i2c_strong_pullups"."""
    from .circuit import Problem
    lcds = [p for p in circuit.parts if isinstance(p, P.I2cLcd)]
    if not lcds:
        return []
    found = []
    on_board = getattr(circuit, "board", None) is not None
    if on_board:
        for p in lcds:
            sda, scl = p.nodes[2], p.nodes[3]
            if (sda, scl) == (BUS_PINS["scl"], BUS_PINS["sda"]):
                found.append(Problem("i2c_not_on_bus", p.name, "%s's SDA is on A5 and its SCL on A4: they are "
                                     "swapped. On an Uno SDA is A4 and SCL is A5, so the sketch's messages never "
                                     "reach it (Wire's endTransmission returns 2, no answer). Swap the two wires."
                                     % p.name))
            elif (sda, scl) != (BUS_PINS["sda"], BUS_PINS["scl"]):
                found.append(Problem("i2c_not_on_bus", p.name, "%s's SDA is on %s and its SCL on %s, but an Uno's "
                                     "I2C bus is A4 (SDA) and A5 (SCL), so the sketch's messages never reach it. "
                                     "Move them to A4 and A5." % (p.name, sda, scl)))
    buses = {}
    for p in lcds:
        buses.setdefault((p.nodes[2], p.nodes[3], p.nodes[0]), []).append(p)
    for (sda, scl, supply), members in buses.items():
        supply_volts = abs(solution.v(supply) - solution.v(members[0].nodes[1])) if solution is not None else 5.0
        if supply_volts < 1.0:
            continue                                   # no supply: the part's own check says so
        for line, label in ((sda, "SDA"), (scl, "SCL")):
            ups = _pullups(circuit, line, supply)
            if not ups:
                from .board import PIN_MODEL
                internal = rise_seconds(PIN_MODEL["pullup_ohms"])
                found.append(Problem("i2c_weak_pullups", line, "%s (%s) has no pull-up resistor, only the chip's own "
                                     "(about %s, which Wire turns on). With %s on the bus it rises in about %s "
                                     "(0.8473 x R x C), more than the %s the I2C standard allows at 100 kHz. A short "
                                     "lead often works anyway, a long one fails. Add %s from %s to %s." % (
                                         line, label, _si(PIN_MODEL["pullup_ohms"], "Ω"),
                                         _si(P.I2C_LCD["bus_farads"], "F"), _si(internal, "s"),
                                         _si(RISE_LIMIT, "s"), _si(SUGGESTED_OHMS, "Ω"), line, supply)))
                continue
            together = 1.0 / sum(1.0 / ohms for _, ohms in ups)
            least = min_pullup_ohms(supply_volts)
            if together < least:
                found.append(Problem("i2c_strong_pullups", line, "%s (%s) has %d pull-ups (%s), together %s: to hold "
                                     "it LOW at 0.4 V a device must sink %s, more than the %s the I2C standard asks "
                                     "of it, so a LOW may not read as LOW. Together they must be at least %s: take "
                                     "the pull-ups off all but one module." % (
                                         line, label, len(ups), ", ".join(n for n, _ in ups), _si(together, "Ω"),
                                         _si((supply_volts - LOW_VOLTS) / together, "A"), _si(SINK_AMPS, "A"),
                                         _si(least, "Ω"))))
    return found


# --- the screen as text -----------------------------------------------------------------------------------------------
_SHOWN = {0x5C: "¥", 0x7E: "→", 0x7F: "←", 0xDF: "°", 0xFF: "█"}   # A00 codes that are not their ASCII character


def _char(rows):
    """The character whose dots are ``rows`` (eight rows of five dots, as numbers), or □ for one not in the font."""
    code = _BY_DOTS.get(tuple(rows))
    if code is None:
        return "□"
    return _SHOWN.get(code, chr(code))


_BY_DOTS = {tuple(rows): code for code, rows in sorted(GLYPHS.items(), reverse=True)}   # the lowest code wins a tie


@dataclass
class LcdScreen:
    """What a display shows: ``lines`` as text (16 characters each), whether its ``backlight`` is on, and whether it
    has been ``initialised``. One that has not been is in its power-on 1-line mode, which shows its first line as a
    row of blocks (``overdriven``, Repath's word), as a real one does: the first sign a sketch never reached it."""
    lines: list
    backlight: bool
    initialised: bool
    cursor: tuple | None = None    # (row, column) of the underline cursor, or None when it is hidden
    blink: bool = False
    overdriven: bool = False

    def __str__(self):
        edge = "+" + "-" * COLUMNS + "+"
        return "\n".join([edge] + ["|%s|" % line for line in self.lines] + [edge])


def screen(state):
    """An LcdScreen from the binding's ``lcd_state`` (its JSON text, or the decoded dict)."""
    if isinstance(state, str):
        state = json.loads(state)
    if state is None:
        raise ValueError("no such display in the run")
    cells = state["cells"]
    lines = []
    for row in range(ROWS):
        text = ""
        for col in range(COLUMNS):
            dots = cells[row * COLUMNS + col]
            text += _char(dots)
        lines.append(text)
    overdriven = bool(state.get("overdriven"))
    if overdriven:                                     # 1-line mode, as at power-on: its first line shows as blocks
        lines[0] = "█" * COLUMNS
    cursor = state.get("cursor")                       # the cell it is under, counted along both rows
    return LcdScreen(lines=lines, backlight=bool(state.get("backlight")), initialised=not overdriven,
                     cursor=divmod(cursor, COLUMNS) if cursor is not None else None,
                     blink=state.get("blink") is not None,
                     overdriven=overdriven)
