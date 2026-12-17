"""FC-S-023 (CIR-24): the simulated Uno answers fg_link 2's lines as the real firmware does, keeps a two-way
transcript, and refuses in the real board's words. With FUNGROUND_EXAMPLES set to a funground checkout's
examples/lessons/board, every reply and reason is also checked word for word against fg_link.ino."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

import funground_circuits as fc
from funground_circuits import fg_link as FG
from funground_circuits.fg_link import FgLink

FOLDER = Path(os.environ.get("FUNGROUND_EXAMPLES", "")).expanduser()
INO = FOLDER / "fg_link" / "fg_link" / "fg_link.ino"


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def bench():
    """An Uno with an LED on 9, a button on 2 (to GND), a knob on A0, and fg_link running."""
    c = fc.Circuit("fg_link bench")
    uno = fc.Uno(c)
    c.resistor("D9", "a", 220)
    c.led("a", "GND")
    button = c.button("D2", "GND")
    knob = c.potentiometer("5V", "A0", "GND", turn=0.5)
    clock = Clock()
    return uno, FgLink(uno, clock), clock, button, knob


def ask(link, clock, line, wait=0.05):
    """Send one line, let the board run ``wait`` seconds, and return every line it said since."""
    before = len(link.transcript)
    link.write((line + "\n").encode())
    clock.now += wait
    link.in_waiting
    return [text for _t, d, text in link.transcript[before:] if d == "<"]


# --- starting up -------------------------------------------------------------------------------------------------

def test_it_starts_as_the_firmware_does():
    _, link, clock, _, _ = bench()
    assert link.read(100) == b"READY uno fg_link 2\r\nWIRE 0\r\n"
    assert ask(link, clock, "HELLO") == ["UNO fg_link 2"]


def test_a_wire_already_on_pin_2_is_reported_at_start():
    c = fc.Circuit("wired")
    uno = fc.Uno(c)
    c.switch("D2", "GND", closed=True)                                  # a wire from pin 2 to GND
    link = FgLink(uno, Clock())
    assert link.read(100).endswith(b"WIRE 1\r\n")


def test_only_an_uno_runs_fg_link():
    with pytest.raises(TypeError, match="fg_link is the Uno's firmware"):
        FgLink(fc.Nano())


# --- commands ------------------------------------------------------------------------------------------------------

def test_the_commands_answer_as_the_firmware_does_and_move_the_circuit():
    uno, link, clock, _, _ = bench()
    assert ask(link, clock, "led 1") == ["OK LED 1"]                      # lower case works, as toupper()
    assert uno.volts("L") > 1.5
    assert ask(link, clock, "MODE 7 OUT") == ["OK MODE 7 OUT"]
    assert ask(link, clock, "WRITE 7 1") == ["OK WRITE 7 1"] and uno.volts("D7") > 4.9
    assert ask(link, clock, "READ 2") == ["PIN 2 1"]
    assert ask(link, clock, "READ A0") == ["A0 511"]                       # the knob at half way (simulated)
    assert ask(link, clock, "READ 14") == ["A0 511"]                       # 14 is A0, as pinOf reads it
    assert ask(link, clock, "PWM 9 128") == ["OK PWM 9 128"] and uno.pin(9).duty == pytest.approx(128 / 255)
    assert ask(link, clock, "CAPS") == [FG.CAPS]


def test_windows_line_ends_and_split_writes_are_one_line():
    _, link, clock, _, _ = bench()
    link.write(b"HEL")
    link.write(b"LO\r\n")
    clock.now += 0.01
    assert [t for _w, d, t in link.transcript if d == "<"][-1] == "UNO fg_link 2"


@pytest.mark.parametrize("line, reply", [
    ("PWM 13 5", "ERR PWM 13 5 dims only on pins 3 5 6 9 10 11"),
    ("WRITE 1 1", "ERR WRITE 1 1 pins 0 and 1 carry the USB serial line"),
    ("READ A6", "ERR READ A6 no such pin (0..13 or A0..A5)"),
    ("MODE 7 SIDEWAYS", "ERR MODE 7 SIDEWAYS mode is OUT, IN or PULLUP"),
    ("WRITE 7 2", "ERR WRITE 7 2 value is 0 or 1"),
    ("WRITE 7", "ERR WRITE 7 needs more numbers"),
    ("PWM 9 LOTS", "ERR PWM 9 LOTS value is 0..255"),
    ("TONE 8 20", "ERR TONE 8 20 frequency is 31..20000 Hz"),
    ("SERVO 9 LEFT", "ERR SERVO 9 LEFT angle is 0..180 or OFF"),
    ("COUNT 4 ON", "ERR COUNT 4 ON counts only on pins 2 and 3"),
    ("COUNT 2 MAYBE", "ERR COUNT 2 MAYBE COUNT pin ON, OFF or ?"),
    ("LED 2", "ERR LED 2 unknown command (try CAPS)"),
    ("FLY", "ERR FLY unknown command (try CAPS)"),
    ("X" * 64, "ERR  line too long (63 characters at most)"),
])
def test_refusals_are_the_real_board_s_words(line, reply):
    _, link, clock, _, _ = bench()
    assert ask(link, clock, line) == [reply]


def test_the_shared_timers_are_refused_as_the_firmware_does():
    uno, link, clock, _, _ = bench()
    assert ask(link, clock, "TONE 8 440") == ["OK TONE 8 440"]
    assert uno.pin(8).hertz == 440 and uno.pin(8).duty == 0.5
    assert ask(link, clock, "PWM 3 10") == ["ERR PWM 3 10 pins 3 and 11 cannot dim while a tone plays (Timer2)"]
    assert ask(link, clock, "SERVO 10 90") == ["OK SERVO 10 90"]
    assert ask(link, clock, "PWM 9 10") == ["ERR PWM 9 10 pins 9 and 10 cannot dim while a servo runs (Timer1)"]
    assert ask(link, clock, "WRITE 10 1") == ["ERR WRITE 10 1 pin is a servo; SERVO pin OFF first"]


def test_a_servo_is_arduino_s_pulse_50_times_a_second():
    uno, link, clock, _, _ = bench()
    for angle, us in ((0, 544), (90, 1472), (180, 2400)):
        ask(link, clock, "SERVO 5 %d" % angle)
        assert uno.pin(5).hertz == pytest.approx(50) and uno.pin(5).duty == pytest.approx(us / 20000)
    ask(link, clock, "SERVO 5 OFF")
    assert uno.pin(5).duty is None and uno.pin(5).level == 0
    for k, pin in enumerate((3, 4, 6, 7, 8, 11)):
        assert ask(link, clock, "SERVO %d 10" % pin) == ["OK SERVO %d 10" % pin]
    assert ask(link, clock, "SERVO 12 10") == ["ERR SERVO 12 10 six servos at most"]


def test_a_timed_tone_ends_by_itself_and_leaves_the_pin_low():
    uno, link, clock, _, _ = bench()
    ask(link, clock, "TONE 8 440 100", wait=0.05)
    assert uno.pin(8).duty == 0.5
    clock.now += 0.06
    link.in_waiting
    assert uno.pin(8).duty is None and uno.pin(8).level == 0
    assert ask(link, clock, "PWM 3 10") == ["OK PWM 3 10"]                 # Timer2 is free again


def test_what_the_simulation_cannot_do_is_refused_in_the_same_form_and_left_out_of_caps():
    _, link, clock, _, _ = bench()
    for word, what in FG.NOT_SIMULATED.items():
        line = word + " 1 2 3 4 5"
        (reply,) = ask(link, clock, line)
        assert reply == f"ERR {line} not simulated: it needs {what}, and the simulation has none (CAPS lists what it does)"
        assert word not in FG.CAPS.split()


# --- reports the board makes by itself ---------------------------------------------------------------------------

def test_the_wire_report_waits_20_ms_before_believing_a_change():
    _, link, clock, button, _ = bench()
    link.read(100)
    button.closed = True
    clock.now += 0.010                                                     # a 10 ms touch: a bounce
    link.in_waiting
    button.closed = False
    clock.now += 0.050
    assert link.in_waiting == 0
    button.closed = True
    clock.now += 0.050
    assert link.read(100) == b"WIRE 1\r\n"
    button.closed = False
    clock.now += 0.050
    assert link.read(100) == b"WIRE 0\r\n"


def test_using_pin_2_for_anything_but_read_stops_the_wire_report():
    _, link, clock, button, _ = bench()
    ask(link, clock, "READ 2")
    assert link.wire_report
    ask(link, clock, "MODE 2 PULLUP")
    assert not link.wire_report
    link.read(1000)                                                        # the start-up lines and replies so far
    button.closed = True
    clock.now += 0.1
    assert b"WIRE" not in link.read(100)


def test_watch_reports_the_start_then_each_settled_change():
    _, link, clock, button, knob = bench()
    assert ask(link, clock, "WATCH 2") == ["OK WATCH 2", "PIN 2 1"]
    button.closed = True
    assert ask(link, clock, "HELLO", wait=0.1) == ["UNO fg_link 2", "PIN 2 0"]
    assert ask(link, clock, "WATCH A0 50") == ["OK WATCH A0 50", "A0 511"]
    knob.turn = 0.75
    clock.now += 0.1
    link.in_waiting
    lines = [t for _w, d, t in link.transcript if d == "<"]
    assert lines[-1] == "A0 767"
    assert ask(link, clock, "UNWATCH A0") == ["OK UNWATCH A0"]
    knob.turn = 0.25
    clock.now += 0.1
    link.in_waiting
    assert [t for _w, d, t in link.transcript if d == "<"][-1] == "OK UNWATCH A0"


def test_count_counts_presses():
    _, link, clock, button, _ = bench()
    assert ask(link, clock, "COUNT 2 ON") == ["OK COUNT 2 ON"]
    for _ in range(3):
        button.closed = True
        clock.now += 0.03
        link.in_waiting
        button.closed = False
        clock.now += 0.03
        link.in_waiting
    assert ask(link, clock, "COUNT 2 ?") == ["COUNT 2 3"]


def test_stop_turns_everything_off():
    uno, link, clock, _, _ = bench()
    ask(link, clock, "PWM 9 200")
    ask(link, clock, "SERVO 5 90")
    ask(link, clock, "TONE 8 440")
    ask(link, clock, "WATCH 2")
    assert ask(link, clock, "STOP") == ["OK STOP"]
    for pin in (5, 8, 9, 13):
        p = uno.pin(pin)
        assert p.mode == "input" and p.duty is None
    assert not link.watched and not link.servos and link.tone_pin == -1 and not link.wire_report


# --- the transcript and plugging in ---------------------------------------------------------------------------------

def test_the_transcript_has_both_directions_with_the_board_s_time():
    _, link, clock, _, _ = bench()
    ask(link, clock, "HELLO")
    ask(link, clock, "PWM 13 5")
    text = link.transcript_text().splitlines()
    assert text[0] == "   0.000 s < READY uno fg_link 2"
    assert "   0.050 s > PWM 13 5" in text
    assert "   0.050 s < ERR PWM 13 5 dims only on pins 3 5 6 9 10 11" in text


def test_plug_in_with_fg_link_makes_import_serial_reach_the_board(monkeypatch):
    c = fc.Circuit("plugged")
    uno = fc.Uno(c)
    monkeypatch.delitem(sys.modules, "serial", raising=False)
    fc.plug_in(uno, clock=Clock(), firmware="fg_link")
    import serial
    port = serial.Serial("COM4", 115200)
    assert port.read(100).startswith(b"READY uno fg_link 2")
    port.write(b"HELLO\n")
    assert serial.links[0].transcript[-1][2] == "UNO fg_link 2"
    with pytest.raises(ValueError, match="firmware is 'line_link' or 'fg_link'"):
        fc.board.serial_module(uno, firmware="blink")
    monkeypatch.delitem(sys.modules, "serial", raising=False)


# --- against the firmware's source ------------------------------------------------------------------------------

needs_firmware = pytest.mark.skipif(not INO.exists(), reason="FUNGROUND_EXAMPLES is not set to a checkout with fg_link")


@needs_firmware
def test_every_reason_and_fixed_reply_is_the_firmware_s_own():
    source = INO.read_text(encoding="utf-8")
    quoted = set(re.findall(r'F\("([^"]*)"\)', source))
    for key, why in FG.WHY.items():
        assert why in quoted, key
    for fixed in (FG.BANNER, FG.HELLO, "OK STOP", "WIRE 1", "WIRE 0"):
        assert fixed in quoted
    real_caps = [q for q in quoted if q.startswith("CAPS ")][0].split()
    assert set(FG.CAPS.split()) <= set(real_caps)
    assert set(real_caps) - set(FG.CAPS.split()) == set(FG.NOT_SIMULATED)
    for word in FG.NOT_SIMULATED:
        assert f'!strcmp(c, "{word}")' in source


def test_the_example_s_transcript_is_the_page_s():
    import contextlib
    import io
    import runpy
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        runpy.run_path(str(Path(__file__).resolve().parent.parent / "examples" / "14_fg_link.py"), run_name="__main__")
    page = (Path(__file__).resolve().parent.parent / "docs" / "reference" / "fg_link.md").read_text(encoding="utf-8")
    assert out.getvalue().strip() in page
    assert "0.160 s < A0 250" in out.getvalue()                            # the dark room, reported by WATCH
