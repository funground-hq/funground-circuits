"""Integration evidence (the DO NOT MERGE branch only): the open stacks, merged, working together.

1. fg_link's PULSE, SHIFT, STEP, DHT, I2C and COUNT, each through the board call its own story added.
2. The L293D (FC-S-048) driving the real Motor part (FC-S-041), which no single stack has together.
3. The weather station end to end: a DHT11 (FC-S-046) and a clock (FC-S-043) read, shown on the I2C LCD backpack
   (FC-S-053), on one Uno, by a sketch and by fg_link.

Strict xfails record what the meeting found broken; each names the story it belongs to.
"""
from __future__ import annotations

import pytest

import funground_circuits as fc
from funground_circuits.engines import chosen
from funground_circuits.fg_link import FgLink
from funground_circuits.liquid_crystal_i2c import LiquidCrystal_I2C

repath = pytest.mark.skipif(chosen() == "native", reason="these parts are solved by the repath engine only")


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def ask(link, clock, line, wait=0.05):
    before = len(link.transcript)
    link.write((line + "\n").encode())
    clock.now += wait
    link.in_waiting
    return [text for _t, d, text in link.transcript[before:] if d == "<"]


def linked(c):
    uno = fc.Uno(c, onboard_led=False)
    clock = Clock()
    return uno, FgLink(uno, clock), clock


# --- 1. fg_link, every command --------------------------------------------------------------------------------------

def test_caps_lists_every_command_the_firmware_has():
    _, link, clock = linked(fc.Circuit("caps"))
    assert ask(link, clock, "CAPS") == ["CAPS DOUT DIN AIN PWM TONE SERVO WATCH PULSE SHIFT STEP DHT I2C COUNT"]


@repath
def test_pulse_times_an_hc_sr04_echo():
    c = fc.Circuit("pulse")
    c.ultrasonic("5V", "D7", "D6", "GND", distance_cm=40, name="US1")
    _, link, clock = linked(c)
    (reply,) = ask(link, clock, "PULSE 7 6")
    assert reply.startswith("CM 7 ") and abs(int(reply.split()[2]) - 40) <= 1
    c["US1"].distance_cm = 600                                         # beyond 25 ms: no echo in time
    assert ask(link, clock, "PULSE 7 6") == ["CM 7 -1"]


@repath
def test_shift_sets_a_74hc595_s_outputs():
    c = fc.Circuit("shift")
    u = c.shift_register("5V", "GND", "D4", "D3", "D5", ["q%d" % k for k in range(8)], name="U1")
    _, link, clock = linked(c)
    assert ask(link, clock, "SHIFT 4 3 5 170") == ["OK SHIFT 1"]
    assert u.outputs == "10101010"
    assert ask(link, clock, "SHIFT 4 3 5 1 2 X 3") == ["OK SHIFT 3"]   # a word that is not a number is skipped
    assert u.outputs == format(3, "08b")


@repath
def test_step_turns_a_28byj48_through_a_uln2003_and_says_done():
    c = fc.Circuit("step")
    c.uln2003("GND", "5V", ["D8", "D9", "D10", "D11"], ["a", "b", "cc", "d"], name="U1")
    m = c.stepper("5V", "a", "b", "cc", "d", name="M1")
    _, link, clock = linked(c)
    assert ask(link, clock, "STEP 8 9 10 11 64 3") == ["OK STEP 64"]
    for _ in range(2):                                                 # 64 half steps, at most one a 5 ms tick
        clock.now += 0.25
        link.in_waiting
    assert link.transcript[-1][2] == "DONE STEP" and abs(m.position) == 64 and not m.missed
    assert ask(link, clock, "STEP 8 9 10 11 FAST") == ["ERR STEP 8 9 10 11 FAST steps is a whole number, negative to "
                                                       "reverse"]


def test_dht_reads_a_dht11_and_refuses_an_empty_pin():
    c = fc.Circuit("dht")
    c.dht11("5V", "D5", "GND", celsius=24.4, humidity=61.2, name="DHT1")
    uno, link, clock = linked(c)
    for _ in range(5):                                                 # it answers after its first second
        clock.now += 0.25
        link.in_waiting
    assert ask(link, clock, "DHT 5") == ["DHT 5 24 61"]
    assert ask(link, clock, "DHT 6") == ["ERR DHT 6 no reply from a DHT11 on that pin"]


def test_i2c_writes_and_reads_a_ds3231_and_a_missing_device_is_refused():
    c = fc.Circuit("i2c")
    c.clock_module("5V", "GND", "A4", "A5", time="2026-12-17 09:30:00", name="RTC")
    _, link, clock = linked(c)
    assert ask(link, clock, "I2C W 104 0 0") == ["OK I2C W 104 2"]     # seconds back to 0
    (reply,) = ask(link, clock, "I2C R 104 3 0")
    assert reply == "I2C 104 0 48 9"                                   # 00 s, 0x30 min, 0x09 h (BCD)
    assert ask(link, clock, "I2C W 39 1") == ["ERR I2C W 39 1 no device answered at that address"]
    assert ask(link, clock, "I2C R 39 1") == ["ERR I2C R 39 1 the device sent fewer bytes"]
    assert ask(link, clock, "I2C X 104") == ["ERR I2C X 104 I2C W or I2C R"]


@repath
def test_count_catches_edges_faster_than_the_loop_as_an_interrupt_does():
    c = fc.Circuit("count")
    c.slot_sensor("5V", "GND", "D2", slots=20, turns_per_second=30, name="U1")   # 600 falling edges a second
    _, link, clock = linked(c)
    assert ask(link, clock, "COUNT 2 ON", wait=0.0) == ["OK COUNT 2 ON"]
    clock.now += 0.25
    link.in_waiting
    clock.now += 0.25
    link.in_waiting
    clock.now += 0.25
    link.in_waiting
    clock.now += 0.25
    (reply,) = ask(link, clock, "COUNT 2 ?", wait=0.0)
    assert abs(int(reply.split()[2]) - 600) <= 2                       # a 5 ms loop could see at most 200
    assert ask(link, clock, "COUNT 2 OFF") == ["OK COUNT 2 OFF"]
    first = ask(link, clock, "COUNT 2 ?")
    clock.now += 0.5
    assert ask(link, clock, "COUNT 2 ?") == first                      # kept, no longer counting


# --- 2. the L293D and the real motor --------------------------------------------------------------------------------

def l293d_motor():
    c = fc.Circuit("l293d and motor")
    uno = fc.Uno(c, onboard_led=False)
    c.battery("VM", "GND", 9, name="BAT1")
    c.motor_driver("5V", "VM", "GND", "D9", "D7", "D8", "m1", "m2", name="U1")
    c.motor("m1", "m2", name="M1")
    return c, uno


def drive(uno, en, a1, a2, seconds):
    uno.write(9, en)
    uno.write(7, a1)
    uno.write(8, a2)
    uno.advance(seconds)
    return uno.now()


@repath
def test_l293d_runs_the_motor_forward_reverses_it_coasts_and_brakes():
    c, uno = l293d_motor()
    r = drive(uno, 1, 1, 0, 0.5)
    assert r.part("M1")["rpm"] > 10000 and c["U1"].outputs()[:2] == ["H", "L"]
    r = drive(uno, 1, 0, 1, 0.6)                                       # reversed while turning: slows, then backwards
    assert r.part("M1")["rpm"] < -8000
    r = drive(uno, 0, 0, 1, 0.2)                                       # EN LOW: both let go, it coasts on
    assert c["U1"].outputs()[:2] == ["-", "-"] and r.part("M1")["rpm"] < -1000 and abs(r.part("M1")["amps"]) < 1e-6
    r = drive(uno, 1, 1, 1, 0.5)                                       # both HIGH: braked
    assert abs(r.part("M1")["rpm"]) < 0.2 * 10000


@repath
def test_l293d_starts_the_motor_in_reverse_from_rest():
    """Failed before integration FIX 4: the chip's new outputs did not enter the circuit's signature, so the live run
    (kept for the motor's coil) carried on with the outputs from before."""
    c, uno = l293d_motor()
    r = drive(uno, 1, 0, 1, 0.5)
    assert r.part("M1")["rpm"] < -8000


@repath
@pytest.mark.xfail(strict=True, reason="FC-S-048 (#39): a capacitor in its output loop cannot start: its let-go "
                                       "outputs are 1/GMIN resistors, singular for Repath")
def test_l293d_with_a_capacitor_on_its_outputs_starts():
    c = fc.Circuit("l293d and rc")
    uno = fc.Uno(c, onboard_led=False)
    c.battery("VM", "GND", 9, name="BAT1")
    c.motor_driver("5V", "VM", "GND", "D9", "D7", "D8", "m1", "m2", name="U1")
    c.resistor("m1", "x", 20, name="R")
    c.capacitor("x", "m2", 100e-6, name="C1")
    assert drive(uno, 1, 1, 0, 0.01).ok


# --- 3. the weather station, end to end -----------------------------------------------------------------------------

def weather_station():
    c = fc.Circuit("weather station")
    uno = fc.Uno(c, onboard_led=False)
    dht = c.dht11("5V", "D2", "GND", celsius=24.4, humidity=61.2, name="DHT1")
    c.clock_module("5V", "GND", "A4", "A5", time="2026-12-17 09:30:00", name="RTC")
    screen = c.lcd_backpack("5V", "GND", "A4", "A5", name="LCD1")
    return c, uno, dht, screen


def test_weather_station_sketch_reads_the_dht11_and_clock_and_shows_both_on_the_lcd():
    c, uno, dht, screen = weather_station()
    lcd = LiquidCrystal_I2C(uno, 0x27, 16, 2)
    lcd.init()
    lcd.backlight()
    uno.advance(1.0)                                                   # the DHT11's first second (init took ~1 s too)
    shown = []
    for celsius, humidity in ((24.4, 61.2), (31.0, 72.0)):
        dht.celsius, dht.humidity = celsius, humidity
        h, _, t, _, _ = uno.dht_read(2)
        seconds, minutes, hours = uno.i2c_read(0x68, 3, register=0)
        lcd.clear()
        lcd.print("%02x:%02x:%02x" % (hours, minutes, seconds))
        lcd.set_cursor(0, 1)
        lcd.print("%d C  %d %%" % (t, h))
        shown.append(screen.text())
        uno.advance(2.0)
    assert [line.rstrip() for line in shown[0]] == ["09:30:02", "24 C  61 %"]
    assert [line.rstrip() for line in shown[1]][1] == "31 C  72 %"
    r = uno.now()
    assert r.ok and not [p for p in r.problems if p.kind != "info"]


def test_weather_station_over_fg_link():
    c, uno, dht, screen = weather_station()
    clock = Clock()
    link = FgLink(uno, clock)
    for _ in range(5):
        clock.now += 0.25
        link.in_waiting
    assert ask(link, clock, "DHT 2") == ["DHT 2 24 61"]
    (time_reply,) = ask(link, clock, "I2C R 104 3 0")
    assert time_reply.startswith("I2C 104 ") and time_reply.endswith(" 48 9")
    for byte in (0x0C, 0x08):                                          # the backpack's pins: backlight on, E LOW
        assert ask(link, clock, "I2C W 39 %d" % byte) == ["OK I2C W 39 1"]
    assert screen.backlight
