"""The simulated Nano: pins as electrical parts, and line_link spoken as the real firmware speaks it."""
from __future__ import annotations

import funground_circuits as circuits


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def talk(link, line):
    link.write((line + "\n").encode())
    link.in_waiting
    return link.read(1000).decode().split("\r\n")[-2]


def test_line_link_greets_and_answers_like_the_firmware():
    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.potentiometer("5V", "A0", "GND", turn=0.5)
    link = circuits.LineLink(nano, Clock())
    assert link.read(1000) == b"READY uno line_link 1\r\nWIRE 0\r\n"
    assert talk(link, "HELLO") == "UNO line_link 1"
    assert talk(link, "read a0") == "A0 511"
    assert talk(link, "READ 7") == "PIN 7 1"                   # nothing on pin 7: the pull-up holds it HIGH
    assert talk(link, "LED 1") == "OK LED 1"
    assert talk(link, "FLY") == "ERR FLY"


def test_led_1_lights_an_led_wired_to_pin_13():
    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.resistor("D13", "x", 330)
    c.led("x", "GND", color="red", name="mine")
    link = circuits.LineLink(nano, Clock())
    assert nano.result.amps("mine") < 1e-9
    talk(link, "LED 1")
    assert 0.007 < nano.result.amps("mine") < 0.010            # (4.7 - 2.0) / 330, less the board's own L light


def test_a_switch_to_gnd_on_pin_2_is_reported_by_itself():
    c = circuits.Circuit()
    nano = circuits.Nano(c)
    button = c.switch("D2", "GND", closed=False)
    clock = Clock()
    link = circuits.LineLink(nano, clock)
    link.read(1000)
    button.closed = True
    clock.now += 0.02
    nano.mode(2, "input_pullup")                               # wiring changed: solve again
    assert link.in_waiting and link.read(1000) == b"WIRE 1\r\n"


def test_a_capacitor_on_a0_charges_in_the_boards_own_time():
    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.resistor("D9", "A0", 10_000)
    c.capacitor("A0", "GND", 100e-6)
    clock = Clock()
    link = circuits.LineLink(nano, clock)
    nano.write(9, 1)
    readings = []
    for _ in range(4):
        clock.now += 0.25
        readings.append(int(talk(link, "READ A0").split()[1]))
    assert readings == sorted(readings) and 200 < readings[0] < 260 and 600 < readings[-1] < 680


def test_plug_in_gives_a_serial_module():
    import importlib
    import sys

    nano = circuits.Nano(circuits.Circuit())
    circuits.plug_in(nano)
    try:
        serial = importlib.import_module("serial")
        port = serial.Serial("COM4", 115200, timeout=0)
        assert port.in_waiting > 0
    finally:
        sys.modules.pop("serial", None)
