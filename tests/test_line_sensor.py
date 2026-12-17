"""FC-S-051: the line sensor module (TCRT5000 and an LM393): DO LOW over white, HIGH over black; AO low over white."""
from __future__ import annotations

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit


def _board(**kw):
    c = Circuit("line")
    uno = circuits.Uno(c, onboard_led=False)
    s = c.line_sensor("5V", "GND", "D4", "A0", name="U1", **kw)
    return uno, s


def test_white_is_low_and_black_is_high_on_do():
    uno, s = _board()
    assert s.over == "white" and uno.digital_read(4) == 0
    s.over = "black"
    assert uno.digital_read(4) == 1


def test_ao_is_low_over_white_and_high_over_black():
    uno, s = _board()
    white = uno.analog_read("A0")
    s.over = "black"
    black = uno.analog_read("A0")
    assert white < 150 < 600 < black
    assert abs(uno.volts("A0") - 5.0 * s.share) < 0.05


def test_the_knob_moves_where_it_trips():
    uno, s = _board()
    s.reflectance = 0.3                                  # light wood: AO about a quarter of VCC
    assert uno.digital_read(4) == 0
    s.trip = 0.2                                         # knob turned down: wood now counts as the line
    assert uno.digital_read(4) == 1 and s.over == "black"


def test_reflectance_is_clamped_in_the_dark_and_over_must_be_a_colour():
    s = P.LineSensor("U9", reflectance=0.0)
    assert s.sensor_ohms == P.LINE["dark_ohms"] and not s.sees_white
    try:
        s.over = "grey"
    except ValueError as e:
        assert "white" in str(e)
    else:
        raise AssertionError("grey was accepted")


def test_unused_ao_is_no_problem_and_the_draw_is_about_20_ma():
    c = Circuit("line")
    uno = circuits.Uno(c, onboard_led=False)
    c.line_sensor("5V", "GND", "D4", name="U1")
    r = uno.now()
    assert r.ok and not [p for p in r.problems if p.part == "U1"]
    assert 0.018 < r.part("U1")["amps"] < 0.026


def test_explains_what_it_sees_and_too_little_vcc():
    c = Circuit("line")
    c.battery("V+", "GND", 2.0)
    c.line_sensor("V+", "GND", "do", "ao", name="U1", over="black")
    text = c.solve().explain("U1")
    assert "sees black and DO is HIGH" in text and "too little to work" in text


def test_both_engines_agree():
    import os
    volts, before = {}, os.environ.get("FUNGROUND_CIRCUITS_ENGINE")
    for engine in ("repath", "native"):
        os.environ["FUNGROUND_CIRCUITS_ENGINE"] = engine
        try:
            c = Circuit("line")
            c.battery("V+", "GND", 5.0)
            c.line_sensor("V+", "GND", "do", "ao", name="U1")
            r = c.solve()
            volts[engine] = (round(r.v("do"), 4), round(r.v("ao"), 4))
        except Exception as e:                           # an engine not here (Pyodide without the wheel) is skipped
            volts[engine] = None
            print("skipped", engine, e)
        finally:
            if before is None:
                os.environ.pop("FUNGROUND_CIRCUITS_ENGINE", None)
            else:
                os.environ["FUNGROUND_CIRCUITS_ENGINE"] = before
    found = [v for v in volts.values() if v is not None]
    assert found and all(v == found[0] for v in found)
