"""Write funground_circuits/lcd_font.py from Repath's HD44780 character ROM (third_party/repath, MIT): FC-S-038.

    python tools/repath/lcd_font.py            # rewrite it
    python tools/repath/lcd_font.py --check    # exit 1 if it differs from what Repath has now

The bench reads an LCD's text back from its dots; the dots come from Repath, so the table must be Repath's own.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "third_party/repath/crates/repath-core/src/i2c/a00.rs"
OUT = ROOT / "funground_circuits/lcd_font.py"


def table():
    rows = re.findall(r"^\s*\[((?:0x[0-9A-F]{2}, ){6}0x[0-9A-F]{2})\], // ", SOURCE.read_text(encoding="utf-8"), re.M)
    assert len(rows) == 96, len(rows)
    glyphs = {0x20 + k: tuple(int(x, 16) for x in r.split(", ")) + (0,) for k, r in enumerate(rows)}
    glyphs[0xDF] = (0x1C, 0x14, 0x1C, 0, 0, 0, 0, 0)          # the degree sign, as a00.rs draws it
    glyphs[0xFF] = (0x1F,) * 8                                 # the solid block
    return glyphs


def text():
    lines = ['"""The HD44780 character ROM (code A00) as Repath draws it: code -> eight rows of five dots, the top row',
             'first and the leftmost dot as bit 4. Written by tools/repath/lcd_font.py from Repath\'s',
             'repath-core/src/i2c/a00.rs (MIT, third_party/repath/LICENSE); do not edit by hand. FC-S-038."""',
             "GLYPHS = {"]
    for code, rows in sorted(table().items()):
        lines.append("    0x%02X: (%s)," % (code, ", ".join("0x%02X" % r for r in rows)))
    lines.append("}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if OUT.read_text(encoding="utf-8") == text() else 1)
    OUT.write_text(text(), encoding="utf-8")
