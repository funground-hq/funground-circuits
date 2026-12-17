"""FC-S-021 (CIR-22): the simulated board is an Uno. Its pins (A0 to A5 only, the same PWM pins, 5 V), its L light
driven through a buffer, its R3 headers in order and labelled, and a wiring picture that matches them."""
from __future__ import annotations

import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import funground_circuits as fc
from funground_circuits import parts as P
from funground_circuits import uno_picture
from funground_circuits.board import PWM_HERTZ, UNO_HEADERS, header_net

REPO = Path(__file__).resolve().parent.parent


def amps(board, name):
    return P.report(board.circuit[name], board.now().solution)["amps"]


def night_light_on(board_class):
    c = fc.Circuit("Night light")
    board = board_class(c)
    c.light_sensor("5V", "A0", lux=2.0)
    c.resistor("A0", "GND", 10000)
    c.resistor("D9", "a", 220)
    c.led("a", "GND", color="yellow")
    return c, board


# --- the pins ------------------------------------------------------------------------------------------------------

def test_an_uno_reads_a0_to_a5_and_refuses_a6_and_a7_in_the_board_s_words():
    uno = fc.Uno()
    for k in range(6):
        assert 0 <= uno.analog_read("A%d" % k) <= 1023
    for name in ("A6", "A7"):
        with pytest.raises(ValueError, match="an Uno has no %s: its analogue pins are A0 to A5" % name):
            uno.analog_read(name)
        with pytest.raises(ValueError, match="an Uno has no"):
            uno.pin(name)
    assert fc.Nano().analog_read("A7") == 0                   # a Nano has them


def test_a_digital_pin_is_not_an_analogue_input():
    with pytest.raises(ValueError, match="D9 is not an analogue input: on an Uno they are A0 to A5"):
        fc.Uno().analog_read(9)


def test_the_uno_s_pwm_pins_are_the_nano_s_and_a_refusal_points_at_the_tilde():
    uno = fc.Uno()
    for pin in PWM_HERTZ:
        uno.analog_write(pin, 128)
        assert uno.pin(pin).duty == pytest.approx(128 / 255)
    with pytest.raises(ValueError, match=r"D13 cannot do PWM on an Uno: use pin 3, 5, 6, 9, 10 or 11 \(marked ~"):
        uno.analog_write(13, 100)


def test_the_uno_s_5v_pin_is_5_volts_and_the_night_light_reads_as_on_a_nano():
    c, uno = night_light_on(fc.Uno)
    _, nano = night_light_on(fc.Nano)
    assert uno.volts("5V") == pytest.approx(5.0, abs=0.01)
    assert uno.analog_read("A0") == nano.analog_read("A0") == 250
    uno.write(9, 1)
    nano.write(9, 1)
    assert amps(uno, "LED1") == pytest.approx(amps(nano, "LED1"), rel=1e-6)


# --- the L light -----------------------------------------------------------------------------------------------------

def test_the_l_light_follows_pin_13_and_draws_nothing_from_it():
    uno, nano = fc.Uno(), fc.Nano()
    uno.write(13, 1)
    nano.write(13, 1)
    assert amps(uno, "L") == pytest.approx(2.9e-3, abs=0.2e-3)          # lit, as on a Nano
    assert abs(amps(uno, "pin D13")) < 1e-6                             # the buffer takes nothing from the pin
    assert amps(nano, "pin D13") == pytest.approx(amps(nano, "L"), rel=1e-3)   # a Nano's pin feeds its L
    uno.write(13, 0)
    assert amps(uno, "L") == pytest.approx(0, abs=1e-6)


def test_the_l_light_comes_on_with_pin_13_s_pull_up_and_stays_off_for_a_bare_input():
    uno = fc.Uno()
    uno.mode(13, "input_pullup")
    assert amps(uno, "L") > 2e-3                    # a real Uno's L lights with INPUT_PULLUP on pin 13
    uno.mode(13, "input")
    assert amps(uno, "L") == pytest.approx(0, abs=1e-6)


def test_an_uno_with_nothing_on_pin_13_has_its_l_off_and_no_pin_13_part():
    uno = fc.Uno()
    assert amps(uno, "L") == pytest.approx(0, abs=1e-9)
    assert "pin D13" not in [p.name for p in uno.circuit.parts]


def test_the_buffer_says_what_it_assumes():
    assert "LMV358" in fc.Uno().circuit["L buffer"].assumptions


# --- documents --------------------------------------------------------------------------------------------------------

def test_an_uno_circuit_saves_and_loads_as_an_uno():
    c, uno = night_light_on(fc.Uno)
    uno.analog_write(9, 64)
    data = c.to_dict()
    assert data["board"]["type"] == "uno"
    again = fc.Circuit.from_dict(data)
    assert type(again.board) is fc.Uno and again.board.pin(9).duty == pytest.approx(64 / 255)


def test_an_unknown_board_is_refused_with_the_known_ones():
    c, _ = night_light_on(fc.Uno)
    data = c.to_dict()
    data["board"]["type"] = "mega"
    with pytest.raises(ValueError, match="unknown board 'mega': known boards are nano, uno"):
        fc.Circuit.from_dict(data)


# --- the headers ------------------------------------------------------------------------------------------------------

def test_the_headers_hold_every_simulated_pin_once_and_mark_pwm_with_a_tilde():
    nets = [header_net(label) for labels in UNO_HEADERS.values() for label in labels]
    for net in ["D%d" % n for n in range(2, 14)] + ["A%d" % n for n in range(6)] + ["5V", "3V3"]:
        assert nets.count(net) == 1, net
    assert nets.count("GND") == 3
    tilde = sorted(int(label[1:]) for labels in UNO_HEADERS.values() for label in labels if label.startswith("~"))
    assert tilde == sorted(PWM_HERTZ)
    assert [len(v) for v in UNO_HEADERS.values()] == [10, 8, 8, 6]


def test_the_pins_sit_on_the_r3_s_grid_with_the_gap_between_8_and_7():
    pos = uno_picture.pin_positions()
    for header, pins in pos.items():
        xs = [x for _label, x, _y in pins]
        assert all(b - a == pytest.approx(2.54) for a, b in zip(xs, xs[1:])), header
        assert len({y for _l, _x, y in pins}) == 1
    eight = pos["digital high"][-1]
    seven = pos["digital low"][0]
    assert (eight[0], seven[0]) == ("8", "7")
    assert seven[1] - eight[1] == pytest.approx(0.16 * 25.4)          # the R3's 0.16-inch gap
    assert pos["digital high"][0][2] > pos["power"][0][2]               # digital on top, power below
    assert pos["analog"][0][1] > pos["power"][-1][1]                     # the analogue header right of power
    w, h = uno_picture.BOARD_MM
    for pins in pos.values():
        for _label, x, y in pins:
            assert 0 < x < w and 0 < y < h


# --- the wiring picture -------------------------------------------------------------------------------------------

def test_the_wiring_picture_labels_every_pin_in_the_board_s_order():
    _, uno = night_light_on(fc.Uno)
    svg = uno_picture.wiring_svg(uno)
    root = ET.fromstring(svg)                                           # well-formed SVG
    texts = [t.text for t in root.iter("{http://www.w3.org/2000/svg}text")]
    for labels in UNO_HEADERS.values():
        found = [t for t in texts if t in labels]
        assert [t for t in found if t != "GND"] == [t for t in labels if t != "GND"]


def test_the_wiring_picture_leads_from_each_used_pin_to_its_parts():
    _, uno = night_light_on(fc.Uno)
    used = {(label, net): parts for _h, label, net, parts in uno_picture.used_pins(uno)}
    assert used[("~9", "D9")] == ["R2"]
    assert used[("A0", "A0")] == ["LDR1", "R1"]
    assert used[("5V", "5V")] == ["LDR1"]
    svg = uno_picture.wiring_svg(uno)
    for line in ("D9: R2", "A0: LDR1, R1", "5V: LDR1", "GND: R1, LED1"):
        assert line in svg
    assert svg.count("GND: ") == 1                                      # one GND lead, not three
    assert svg.count('fill="#ffd400"') == 4                             # D9, A0, 5V and one GND


def test_the_example_prints_the_night_light_on_an_uno_and_saves_its_picture(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(REPO / "examples" / "12_uno.py"), run_name="__main__")
    out = capsys.readouterr().out
    assert "A0 reads 250" in out and "an Uno has no A6" in out
    assert (tmp_path / "uno_wiring.svg").read_text(encoding="utf-8").startswith("<svg")


def test_the_pages_say_what_the_boards_do():
    nano = fc.Nano()
    nano.mode(13, "input_pullup")
    assert amps(nano, "L") == pytest.approx(0.1e-3, abs=0.02e-3)        # "about 0.1 mA": off to the eye
    ref = (REPO / "docs" / "reference" / "Uno.md").read_text(encoding="utf-8")
    lesson = (REPO / "docs" / "learn" / "12_nano_or_uno.md").read_text(encoding="utf-8")
    for message in ("an Uno has no A6: its analogue pins are A0 to A5",
                    "D13 cannot do PWM on an Uno: use pin 3, 5, 6, 9, 10 or 11 (marked ~ on the board)"):
        assert message in ref
    assert "an Uno has no A6: its analogue pins are A0 to A5" in lesson
    for header, labels in UNO_HEADERS.items():
        assert " · ".join(labels) in ref, header
    assert (REPO / "docs" / "images" / "uno_wiring.svg").read_text(encoding="utf-8") == \
        uno_picture.wiring_svg(night_light_on(fc.Uno)[1], "The night light on an Uno")
