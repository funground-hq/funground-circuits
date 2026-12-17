"""Power and safety (CIR-13, lesson 15): how long a battery lasts, and what happens when too much current flows.

Run it: python examples/16_battery_life.py. It prints; no window.
"""
import funground_circuits as circuits

# 1. An LED on a 9 V battery: how long does the battery last?
c = circuits.Circuit("LED on a 9 V battery")
c.battery("plus", "GND", volts=9)
c.resistor("plus", "a", ohms=470)
c.led("a", "GND", color="red")
result = c.solve()
print(result.battery_life())
print()

# 2. The same LED with a bigger resistor: less current, so longer.
c["R1"].ohms = 2200
print(c.solve().battery_life())
print()

# 3. A battery whose capacity funground does not know (12 V has no typical one), then the same with mah= given.
c = circuits.Circuit("a 12 V pack")
c.battery("plus", "GND", volts=12)
c.resistor("plus", "GND", ohms=1000)
print(c.solve().battery_life())
c["B1"].mah = 2000
print(c.solve().battery_life())
print()

# 4. A short: a wire (a closed switch) straight across a battery with some resistance inside.
c = circuits.Circuit("a short")
c.battery("plus", "GND", volts=9, ohms=1.5)
c.switch("plus", "GND", closed=True)
for problem in c.solve().problems:
    print("!", problem)
print()

# 5. Too much current: an LED with too small a resistor, on two AA cells.
c = circuits.Circuit("too much current")
c.battery("plus", "GND", volts=3)
c.resistor("plus", "a", ohms=22)
c.led("a", "GND", color="red")
result = c.solve()
for problem in result.problems:
    print("!", problem)
print(result.explain("B1"))
