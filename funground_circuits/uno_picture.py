"""A wiring picture of the simulated Uno (FC-S-021): the board seen from above, USB on the left, its four headers in
the order and on the sides the real Uno R3 has them, each pin labelled as printed on the board, and a lead from every
pin the circuit uses to the parts on it.

Pure Python: it writes SVG text (any browser, GitHub and funground's image loader can show it) and needs nothing else.

    from funground_circuits import Uno, uno_picture
    uno = Uno(circuit)
    open("wiring.svg", "w").write(uno_picture.wiring_svg(uno))

**How true it is:** the order of the pins, which edge each header is on, and the gap between the two top headers are
the R3's. The positions are from the R3's 0.1-inch grid as published for shields, to about 0.5 mm; the USB socket
and the power jack are drawn where they are, but their sizes are approximate. It is a map for wiring, not a drawing
to make a board from.
"""
from __future__ import annotations

from xml.sax.saxutils import escape

from .board import UNO_HEADERS, header_net

INCH = 25.4
BOARD_MM = (68.6, 53.3)                  # 2.7 × 2.1 inches
# Each header's first pin, in inches from the board's bottom-left corner (USB on the left), and its row: the shield
# grid. The top headers' famous gap: pin 8 at 1.74", pin 7 at 1.90", 0.16" apart, not 0.1".
FIRST_PIN = {"digital high": (0.84, 2.0), "digital low": (1.90, 2.0), "power": (1.10, 0.1), "analog": (2.00, 0.1)}
PITCH = 0.1
USB_MM = (-6.2, 31.8, 16.0, 12.0)       # x, y (bottom), width, height: the USB-B socket, past the left edge
JACK_MM = (-1.8, 3.3, 14.0, 9.0)        # the 2.1 mm power jack, below it

PX = 8.0                                 # pixels a millimetre
MARGIN = 40.0                            # px round the board; labels for the parts go outside it


def pin_positions():
    """Every header pin's (x, y) in mm from the board's bottom-left corner, by header, in the board's order."""
    out = {}
    for header, labels in UNO_HEADERS.items():
        x0, y = FIRST_PIN[header]
        out[header] = [(label, round((x0 + k * PITCH) * INCH, 3), round(y * INCH, 3)) for k, label in enumerate(labels)]
    return out


def _on_net(board, net):
    """The learner's parts with a terminal on *net* (not the board's own), as short labels."""
    names = []
    for p in board.circuit.parts:
        if getattr(p, "board_part", False):
            continue
        if net in p.nodes:
            names.append(p.name)
    return names


def used_pins(board):
    """The header pins the circuit uses: (header, label, net, [parts on that net])."""
    out = []
    for header, pins in pin_positions().items():
        for label, _x, _y in pins:
            net = header_net(label)
            if net is None:
                continue
            parts = _on_net(board, net)
            if parts:
                out.append((header, label, net, parts))
    return out


def wiring_svg(board, title=None):
    """The board from above with every pin labelled, and a lead from each pin the circuit uses to its parts' names.

    GND appears on three pins; a circuit that uses GND is drawn wired to the power header's first, as any will do."""
    W, H = BOARD_MM
    width = W * PX + 2 * MARGIN + 220

    def sx(x):
        return MARGIN + 60 + x * PX

    def sy(y):
        return MARGIN + 30 + (H - y) * PX           # SVG counts y downward; the board's y counts up

    out = [f'<text x="{MARGIN:.0f}" y="24" font-size="16" fill="#222">'
           f'{escape(title or "Arduino Uno (simulated): what goes where")}</text>']
    # the board, its USB socket and power jack
    out.append(f'<rect x="{sx(0):.1f}" y="{sy(H):.1f}" width="{W * PX:.1f}" height="{H * PX:.1f}" rx="10" '
               f'fill="#1b7f8e" stroke="#0f5560" stroke-width="2"/>')
    for (x, y, w, h), name in ((USB_MM, "USB"), (JACK_MM, "power jack")):
        out.append(f'<rect x="{sx(x):.1f}" y="{sy(y + h):.1f}" width="{w * PX:.1f}" height="{h * PX:.1f}" '
                   f'fill="#c9ced2" stroke="#7a8288"/>')
        out.append(f'<text x="{sx(x + w / 2):.1f}" y="{sy(y + h / 2) + 4:.1f}" font-size="11" text-anchor="middle" '
                   f'fill="#333">{name}</text>')
    out.append(f'<text x="{sx(W / 2):.1f}" y="{sy(H / 2):.1f}" font-size="20" text-anchor="middle" fill="white" '
               f'opacity="0.85">UNO</text>')
    # the L light, beside pin 13, as on the board
    l_x = pin_positions()["digital high"][4][1]
    out.append(f'<rect x="{sx(l_x) - 6:.1f}" y="{sy(44.0):.1f}" width="12" height="7" fill="#f6a623"/>'
               f'<text x="{sx(l_x) + 10:.1f}" y="{sy(44.0) + 7:.1f}" font-size="10" fill="white">L</text>')

    used = {(h, label): (net, parts) for h, label, net, parts in used_pins(board)}
    gnd_drawn = False
    callouts = []
    for header, pins in pin_positions().items():
        top = FIRST_PIN[header][1] > 1
        for label, x, y in pins:
            key = (header, label)
            # one GND is enough: the power header's first, beside 5V, where a learner looks for it
            is_used = key in used and not (label == "GND" and (gnd_drawn or header != "power"))
            if is_used and label == "GND":
                gnd_drawn = True
            fill = "#ffd400" if is_used else "#111"
            out.append(f'<rect x="{sx(x) - 4:.1f}" y="{sy(y) - 4:.1f}" width="8" height="8" fill="{fill}"/>')
            ty = sy(y) + (-12 if not top else 20)
            anchor = "end" if top else "start"
            out.append(f'<text x="{sx(x) + 3:.1f}" y="{ty:.1f}" font-size="9" fill="white" '
                       f'transform="rotate(-90 {sx(x) + 3:.1f} {ty:.1f})" text-anchor="{anchor}">{escape(label)}</text>')
            if is_used:
                callouts.append((sx(x), sy(y), top, used[key][0], used[key][1]))
    # leads: from each used pin straight off the board's edge, then across to a label on the right
    right = sx(W) + 30
    top_rows = [c for c in callouts if c[2]]
    bottom_rows = [c for c in callouts if not c[2]]
    for rows, edge, step in ((top_rows, sy(H) - 14, -16), (bottom_rows, sy(0) + 14, 16)):
        for k, (px, py, _top, net, parts) in enumerate(sorted(rows, key=lambda c: -c[0])):
            ly = edge + k * step
            out.append(f'<polyline points="{px:.1f},{py:.1f} {px:.1f},{ly:.1f} {right:.1f},{ly:.1f}" fill="none" '
                       f'stroke="#ffb000" stroke-width="2"/>')
            out.append(f'<text x="{right + 6:.1f}" y="{ly + 4:.1f}" font-size="12" fill="#222">'
                       f'{escape(net)}: {escape(", ".join(parts))}</text>')
    height = sy(0) + 14 + 16 * len(bottom_rows) + 30
    out.append(f'<text x="{MARGIN:.0f}" y="{height - 12:.0f}" font-size="11" fill="#555">Seen from above, USB on the '
               'left. Pin order and sides as on the Uno R3; positions to about 0.5 mm. ~ marks PWM. '
               'Yellow: pins this circuit uses.</text>')
    head = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
            f'viewBox="0 0 {width:.0f} {height:.0f}" font-family="Helvetica, Arial, sans-serif">',
            '<rect width="100%" height="100%" fill="white"/>']
    return "\n".join(head + out + ["</svg>"])
