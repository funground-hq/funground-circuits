# A thermometer with a dial and an alarm: a TMP36, a servo and a piezo buzzer on an Uno (FC-S-035).
#
#   python examples/19_project_parts.py
#
# The sketch reads the TMP36 on A0, turns the servo to point at the temperature (0 to 40 °C across 0 to 180 degrees)
# and, above 30 °C, sounds the buzzer. These three parts unlock the most projects in funground's project catalogue
# that circuits could not yet build: a tone (9 projects), an analogue sensor (12) and a servo (4). Every number is
# simulated by Repath.
import funground_circuits as circuits

c = circuits.Circuit("Thermometer with a dial and an alarm")
uno = circuits.Uno(c, onboard_led=False)
c.tmp36("5V", "A0", "GND", celsius=25, name="TEMP1")      # vs, out, gnd
c.servo("5V", "GND", "D9", load="idle", name="SERVO1")    # red to 5V, brown to GND, orange (signal) to D9
c.resistor("D8", "p", 100, name="R1")                     # keeps each edge's spike within the pin's limit
c.piezo("p", "GND", name="PZ1")


def loop():
    """One pass of the sketch: read, point, and warn."""
    reading = uno.analog_read("A0")
    celsius = (reading * 5.0 / 1024 - 0.5) * 100          # the datasheet's line, turned round
    uno.servo_write(9, max(0, min(180, celsius * 180 / 40)))
    if celsius > 30:
        uno.tone(8, 880)
    else:
        uno.no_tone(8)
    return reading, celsius


for room in (25, 35):
    c["TEMP1"].celsius = room
    c["SERVO1"].load = "moving"                           # it turns to the new angle...
    reading, celsius = loop()
    r = c.run(0.04)
    print("== The room at %d °C ==" % room)
    print("A0 reads %d, so the sketch works out %.1f °C." % (reading, celsius))
    for name in ("TEMP1", "SERVO1", "PZ1"):
        print(r.explain(name))
    c["SERVO1"].load = "idle"                             # ...and then holds there
    print()

print("== Try: hold the servo's arm so it cannot turn ==")
c["SERVO1"].load = "stalled"
r = c.run(0.04)
for q in r.problems:
    print(q)
