"""The simulated Nano: pins as electrical parts, and line_link spoken as the real firmware speaks it."""
from __future__ import annotations

import os

import pytest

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


# FC-S-003 (PWM) --------------------------------------------------------------------------------------------------------

def test_pwm_average_is_the_duty_times_the_on_current():
    c = circuits.Circuit()
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "a", 220)
    c.led("a", "GND")
    nano.write(9, 1)
    on = c.solve().amps("LED1")
    nano.analog_write(9, 64)
    r = c.solve()
    assert r.amps("LED1") == pytest.approx(on * 64 / 255, rel=1e-6)   # off, it carries nothing: the average is exact
    assert not r.problems


def test_pwm_only_on_the_nanos_pwm_pins_and_ends_with_a_write():
    c = circuits.Circuit()
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D4", "GND", 1000)
    with pytest.raises(ValueError):
        nano.analog_write(4, 100)
    c.resistor("D5", "GND", 1000)
    nano.analog_write(5, 128)
    assert nano.pin(5).duty == pytest.approx(128 / 255) and nano.pin(5).hertz == pytest.approx(976.5625)
    nano.analog_write(5, 255)                                        # 255 is plain HIGH, as on an Arduino
    assert nano.pin(5).duty is None and nano.pin(5).level == 1
    nano.analog_write(5, 10)
    nano.write(5, 0)                                                 # digitalWrite stops PWM
    assert nano.pin(5).duty is None


def test_pwm_peak_current_is_checked_against_the_pins_rating():
    c = circuits.Circuit()
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "GND", 50)                                      # 5 V / 75 ohms: 67 mA while on, 17 mA average
    nano.analog_write(9, 64)
    problems = [q for q in c.solve().problems if q.part == "pin D9"]
    assert problems and "while a switching pin is on" in problems[0].message


def test_pwm_survives_saving():
    c = circuits.Circuit()
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "GND", 1000)
    nano.analog_write(9, 100)
    again = circuits.Circuit.from_dict(c.to_dict())
    assert again["pin D9"].duty == pytest.approx(100 / 255)


def test_pwm_pins_on_one_timer_overlap_and_on_two_timers_are_independent():
    c = circuits.Circuit()
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "m", 1000)
    c.resistor("D10", "m", 1000)
    c.resistor("D5", "m", 1000)
    c.resistor("m", "GND", 1000)
    nano.analog_write(9, 51)                               # 20 %, 490 Hz
    nano.analog_write(10, 102)                             # 40 %, 490 Hz: on whenever 9 is (both start each period)
    nano.analog_write(5, 128)                              # about 50 %, 976 Hz: independent of the other two
    pieces = c.solve().solution.pieces
    assert sum(w for w, _ in pieces) == pytest.approx(1.0)
    assert len(pieces) == 6                                # (9 and 10 on, only 10 on, both off) x (5 on, 5 off)


# FC-S-011 (the Repath gate), bar G-1: the one test Repath fails. Its integration around PWM edges errs by about 0.8 mV on
# the capacitor at 50 steps a period (ngspice: 1.2 mV at the same step), and R1's average current, a small difference of
# two large voltages, comes out 6 % high. Recorded as a failed bar in Lekhagar (sprints/fc-sprint-02/review.md); marked
# strict, so the day it passes, this fails and the mark comes off.
@pytest.mark.xfail(os.environ.get("FUNGROUND_CIRCUITS_ENGINE", "native") == "repath", strict=True,
                   reason="FC-S-011 gate bar G-1: Repath's PWM-into-capacitor average current is 6 % high")
def test_pwm_run_average_with_a_capacitor_matches_fine_equal_steps():
    def build():
        c = circuits.Circuit()
        nano = circuits.Nano(c, onboard_led=False)
        c.resistor("D9", "n", 1000)
        c.capacitor("n", "GND", 10e-6)
        c.resistor("n", "GND", 100_000)
        nano.analog_write(9, 64)
        c.run(0.3)                                         # settled into its ripple
        return c
    period = 64 * 510 / 16e6
    chosen = build().run(4 * period)                       # steps the solver picks (long ones, up to an edge)
    fine = build().run(4 * period, step=5e-6)              # equal 5 µs steps: the reference
    assert chosen.v("n") == pytest.approx(fine.v("n"), rel=0.005)                 # the averages, not the ends
    # Settled, the capacitor's average current is 0, so all of R1's average current goes on through 100 kΩ.
    assert chosen.amps("R1") == pytest.approx(chosen.v("n") / 100_000, rel=0.01)
    assert abs(chosen.amps("C1")) < 0.01 * chosen.amps("R1")
