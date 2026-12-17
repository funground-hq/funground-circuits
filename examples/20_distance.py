# How far away is it? An HC-SR04 ultrasonic distance sensor on an Uno (FC-S-036).
#
#   python examples/20_distance.py
#
# The sketch does what every HC-SR04 sketch does: trig HIGH for 10 µs, then LOW, then pulseIn on echo, and
# centimetres = microseconds / 58. Then it tries the two mistakes learners make most. Every number is simulated.
import funground_circuits as circuits

c = circuits.Circuit("Distance")
uno = circuits.Uno(c, onboard_led=False)
c.ultrasonic("5V", "D9", "D10", "GND", distance_cm=42, name="US1")   # vcc, trig, echo, gnd


def measure(trigger_seconds=10e-6):
    uno.write(9, 1)                    # digitalWrite(9, HIGH);
    uno.advance(trigger_seconds)       # delayMicroseconds(10);
    uno.write(9, 0)                    # digitalWrite(9, LOW);
    return uno.pulse_in(10)            # pulseIn(10, HIGH);


for cm in (42, 150):
    c["US1"].distance_cm = cm
    micros = measure()
    print("Something %d cm away: the echo lasts %d µs, so the sketch says %.1f cm." % (cm, micros, micros / 58))

c["US1"].distance_cm = None
micros = measure()
print("Nothing in range: the echo lasts %d µs. That is the sensor's \"no echo\", not %.0f cm: a sketch should treat "
      "38 ms (or more than 400 cm) as nothing there." % (micros, micros / 58))

c["US1"].distance_cm = 42
print()
print("Forgot delayMicroseconds(10)? pulse_in gives", measure(trigger_seconds=0), "after waiting a whole second.")
print()
print(uno.now().explain("US1"))
