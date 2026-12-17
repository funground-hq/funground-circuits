"""FC-S-020, days 2 and 3: the night light's case. The plan (plain numbers) is checked everywhere; the solids only where
funground-solid is installed (the optional ``case`` extra), and skipped without it."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LADDER = REPO / "examples" / "ladder"
sys.path.insert(0, str(LADDER))

from funground_circuits import bodies, case   # noqa: E402

import night_light as NL                        # noqa: E402
import night_light_case as NLC                  # noqa: E402


@pytest.fixture(scope="module")
def plan():
    return case.plan(NL.build()[0])


# --- the plan: numbers only ---------------------------------------------------------------------------------------

def test_the_case_opens_over_every_part_that_needs_it_and_nowhere_else(plan):
    circuit = NL.build()[0]
    need = {r["name"] for r in bodies.parts_list(circuit) if r["body"].needs_hole}
    assert {h.name for h in plan.holes} == need == {"USB", "LDR1", "LED1"}


def test_each_hole_is_the_part_plus_its_tolerance_plus_the_clearance_each_side(plan):
    for name, kind in (("LED1", "led"), ("LDR1", "light_sensor"), ("USB", "usb")):
        nominal = bodies.NOMINAL[kind]
        assert plan.hole(name).width_mm == pytest.approx(nominal.across_mm + 2 * (nominal.tolerance_mm + 0.3))
    assert plan.hole("LED1").width_mm == pytest.approx(6.0)
    assert plan.hole("LDR1").width_mm == pytest.approx(6.2)
    assert plan.hole("USB").height_mm == pytest.approx(4.0 + 2 * (0.5 + 0.3))


def test_a_measured_size_replaces_the_nominal_one_with_the_caliper_s_tolerance():
    p = case.plan(NL.build()[0], measured={"led": 5.1}, clearance=0.2)
    assert p.hole("LED1").width_mm == pytest.approx(5.1 + 2 * (case.CALIPER_MM + 0.2))
    assert "measured" in p.hole("LED1").why and "nominal" in p.hole("LDR1").why
    assert "Measured sizes: led." in p.assumptions()[0]


def test_the_rim_sentence_follows_the_numbers():
    loose = case.plan(NL.build()[0])
    tight = case.plan(NL.build()[0], measured={"led": 5.0}, clearance=0.0)        # 5.1 mm hole, under the 5.8 rim
    assert any("does not hold it" in a for a in loose.assumptions())
    assert any("its rim stops it" in a for a in tight.assumptions())


def test_the_box_holds_the_nano_with_room_and_its_walls_round_that(plan):
    nano = bodies.NOMINAL["nano"]
    L, W, H = plan.inside
    assert L == pytest.approx(nano.across_mm + 2 * (nano.tolerance_mm + 0.3))
    assert W == pytest.approx(nano.depth_mm + 2 * (nano.tolerance_mm + 0.3) + case.PARTS_BAY_MM)
    assert plan.outside == pytest.approx((L + 4, W + 4, H + 2))


def test_the_led_and_the_sensor_sit_far_apart_inside_the_lid(plan):
    led, ldr = plan.hole("LED1"), plan.hole("LDR1")
    oL, oW, _ = plan.outside
    assert abs(led.x_mm - ldr.x_mm) > 25
    for h in (led, ldr):
        r = h.width_mm / 2
        assert plan.wall_mm + r <= h.x_mm <= oL - plan.wall_mm - r
        assert plan.wall_mm + r <= h.y_mm <= oW - plan.wall_mm - r


def test_every_choice_not_in_the_circuit_is_an_assumption_line(plan):
    text = " ".join(plan.assumptions())
    for word in ("nominal", "clearance", "header pins", "Inside height", "bay", "opposite ends", "lip"):
        assert word in text
    assert plan.describe()[-len(plan.assumptions()):] == [f"- {a}" for a in plan.assumptions()]


def test_the_coupon_tries_one_step_tighter_the_plan_s_and_one_looser(plan):
    assert case.coupon_clearances(plan) == (0.2, 0.3, 0.4)
    holes = case._coupon_holes(plan)
    assert [round(d, 3) for k, _c, d, _x, _y in holes if k == "led"] == [5.8, 6.0, 6.2]


@pytest.mark.parametrize("bad", [{"measured": {"nano": 44}}, {"measured": {"led": 0}}, {"clearance": -0.1},
                                 {"wall": 0.2}])
def test_bad_inputs_say_what_is_wrong(bad):
    with pytest.raises(ValueError):
        case.plan(NL.build()[0], **bad)


def test_without_funground_solid_the_case_says_how_to_install_it(plan, monkeypatch):
    import builtins
    real = builtins.__import__

    def no_solid(name, *args, **kwargs):
        if name == "funground" and args and args[2] and "solid" in args[2]:
            raise ImportError("no funground_solid")
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_solid)
    with pytest.raises(ImportError, match=r'funground-circuits\[case\]'):
        case.make_solids(plan)


# --- the solids: only with funground-solid --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def solids(plan):
    pytest.importorskip("funground_solid")
    return case.make_solids(plan)


def _solid():
    from funground import solid
    return solid


def test_every_part_prints(solids):
    for name in ("tray", "lid", "coupon", "closed"):
        assert solids[name].is_printable(), name


def test_each_lid_hole_takes_the_biggest_part_the_source_allows_and_no_more(plan, solids):
    solid = _solid()
    lid = solids["lid"].translate(0, -(plan.outside[1] + 10), 0)          # back to where make_solids made it
    oW = plan.outside[1]
    for h in plan.holes:
        if h.face != "lid":
            continue
        across, tol, _ = plan.sizes[h.kind]
        part = solid.cylinder(20, across + tol).translate(h.x_mm, oW - h.y_mm, -5)
        too_big = solid.cylinder(20, h.width_mm + 0.4).translate(h.x_mm, oW - h.y_mm, -5)
        assert (lid & part).volume == pytest.approx(0, abs=1e-6), h.name
        assert (lid & too_big).volume > 0.1, h.name


def _hole_across(plate, x, y, z0, thick, size):
    """The diameter of a round hole through ``plate`` at (x, y), from its area alone: a square ``size`` across around
    it, the plate's volume within it taken away, over the plate's thickness (z0 to z0 + thick). Boxes only, so the
    measure does not depend on how ``cylinder`` reads its numbers (D-222: a radius read as a diameter halves every
    hole, and a probe made with ``cylinder`` would shrink with it and still pass)."""
    solid = _solid()
    square = solid.box(size, size, thick).translate(x - size / 2, y - size / 2, z0)
    area = size * size - (plate & square).volume / thick
    return math.sqrt(4 * area / math.pi)


def test_each_hole_measures_its_planned_diameter(plan, solids):
    oL, oW, _ = plan.outside
    w = plan.wall_mm
    for h in plan.holes:                                               # the lid, as make_solids placed it on the bed
        if h.face == "lid":
            across = _hole_across(solids["lid"], h.x_mm, oW - h.y_mm + oW + 10, 0.0, w, h.width_mm + 2)
            assert across == pytest.approx(h.width_mm, rel=0.01), h.name
    for kind, _c, d, x, y in case._coupon_holes(plan):                  # the coupon, 2 mm thick, holes 10 mm apart
        across = _hole_across(solids["coupon"], x + oL + 10, y, 0.0, 2.0, min(d + 2, 9.0))
        assert across == pytest.approx(d, rel=0.01), (kind, d)


def test_the_usb_plug_passes_the_end_wall(plan, solids):
    solid = _solid()
    h = plan.hole("USB")
    usb = bodies.NOMINAL["usb"]
    a, t = usb.across_mm + usb.tolerance_mm, usb.depth_mm + usb.tolerance_mm
    plug = solid.box(10, a, t).translate(-5, h.y_mm - a / 2, plan.wall_mm + h.z_mm + (h.height_mm - t) / 2)
    assert (solids["tray"] & plug).volume == pytest.approx(0, abs=1e-6)


def test_the_lid_closes_on_the_tray_without_touching_it(plan, solids):
    solid = _solid()
    oL, oW, oH = plan.outside
    lid = solids["lid"].translate(0, -(oW + 10), 0).rotate(x=180).translate(0, oW, oH + plan.wall_mm)
    assert (solids["tray"] & lid).volume == pytest.approx(0, abs=1e-6)
    assert [round(n, 3) for n in solids["closed"].size] == [round(oL, 3), round(oW, 3), round(oH + plan.wall_mm, 3)]
    # the lip reaches inside: a lid shifted by more than the clearance would hit the wall
    assert (solids["tray"] & lid.translate(plan.clearance_mm + 0.2, 0, 0)).volume > 0
    del solid


def test_the_example_saves_the_coupon_the_case_and_a_picture(tmp_path, monkeypatch, solids):
    monkeypatch.setenv("FUNGROUND_HEADLESS", "1")
    paths = NLC.save(NLC.night_light_plan(), str(tmp_path))
    assert [Path(p).name for p in paths] == ["night_light_coupon.3mf", "night_light_case.3mf", "night_light_case.png"]
    assert all(Path(p).stat().st_size > 1000 for p in paths)


# --- the import rule and the page -----------------------------------------------------------------------------------

def test_only_the_bench_imports_funground_and_only_case_s_one_importer_imports_its_solids():
    import ast
    package = REPO / "funground_circuits"
    for path in package.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            for name in names:
                if not (name == "funground" or name.startswith("funground.") or name.startswith("funground_solid")):
                    continue
                if path.name == "bench.py" and "solid" not in name:
                    continue
                if name.startswith("funground.core_contracts"):    # optional: records use core's honest model if installed (#21)
                    continue
                fn = node
                while fn in parents and not isinstance(fn, ast.FunctionDef):
                    fn = parents[fn]
                assert path.name == "case.py" and getattr(fn, "name", None) == "_solid", (path.name, name)


def test_the_page_quotes_the_plan(plan):
    page = (REPO / "docs" / "learn" / "ladder" / "3_days.md").read_text(encoding="utf-8")
    assert f"= {plan.hole('LED1').width_mm:.1f} mm" in page
    assert f"= {plan.hole('LDR1').width_mm:.1f} mm" in page
    usb = plan.hole("USB")
    assert f"= {usb.width_mm:.1f} mm wide" in page and f"= {usb.height_mm:.1f} mm tall" in page
    measured = case.plan(NL.build()[0], measured={"led": 5.1})
    assert f"= {measured.hole('LED1').width_mm:.1f} mm" in page
    assert f"lip {plan.clearance_mm:g} each side" in page
    assert f"plan's {case.NANO_ON_PINS_MM:g} mm" in page
