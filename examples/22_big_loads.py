# Bigger loads: a 12 V lamp switched from a pin by a TIP120, with a 1N4007 across it (FC-S-039, CIR-21).
#
#   python examples/22_big_loads.py
#
# A pin gives 20 mA at 5 V. A 12 V, 12 W lamp wants 1 A at 12 V. A TIP120 Darlington lets the pin's few milliamps
# switch it from a 12 V supply; a 1N4007 across the lamp is there for the day the lamp is a motor or a relay.
import funground_circuits as circuits
from funground_circuits import parts as P


def build(model, lamp_ohms=12.0, base_ohms=1000.0):
    c = circuits.Circuit("Big loads")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("12V", "GND", 12, name="B1")                      # the lamp's own supply: its GND joined to the Uno's
    lamp = c.resistor("12V", "k", lamp_ohms, name="LAMP")       # a lamp is, near enough, a resistor
    lamp.rating = P.Rating(max_power=15.0, source="a 12 V, 12 W lamp")
    c.diode("k", "12V", model="1N4007", name="D1")              # cathode to +12 V: backwards while the lamp is on
    c.resistor("D9", "b", base_ohms, name="RB")
    c.npn("k", "b", "GND", model=model, name="Q1")
    return c, uno


c, uno = build("TIP120")
uno.write(9, 1)
r = uno.now()
print("== A TIP120 switching a 12 V, 12 W lamp ==")
print(r.explain("Q1"))
print(r.explain("D1"))
print("Pin D9 gives %.1f mA." % (abs(r.part("pin D9")["amps"]) * 1000))
print()

c, uno = build("TIP120", lamp_ohms=4.0)
uno.write(9, 1)
r = uno.now()
print("== A 36 W lamp instead: 3 A through the same TIP120 ==")
print(r.explain("Q1"))
print()

c, uno = build("2N2222")
uno.write(9, 1)
r = uno.now()
print("== A 2N2222 instead, with the same 1 kΩ base resistor ==")
print(r.explain("Q1"))
print()
print(c["Q1"].record())
