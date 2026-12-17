"""FC-S-042 (CIR-5): the modules the catalogue's three biggest abilities still lacked.

DOUT: a relay (SRD-05VDC-SL-C) and the one-channel module built round it. WATCH: a PIR motion sensor (HC-SR501) and a
sound sensor (an LM393 module). AIN: a soil moisture probe. Each test says which number it checks and where it is from.
"""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit
from funground_circuits.engines import chosen

repath = pytest.mark.skipif(chosen() == "native", reason="the relay is solved by the repath engine only")
K = P.RELAY


def relay_on(coil_volts, energised=False):
    c = Circuit("relay")
    c.battery("v", "GND", coil_volts, name="B1")
    k = c.relay("v", "GND", "s", "on", "off", name="K1")
    k.energised = energised
    c.battery("s", "GND", 12, name="B2")
    c.resistor("on", "GND", 100, name="RA")
    c.resistor("off", "GND", 200, name="RB")
    return c


def module_on_uno():
    c = Circuit("module")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("6V", "GND", 6, name="B2")
    c.relay_module("5V", "GND", "D7", "6V", "m", "nc")
    c.motor("m", "GND", name="M1")
    return c, uno


# --- the relay ----------------------------------------------------------------------------------------------------
@repath
def test_at_five_volts_its_coil_takes_seventy_one_milliamps_and_throws_it():
    r = relay_on(5.0).solve()
    k = r.part("K1")
    assert k["amps"] == pytest.approx(5.0 / K["ohms"], rel=1e-6)           # the datasheet's 71.4 mA
    assert k["energised"] and r.v("on") == pytest.approx(12 * 100 / (100 + K["contact_ohms"]), rel=1e-6)
    assert r.v("off") == pytest.approx(0.0, abs=1e-6)
    assert k["contact_amps"] == pytest.approx(r.v("on") / 100, rel=1e-6)


@repath
@pytest.mark.parametrize("volts, was, thrown", [(5.0, False, True), (3.8, False, True), (3.7, False, False),
                                                (2.0, False, False), (2.0, True, True), (0.6, True, True),
                                                (0.4, True, False)])
def test_between_pull_in_and_drop_out_it_stays_as_it_was(volts, was, thrown):
    """It throws at 3.75 V (75 % of 5 V at most) and lets go at 0.5 V (10 % at least): between, it keeps its place."""
    r = relay_on(volts, energised=was).solve()
    assert r.part("K1")["energised"] is thrown
    assert (r.v("on") > 11) is thrown and (r.v("off") > 11) is not thrown


def test_its_contacts_agree_with_ngspice_s_hysteresis_switch():
    from funground_circuits import ngspice
    if chosen() == "native" or not ngspice.available():
        return                                         # Repath only, and only where ngspice is installed
    for volts, was in ((5.0, False), (2.0, False), (2.0, True), (0.3, True)):
        c = relay_on(volts, was)
        r, spice = c.solve(), ngspice.operating_point(c)
        assert [round(r.v(n), 3) for n in ("on", "off")] == [round(spice[n], 3) for n in ("on", "off")]


@repath
def test_a_module_on_a_pin_throws_after_its_coil_charges_and_lets_go_after_it_decays():
    c, uno = module_on_uno()
    uno.write(7, 1)
    uno.advance(0.002)
    assert not uno.now().part("K1")["energised"]       # L / R is 2.9 ms: 2 ms in, the coil is not yet at 53.6 mA
    uno.advance(0.02)
    r = uno.now()
    assert r.part("K1")["energised"] and r.part("M1")["amps"] > 1.0          # the motor starting through COM-NO
    assert [q for q in r.problems if q.part in ("QK1", "K1", "DK1")] == []   # nothing open, reversed or overdriven
    uno.write(7, 0)
    uno.advance(0.002)
    assert uno.now().part("K1")["energised"]           # the diode keeps the coil's current going: it holds a while
    assert c["QK1"].peak_volts < 6                     # and the transistor sees only 5 V and a diode drop
    uno.advance(0.02)
    assert not uno.now().part("K1")["energised"] and abs(uno.now().part("M1")["amps"]) < 1e-3


@repath
def test_without_its_diode_the_relay_s_transistor_takes_the_spike():
    c = Circuit("bare relay")
    uno = circuits.Uno(c, onboard_led=False)
    c.relay("5V", "k", "com", "no", "nc", name="K1")
    c.resistor("D7", "b", 1000, name="RB")
    c.npn("k", "b", "GND", name="Q1")
    uno.write(7, 1)
    uno.advance(0.05)
    uno.write(7, 0)
    uno.advance(0.001)
    assert c["Q1"].peak_volts > 40 and any(q.kind == "over_voltage" and q.part == "Q1" for q in uno.now().problems)


@repath
def test_its_explanations():
    c, uno = module_on_uno()
    uno.write(7, 1)
    uno.advance(0.05)
    r = uno.now()
    assert "its contacts are thrown: COM is joined to NO" in r.explain("K1")
    assert "DK1 is across K1, backwards on purpose" in r.explain("DK1") and "K1 is a coil" in r.explain("DK1")
    assert not any("open circuit" in q.message for q in r.problems)          # its unused NC end is allowed
    uno.write(7, 0)
    uno.advance(0.002)
    assert "stays as it was" in uno.now().explain("K1")


# --- the sensor modules, on both engines ---------------------------------------------------------------------------
def sensors():
    c = Circuit("sensors")
    uno = circuits.Uno(c, onboard_led=False)
    c.motion_sensor("5V", "D2", "GND", name="PIR1")
    c.sound_sensor("5V", "D3", "GND", name="MIC1")
    c.soil_probe("5V", "A0", name="S1")
    c.resistor("A0", "GND", 10000, name="R1")
    return c, uno


def test_a_pir_s_three_point_three_volts_reads_high_on_an_uno():
    c, uno = sensors()
    assert uno.digital_read(2) == 0
    c["PIR1"].motion = True
    uno.advance(0.001)
    assert uno.now().v("D2") == pytest.approx(3.3, abs=0.01) and uno.digital_read(2) == 1
    assert uno.now().part("PIR1")["amps"] == pytest.approx(50e-6, rel=0.01)  # under 50 µA standing, its datasheet


def test_a_sound_module_pulls_low_on_a_clap_and_says_modules_differ():
    c, uno = sensors()
    assert uno.digital_read(3) == 1                    # its pull-up holds OUT at 5 V while quiet
    c["MIC1"].loud = True
    uno.advance(0.001)
    r = uno.now()
    assert r.v("D3") < 0.1 and uno.digital_read(3) == 0
    assert "some go the other way, so check yours" in r.explain("MIC1")
    c["MIC1"].low_when_loud = False
    uno.advance(0.001)
    assert uno.digital_read(3) == 1


def test_a_weak_pull_up_shows_on_a_sound_module_s_output():
    """The module's 10 kΩ pull-up against a 1 kΩ load to GND: OUT never gets near 5 V, and the Uno reads LOW."""
    c, uno = sensors()
    c.resistor("D3", "GND", 1000, name="RL")
    assert uno.now().v("D3") == pytest.approx(5 * 1000 / 11000, rel=1e-3) and uno.digital_read(3) == 0


@pytest.mark.parametrize("moisture, reads", [(0.0, 10), (0.5, 126), (1.0, 682)])
def test_a_soil_probe_reads_higher_the_wetter_it_is(moisture, reads):
    c, uno = sensors()
    c["S1"].moisture = moisture
    ohms = P.SOIL["dry_ohms"] * (P.SOIL["wet_ohms"] / P.SOIL["dry_ohms"]) ** moisture
    assert c["S1"].ohms == pytest.approx(ohms)
    assert uno.analog_read("A0") == int(5 * 10000 / (10000 + ohms) * 1024 / 5)
    assert abs(uno.analog_read("A0") - reads) <= 1


def test_the_sensors_agree_with_ngspice():
    from funground_circuits import ngspice
    if not ngspice.available():
        return
    c, uno = sensors()
    c["PIR1"].motion, c["MIC1"].loud, c["S1"].moisture = True, True, 0.3
    r, spice = c.solve(), ngspice.operating_point(c)
    assert [round(r.v(n), 4) for n in ("D2", "D3", "A0")] == [round(spice[n], 4) for n in ("D2", "D3", "A0")]


# --- the parts ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cls", [P.Relay, P.MotionSensor, P.SoundSensor, P.SoilProbe])
def test_their_records_are_honest(cls):
    rec = cls("X1").record()
    assert rec.untraced() == [] and P.KINDS[cls.kind] is cls


def test_they_go_into_and_come_out_of_a_document():
    c = Circuit("doc")
    c.relay("a", "b", "c", "d", "e", name="K1")
    c.motion_sensor("v", "o", "GND", motion=True, name="PIR1")
    c.sound_sensor("v", "p", "GND", low_when_loud=False, name="MIC1")
    c.soil_probe("v", "w", moisture=0.25, name="S1")
    back = Circuit.from_dict(c.to_dict())
    assert isinstance(back["K1"], P.Relay) and back["PIR1"].motion and back["MIC1"].low_when_loud is False
    assert back["S1"].moisture == 0.25


@pytest.mark.skipif(chosen() != "native", reason="the native engine's refusal")
def test_the_native_engine_refuses_the_relay_by_name():
    with pytest.raises(ValueError, match="relay 'K1' is solved by the repath engine only"):
        relay_on(5.0).solve()


def test_on_the_bench_holding_a_card_waves_or_claps_and_letting_go_leaves_a_program_s_setting():
    try:
        from funground_circuits import bench as B
    except ImportError:
        return                                         # no funground here (Pyodide's copy of the tests)
    c, uno = sensors()
    c["PIR1"].motion = True                            # set by the program: the bench must leave it
    bench = B.Bench(uno)
    cards = list(bench.cards())
    mic = cards.index(c["MIC1"])
    x, y, w, h = bench._card_box(mic)

    def mouse(mx, my, pressed):
        B.f.mouse_x, B.f.mouse_y, B.f.is_mouse_pressed = mx, my, pressed
        bench._mouse()
    saved = (B.f.mouse_x, B.f.mouse_y, B.f.is_mouse_pressed)
    try:
        mouse(x + w / 2, y + h / 2, True)
        assert c["MIC1"].loud and c["PIR1"].motion
        mouse(x + w / 2, y + h / 2, False)
        assert not c["MIC1"].loud and c["PIR1"].motion
    finally:
        B.f.mouse_x, B.f.mouse_y, B.f.is_mouse_pressed = saved
