# Lesson 17: a pin is too weak, so a transistor or a MOSFET does the heavy lifting (FC-S-034).
#
#   python examples/18_transistor_switches.py
#
# Five red LEDs, each behind 150 ohms, want about 95 mA together. An Uno's pin should give no more than 20 mA. This
# tries three ways to switch them from pin D9 and prints what each does to the pin:
#
#   1. straight from the pin            the pin is overloaded (a problem is reported)
#   2. through an NPN transistor        a few mA into its base switches all 95 mA
#   3. through an N-channel MOSFET      a voltage on its gate does it, with almost no current from the pin
#
# These parts are solved by Repath (the default engine). Every number is simulated.
import funground_circuits as circuits


def five_leds(switch, base_ohms=1000):
    c = circuits.Circuit("Five LEDs, switched by " + switch)
    uno = circuits.Uno(c)
    for k in range(1, 6):
        c.resistor("D9" if switch == "the pin itself" else "5V", "a%d" % k, 150, name="R%d" % k)
        c.led("a%d" % k, "GND" if switch == "the pin itself" else "k", color="red", name="LED%d" % k)
    if switch == "an NPN transistor":
        c.resistor("D9", "b", base_ohms, name="RB")      # the base resistor: it sets the base current
        c.npn("k", "b", "GND", name="Q1")                # collector, base, emitter
    elif switch == "a MOSFET":
        c.nmos("k", "D9", "GND", name="M1")              # drain, gate, source
        c.resistor("D9", "GND", 10000, name="RG")        # holds the gate LOW while the pin is not driven
    uno.write(9, 1)
    return c, c.solve()


for switch in ("the pin itself", "an NPN transistor", "a MOSFET"):
    c, r = five_leds(switch)
    pin = r.part("pin D9")["amps"]
    leds = sum(r.part("LED%d" % k)["amps"] for k in range(1, 6))
    print("== %s ==" % c.name)
    print("The five LEDs take %.1f mA; pin D9 gives %.2f mA." % (1000 * leds, 1000 * pin))
    for name in ("pin D9", "Q1", "M1"):
        try:
            print(r.explain(name))
        except KeyError:
            pass
    print()

c, r = five_leds("an NPN transistor", base_ohms=100_000)
print("== Try: a 100 kΩ base resistor ==")
print(r.explain("Q1"))
print()

print("== Where the 5 V comes from: a regulator ==")
c = circuits.Circuit("A 9 V battery through a regulator")
c.battery("9V", "GND", 9, name="B1")
c.regulator("9V", "GND", "5V", name="U1")
c.resistor("5V", "GND", 50, name="LOAD")
r = c.solve()
print(r.explain("U1"))
print()
print(c["U1"].record())
