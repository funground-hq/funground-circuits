# Modules: a relay, a motion sensor, a sound sensor and a soil probe (FC-S-042, CIR-5).
#
#   python examples/24_modules.py
#
# Motion in front of a PIR turns a fan on through a relay module, a clap switches an LED, and a soil probe on A0
# says when the plant needs water. Every number is simulated by Repath; the modules' numbers are their datasheets'
# where there is one, and typical (assumed) where there is not.
import funground_circuits as circuits

c = circuits.Circuit("Modules")
uno = circuits.Uno(c, onboard_led=False)
c.motion_sensor("5V", "D2", "GND", name="PIR1")       # OUT to pin 2
c.sound_sensor("5V", "D3", "GND", name="MIC1")        # OUT to pin 3: LOW while it hears a clap
c.battery("6V", "GND", 6, name="B1")                  # the fan's own supply; its GND joined to the Uno's
c.relay_module("5V", "GND", "D7", "6V", "fan", "nc")  # K1 and its transistor, resistor and diode
c.motor("fan", "GND", name="FAN")
c.resistor("D13", "led", 220, name="R1")
c.led("led", "GND", color="green", name="LED1")
c.soil_probe("5V", "A0", moisture=0.2, name="S1")
c.resistor("A0", "GND", 10000, name="R2")

light, heard = 0, False


def loop(ms):
    """The program: what a sketch's loop() would do, every millisecond, for ``ms`` milliseconds."""
    global light, heard
    for _ in range(ms):
        uno.write(7, uno.digital_read(2))              # the fan follows the PIR
        clap = uno.digital_read(3) == 0
        if clap and not heard:                         # a new clap: switch the light
            light = 1 - light
            uno.write(13, light)
        heard = clap
        uno.advance(0.001)


def show(when):
    r = uno.now()
    print("%-28s PIR %d  relay %-5s fan %5d rpm  LED %s  soil reads %d" % (
        when, uno.digital_read(2), "on" if r.part("K1")["energised"] else "off", round(r.part("FAN")["rpm"]),
        "on " if light else "off", uno.analog_read("A0")))


loop(20)
show("Nothing moving:")
c["PIR1"].motion = True
loop(3)
show("3 ms after motion:")
loop(500)
show("half a second of motion:")
print(uno.now().explain("K1"))
c["PIR1"].motion = False
loop(3)
show("3 ms after it stops:")
loop(30)
show("30 ms later:")
print()
c["MIC1"].loud = True                                  # a clap: a few tens of milliseconds of sound
loop(40)
c["MIC1"].loud = False
loop(10)
show("after a clap:")
print(uno.now().explain("MIC1"))
print()
for wet in (0.2, 0.6, 1.0):
    c["S1"].moisture = wet
    loop(1)
    print("soil %3d%% of the way to water: A0 reads %4d%s" % (
        round(100 * wet), uno.analog_read("A0"), "  (water it)" if uno.analog_read("A0") < 100 else ""))
