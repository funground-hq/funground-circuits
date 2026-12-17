"""FC-S-004 slice 1: the breadboard view. Positions live in a layout beside the circuit document, keyed by part name;
a placement that joins what the circuit does not is refused; moving a part leaves the document as it was; the first
lessons' layouts load, are complete, and draw with the LEDs glowing and the volts shown."""
from __future__ import annotations

import json
import os
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import funground_circuits as fc
from funground_circuits import breadboard as bb

LESSONS = Path(__file__).resolve().parent.parent / "examples" / "breadboard"
HAVE_LESSONS = LESSONS.is_dir()                     # Pyodide's copy has the package and tests only


def first_circuit():
    c = fc.Circuit("first circuit")
    c.battery("plus", "GND", volts=9)
    c.resistor("plus", "a", ohms=470)
    c.led("a", "GND", color="green")
    return c


def first_layout(c):
    layout = bb.Layout(c)
    layout.place("B1", "T+2", "T-2").place("R1", "T+6", "a10").place("LED1", "c10", "c11")
    layout.wire("a11", "T-11")
    return layout


def night_light():
    c = fc.Circuit("Night light")
    nano = fc.Nano(c)
    c.light_sensor("5V", "A0", lux=300)
    c.resistor("A0", "GND", 10_000)
    c.resistor("D9", "a", 220)
    c.led("a", "GND", color="yellow")
    return c, nano


# --- holes and strips ---------------------------------------------------------------------------------------------
def test_holes_in_one_column_half_are_one_strip_and_the_channel_splits_them():
    assert bb.strip_of("a5") == bb.strip_of("e5")
    assert bb.strip_of("e5") != bb.strip_of("f5")          # the centre channel
    assert bb.strip_of("f5") == bb.strip_of("j5")
    assert bb.strip_of("a5") != bb.strip_of("a6")
    assert bb.strip_of("T+1") == bb.strip_of("T+30")       # a rail runs the whole length
    assert bb.strip_of("T+1") != bb.strip_of("T-1") != bb.strip_of("B-1")


@pytest.mark.parametrize("hole", ["k5", "a0", "a31", "T+", "5a", "X+3", ""])
def test_a_hole_that_is_not_there_is_refused(hole):
    with pytest.raises(bb.PlacementError, match="hole|column|named"):
        bb.strip_of(hole)


def test_the_layout_file_sits_beside_the_document():
    assert bb.beside("lessons/night_light.json") == "lessons/night_light.breadboard.json"
    assert bb.beside("x") == "x.breadboard.json"


# --- the rule: the breadboard may not join what the circuit does not ---------------------------------------------
def test_an_led_with_both_legs_in_one_strip_is_refused_and_nothing_changes():
    c = first_circuit()
    layout = first_layout(c)
    before = layout.to_dict()
    with pytest.raises(bb.PlacementError, match=r"LED1's anode leg \(c10\) and LED1's cathode leg \(e10\).*"
                                                r"column 10, a–e.*different nets \(a and GND\)"):
        layout.place("LED1", "c10", "e10")
    assert layout.to_dict() == before


def test_a_wire_that_shorts_two_nets_is_refused():
    c = first_circuit()
    layout = first_layout(c)
    with pytest.raises(bb.PlacementError, match="joined by wires"):
        layout.wire("b10", "T-20")                          # the LED's anode row to the - rail: a short across it
    assert ["b10", "T-20"] not in layout.to_dict()["wires"]


def test_a_taken_hole_is_refused():
    layout = first_layout(first_circuit())
    with pytest.raises(bb.PlacementError, match="hole c10 already holds LED1's anode leg"):
        layout.wire("c10", "d20")


def test_ground_names_are_one_net():
    c = fc.Circuit("two grounds")
    c.battery("plus", "0", volts=3)
    c.resistor("plus", "GND", 100)
    layout = bb.Layout(c).place("B1", "T+1", "T-1").place("R1", "T+5", "T-5")     # "0" and "GND" share the rail
    assert layout.gaps() == [] and layout.unplaced() == []


def test_parts_and_legs_are_named_as_the_circuit_names_them():
    layout = bb.Layout(first_circuit())
    with pytest.raises(bb.PlacementError, match="no part called 'R9'"):
        layout.place("R9", "a1", "a2")
    with pytest.raises(bb.PlacementError, match="2 legs"):
        layout.place("R1", "a1")
    with pytest.raises(bb.PlacementError, match="no leg called plus"):
        layout.place("LED1", plus="a1")
    layout.place("LED1", cathode="a2")                     # one leg at a time is fine
    assert layout.to_dict()["parts"] == {"LED1": {"cathode": "a2"}}


def test_board_pins_are_wire_ends_and_carry_their_net():
    c, _nano = night_light()
    layout = bb.Layout(c).place("R2", "c20", "c24")
    layout.wire("pin:D9", "a20")
    with pytest.raises(bb.PlacementError, match="the board's A0 pin.*R2's a leg"):
        layout.wire("pin:A0", "b20")                        # A0 and D9 in one strip
    with pytest.raises(bb.PlacementError, match="no pin 'D1'"):
        layout.wire("pin:D1", "a1")
    with pytest.raises(bb.PlacementError, match="part of the board"):
        layout.place("L", "a1", "a2")
    with pytest.raises(bb.PlacementError, match="no board"):
        bb.Layout(first_circuit()).wire("pin:5V", "a1")


# --- unfinished is not wrong -----------------------------------------------------------------------------------------
def test_a_half_built_breadboard_lists_what_is_left():
    c = first_circuit()
    layout = bb.Layout(c).place("R1", "T+6", "a10").place("LED1", "c12", "c13")
    assert layout.unplaced() == ["B1"]
    assert ("a", ["R1 b", "LED1 anode"]) in layout.gaps()
    layout.wire("b10", "b12")
    assert all(net != "a" for net, _ in layout.gaps())


def test_a_part_removed_from_the_circuit_makes_the_layout_fail_its_check():
    c = first_circuit()
    layout = first_layout(c)
    c.remove("LED1")
    with pytest.raises(bb.PlacementError, match="LED1 is on the breadboard but not in the circuit"):
        layout.check()


# --- the document stays view-free -------------------------------------------------------------------------------------
def test_moving_a_part_leaves_the_document_and_the_answer_unchanged():
    c = first_circuit()
    document = json.dumps(c.to_dict(), sort_keys=True)
    revision = c.revision
    amps = c.solve().amps("LED1")
    layout = first_layout(c)
    layout.move("LED1", "c20", "c21").wire("d10", "a20").wire("a21", "T-21").unwire("a11", "T-11")
    layout.lift("R1").place("R1", "T+3", "b10")
    assert json.dumps(c.to_dict(), sort_keys=True) == document
    assert c.revision == revision
    assert "breadboard" not in json.dumps(c.to_dict()) and "T+" not in json.dumps(c.to_dict())
    assert c.solve().amps("LED1") == pytest.approx(amps, rel=1e-5)       # the same circuit, solved again


def test_a_layout_round_trips_through_its_file_and_a_wrong_file_is_refused():
    c = first_circuit()
    layout = first_layout(c)
    with tempfile.TemporaryDirectory() as folder:
        path = layout.save(bb.beside(os.path.join(folder, "first.json")))
        back = bb.Layout.load(path, c)
        assert back.to_dict() == layout.to_dict()
        assert json.loads(Path(path).read_text())["schema"] == bb.SCHEMA
    bad = layout.to_dict()
    bad["parts"]["LED1"] = {"anode": "c10", "cathode": "d10"}
    with pytest.raises(bb.PlacementError, match="different nets"):
        bb.Layout.from_dict(bad, c)
    with pytest.raises(ValueError, match="not a funground-circuits-breadboard/1 layout"):
        bb.Layout.from_dict(dict(bad, schema="funground-circuits/1"), c)


# --- the drawing ----------------------------------------------------------------------------------------------------
def test_the_drawing_glows_with_the_solved_current_and_shows_volts():
    c = first_circuit()
    layout = first_layout(c)
    dark = bb.svg(layout)
    lit = bb.svg(layout, c.solve())
    ET.fromstring(lit)                                      # well-formed
    assert "Voltmeter" not in dark and "opacity" not in dark.split("LED1")[0][-400:]
    assert "a 2.22 V" in lit and "plus 9 V" in lit and "GND 0 V" in lit
    assert "LED1: 14.4 mA, 72% of rated" in lit
    assert "Every part placed and every join made" in lit


def test_the_drawing_refuses_a_layout_that_does_not_check_and_names_what_is_left():
    c = first_circuit()
    layout = bb.Layout(c).place("R1", "T+6", "a10")
    assert "Not placed yet: B1, LED1." in bb.svg(layout)
    c.remove("R1")
    with pytest.raises(bb.PlacementError):
        bb.svg(layout)


def test_a_board_circuit_draws_its_pins():
    c, nano = night_light()
    layout = bb.Layout(c).place("R2", "c20", "c24").place("LED1", "d24", "d25")
    layout.wire("pin:D9", "a20").wire("a25", "T-25").wire("pin:GND", "T-1")
    nano.write(9, 1)
    picture = bb.svg(layout, nano.result)
    ET.fromstring(picture)
    assert ">D9<" in picture and ">Nano<" in picture and "D9 4.7" in picture


# --- the lessons' layouts -------------------------------------------------------------------------------------------
@pytest.mark.skipif(not HAVE_LESSONS, reason="no examples folder here")
@pytest.mark.parametrize("stem", sorted(p.name[:-len(".breadboard.json")] for p in LESSONS.glob("*.breadboard.json")))
def test_each_lesson_layout_is_complete_and_draws(stem):
    document = LESSONS / (stem + ".json")
    try:
        c = fc.Circuit.from_dict(json.loads(document.read_text(encoding="utf-8")))
    except ValueError as e:
        if "repath engine only" in str(e):
            pytest.skip("%s has a part only Repath solves" % document.name)
        raise
    layout = bb.Layout.load(bb.beside(str(document)), c)
    assert layout.unplaced() == [] and layout.gaps() == []
    result = c.board.result if c.board is not None else c.solve()
    assert result.ok
    ET.fromstring(bb.svg(layout, result))
    assert Path(bb.beside(str(document))).read_text(encoding="utf-8") == layout.to_json()   # saved as it writes


@pytest.mark.skipif(not HAVE_LESSONS, reason="no examples folder here")
def test_the_lesson_documents_are_the_lessons_circuits():
    c, _ = night_light()
    saved = json.loads((LESSONS / "04_night_light.json").read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(c.to_dict()))
    saved = json.loads((LESSONS / "01_first_circuit.json").read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(first_circuit().to_dict()))
    assert "breadboard" not in json.dumps(saved)


@pytest.mark.skipif(not HAVE_LESSONS, reason="no examples folder here")
def test_the_example_draws_every_lesson_with_its_code_applied():
    import runpy
    example = runpy.run_path(str(LESSONS / "draw.py"))
    with tempfile.TemporaryDirectory() as folder:
        lit = {}
        for stem in example["LESSONS"]:
            path, result = example["draw"](stem, folder)
            ET.fromstring(Path(path).read_text(encoding="utf-8"))
            lit[stem] = [p.name for p in result.circuit.parts if isinstance(p, fc.LED)
                         and not getattr(p, "board_part", False) and p.brightness(result.solution) > 0.3]
    assert lit == {"01_first_circuit": ["LED1"], "02_bench_led": ["LED1"], "03_knob_colour": [],
                   "04_night_light": ["LED1"],                  # dark room: the code lights it
                   "05_button_counter": [], "06_capacitor_scope": [],
                   "07_mistakes": ["no resistor"],              # far past its rating; the backwards one stays dark
                   "08_board_lesson_simulated": [], "09_fade": [],   # a quarter turn: about a quarter of 20 mA
                   "12_uno": ["LED1"], "13_checking_a_program": []}  # 2 lux on the Uno; 300 lux, light enough
    saved = json.loads((LESSONS / "04_night_light.json").read_text(encoding="utf-8"))
    assert saved["parts"][0]["params"]["lux"] == 300            # the file was not touched


# --- what the SVG and the bench's pane share (FC-S-004b): pure Python, so Pyodide runs these too ------------------
def test_the_shared_readings_are_the_solved_ones():
    c = first_circuit()
    layout = first_layout(c)
    sol = c.solve().solution
    readings = {net: volts for net, volts, _places in bb.meters(layout, sol)}
    assert readings == {"plus": pytest.approx(9.0), "a": pytest.approx(sol.v("a")), "GND": pytest.approx(0.0)}
    assert bb.glow_of(c["LED1"], sol) == pytest.approx(min(1.0, c["LED1"].brightness(sol)))
    assert bb.led_lines(layout, sol) == ["LED1: 14.4 mA, 72% of rated"]
    assert ("a" in [net for _x, _y, net in bb.channel_labels(layout)])
    assert bb.status(layout, solved=True) == ["Every part placed and every join made. Volts from GND, as solved."]


def test_a_part_is_found_by_its_body_and_nothing_far_from_one():
    layout = first_layout(first_circuit())
    x, y = bb.body_xy(layout, "LED1")
    assert bb.part_at(layout, x + 3, y - 3) == "LED1"
    assert bb.part_at(layout, x + 200, y + 200) is None
    assert bb.body_xy(layout, "R9") is None
    assert bb.end_xy(layout, "a11") == bb.hole_xy("a11")


# --- the Uno's headers (FC-S-004e): wires land on the R3's own pin holes ----------------------------------------
def uno_night_light():
    c = fc.Circuit("Night light on an Uno")
    fc.Uno(c)
    c.light_sensor("5V", "A0", lux=2.0)
    c.resistor("A0", "GND", 10000)
    c.resistor("D9", "a", 220)
    c.led("a", "GND", color="yellow")
    return c


def same_point(a, b):
    return abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9     # Pyodide's stand-in approx is for numbers only


def test_an_uno_is_drawn_with_every_header_pin_where_the_r3_has_it():
    from funground_circuits.board import UNO_HEADERS
    from funground_circuits.uno_picture import pin_positions
    c = uno_night_light()
    layout = bb.Layout(c).place("R2", "c20", "c24").wire("pin:D9", "a20").wire("pin:GND", "T-1").wire("pin:A0", "a8")
    picture = bb.board_picture(layout)
    assert len(picture["pins"]) == sum(len(v) for v in UNO_HEADERS.values())
    where = {label: (x, y) for header in pin_positions().values() for label, x, y in header}
    ends = {end: (x, y) for x, y, _label, _net, end in picture["pins"] if end}
    assert same_point(ends["pin:D9"], bb.uno_xy(*where["~9"]))
    assert same_point(ends["pin:A0"], bb.uno_xy(*where["A0"]))
    power_gnd = [(x, y) for label, x, y in pin_positions()["power"] if label == "GND"][0]
    assert same_point(ends["pin:GND"], bb.uno_xy(*power_gnd))      # the power header's first GND, beside 5V
    assert bb.end_xy(layout, "pin:D9") == ends["pin:D9"]
    # 0.1 inch apart along a header, on the breadboard's own grid; the famous 0.16 inch gap between 8 and 7
    assert abs(bb.uno_xy(*where["~10"])[1] - bb.uno_xy(*where["~9"])[1]) == pytest.approx(bb.PITCH)
    assert abs(bb.uno_xy(*where["7"])[1] - bb.uno_xy(*where["8"])[1]) == pytest.approx(1.6 * bb.PITCH)
    # the digital header faces the breadboard; the Uno lies to the left of it
    assert bb.uno_xy(*where["~9"])[0] > bb.uno_xy(*where["A0"])[0]
    x_min, _y, _x, _y_max = bb.bounds(layout)
    assert x_min < picture["outline"][0] < picture["outline"][0] + picture["outline"][2] < bb.LEFT


def test_an_uno_picture_draws_and_a_nano_stays_a_strip():
    c = uno_night_light()
    layout = bb.Layout(c).place("R2", "c20", "c24").place("LED1", "d24", "d25").wire("pin:D9", "a20")
    layout.wire("a25", "T-25").wire("pin:GND", "T-1")
    picture = bb.svg(layout, c.board.result)
    ET.fromstring(picture)
    assert "Uno R3" in picture and ">~9<" in picture and ">SCL<" in picture
    nano_c, _ = night_light()
    strip = bb.board_picture(bb.Layout(nano_c).wire("pin:D9", "a20"))
    assert strip["extras"] == [] and [p[4] for p in strip["pins"]] == ["pin:D9"]
    assert bb.board_picture(bb.Layout(first_circuit())) is None


@pytest.mark.skipif(not HAVE_LESSONS, reason="no examples folder here")
def test_more_lesson_documents_are_the_lessons_circuits():
    saved = json.loads((LESSONS / "12_uno.json").read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(uno_night_light().to_dict()))
    c = fc.Circuit("What went wrong?")
    fc.Nano(c, onboard_led=False)
    c.led("D9", "GND", color="red", name="no resistor")
    c.resistor("D10", "b", 220)
    c.led("GND", "b", color="green", name="backwards")
    c.resistor("D11", "loose", 220, name="loose wire")
    saved = json.loads((LESSONS / "07_mistakes.json").read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(c.to_dict()))


def test_a_leg_on_a_board_pin_s_net_left_off_the_pin_s_strip_is_a_gap():
    c, _nano = night_light()
    layout = bb.Layout(c).place("R1", "d8", "d12").wire("pin:GND", "T-1")      # R1's GND end, not joined to the rail
    assert ("GND", ["R1 b", "the board's GND pin"]) in layout.gaps()
    layout.wire("a12", "T-12")
    assert all(net != "GND" for net, _ in layout.gaps())
