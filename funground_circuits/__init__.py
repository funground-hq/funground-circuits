"""funground-circuits: circuits you can code with. A small, honest electrical solver for learning, and a simulated
Arduino Nano whose pins are part of the circuit.

    import funground_circuits as circuits

    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.resistor("D9", "a", 220)
    c.led("a", "GND", color="red")
    nano.write(9, 1)
    print(nano.result.explain("LED1"))     # LED1 drops 1.98 V and carries 12.2 mA: 61% of its rated current.

Every number comes from solving the circuit (Modified Nodal Analysis), never from a rule about pictures.
"""
from .board import PIN_MODEL, LineLink, Nano, Pin, plug_in, serial_module
from .circuit import SCHEMA, Circuit, Problem, Result
from .parts import LED, Capacitor, Diode, Part, Potentiometer, Rating, Resistor, Switch, VoltageSource
from .solver import SolveError

__version__ = "0.1.0.dev0"

__all__ = ["Circuit", "Result", "Problem", "SCHEMA", "Nano", "Pin", "LineLink", "PIN_MODEL", "plug_in",
           "serial_module", "Part", "Rating", "Resistor", "Switch", "Potentiometer", "VoltageSource", "Diode", "LED",
           "Capacitor", "SolveError"]
