"""funground-circuits: circuits you can code with. Circuits solved by Repath and explained for learners, and a
simulated Arduino Nano whose pins are part of the circuit.

    import funground_circuits as circuits

    c = circuits.Circuit()
    nano = circuits.Nano(c)
    c.resistor("D9", "a", 220)
    c.led("a", "GND", color="red")
    nano.write(9, 1)
    print(nano.result.explain("LED1"))     # LED1 drops 1.98 V and carries 12.2 mA: 61% of its rated current.

Every number comes from solving the circuit (Repath, a circuit simulator; FC-D-018), never from a rule about pictures.
The spike's own solver stays as a reference: FUNGROUND_CIRCUITS_ENGINE=native.
"""
from .board import PIN_MODEL, LineLink, Nano, Pin, Uno, plug_in, serial_module
from .circuit import SCHEMA, Circuit, Problem, Result
from .display import FourDigitDisplay, OneDigitDisplay
from .backends import backend
from .liquid_crystal import LiquidCrystal
from .parts import (LED, NMOS, NPN, TMP36, Capacitor, Diode, LightSensor, Part, Piezo, Potentiometer, Rating,
                    Regulator, Resistor, Segment, Servo, Switch, Ultrasonic, VoltageSource)
from .scope import Scope
from .solver import SolveError

__version__ = "0.1.0.dev0"

__all__ = ["Circuit", "Result", "Problem", "SCHEMA", "Nano", "Uno", "Pin", "LineLink", "PIN_MODEL", "plug_in",
           "serial_module", "Part", "Rating", "Resistor", "Switch", "Potentiometer", "VoltageSource", "Diode", "LED",
           "Capacitor", "LightSensor", "NPN", "NMOS", "Regulator", "Piezo", "Servo", "TMP36", "Ultrasonic",
           "Segment", "FourDigitDisplay", "OneDigitDisplay", "Scope", "SolveError", "backend", "Bench", "LiquidCrystal"]


def __getattr__(name):
    """``Bench`` needs funground; it is imported only when asked for, so the solver alone needs nothing."""
    if name == "Bench":
        from .bench import Bench
        return Bench
    raise AttributeError("module 'funground_circuits' has no attribute %r" % name)
