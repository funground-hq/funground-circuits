"""S-506 (a circuit you can read): the bench draws a circuit diagram.

The layout is pure, so most of this needs no window: every part of the simple examples is placed, and nothing
overlaps. Drawing is checked by running a sketch for a few frames, headless, as the other bench tests do.
"""
import os
import runpy
from pathlib import Path

import pytest

import funground_circuits as circuits
from funground_circuits import diagram as D
from funground_circuits.chart import Chart, counts

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def load(name, monkeypatch):
    """Run an example's own file with the window left out, and return what it made: ``c`` and, if it has one, a bench."""
    funground = pytest.importorskip("funground")
    monkeypatch.setattr(funground, "run", lambda **_: None)
    return runpy.run_path(str(EXAMPLES / name), run_name="__sketch__")


def night_light():
    c = circuits.Circuit("Night light")
    nano = circuits.Nano(c)
    c.light_sensor("5V", "A0", lux=300)
    c.resistor("A0", "GND", 10_000)
    c.resistor("D9", "a", 220)
    c.led("a", "GND", color="yellow")
    return c, nano


# --- the five simple examples lay out with nothing in the way ------------------------------------------------------
@pytest.mark.parametrize("name, board", [("01_first_circuit.py", False), ("02_bench_led.py", True),
                                         ("03_knob_colour.py", True), ("04_night_light.py", True),
                                         ("05_button_counter.py", True)])
def test_every_part_of_a_simple_example_is_placed_and_nothing_overlaps(name, board, monkeypatch, capsys):
    made = load(name, monkeypatch)
    capsys.readouterr()
    c = made["c"]
    layout = made["bench"]._placed() if board else D.place(c, None)
    assert layout is not None
    mine = [p.name for p in D.learner_parts(c)]
    assert sorted(layout.part_names()) == sorted(mine) and mine
    assert layout.clashes() == []


def test_the_first_circuit_has_no_board_so_its_battery_stands_where_the_board_would(monkeypatch, capsys):
    c = load("01_first_circuit.py", monkeypatch)["c"]
    capsys.readouterr()
    layout = D.place(c, None)
    assert layout.source == "B1" and layout.part_names()[0] == "B1"
    assert layout.board_title == "B1"
    assert [col.parts for col in layout.columns] == [("R1", "LED1")]
    assert layout.columns[0].nets == ("plus", "a", "GND")


def test_night_light_stands_as_two_columns_one_each_side_with_a_level_wire_from_a0():
    c, nano = night_light()
    layout = D.place(c, nano)
    left, right = sorted(layout.columns, key=lambda col: col.x)
    assert (left.side, left.parts, left.nets) == ("left", ("LDR1", "R1"), ("5V", "A0", "GND"))
    assert (right.side, right.parts, right.nets) == ("right", ("R2", "LED1"), ("D9", "a", "GND"))
    tap = next(w for w in layout.wires if w.net == "A0" and w.points[0][1] == w.points[1][1])    # the level one
    assert tap.points[1][0] == layout.board.x                           # it ends on the board's left edge


def test_a_knob_stands_as_one_resistor_with_its_wiper_tapped_to_its_pin():
    c = circuits.Circuit("knob")
    nano = circuits.Nano(c)
    c.potentiometer("5V", "A0", "GND")
    layout = D.place(c, nano)
    assert layout.part_names() == ["POT1"] and layout.columns[0].nets == ("5V", "GND")
    assert any(w.net == "A0" for w in layout.wires) and layout.clashes() == []


def test_a_chain_given_upside_down_is_turned_so_its_supply_is_on_top():
    c = circuits.Circuit("upside down")
    nano = circuits.Nano(c)
    c.led("a", "D9")
    c.resistor("GND", "a", 220)                                          # written from the ground end
    layout = D.place(c, nano)
    assert layout.columns[0].nets == ("D9", "a", "GND")


def two_leds(top1, top2):
    c = circuits.Circuit("two on a side")
    nano = circuits.Nano(c)
    c.resistor(top1, "a", 220)
    c.led("a", "GND", color="red")
    c.resistor(top2, "b", 220)
    c.led("b", "GND", color="green")
    return c, nano


@pytest.mark.parametrize("tops", [("D9", "D10"), ("5V", "5V"), ("5V", "A1"), ("D10", "5V")])
def test_two_columns_on_a_side_keep_their_rails_from_crossing_a_column(tops):
    layout = D.place(*two_leds(*tops))
    assert len(layout.columns) == 2 and layout.clashes() == []


def test_three_columns_on_a_side_fit_and_a_fourth_does_not():
    c, nano = two_leds("D9", "D10")
    c.resistor("D11", "d", 220)
    c.led("d", "GND", color="blue")
    layout = D.place(c, nano)
    assert len(layout.columns) == 3 and layout.clashes() == []
    c.resistor("D12", "e", 220)
    c.led("e", "GND", color="white")
    with pytest.raises(D.NotALadder, match="4 columns"):
        D.place(c, nano)


# --- a loose end: a net only one part touches -----------------------------------------------------------------------
def test_the_mistakes_example_is_drawn_with_its_loose_end_marked_and_nothing_overlaps(monkeypatch, capsys):
    made = load("07_mistakes.py", monkeypatch)
    capsys.readouterr()
    layout = made["bench"]._placed()
    assert layout is not None and len(layout.columns) == 3 and layout.clashes() == []
    assert sorted(layout.part_names()) == sorted(p.name for p in D.learner_parts(made["c"]))
    ring, = [j for j in layout.junctions if j.loose]
    assert ring.net == "loose" and [i.name for i in layout.items if i.kind == "loose"] == ["loose"]
    assert not any(pin.net == "loose" for pin in layout.pins)


@pytest.mark.parametrize("ends", [("D9", "x"), ("x", "GND"), ("5V", "x"), ("x", "y")])
def test_a_loose_end_fits_at_the_top_or_the_foot_of_a_column(ends):
    c = circuits.Circuit("loose")
    nano = circuits.Nano(c)
    c.resistor(*ends, 220)
    c.resistor("D10", "b", 220)                          # a taller column beside it, with rails to clear
    c.led("b", "GND", color="red")
    layout = D.place(c, nano)
    assert layout.clashes() == []
    assert sorted(j.net for j in layout.junctions if j.loose) == sorted(n for n in ends if n in ("x", "y"))


def test_a_part_joined_to_a_display_is_not_called_loose_the_circuit_is_shown_as_cards():
    c = circuits.Circuit("display")
    nano = circuits.Nano(c)
    c.resistor("D2", "display a", 1200)
    circuits.FourDigitDisplay(c)
    with pytest.raises(D.NotALadder, match="not drawn"):
        D.place(c, nano)


# --- the voltmeter and a display are rows beside the diagram ---------------------------------------------------------
def test_a_voltmeter_or_a_display_keeps_the_diagram():
    c, nano = night_light()
    assert circuits.Bench(nano, voltmeter=("A0", "GND"))._placed() is not None
    circuits.FourDigitDisplay(c)
    bench = circuits.Bench(nano, voltmeter=("A0", "GND"))
    assert bench._placed() is not None and bench._why_cards() == ""
    assert bench._instruments() == [bench.voltmeter] + bench.displays()


def test_a_lead_beside_the_diagram_moves_only_to_nets_it_draws():
    c, nano = night_light()
    nano.write(13, 1)                                                  # brings the board's own light and its nets
    bench = circuits.Bench(nano, voltmeter=("A0", "GND"))
    assert bench._placed() is not None
    nets = bench.meter_nets()
    assert nets[0] == "GND" and {"5V", "A0", "D9", "a"} <= set(nets)
    assert not [n for n in nets if n.startswith("L")]


def test_a_lead_is_marked_where_its_net_is_drawn():
    import funground_circuits.bench as B
    c, nano = night_light()
    layout = D.place(c, nano)
    for net in ("5V", "A0", "D9", "a", "GND"):
        x, y, toward = B._touch(layout, net)
        assert toward in (-1, 1)
        mark = D.Box(x + 17 * toward - 9, y - 9, 18, 18)
        assert not any(mark.overlaps(i.box) for i in layout.items if i.kind in ("part", "label"))
    assert B._touch(layout, "nowhere") is None


def test_the_clash_check_sees_what_it_is_there_to_see():
    box = D.Box
    layout = D.Layout(items=[D.Item("part", "A", box(0, 0, 50, 50)), D.Item("part", "B", box(40, 40, 50, 50)),
                             D.Item("label", "C", box(200, 0, 40, 40))],
                      wires=[D.Wire("x", ((-10, 20), (100, 20))), D.Wire("y", ((220, -10), (220, 100))),
                             D.Wire("z", ((230, -10), (230, 100))), D.Wire("z", ((225, 30), (260, 30)))])
    found = "\n".join(layout.clashes())
    assert "part A overlaps part B" in found
    assert "wire x goes through part A" in found
    assert "wire y goes through label C" in found
    assert "wires of z cross at (230, 30) with no dot" in found
    assert "wire y meets" not in found
    layout.junctions.append(D.Junction("z", 230, 30))
    assert not any("wires of z" in line for line in layout.clashes())


# --- what is not a ladder is drawn as cards, and says so --------------------------------------------------------------
def not_a_ladder():
    c = circuits.Circuit("a junction")
    nano = circuits.Nano(c)
    for _ in range(3):
        c.resistor("D9", "a", 100)                                       # three parts meet at "a": no ladder
    c.led("a", "GND")
    return c, nano


def test_a_circuit_beyond_the_ladder_has_no_layout_and_the_bench_says_why():
    c, nano = not_a_ladder()
    with pytest.raises(D.NotALadder, match="pin D9 has 3 part ends"):
        D.place(c, nano)
    bench = circuits.Bench(nano)
    assert bench._placed() is None
    assert bench._why_cards() == "This circuit is too large for a diagram, so its parts are shown as cards."


def test_a_part_with_three_ends_is_not_a_ladder():
    c = circuits.Circuit("a transistor")
    nano = circuits.Nano(c)
    c.resistor("D9", "b", 1000)
    c.resistor("5V", "k", 220)
    try:
        c.npn("k", "b", "GND")
    except ValueError:
        pytest.skip("the native solver has no model for a transistor")
    with pytest.raises(D.NotALadder, match="3 ends"):
        D.place(c, nano)


def test_no_parts_at_all_keeps_the_cards_with_nothing_to_explain():
    empty = circuits.Bench(circuits.Nano(circuits.Circuit("nothing")))
    assert empty._placed() is None and empty._why_cards() == ""


def test_the_layout_is_made_once_and_made_again_only_when_the_parts_change():
    c, nano = night_light()
    bench = circuits.Bench(nano)
    first = bench._placed()
    assert bench._placed() is first
    nano.write(9, 1)                                                     # what the code does is not the circuit's parts
    nano.write(9, 0)
    assert bench._placed() is first
    c.resistor("D2", "GND", 1000)
    assert bench._placed() is not first


# --- the chart: its lines, limits and when the outputs were on (FC-D-023) ---------------------------------------------
def test_scope_takes_a_list_as_it_always_did_and_a_dict_of_net_to_limit():
    c, nano = night_light()
    listed = circuits.Bench(nano, scope=["A0", "a"])
    assert listed.scope.nets == ["A0", "a"] and [ln.limit for ln in listed._chart.lines()] == [None, None]
    limited = circuits.Bench(nano, scope={"A0": 512, "a": None, "D9": 2.5})
    assert limited.scope.nets == ["A0", "a", "D9"]
    assert [ln.limit for ln in limited._chart.lines()] == [512, None, 2.5]


def test_a_line_is_named_after_the_parts_on_its_net_and_drawn_in_the_units_the_code_reads():
    c, nano = night_light()
    lines = {ln.net: ln for ln in Chart(c, ["A0", "a", "D9", "5V", "X9"], nano.ANALOG_PINS).lines()}
    assert lines["A0"].name == "A0: LDR1 and R1" and lines["A0"].analog
    assert lines["a"].name == "a: R2 and LED1" and not lines["a"].analog
    assert lines["D9"].name == "D9: R2" and not lines["D9"].analog
    assert lines["5V"].name == "5V: LDR1" and lines["X9"].name == "X9"
    assert counts(2.5) == 512 and counts(5.0) == 1023 and counts(-1) == 0


def test_a_limit_must_be_a_number():
    c, nano = night_light()
    with pytest.raises(ValueError, match="limit for A0"):
        circuits.Bench(nano, scope={"A0": "dark"})


def test_the_chart_remembers_when_each_output_pin_was_on_and_names_what_it_drives():
    c, nano = night_light()
    chart = Chart(c, ["A0"], nano.ANALOG_PINS)
    pin = nano.pin(9)
    nano.write(9, 1)
    chart.sample(1.0, 5.0)
    chart.sample(2.0, 5.0)
    nano.write(9, 0)
    chart.sample(3.0, 5.0)
    nano.write(9, 1)
    chart.sample(4.0, 5.0)
    assert pin.mode == "output"
    assert chart.on_runs(5.0) == {"D9": [(1.0, 3.0), (4.0, 5.0)]}
    assert chart.driven("D9") == "LED1"
    chart.sample(9.5, 5.0)                                               # the first run has scrolled off the left
    assert chart.on_runs(9.5)["D9"][0][0] == 4.0


@pytest.mark.parametrize("scope", [["A0"], ["A0", "a"], {"A0": 512, "a": None, "D9": 2.5}, ["A0", "a", "D9", "5V"],
                                   {"A0": 512, "a": 2, "D9": None, "5V": 1}])
@pytest.mark.parametrize("width", [300, 636, 960])
def test_no_text_of_the_chart_sits_on_its_plot_whatever_the_lines(scope, width):
    from funground_circuits.chart import frame, height_for
    c, nano = night_light()
    n = len(scope)
    top, panel = 40, D.Box(10, 40, width, height_for(n))
    boxes = frame(panel.x, panel.y, panel.w, panel.h, n)
    assert len(boxes.legend) == n
    everything = boxes.boxes()
    for k, a in enumerate(everything):
        assert panel.x <= a.x and a.right <= panel.right and panel.y <= a.y and a.bottom <= panel.bottom
        assert not any(a.overlaps(b) for b in everything[k + 1:]), (k, a)
    assert boxes.plot.h >= 70 and boxes.plot.y >= boxes.band.bottom >= boxes.legend[-1].bottom
    assert circuits.Bench(nano, scope=scope)._chart.lines()


def test_a_part_is_named_in_plain_words_beside_its_code_name():
    import funground_circuits.bench as B
    c, nano = night_light()
    c.button("D2", "GND")
    c.potentiometer("5V", "A1", "GND")
    said = {p.name: B._plain_name(p) for p in D.learner_parts(c)}
    assert said == {"LDR1": "light sensor", "R1": "resistor", "R2": "resistor", "LED1": "yellow LED",
                    "BTN1": "push button", "POT1": "knob"}
    assert B._plain_name(c.capacitor("D3", "GND", 1e-6)) == "capacitor"
    assert B._plain_name(c.tmp36("5V", "A2", "GND")) == "temperature sensor"


# --- drawing ---------------------------------------------------------------------------------------------------------
NIGHT_SKETCH = '''
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("Night light")
nano = circuits.Nano(c)
c.light_sensor("5V", "A0", lux=3)
c.resistor("A0", "GND", 10_000)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="yellow")
bench = circuits.Bench(nano, scope={"A0": 512})


def setup():
    f.size(%d, %d)


def draw():
    nano.write(9, 1 if nano.analog_read("A0") < 512 else 0)
    bench.update()
    bench.draw()


f.run()
'''


def run_sketch(source, frames=30):
    funground = pytest.importorskip("funground")
    from funground import api
    os.environ["FUNGROUND_HEADLESS"] = "1"
    namespace = {"__name__": "__sketch__"}
    original = funground.run
    funground.run = lambda **_: api.active_sketch().run_namespace(namespace, fps=1000, max_frames=frames)
    try:
        exec(compile(source, "diagram_sketch", "exec"), namespace)
    finally:
        funground.run = original
    return namespace["bench"]


@pytest.mark.parametrize("size", [(960, 600), (390, 760), (480, 480)])
def test_the_bench_draws_the_diagram_in_a_wide_a_tall_and_a_small_window(size):
    bench = run_sketch(NIGHT_SKETCH % size)
    assert bench._placed() is not None
    names = {p.name for p, _ in bench._hits}
    assert {"LDR1", "R1", "R2", "LED1"} <= names                       # the parts, in the diagram or in a row
    assert bench._chart.on_runs(bench.scope.last_time)                  # the LED was on: the sketch ran in the dark


@pytest.mark.parametrize("size, whole", [((960, 600), True), ((390, 760), False)])
def test_the_clock_beside_the_title_is_shortened_where_it_would_run_into_it(size, whole, monkeypatch):
    funground = pytest.importorskip("funground")
    said, text = [], funground.text
    monkeypatch.setattr(funground, "text", lambda words, *a, **k: (said.append(str(words)), text(words, *a, **k))[1])
    run_sketch(NIGHT_SKETCH % size)
    clock = [w for w in said if w.startswith("circuit time")]
    assert clock and all(("Space" in w) is whole for w in clock)


def test_pointing_at_a_part_in_the_list_or_the_diagram_marks_it_in_both(monkeypatch):
    bench = run_sketch(NIGHT_SKETCH % (960, 600))
    seen = {}
    for part, box in bench._hits:
        seen.setdefault(part.name, []).append(box)
    assert len(seen["LED1"]) == 2 and len(seen["pin D9"]) == 2         # a symbol or pin, and a row
    funground = pytest.importorskip("funground")
    for box in seen["LED1"]:
        monkeypatch.setattr(funground, "mouse_x", box[0] + box[2] / 2, raising=False)
        monkeypatch.setattr(funground, "mouse_y", box[1] + box[3] / 2, raising=False)
        bench._mouse()
        assert bench.hover is bench.circuit["LED1"]


def test_the_row_that_says_what_a_part_does_is_the_one_pointed_at_else_the_last_one_else_the_led():
    bench = run_sketch(NIGHT_SKETCH % (960, 600), frames=3)
    rows = [bench.circuit[n] for n in ("LDR1", "R1", "R2", "LED1")]
    bench.hover = bench._picked = None
    assert bench._shown(rows) is bench.circuit["LED1"]
    bench._picked = rows[1]
    assert bench._shown(rows) is rows[1]
    bench.hover = rows[0]
    assert bench._shown(rows) is rows[0]


def test_the_current_is_drawn_as_dots_that_are_never_more_than_a_bound_and_none_when_it_is_tiny():
    import funground_circuits.bench as B
    path = ((0, 0), (100, 0), (100, 100))
    points = B._along(path, 18, 5)
    assert points[0] == (5, 0) and len(points) == 11
    assert B._length(path) == 200
    assert len(B._along(path, 18, 0)) <= B.MAX_DOTS
    assert B.DOTS_MIN_AMPS > 1e-6


@pytest.mark.parametrize("size", [(960, 600), (390, 760)])
def test_the_bench_draws_a_voltmeter_and_a_display_as_rows_and_a_click_moves_a_lead(size, monkeypatch):
    source = NIGHT_SKETCH.replace("bench = circuits.Bench(nano, ",
                                  'circuits.FourDigitDisplay(c)\nbench = circuits.Bench(nano, voltmeter=("A0", "GND"), ')
    bench = run_sketch(source % size)
    rows = {getattr(p, "name", "voltmeter"): box for p, box in bench._hits}
    assert {"voltmeter", "display"} <= set(rows)
    funground = pytest.importorskip("funground")
    x, y, w, h = rows["voltmeter"]
    nets = bench.meter_nets()
    monkeypatch.setattr(funground, "mouse_x", x + w / 4, raising=False)
    monkeypatch.setattr(funground, "mouse_y", y + h / 2, raising=False)
    monkeypatch.setattr(funground, "is_mouse_pressed", True, raising=False)
    bench._mouse()
    assert bench.voltmeter.plus == nets[(nets.index("A0") + 1) % len(nets)] and bench.voltmeter.minus == "GND"
    assert bench._picked is not bench.voltmeter                          # a part's sentence is not lost to it
