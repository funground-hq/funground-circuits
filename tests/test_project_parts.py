"""FC-S-035 (CIR-5): the three parts the project catalogue says unlock the most projects.

From funground-product's lane C catalogue of 55 projects: a tone (TONE, 9 projects) needs a piezo buzzer; measuring
a voltage (AIN, 12) needs analogue sensors, and the TMP36 is the one circuits lacked (the LDR and the knob were
there); a servo (SERVO, 4) is a load on the board's 5 V.
"""
from __future__ import annotations

import math

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit, note_name
from funground_circuits.engines import NativeEngine, chosen

# The servo and the TMP36 are solved by Repath only; the piezo's spikes are Repath's (the native engine's own steps
# land beside them, so it finds a smaller peak).
repath = pytest.mark.skipif(chosen() == "native", reason="solved by the repath engine")


# --- the piezo buzzer and tone() -------------------------------------------------------------------------------------

def buzzer(series_ohms):
    c = Circuit("buzzer")
    uno = circuits.Uno(c, onboard_led=False)
    if series_ohms:
        c.resistor("D8", "p", series_ohms)
    c.piezo("p" if series_ohms else "D8", "GND", name="PZ1")
    uno.tone(8, 440)
    return c, uno


def test_tone_is_a_half_duty_square_wave_on_any_pin():
    c, uno = buzzer(100)
    pin = uno.pin("D8")
    assert (pin.mode, pin.duty, pin.hertz) == ("output", 0.5, 440.0)
    with pytest.raises(ValueError, match="31 Hz"):
        uno.tone(8, 20)
    uno.no_tone(8)
    assert (pin.duty, pin.level) == (None, 0)


@repath
@pytest.mark.parametrize("series_ohms, peak", [(0, 0.200), (100, 0.040), (220, 5.0 / 245)])
def test_each_edge_charges_the_piezo_through_the_pin_s_25_ohms(series_ohms, peak):
    """A spike of 5 V over the pin's 25 ohms and any series resistor, lasting a fraction of a microsecond."""
    c, uno = buzzer(series_ohms)
    r = c.run(0.02)
    assert P.peak_amps(c["PZ1"], r.solution) == pytest.approx(peak, rel=0.03)
    over = [q for q in r.problems if q.kind == "over_rating" and q.part == "pin D8"]
    assert bool(over) == (series_ohms == 0)        # straight on the pin, the spikes pass its absolute maximum


@repath
def test_the_piezo_says_which_note_it_plays():
    c, uno = buzzer(100)
    r = c.run(0.02)
    text = r.explain("PZ1")
    assert "pin D8 at 440 Hz" in text and "near A4" in text and "40 mA" in text
    uno.no_tone(8)
    assert "silent" in c.now().explain("PZ1")
    assert [note_name(h) for h in (261.63, 440, 523.25, 31)] == ["C4", "A4", "C5", "B0"]


# --- the servo ---------------------------------------------------------------------------------------------------------

def servo(load):
    c = Circuit("servo")
    uno = circuits.Uno(c, onboard_led=False)
    c.servo("5V", "GND", "D9", load=load, name="SERVO1")
    uno.servo_write(9, 90)
    return c, uno


@repath
@pytest.mark.parametrize("degrees, micros", [(0, 544), (90, 1472), (180, 2400), (200, 2400)])
def test_servo_write_sends_arduino_s_pulses(degrees, micros):
    c, uno = servo("idle")
    uno.servo_write(9, degrees)
    pin = uno.pin("D9")
    assert pin.hertz == 50.0 and pin.duty / pin.hertz == pytest.approx(micros * 1e-6)
    assert P.servo_angle(pin) == pytest.approx(min(degrees, 180))


@repath
@pytest.mark.parametrize("load, amps", [("idle", 0.010), ("moving", 0.250), ("stalled", 0.650)])
def test_a_servo_draws_its_state_s_current_from_5v(load, amps):
    c, uno = servo(load)
    r = c.run(0.04)
    assert r.part("SERVO1")["amps"] == pytest.approx(amps, rel=0.01)
    supply = [q for q in r.problems if q.kind == "over_rating" and q.part == "5V supply"]
    assert bool(supply) == (load == "stalled")     # 650 mA is past the USB supply's 500 mA fuse
    assert "turn to 90 degrees" in r.explain("SERVO1") and load in r.explain("SERVO1")


def test_a_servo_s_load_must_be_one_it_knows():
    with pytest.raises(ValueError, match="idle, moving or stalled"):
        P.Servo("S", load="spinning")


# --- the TMP36 ---------------------------------------------------------------------------------------------------------

def thermometer(celsius, supply="5V"):
    c = Circuit("thermometer")
    uno = circuits.Uno(c, onboard_led=False)
    c.tmp36(supply, "A0", "GND", celsius=celsius, name="TEMP1")
    return c, uno


@repath
@pytest.mark.parametrize("celsius, volts, reading", [(25, 0.75, 153), (0, 0.5, 102), (-40, 0.1, 20), (100, 1.5, 307)])
def test_the_tmp36_gives_half_a_volt_and_10_mv_a_degree(celsius, volts, reading):
    c, uno = thermometer(celsius)
    assert uno.analog_read("A0") == reading
    r = c.solve()
    assert r.part("TEMP1")["volts"] == pytest.approx(volts, abs=1e-4)
    assert r.part("TEMP1")["amps"] == pytest.approx(50e-6, rel=0.01)
    assert "0.5 V and 10 mV a degree" in r.explain("TEMP1")


@repath
def test_a_tmp36_on_too_little_supply_is_reported():
    c = Circuit()
    c.battery("V", "GND", 2.0, name="B1")
    c.tmp36("V", "o", "GND", name="TEMP1")
    c.resistor("o", "GND", 100_000)
    (q,) = [q for q in c.solve().problems if q.kind == "unpowered"]
    assert q.part == "TEMP1" and "2.7 V" in str(q)
    c["B1"].volts = 0.5                             # below its line's 0.75 V: the output stops at about its supply
    assert c.solve().part("TEMP1")["volts"] == pytest.approx(0.5, abs=0.01)


@repath
def test_a_load_on_its_output_is_given_by_its_supply():
    c = Circuit()
    c.battery("V", "GND", 5.0, name="B1")
    c.tmp36("V", "o", "GND", name="TEMP1")
    c.resistor("o", "GND", 1000)
    r = c.solve()
    t = r.part("TEMP1")
    assert t["out_amps"] == pytest.approx(t["volts"] / 1000)
    assert t["volts"] == pytest.approx(0.75, abs=1e-4)                    # an amplifier holds it there
    assert t["amps"] == pytest.approx(50e-6 + t["out_amps"])
    assert t["amps"] == pytest.approx(r.part("B1")["amps"], rel=1e-6)     # all of the battery's current


# --- together, and the rest --------------------------------------------------------------------------------------------

def test_they_go_into_and_come_out_of_a_document():
    c = Circuit()
    c.piezo("a", "b", name="PZ1")
    c.servo("p", "GND", "s", load="idle", name="S1")
    c.tmp36("p", "o", "GND", celsius=-5, name="T1")
    back = Circuit.from_dict(c.to_dict())
    assert [(p.kind, p.nodes) for p in back.parts] == [("piezo", ("a", "b")), ("servo", ("p", "GND", "s")),
                                                      ("tmp36", ("p", "o", "GND"))]
    assert back["S1"].load == "idle" and back["T1"].celsius == -5 and back["PZ1"].farads == 20e-9


@pytest.mark.parametrize("add", [lambda c: c.servo("V", "GND", "V", name="X1"),
                                 lambda c: c.tmp36("V", "o", "GND", name="X1")], ids=["servo", "tmp36"])
def test_the_native_engine_refuses_the_servo_and_the_tmp36(add):
    c = Circuit()
    c.engine = NativeEngine()
    c.battery("V", "GND", 5)
    add(c)
    with pytest.raises(ValueError, match="'X1' is solved by the repath engine only"):
        c.solve()


def test_the_piezo_is_a_capacitor_to_both_engines():
    c = Circuit()
    c.engine = NativeEngine()
    c.battery("V", "GND", 5)
    c.resistor("V", "a", 1000)
    c.piezo("a", "GND", name="PZ1")
    assert c.run(1e-4).v("a") == pytest.approx(5.0 * (1 - math.exp(-5)), rel=1e-3)   # five 20 µs time constants
