# The night light on an Uno, and what changes on a Nano (FC-S-021).
#
#   python examples/12_uno.py
#
# The same chip, so the same pins and the same numbers; the board around it differs. This prints what changes and
# saves uno_wiring.svg: the Uno seen from above, its headers as printed on the board, and a lead from each pin this
# circuit uses to the parts on it. Open the picture in a browser and wire your real Uno to match it.
import funground_circuits as circuits

c = circuits.Circuit("Night light on an Uno")
uno = circuits.Uno(c)
c.light_sensor("5V", "A0", lux=2.0)
c.resistor("A0", "GND", 10000)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="yellow")

reading = uno.analog_read("A0")
uno.write(9, 1 if reading < 512 else 0)
print(f"In the dark (2 lux), A0 reads {reading}, so the sketch writes D9 HIGH (simulated).")
print()
print(c.now().table())
print()
try:
    uno.analog_read("A6")
except ValueError as e:
    print(f"Asking for A6: {e}.")
uno.write(13, 1)
print("Pin 13 HIGH lights the L light. On an Uno a buffer drives it, so pin 13 itself gives no current to it.")

from funground_circuits import uno_picture  # noqa: E402

with open("uno_wiring.svg", "w", encoding="utf-8") as out:
    out.write(uno_picture.wiring_svg(uno, "The night light on an Uno"))
print("Saved uno_wiring.svg: open it in a browser.")
