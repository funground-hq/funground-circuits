"""CIR-28: a two-part case for an Uno with a 16×2 LCD in its lid, sized from bodies.BOARDS, checked with
case.mistakes: no overlap but the screws' bites, and no plastic thinner than 1.6 mm."""
from __future__ import annotations

import math

import pytest

from funground_circuits import bodies, case


@pytest.fixture(scope="module")
def plan():
    return case.board_case_plan()


# --- the plan: plain numbers ----------------------------------------------------------------------------------------

def test_the_default_clearance_is_funground_solid_s_fit_test_s(plan):
    assert case.BOARD_CASE_CLEARANCE_MM == 0.2 and plan.clearance_mm == 0.2


def test_no_plastic_is_thinner_than_one_point_six_millimetres(plan):
    where, mm = plan.thinnest()[0]
    assert mm >= case.MIN_WALL_MM, where
    assert {w for w, _mm in plan.thinnest()} >= {"the walls", "the floor", "the lid", "under the USB-B socket opening",
                                                  "beside the power jack opening"}


def test_a_thin_wall_is_named():
    where, mm = case.board_case_plan(wall=1.2).thinnest()[0]
    assert mm == 1.2 and mm < case.MIN_WALL_MM


def test_the_window_is_the_display_s_frame_plus_the_clearance_each_side(plan):
    display = next(k for k in bodies.board("lcd1602").blocks if k.name == "display")
    for c in (0.2, 0.4):
        p = case.board_case_plan(clearance=c)
        assert p.window[2:] == pytest.approx((display.length_mm + 2 * c, display.width_mm + 2 * c))
        assert p.window[0] == pytest.approx(p.lcd_at[0] + display.x_mm - c)


def test_each_opening_takes_the_bigger_of_socket_and_plug(plan):
    uno = bodies.board("uno")
    by = {o.name: o for o in plan.openings}
    assert sorted(by) == ["USB-B socket", "power jack"]
    for k in uno.blocks:
        o = by[k.name]
        plug_w, plug_h, _why = case.PLUGS[k.name]
        assert o.width_mm == pytest.approx(max(k.width_mm, plug_w) + 0.4)
        assert o.height_mm == pytest.approx(max(k.tall_mm, plug_h) + 0.4)
        assert o.y_mm == pytest.approx(plan.uno_at[1] + k.y_mm + k.width_mm / 2)


def test_the_sockets_stand_a_clearance_from_the_end_wall(plan):
    usb = min(bodies.board("uno").blocks, key=lambda k: k.x_mm)
    assert plan.uno_at[0] + usb.x_mm == pytest.approx(plan.wall_mm + plan.clearance_mm)


def test_the_lcd_s_pin_tips_clear_the_wires_on_the_uno_and_its_display_is_flush(plan):
    uno, lcd = bodies.board("uno"), bodies.board("lcd1602")
    tips = plan.lcd_at[2] + min(k.z_mm for k in lcd.blocks)
    wired = plan.uno_at[2] + uno.thick_mm + case.HEADER_MM + case.WIRES_MM
    assert tips == pytest.approx(wired + case.AIR_MM)
    display = next(k for k in lcd.blocks if k.name == "display")
    assert plan.lcd_at[2] + display.z_mm + display.tall_mm == pytest.approx(plan.closed_mm)
    assert plan.post_mm >= case.SCREW_LONG_MM - lcd.thick_mm


def test_less_room_for_wires_makes_a_shorter_case_down_to_the_uno_s_tallest_socket(plan):
    assert case.board_case_plan(wires=5.0).closed_mm == pytest.approx(plan.closed_mm - (case.WIRES_MM - 5.0))
    uno = bodies.board("uno")
    tallest = max(k.z_mm + k.tall_mm for k in uno.blocks)
    assert case.board_case_plan(wires=0).lcd_at[2] == pytest.approx(
        plan.uno_at[2] + tallest + case.AIR_MM + 8.5)


def test_every_choice_is_a_line_and_every_board_number_keeps_its_label(plan):
    text = "\n".join(plan.describe())
    for name in ("uno", "lcd1602"):
        for line in bodies.board(name).lines():
            assert line in text
    assert "0.2 mm of clearance" in text and "typical" in text


@pytest.mark.parametrize("bad", [dict(clearance=-0.1), dict(wall=0), dict(wires=-1), dict(standoff_mm=float("nan"))])
def test_bad_inputs_say_what_is_wrong(bad):
    with pytest.raises(ValueError, match=next(iter(bad))):
        case.board_case_plan(**bad)


def test_a_table_or_a_name_is_needed_to_tell_mistakes():
    with pytest.raises(ValueError, match="name or a table"):
        case.mistakes({})


# --- the solids: only with funground-solid --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def made(plan):
    pytest.importorskip("funground_solid")
    return case.make_board_case(plan)


def test_closed_the_only_overlaps_are_the_screws_biting_their_own_posts(plan, made):
    assert case.mistakes(made["parts"], bites=plan.bites()) == []
    found = case.clashes(made["parts"])
    assert len(found) == len(plan.bites()) == 8


def test_every_post_pilot_board_hole_and_screw_in_the_closed_case_measures_its_diameter(plan, made):
    """Each round thing in the case as it closes, measured from area and volume, never with ``cylinder`` (D-222: a
    radius passed as a diameter halves every hole without an error)."""
    solid = case._solid()
    parts = made["parts"]
    for name, post, at, tall in (("uno", "standoff", plan.uno_at, plan.uno_at[2] - plan.wall_mm),
                                 ("lcd1602", "post", plan.lcd_at, plan.post_mm)):
        b = bodies.board(name)
        across = case.standoff_across(name)
        bx, by, bz = at
        for n, (x, y) in enumerate(b.holes, 1):
            p = parts[f"{name} {post} {n}"]
            assert p.size[0] == pytest.approx(across, rel=0.01)
            pilot = math.sqrt(across ** 2 - 4 * p.volume / (math.pi * tall))
            assert pilot == pytest.approx(b.pilot_mm, rel=0.02), (name, n)
            rod = parts[f"{name} screw {n}"]
            assert math.sqrt(4 * rod.volume / (math.pi * case.SCREW_LONG_MM)) == pytest.approx(b.screw_mm, rel=0.01)
            size = b.hole_mm + 1.0
            square = solid.box(size, size, b.thick_mm).translate(bx + x - size / 2, by + y - size / 2, bz)
            hole = size * size - (parts[f"{name} board"] & square).volume / b.thick_mm
            assert math.sqrt(4 * hole / math.pi) == pytest.approx(b.hole_mm, rel=0.01), (name, n)


@pytest.mark.parametrize("name, post", [("uno", "standoff"), ("lcd1602", "post")])
def test_a_board_whose_holes_are_one_millimetre_off_its_posts_is_found(plan, made, name, post):
    parts = dict(made["parts"])
    for k in [k for k in parts if k.startswith(f"{name} ") and f" {post} " not in k]:
        parts[k] = parts[k].translate(1.0, 0, 0)        # the board and its screws, not the posts printed in the case
    found = case.mistakes(parts, bites=plan.bites())
    bites = {(f"{name} {post} {n}", f"{name} screw {n}") for n in range(1, 5)}
    also = {("lid", "lcd1602 display")} if name == "lcd1602" else set()     # 1 mm is more than the window's 0.2
    assert {(a, b) for a, b, _v, _why in found} == bites | also
    assert all("off its hole" in why for a, b, _v, why in found if (a, b) in bites)


def test_both_parts_print_and_are_the_plan_s_size(plan, made):
    assert made["base"].is_printable() and made["lid"].is_printable()
    oL, oW, H = plan.outside
    assert made["base"].size == pytest.approx((oL, oW, H))
    assert made["lid"].size[:2] == pytest.approx((oL, oW))
    assert made["lid"].size[2] == pytest.approx(plan.wall_mm + max(plan.lip_mm, plan.post_mm))


def test_the_walls_floor_and_lid_are_solid_for_one_point_six_millimetres(plan, made):
    from funground import solid
    oL, oW, H = plan.outside
    t = case.MIN_WALL_MM
    base, lid = made["parts"]["base"], made["parts"]["lid"]
    probes = [(base, solid.box(oL - 2, t, H - 2).translate(1, 0, 1)),            # the side walls
              (base, solid.box(oL - 2, t, H - 2).translate(1, oW - t, 1)),
              (base, solid.box(t, oW - 2, H - 2).translate(oL - t, 1, 1)),        # the far end wall
              (base, solid.box(oL - 2, oW - 2, t).translate(1, 1, 0)),            # the floor
              (lid, solid.box(oL - 2, 6, t).translate(1, 1, H + plan.wall_mm - t))]   # the lid, beside the window
    for part, probe in probes:
        assert (part & probe).volume == pytest.approx(probe.volume, rel=1e-6)


def test_the_display_stands_in_the_window_and_the_plugs_pass_the_end_wall(plan, made):
    from funground import solid
    parts = made["parts"]
    assert (parts["lid"] & parts["lcd1602 display"]).volume == 0
    for o in plan.openings:
        plug = solid.box(plan.wall_mm + plan.clearance_mm, o.width_mm - 0.2, o.height_mm - 0.2).translate(
            -0.0, o.low + 0.1, o.bottom + 0.1)
        assert (parts["base"] & plug).volume < 0.001, o.name


def test_the_example_saves_the_base_and_the_lid(made, tmp_path):
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "examples" / "ladder" / "uno_lcd_case.py"
    spec = importlib.util.spec_from_file_location("uno_lcd_case", path)
    example = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(example)
    paths = example.save(case.board_case_plan(), str(tmp_path))
    assert [Path(p).name for p in paths] == ["uno_lcd_case_base.3mf", "uno_lcd_case_lid.3mf"]
    assert all(Path(p).stat().st_size > 1000 for p in paths)
