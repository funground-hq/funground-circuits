# A battery, a resistor and an LED, solved and explained. No window: the answers are printed.
import funground_circuits as circuits

c = circuits.Circuit("first circuit")
c.battery("plus", "GND", volts=9)
c.resistor("plus", "a", ohms=470)
c.led("a", "GND", color="green")

result = c.solve()
print("The LED's anode is at", round(result.v("a"), 2), "volts.")
print(result.explain("R1"))
print(result.explain("LED1"))

# Swap the resistor for a smaller one and solve again.
c["R1"].ohms = 100
result = c.solve()
print(result.explain("LED1"))
for problem in result.problems:
    print("!", problem)
for line in result.assumptions():
    print("model:", line)
