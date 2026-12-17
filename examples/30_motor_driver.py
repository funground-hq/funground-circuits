# Both ways, and how fast: an L293D motor driver (FC-S-048, CIR-5).
#
#   python examples/30_motor_driver.py
#
# The board can't run a motor from a pin (20 mA at most), and can't reverse one. An L293D can: two inputs set the
# direction, an enable switches it on, and analogWrite on the enable sets the speed. Here the motor is a stand-in:
# a 20 ohm winding, with a red and a green LED across it, one each way, to show which way the current flows.
import funground_circuits as circuits

EN, IN1, IN2 = 9, 7, 8                                  # EN12 on a PWM pin, so analogWrite sets the speed

c = circuits.Circuit("Motor driver")
uno = circuits.Uno(c, onboard_led=False)
c.battery("VM", "GND", 9, name="BAT1")                  # the motor's own supply, on VCC2 (pin 8)
c.motor_driver("5V", "VM", "GND", "D9", "D7", "D8", "m1", "m2", name="U1")
motor = c.resistor("m1", "m2", 20, name="MOTOR")        # the stand-in motor's winding: a 5 W power resistor
motor.rating = circuits.Rating(max_power=5.0, source="a 5 W power resistor", label="typical")
c.resistor("m1", "r", 1000, name="R1")                  # the direction LEDs, through one resistor
c.led("r", "m2", color="green", name="FWD")             # lit when current goes m1 -> m2
c.led("m2", "r", color="red", name="REV")               # lit when it goes m2 -> m1


def show(what):
    r = uno.now()
    volts = round(r.v("m1") - r.v("m2"), 2) + 0.0          # + 0.0: no "-0.00"
    lit = [p for p in ("FWD", "REV") if c[p].brightness(r.solution) > 0.05]
    print("%-22s %+6.2f V across the motor, %5.0f mA  %s" % (what, volts, 1000 * abs(volts) / 20,
                                                               " ".join(lit) or "-"))


uno.write(EN, 1)
uno.write(IN1, 1)
uno.write(IN2, 0)
show("forward (1A H, 2A L)")
uno.write(IN1, 0)
uno.write(IN2, 1)
show("reverse (1A L, 2A H)")
uno.write(IN2, 0)
show("brake (both L)")
uno.write(EN, 0)
show("coast (EN L)")
uno.write(IN1, 1)
for duty in (64, 128, 192, 255):
    uno.analog_write(EN, duty)
    show("forward, EN at %d/255" % duty)
print()
print("9 V in, but forward gets less: the L293D drops some on its HIGH side and some on its LOW side.")
print(uno.now().explain("U1").split(" Y3")[0])
