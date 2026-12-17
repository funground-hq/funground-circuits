"""FC-S-058: a four-digit seven-segment display, multiplexed. 32 segments on twelve nets; what the eye reads on it,
how bright, and whether it flickers, from each segment's current over the circuit's own time."""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import checks
from funground_circuits import display as D
from funground_circuits import parts as P

SEGMENT_PINS = dict(zip(D.LETTERS, range(2, 10)))
DIGIT_PINS = {"1": 10, "2": 11, "3": 12, "4": 13}


def wired(ohms=1000, common="cathode", board=circuits.Uno):
    """The example's wiring: segments on pins 2 to 9 through ``ohms``, digits straight on pins 10 to 13."""
    c = circuits.Circuit("display")
    b = board(c)
    for s, n in SEGMENT_PINS.items():
        c.resistor("D%d" % n, "display " + s, ohms, name="R " + s)
    disp = circuits.FourDigitDisplay(c, common=common, pins={k: "D%d" % v for k, v in DIGIT_PINS.items()})
    return c, b, disp


def multiplex(text, wait, common="cathode", dots=()):
    """A program that lights each digit of ``text`` in turn and waits ``wait`` seconds on each (yield is delay)."""
    on_level = 1 if common == "cathode" else 0                # what a segment pin is to light its segment
    digit_on = 0 if common == "cathode" else 1

    def program(board):
        while True:
            for k, ch in enumerate(text):
                for n in DIGIT_PINS.values():
                    board.write(n, 1 - digit_on)
                lit = D.pattern(ch)
                for s, n in SEGMENT_PINS.items():
                    board.write(n, on_level if (s in lit or (s == "dp" and k in dots)) else 1 - on_level)
                board.write(DIGIT_PINS[str(k + 1)], digit_on)
                yield wait
    return program


# --- the part and its wiring -------------------------------------------------------------------------------------------

def test_it_adds_thirty_two_segments_between_its_twelve_nets():
    c = circuits.Circuit()
    disp = circuits.FourDigitDisplay(c, pins={"1": "D10"})
    segs = [p for p in c.parts if isinstance(p, P.Segment)]
    assert len(segs) == 32 and all(p.kind == "segment" for p in segs)
    assert disp.segment(1, "a").nodes == ("display a", "D10")               # anode on the segment, cathode on the digit
    assert disp.segment(4, "dp").nodes == ("display dp", "display 4")
    assert len(set(disp.nodes)) == 12


def test_a_common_anode_display_has_its_segments_the_other_way_round():
    c = circuits.Circuit()
    disp = circuits.FourDigitDisplay(c, common="anode")
    assert disp.segment(2, "g").nodes == ("display 2", "display g")


def test_a_wrong_pin_or_common_end_is_refused_with_the_right_names():
    with pytest.raises(ValueError, match="no pin 5, h"):
        circuits.FourDigitDisplay(circuits.Circuit(), pins={"h": "D2", 5: "D3"})
    with pytest.raises(ValueError, match="cathode' or 'anode"):
        circuits.FourDigitDisplay(circuits.Circuit(), common="both")


def test_every_character_reads_back_as_itself():
    for ch, letters in D.PATTERNS.items():
        assert D._READ[D._segments(letters)] == ch
    with pytest.raises(ValueError, match="cannot show 'K'"):
        D.pattern("K")


def test_a_display_comes_back_from_a_document():
    c, _, disp = wired()
    again = circuits.Circuit.from_dict(c.to_dict())
    found = circuits.FourDigitDisplay.find(again)
    assert found.nets == disp.nets and found.common == "cathode"
    with pytest.raises(KeyError, match="no four-digit display named 'clock'"):
        circuits.FourDigitDisplay.find(again, "clock")


# --- what the eye sees -------------------------------------------------------------------------------------------------

def test_multiplexed_fast_it_reads_steady_and_each_digit_glows_a_quarter():
    c, uno, disp = wired()
    report = checks.run(uno, multiplex("1234", 0.004, dots=(1,)), [], 0.3)
    assert report.passed
    assert disp.text() == "12.34"
    assert disp.refresh_hertz() == pytest.approx(62.5, rel=1e-6)             # 4 digits x 4 ms = every 16 ms
    assert not disp.flickers()
    # Held on, digit 1's segment b carries what the pin and 1 kilohm give; multiplexed, a quarter of it on average.
    c2, uno2, held = wired()
    checks.run(uno2, multiplex("1", 0.004), [], 0.3)
    assert held.refresh_hertz() is None and held.text() == "1   "
    # The 200 ms window holds 12.5 turns of 16 ms, so digit 1 is lit 13 or 12 of the 50 quarters in it: within 4 %.
    assert disp.glow(1, "b") == pytest.approx(held.glow(1, "b") / 4, rel=0.045)
    assert held.glow(1, "b") == pytest.approx((5 - 1.85) / 1000 / 0.020, rel=0.1)   # about 3 mA of 20 mA


def test_multiplexed_slowly_it_flickers_and_says_so():
    c, uno, disp = wired()
    checks.run(uno, multiplex("1234", 0.010), [], 0.3)
    assert disp.text() == "1234"
    assert disp.refresh_hertz() == pytest.approx(25.0, rel=1e-6)
    assert disp.flickers()
    assert "only 25 times a second: it flickers" in disp.describe()


def test_a_common_anode_display_is_driven_the_other_way_and_reads_the_same():
    c, uno, disp = wired(common="anode")
    checks.run(uno, multiplex("0420", 0.003, common="anode"), [], 0.2)
    assert disp.text() == "0420" and not disp.flickers()


def test_a_digit_changing_faster_than_the_eye_blurs_into_both():
    """Two patterns shown in turn on one digit, each for a stretch of the glow window, are both seen: 1 and 7 make 7."""
    c, uno, disp = wired()

    def program(board):
        while True:
            for ch in "17":
                for s, n in SEGMENT_PINS.items():
                    board.write(n, s in D.pattern(ch))
                board.write(10, 0)
                yield 0.02
    checks.run(uno, program, [], 0.3)
    assert disp.lit(1) == "abc"


def test_nothing_is_seen_before_time_moves_and_forget_starts_again():
    c, uno, disp = wired()
    uno.write(2, 1)
    uno.write(10, 0)
    assert disp.text() == "    " and disp.describe() == "display is dark."
    uno.advance(0.05)
    assert disp.lit(1) == "a"
    disp.forget()
    assert disp.seconds_seen == 0 and disp.text() == "    "


def test_the_glow_window_keeps_only_the_last_stretch():
    c, uno, disp = wired()
    uno.write(2, 1)
    uno.write(10, 0)
    uno.advance(0.5)                                     # lit for half a second
    uno.write(10, 1)
    uno.advance(D.DISPLAY["glow_seconds"] - 0.01)        # then dark for nearly the whole window
    assert disp.seconds_seen == pytest.approx(D.DISPLAY["glow_seconds"])
    lit_amps = (5 - 1.85) / 1000                         # about 3 mA through 1 kilohm while it was lit
    assert disp.average_amps(1, "a") == pytest.approx(0.01 / 0.2 * lit_amps, rel=0.1)   # lit for 10 ms of the 200


# --- what is warned about, and what is not ------------------------------------------------------------------------------

def test_segments_held_backwards_are_not_warned_about():
    c, uno, disp = wired()
    checks.run(uno, multiplex("1234", 0.004), [], 0.05)
    assert [q for q in uno.result.problems if q.kind == "reversed"] == []
    assert disp.problems(uno.result) == []


def test_a_digit_pin_sinking_eight_segments_through_220_ohms_is_over_its_rating():
    """The lesson's point: every lit segment's current goes through its digit's one pin."""
    c, uno, disp = wired(ohms=220)
    for n in SEGMENT_PINS.values():
        uno.write(n, 1)                                  # 8. : every segment
    uno.write(10, 0)
    pin = [q for q in uno.result.problems if q.part == "pin D10"]
    assert pin and pin[0].kind == "over_rating"
    sunk = -P.report(c["pin D10"], uno.result.solution)["amps"]
    assert sunk > 0.040                                  # past the pin's absolute maximum


def test_the_bench_shows_one_card_for_the_display_not_thirty_two(monkeypatch):
    monkeypatch.setenv("FUNGROUND_HEADLESS", "1")
    pytest.importorskip("funground")
    c, uno, disp = wired()
    bench = circuits.Bench(uno)
    cards = bench.cards()
    assert disp in cards and not any(isinstance(p, P.Segment) for p in cards)
    assert set(disp.nodes) <= set(bench.meter_nets())
