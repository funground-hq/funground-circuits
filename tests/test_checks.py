"""FC-S-022 (CIR-25): checking a program in the simulator. Each kind of check passes on a right program and fails on a
wrong one, and the report names the first failed check and its time."""
from __future__ import annotations

import runpy
from pathlib import Path

import pytest

import funground_circuits as fc
from funground_circuits import checks

REPO = Path(__file__).resolve().parent.parent


def blink(on=0.5, off=0.5):
    def program(board):
        board.mode(13, "output")
        while True:
            board.write(13, 1)
            yield on
            board.write(13, 0)
            yield off
    return program


def night_light():
    c = fc.Circuit("Night light")
    uno = fc.Uno(c)
    c.light_sensor("5V", "A0", lux=300.0)
    c.resistor("A0", "GND", 10000)
    c.resistor("D9", "a", 220)
    c.led("a", "GND", color="yellow")
    return uno


def night_light_loop(board, t):
    board.write(9, 1 if board.analog_read("A0") < 512 else 0)


BLINK_CHECKS = [checks.high("D13", at=0.25), checks.low("D13", at=0.75), checks.toggles("D13", every=0.5),
                checks.lit("L", at=0.25), checks.dark("L", during=(0.55, 0.95))]


# --- the runner --------------------------------------------------------------------------------------------------------

def test_a_right_blink_passes_every_check():
    report = checks.run(fc.Uno(), blink(), BLINK_CHECKS, seconds=3)
    assert report.passed and report.first_failure is None
    assert str(report).endswith("All 5 checks passed over 3 s of simulated time (steps of 1 ms).")


def test_a_blink_with_a_long_low_fails_and_says_which_check_and_when():
    report = checks.run(fc.Uno(), blink(off=0.6), BLINK_CHECKS, seconds=3)
    first = report.first_failure
    assert first.check.name == "D13 changes every 0.5 s"
    assert first.time == pytest.approx(1.1)
    assert "0.600 s after the last change, not 0.5 s" in first.detail
    assert "First failure: D13 changes every 0.5 s at 1.100 s." in str(report)
    assert [o.passed for o in report.outcomes] == [True, True, False, True, True]


def test_a_blink_that_stops_fails_where_the_change_was_due():
    def once(board):
        board.write(13, 1)
        yield 0.5
        board.write(13, 0)                                   # and then the program ends
    report = checks.run(fc.Uno(), once, [checks.toggles("D13", every=0.5)], seconds=2)
    first = report.first_failure
    assert first.time == pytest.approx(1.002) and "the change due at 1.000 s never came" in first.detail


def test_a_level_during_a_stretch_fails_at_the_first_wrong_step():
    report = checks.run(fc.Uno(), blink(), [checks.high("D13", during=(0.0, 0.8))], seconds=1)
    assert report.first_failure.time == pytest.approx(0.5)
    assert report.first_failure.detail == "it was LOW"


def test_a_loop_program_and_an_event_the_night_light_comes_on_when_the_room_goes_dark():
    expect = [checks.low("D9", during=(0, 0.999)),
              checks.becomes("D9", 1, after=1.0, within=0.01),
              checks.lit("LED1", at=1.5),
              checks.amps("LED1", low=0.011, high=0.013, at=1.5)]
    dark = [checks.at(1.0, checks.set_lux("LDR1", 2.0))]
    report = checks.run(night_light(), night_light_loop, expect, seconds=2, events=dark)
    assert report.passed, str(report)
    assert report.outcomes[1].time == pytest.approx(1.0)


def test_a_night_light_that_never_looks_fails_at_the_deadline():
    report = checks.run(night_light(), lambda board, t: None, [checks.becomes("D9", 1, after=1.0, within=0.01)],
                        seconds=2, events=[checks.at(1.0, checks.set_lux("LDR1", 2.0))])
    first = report.first_failure
    assert first.check.name == "D9 becomes HIGH after 1 s within 0.01 s"
    assert first.time == pytest.approx(1.012) and first.detail == "it was still LOW"


def test_pwm_is_checked_by_its_duty_and_has_no_level():
    def fade(board):
        board.analog_write(9, 64)
        yield 1
        board.analog_write(9, 192)
        yield 1
    report = checks.run(night_light(), fade, [checks.duty("D9", 64 / 255, at=0.5), checks.duty("D9", 0.5, at=1.5),
                                               checks.high("D9", at=0.5)], seconds=2, step=0.01)
    assert [o.passed for o in report.outcomes] == [True, False, False]
    assert report.outcomes[1].detail == "it is at 75.3 %"
    assert report.outcomes[2].detail.startswith("it is neither")


def test_a_button_press_reads_on_a_pulled_up_input():
    c = fc.Circuit("button")
    uno = fc.Uno(c)
    c.button("D2", "GND")

    def follow(board, t):
        if t == 0:
            board.mode(2, "input_pullup")
        board.write(13, 1 - board.digital_read(2))
    report = checks.run(uno, follow, [checks.high("D2", at=0.2), checks.low("D2", at=0.7), checks.high("D13", at=0.7)],
                        seconds=1, step=0.01, events=[checks.at(0.5, checks.press(c.parts[-1].name))])
    assert report.passed, str(report)


def test_the_run_ending_too_soon_is_a_failure_that_says_so():
    report = checks.run(fc.Uno(), blink(), [checks.high("D13", at=5.0)], seconds=1, step=0.01)
    assert report.first_failure.detail == "the run ended before then: give run() more seconds"


def test_mistakes_in_the_checks_are_caught_before_running():
    with pytest.raises(ValueError, match="give at="):
        checks.high("D13")
    with pytest.raises(KeyError):
        checks.run(fc.Uno(), blink(), [checks.lit("LED9", at=0.1)], seconds=0.1)
    with pytest.raises(ValueError, match="an Uno has no A7"):
        checks.run(fc.Uno(), blink(), [checks.high("A7", at=0.1)], seconds=0.1)
    with pytest.raises(TypeError, match="a program is"):
        checks.run(fc.Uno(), 42, [], seconds=0.1)


def test_it_works_on_a_nano_too():
    assert checks.run(fc.Nano(), blink(), BLINK_CHECKS, seconds=2, step=0.01).passed


def test_the_example_shows_a_pass_and_a_failure(capsys):
    runpy.run_path(str(REPO / "examples" / "13_checking_a_program.py"), run_name="__main__")
    out = capsys.readouterr().out
    assert "All 5 checks passed" in out
    assert "First failure: D13 changes every 0.5 s at 1.100 s." in out
    assert "All 4 checks passed" in out


def test_the_pages_quote_the_runner():
    example = REPO / "examples" / "13_checking_a_program.py"
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        runpy.run_path(str(example), run_name="__main__")
    lines = out.getvalue().splitlines()
    lesson = (REPO / "docs" / "learn" / "13_is_my_program_right.md").read_text(encoding="utf-8")
    ref = (REPO / "docs" / "reference" / "Checks.md").read_text(encoding="utf-8")
    slip = [ln for ln in lines if ln.startswith("FAIL")][0]
    assert slip in lesson and slip in ref
    assert "First failure: D13 changes every 0.5 s at 1.100 s. 1 of 5 checks failed (simulated)." in lesson
