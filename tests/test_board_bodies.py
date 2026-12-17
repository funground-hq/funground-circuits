"""CIR-27: an Uno and a 16×2 LCD as solids with their mounting holes, on printed standoffs, checked for overlaps.

The pattern is funground-solid's board_tray example (funground #58): a screw must bite into its own standoff and
nothing else may overlap. The plain-number tests run everywhere; the solid ones need funground-solid."""
from __future__ import annotations

import math
import re

import pytest

from funground_circuits import bodies, case

BOARDS = sorted(bodies.BOARDS)


# --- the numbers: each one labelled and sourced ---------------------------------------------------------------------

@pytest.mark.parametrize("name", BOARDS)
def test_every_number_has_a_label_and_a_source(name):
    b = bodies.board(name)
    for label, source in ((b.outline_label, b.outline_source), (b.thick_label, b.thick_source),
                          (b.holes_label, b.holes_source), (b.hole_label, b.hole_source),
                          (b.pilot_label, b.pilot_source), *((k.label, k.source) for k in b.blocks)):
        assert label in bodies.LABELS and source.strip()
    assert all(any(f"({label}:" in line for label in bodies.LABELS) for line in b.lines())


def test_the_uno_s_outline_and_holes_are_its_drawing_s_mils_in_millimetres():
    uno = bodies.board("uno")
    assert uno.outline_label == uno.holes_label == "official drawing"
    assert (uno.length_mm, uno.width_mm) == (68.58, 53.34)
    mils = [tuple(int(n) for n in pair) for pair in re.findall(r"\((\d+), (\d+)\)", uno.holes_source)]
    assert [(round(x * 0.0254, 2), round(y * 0.0254, 2)) for x, y in mils] == list(uno.holes)


def test_what_cannot_be_cited_says_typical():
    lcd = bodies.board("lcd1602")
    assert {lcd.outline_label, lcd.holes_label, lcd.hole_label} == {"typical"}
    assert all(k.label == "typical" for b in bodies.BOARDS.values() for k in b.blocks)


@pytest.mark.parametrize("name", BOARDS)
def test_the_holes_are_inside_the_board_and_the_pilot_is_smaller_than_the_screw(name):
    b = bodies.board(name)
    r = b.hole_mm / 2
    assert all(r < x < b.length_mm - r and r < y < b.width_mm - r for x, y in b.holes)
    assert b.pilot_mm < b.screw_mm < b.hole_mm


def test_an_unknown_board_lists_the_known_ones():
    with pytest.raises(ValueError, match="lcd1602, uno"):
        bodies.board("mega")


def test_the_bite_is_the_ring_between_thread_and_pilot_below_the_board():
    assert case.screw_bite("uno") == pytest.approx(math.pi / 4 * (3.0 ** 2 - 2.5 ** 2) * (6 - 1.6))
    assert case.screw_bite("uno") == pytest.approx(9.50, abs=0.01)
    assert case.screw_bite("lcd1602") == pytest.approx(4.98, abs=0.01)


# --- the solids: only with funground-solid --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def solid():
    pytest.importorskip("funground_solid")
    from funground import solid
    return solid


def _meant(a, b):
    """A screw biting its own standoff, which is the point of a pilot hole."""
    return a.startswith("standoff ") and b.startswith("screw ") and a.split()[-1] == b.split()[-1]


@pytest.mark.parametrize("name", BOARDS)
def test_the_board_is_its_outline_less_its_holes(solid, name):
    b = bodies.board(name)
    pcb = case.board_parts(name)[f"{name} board"]
    holes = len(b.holes) * math.pi / 4 * b.hole_mm ** 2 * b.thick_mm
    assert pcb.volume == pytest.approx(b.length_mm * b.width_mm * b.thick_mm - holes, rel=0.002)
    assert pcb.size == pytest.approx((b.length_mm, b.width_mm, b.thick_mm))


def _round_across(area):
    return math.sqrt(4 * area / math.pi)


@pytest.mark.parametrize("name", BOARDS)
def test_each_board_hole_standoff_pilot_and_screw_measures_its_diameter(solid, name):
    """Each round thing's diameter measured from its area, never with ``cylinder``: D-222 made ``cylinder`` take a
    diameter, and a radius passed by mistake halves every hole without an error (a probe made with ``cylinder``
    would shrink with it and still pass)."""
    b = bodies.board(name)
    pcb = case.board_parts(name)[f"{name} board"]
    size = min(b.hole_mm + 2, 2 * min(min(x, y, b.length_mm - x, b.width_mm - y) for x, y in b.holes))
    for x, y in b.holes:                                 # a square around the hole, less the board inside it
        square = solid.box(size, size, b.thick_mm).translate(x - size / 2, y - size / 2, 0)
        across = _round_across(size * size - (pcb & square).volume / b.thick_mm)
        assert across == pytest.approx(b.hole_mm, rel=0.01), (x, y)
    across, tall = case.standoff_across(name), 5.0
    post = case.standoff(0, 0, tall, across, b.pilot_mm, floor=0)
    assert post.size[0] == pytest.approx(across, rel=0.01)                # its outside, from the mesh's extent
    pilot = math.sqrt(across ** 2 - 4 * post.volume / (math.pi * tall))   # the ring's area gives the pilot
    assert pilot == pytest.approx(b.pilot_mm, rel=0.02)
    rod = case.screw(0, 0, 10.0, b.screw_mm, case.SCREW_LONG_MM)
    assert _round_across(rod.volume / case.SCREW_LONG_MM) == pytest.approx(b.screw_mm, rel=0.01)


@pytest.mark.parametrize("name, tall", [("uno", 5.0), ("lcd1602", 10.0)])
def test_on_standoffs_the_only_overlaps_are_the_screws_biting_their_own_standoffs(solid, name, tall):
    found = case.clashes(case.on_standoffs(name, tall=tall))
    holes = len(bodies.board(name).holes)
    assert len(found) == holes and all(_meant(a, b) for a, b, _v in found), found
    for _a, _b, overlap in found:
        assert overlap == pytest.approx(case.screw_bite(name), rel=0.03)
    assert case.mistakes(case.on_standoffs(name, tall=tall), name) == []


def _shifted(off):
    parts = case.on_standoffs("uno")
    b = bodies.board("uno")
    x, y = b.holes[1]
    m = case.MARGIN_MM
    parts["standoff 2"] = case.standoff(m + x + off, m + y, 5.0, case.standoff_across("uno"), b.pilot_mm)
    return parts


def test_a_standoff_one_millimetre_off_is_found(solid):
    found = case.mistakes(_shifted(1.0), "uno")
    assert [(a, b) for a, b, _v, _why in found] == [("standoff 2", "screw 2")]
    assert "off its hole" in found[0][3] and found[0][2] > 1.5 * case.screw_bite("uno")


def test_a_standoff_off_by_less_than_the_pilot_s_gap_does_not_show(solid):
    b = bodies.board("uno")
    assert 0.2 < (b.screw_mm - b.pilot_mm) / 2
    assert case.mistakes(_shifted(0.2), "uno") == []


def test_standoffs_too_short_for_the_lcd_s_header_pins_are_found(solid):
    found = case.mistakes(case.on_standoffs("lcd1602", tall=5.0), "lcd1602")
    assert [(a, b) for a, b, _v, _why in found] == [("floor", "lcd1602 header pins")]


def test_parts_that_only_touch_do_not_clash(solid):
    parts = case.on_standoffs("uno")
    touching = {k: parts[k] for k in ("floor", "standoff 1", "uno board")}
    assert case.clashes(touching) == []


def test_the_pilot_hole_stops_at_the_floor(solid):
    post = case.standoff(10, 10, tall=5.0, across=6.0, pilot=2.5, floor=2.0)
    assert post.size[2] == pytest.approx(5.0)
    assert post.volume == pytest.approx(math.pi / 4 * (6.0 ** 2 - 2.5 ** 2) * 5.0, rel=0.01)
    floor = solid.box(20, 20, 2.0)
    assert (floor - post).volume == pytest.approx(20 * 20 * 2.0)


@pytest.mark.parametrize("name", BOARDS)
def test_the_standoffs_print_and_the_parts_move_together(solid, name):
    parts = case.on_standoffs(name, tall=10.0)
    printed = parts["floor"]
    for n in range(1, len(bodies.board(name).holes) + 1):
        printed = printed + parts[f"standoff {n}"]
    assert printed.is_printable()
    moved = {k: s.translate(100, 0, 0) for k, s in case.board_parts(name).items()}
    assert case.clashes(moved) == case.clashes(case.board_parts(name))


def test_the_example_finds_nothing_and_saves_the_standoffs(solid, tmp_path):
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "examples" / "ladder" / "uno_and_lcd_on_standoffs.py"
    spec = importlib.util.spec_from_file_location("uno_and_lcd_on_standoffs", path)
    example = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(example)
    assert all(example.check(name, tall)[1] == [] for name, tall in example.TALL.items())
    paths = example.save(str(tmp_path))
    assert [Path(p).name for p in paths] == ["uno_standoffs.3mf", "lcd1602_standoffs.3mf"]
    assert all(Path(p).stat().st_size > 1000 for p in paths)
