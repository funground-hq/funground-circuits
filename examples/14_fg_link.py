# A sketch talks fg_link to a simulated Uno, and the transcript shows both sides (FC-S-023).
#
#   python examples/14_fg_link.py
#
# fg_link is funground's one program for a real Uno: load it once, and a sketch on the computer sends it plain text
# lines ("PWM 9 128") over USB. Here the Uno is simulated, so the same lines move a simulated circuit, and every line
# both ways is kept with the board's time. Every reading is simulated.
import funground_circuits as circuits

c = circuits.Circuit("Night light on fg_link")
uno = circuits.Uno(c)
c.light_sensor("5V", "A0", lux=300.0)
c.resistor("A0", "GND", 10000)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="yellow")

clock = [0.0]                                   # the computer's clock, moved by hand so the run is the same each time
serial = circuits.serial_module(uno, clock=lambda: clock[0], firmware="fg_link")
port = serial.Serial("COM4", 115200)


def say(line, then=0.05):
    port.write((line + "\n").encode())
    clock[0] += then
    port.in_waiting


say("HELLO")
say("CAPS")
say("WATCH A0 50")                              # report A0 whenever it moves by 50 or more
c["LDR1"].lux = 2.0                             # the room goes dark
clock[0] += 0.1
port.in_waiting
say("PWM 9 200")                                # the sketch heard A0 drop, so it lights the LED
say("PWM 13 200")                               # a mistake: 13 cannot dim
say("PULSE 7 6")                                # no HC-SR04 on this bench: no echo, so -1
say("STOP")

print(serial.links[0].transcript_text())
