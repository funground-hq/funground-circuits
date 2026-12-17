"""CIR-14: digital logic. 74HC gates (00, 08, 32, 86), a 74HC74 flip-flop, a 74HC393 counter, a 74HC4511 decoder and a
one-digit display, on the logic hook the 74HC595 uses (Circuit._logic). Every test runs on the chosen engine."""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit
from funground_circuits.display import DIGIT_FORMS


def board(title="logic"):
    c = Circuit(title)
    return c, circuits.Uno(c, onboard_led=False)


# --- gates ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("chip, table", [
    ("74hc00", (1, 1, 1, 0)), ("74hc08", (0, 0, 0, 1)), ("74hc32", (0, 1, 1, 1)), ("74hc86", (0, 1, 1, 0))])
def test_each_gate_chip_gives_its_truth_table(chip, table):
    c, uno = board()
    c.gates(chip, "5V", "GND", [("D2", "D3", "y")], name="U1")
    got = []
    for a in (0, 1):
        for b in (0, 1):
            uno.write(2, a)
            uno.write(3, b)
            got.append(c["U1"].bit("1y"))
    assert tuple(got) == table
    r = uno.now()
    assert r.problems == []                       # unused gates have their inputs tied to GND: nothing floats
    assert abs(r.v("y") - (5.0 if table[-1] else 0.0)) < 1e-3


def test_an_output_drives_an_led_through_its_30_ohms():
    c, uno = board()
    c.gates("74hc08", "5V", "GND", [("5V", "5V", "y")], name="U1")
    c.resistor("y", "a", 1000)
    c.led("a", "GND", name="LED1")
    r = c.solve()
    amps = P.report(c["LED1"], r.solution)["amps"]
    assert 2.5e-3 < amps < 3.5e-3
    assert P.report(c["U1"], r.solution)["source_amps"] == pytest.approx(amps, rel=1e-6)
    assert 5.0 - r.v("y") == pytest.approx(amps * 30.0, rel=1e-2)    # the drop across its HIGH side
    assert "puts out 2.97 mA at VCC" in r.explain("U1") and "four AND gates" in r.explain("U1")


def test_a_gate_chip_must_be_one_of_the_four():
    c, _ = board()
    with pytest.raises(ValueError, match="74HC00, 74HC08, 74HC32, 74HC86"):
        c.gates("74hc02", "5V", "GND", [])


def test_gates_chain_through_several_solves():
    """A NOT from a NAND, then an AND of that: two gates in a row settle in one solve() call."""
    c, uno = board()
    c.gates("74hc00", "5V", "GND", [("D2", "D2", "not")], name="U1")
    c.gates("74hc08", "5V", "GND", [("not", "D3", "y")], name="U2")
    uno.write(3, 1)
    for a in (0, 1, 0):
        uno.write(2, a)
        assert c["U2"].bit("1y") == 1 - a


def latch():
    c, uno = board("latch")
    c.resistor("5V", "S", 10000)
    c.button("S", "GND", name="SET")
    c.resistor("5V", "R", 10000)
    c.button("R", "GND", name="RESET")
    c.gates("74hc00", "5V", "GND", [("S", "QN", "Q"), ("R", "Q", "QN")], name="U1")
    return c


def test_a_latch_from_two_nands_remembers_set_and_reset():
    c = latch()
    q = lambda: (c.solve(), (c["U1"].bit("1y"), c["U1"].bit("2y")))[1]
    for button, want in (("SET", (1, 0)), ("RESET", (0, 1)), ("SET", (1, 0))):
        c[button].closed = True
        assert q() == want
        c[button].closed = False
        assert q() == want                        # let go: it holds


def test_both_let_go_together_is_a_race_the_faster_gate_wins_the_same_way_each_run():
    ends = set()
    for _ in range(2):
        c = latch()
        c["SET"].closed = c["RESET"].closed = True
        c.solve()
        assert (c["U1"].bit("1y"), c["U1"].bit("2y")) == (1, 1)          # not a bit at all
        c["SET"].closed = c["RESET"].closed = False
        r = c.solve()
        assert [p.kind for p in r.problems] == []                        # settled, not oscillating
        ends.add((c["U1"].bit("1y"), c["U1"].bit("2y")))
    assert len(ends) == 1 and ends.pop() in ((1, 0), (0, 1))


def test_a_gate_wired_to_its_own_input_never_settles_and_says_so():
    c, _ = board()
    c.gates("74hc00", "5V", "GND", [("y", "y", "y")], name="U1")          # a NOT of itself: a ring of one
    r = c.solve()
    assert "logic_not_settling" in [p.kind for p in r.problems]


def test_a_floating_logic_input_is_named_and_given_its_fix():
    c, _ = board()
    c.switch("5V", "A", name="S1")
    c.gates("74hc08", "5V", "GND", [("A", "5V", "y")], name="U1")
    r = c.solve()
    said = [p.message for p in r.problems if p.kind == "floating"]
    assert len(said) == 1 and "U1's 1A, a logic input" in said[0] and "resistor to GND" in said[0]


def test_below_2_volts_it_drives_nothing():
    c = Circuit()
    c.battery("V", "GND", 1.5)
    c.gates("74hc08", "V", "GND", [("V", "V", "y")], name="U1")
    c.resistor("y", "GND", 1000)
    r = c.solve()
    assert c["U1"].lines == "----" and abs(r.v("y")) < 1e-3
    assert "too little to work" in r.explain("U1")


# --- the 74HC74 ----------------------------------------------------------------------------------------------------
def test_a_d_flip_flop_takes_d_at_the_rise_only():
    c, uno = board()
    c.flip_flops("5V", "GND", [dict(d="D3", cp="D2", q="Q")], name="U1")
    ff = c["U1"]
    uno.write(2, 0)
    uno.write(3, 0)
    uno.write(2, 1)
    assert ff.held(1) == 0
    uno.write(3, 1)
    assert ff.held(1) == 0                         # D changed, no rise
    uno.write(2, 0)
    assert ff.held(1) == 0                         # a fall does nothing
    uno.write(2, 1)
    assert ff.held(1) == 1 and c["U1"].bit("1qn") == 0


def test_set_and_reset_act_at_once_and_both_low_is_both_high():
    c, uno = board()
    c.flip_flops("5V", "GND", [dict(d="GND", cp="GND", q="Q", sd="D4", rd="D5")], name="U1")
    uno.write(4, 1)
    uno.write(5, 0)
    assert c["U1"].held(1) == 0
    uno.write(5, 1)
    uno.write(4, 0)
    assert c["U1"].held(1) == 1
    uno.write(5, 0)
    assert (c["U1"].bit("1q"), c["U1"].bit("1qn")) == (1, 1)
    assert "not a bit at all" in uno.now().explain("U1")


def test_q_bar_into_d_halves_the_clock():
    c, uno = board()
    c.flip_flops("5V", "GND", [dict(d="T", cp="D2", q="Q", qn="T")], name="U1")
    seen = []
    for _ in range(6):
        uno.write(2, 0)
        uno.write(2, 1)
        seen.append(c["U1"].held(1))
    assert seen in ([1, 0, 1, 0, 1, 0], [0, 1, 0, 1, 0, 1])


# --- the 74HC393 ---------------------------------------------------------------------------------------------------
def test_a_counter_counts_falls_wraps_at_16_and_resets():
    c, uno = board()
    c.counter("5V", "GND", "D2", ["q0", "q1", "q2", "q3"], mr="D3", name="U1")
    uno.write(2, 1)
    uno.write(3, 1)
    uno.write(3, 0)
    assert c["U1"].count(1) == 0
    for n in range(1, 18):
        uno.write(2, 0)
        assert c["U1"].count(1) == n % 16
        uno.write(2, 1)
        assert c["U1"].count(1) == n % 16          # a rise does nothing
    r = uno.now()
    assert [round(r.v("q%d" % b) / 5) for b in range(4)] == [1, 0, 0, 0]   # 17 % 16 = 1
    uno.write(3, 1)
    assert c["U1"].count(1) == 0


def test_two_counters_chained_count_to_255():
    c, uno = board()
    c.counter("5V", "GND", "D2", [None, None, None, "q3"], mr="D3", second=("q3", [], "D3"), name="U1")
    uno.write(2, 1)
    uno.write(3, 1)
    uno.write(3, 0)
    for _ in range(200):
        uno.write(2, 0)
        uno.write(2, 1)
    assert c["U1"].count(2) * 16 + c["U1"].count(1) == 200


# --- the 74HC4511 and the digit ------------------------------------------------------------------------------------
def decoded():
    c, uno = board()
    c.decoder("5V", "GND", ["D2", "D3", "D4", "D5"], {s: "U1 " + s for s in "abcdefg"}, le="D6", bl="D7", lt="D8",
              name="U1")
    for s in "abcdefg":
        c.resistor("U1 " + s, "digit " + s, 1000)
    digit = circuits.OneDigitDisplay(c, name="digit", pins={"common": "GND", "dp": "GND"})
    for n in (6, 7, 8):
        uno.write(n, 0 if n == 6 else 1)
    return c, uno, digit


def show(uno, n):
    for b in range(4):
        uno.write(2 + b, n >> b & 1)
    uno.advance(0.25)


def test_the_decoder_draws_0_to_9_and_nothing_above():
    c, uno, digit = decoded()
    for n in range(16):
        show(uno, n)
        assert c["U1"].lit == P.DECODER.get(n, "")
        assert digit.number() == (n if n < 10 else None)
    show(uno, 6)
    assert digit.text() == "b"                     # its 6 has no top bar: alone, it reads as a b
    show(uno, 8)
    assert digit.art() == " _ \n|_|\n|_|"


def test_latch_enable_holds_blank_and_lamp_test():
    c, uno, digit = decoded()
    show(uno, 3)
    uno.write(6, 1)                                # LE HIGH: hold the 3
    show(uno, 5)
    assert c["U1"].number == 3 and digit.number() == 3
    uno.write(7, 0)                                # B-bar-L LOW: blank
    uno.advance(0.25)
    assert digit.text() == " " and "blanked" in uno.now().explain("U1")
    uno.write(8, 0)                                # L-bar-T LOW: every segment, even blanked
    uno.advance(0.25)
    assert digit.lit(1) == "abcdefg" and "lamp test" in uno.now().explain("U1")


def test_a_decade_counter_from_three_chips_counts_0_to_9():
    c, uno = board()
    count = ["b0", "b1", "b2", "b3"]
    c.counter("5V", "GND", "D2", count, mr="ten", name="U1")
    c.gates("74hc08", "5V", "GND", [("b1", "b3", "ten")], name="U2")
    c.decoder("5V", "GND", count, {s: "U3 " + s for s in "abcdefg"}, name="U3")
    for s in "abcdefg":
        c.resistor("U3 " + s, "digit " + s, 1000)
    digit = circuits.OneDigitDisplay(c, name="digit", pins={"common": "GND", "dp": "GND"})
    uno.write(2, 1)
    seen = []
    for _ in range(12):
        uno.write(2, 0)
        uno.write(2, 1)
        uno.advance(0.25)
        seen.append(digit.number())
    start = seen[0]
    assert seen == [(start + k) % 10 for k in range(12)]


def test_the_one_digit_display_has_a_common_pin_and_digit_forms():
    c, _ = board()
    d = circuits.OneDigitDisplay(c, name="d")
    assert d.nets["1"] == "d common" and len(d.segments) == 8
    with pytest.raises(ValueError, match="a one-digit display has no pin 2"):
        circuits.OneDigitDisplay(c, name="e", pins={"2": "x"})
    assert {n for n, _ in DIGIT_FORMS} == set(range(10))
    assert repr(d) == "OneDigitDisplay('d', common='cathode')"


# --- the document and the record -----------------------------------------------------------------------------------
def every_chip():
    c, _ = board()
    c.gates("74hc86", "5V", "GND", [("D2", "D3", "x")], name="U1")
    c.flip_flops("5V", "GND", [dict(d="D2", cp="D3", q="q")], name="U2")
    c.counter("5V", "GND", "D2", ["c0"], name="U3")
    c.decoder("5V", "GND", ["D2", "D3", "D4", "D5"], ["s"], name="U4")
    circuits.OneDigitDisplay(c, name="digit", pins={"a": "s", "common": "GND"})
    return c


def test_every_chip_goes_through_the_document_and_back():
    c = every_chip()
    again = Circuit.from_dict(c.to_dict())
    for name, kind in (("U1", "gates"), ("U2", "74hc74"), ("U3", "74hc393"), ("U4", "74hc4511")):
        assert again[name].kind == kind and again[name].nodes == c[name].nodes
    assert again["U1"].chip == "74hc86"
    assert circuits.OneDigitDisplay.find(again, "digit").nets == circuits.OneDigitDisplay.find(c, "digit").nets


def test_every_chip_has_a_traced_record():
    c = every_chip()
    for name in ("U1", "U2", "U3", "U4"):
        rec = c[name].record()
        assert rec.untraced() == []
    assert "faster" in c["U1"].assumptions and "either" in str(c["U2"].record().unknowns)


def test_the_bench_labels_each_chip():
    pytest.importorskip("funground")               # the bench draws with funground; Pyodide's run has none
    from funground_circuits.bench import _kind_label, _value_label
    c = every_chip()
    assert _value_label(c["U1"]) == "74HC86 · XOR"
    assert _kind_label(c["U3"]) == "counter (74HC393)" and _kind_label(c["U4"]) == "digit decoder (74HC4511)"


def test_the_bench_draws_logic_chips_and_a_one_digit_display():
    """Every chip's card and the digit's card draw headless (the display card held four digits only before). No
    tmp_path fixture: Pyodide's stand-in for pytest has none (it skips here anyway, with no funground)."""
    funground = pytest.importorskip("funground")
    import os
    import tempfile
    from pathlib import Path
    from funground import api
    sketch = Path(tempfile.mkdtemp()) / "logic_bench.py"
    sketch.write_text('''import funground as f
import funground_circuits as circuits
c = circuits.Circuit("Logic on the bench")
uno = circuits.Uno(c, onboard_led=False)
COUNT = ["b0", "b1", "b2", "b3"]
c.counter("5V", "GND", "D2", COUNT, mr="ten", name="U1")
c.gates("74hc08", "5V", "GND", [("b1", "b3", "ten")], name="U2")
c.decoder("5V", "GND", COUNT, {s: "U3 " + s for s in "abcdefg"}, name="U3")
c.flip_flops("5V", "GND", [dict(d="T", cp="D2", q="Q", qn="T")], name="U4")
for s in "abcdefg":
    c.resistor("U3 " + s, "digit " + s, 1000, name="R " + s)
digit = circuits.OneDigitDisplay(c, name="digit", pins={"common": "GND", "dp": "GND"})
bench = circuits.Bench(uno, columns=5)
n = 0
def setup():
    f.size(1280, 760)
def draw():
    global n
    n += 1
    uno.write(2, n % 2)
    uno.advance(0.05)
    bench.draw()
f.run()
''', encoding="utf-8")
    os.environ["FUNGROUND_HEADLESS"] = "1"
    namespace = {"__name__": "__sketch__", "__file__": str(sketch)}
    original = funground.run
    funground.run = lambda **_: api.active_sketch().run_namespace(namespace, fps=1000, max_frames=20)
    try:
        exec(compile(sketch.read_text(encoding="utf-8"), str(sketch), "exec"), namespace)
    finally:
        funground.run = original
    assert namespace["bench"].result.ok and namespace["digit"].number() is not None
