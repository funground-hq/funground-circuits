# An infrared remote lamp (FC-S-061): a VS1838B receiver hears a kit remote's NEC codes, and the board sets an LED's
# brightness from them. Press 1 to 9 on the keyboard to send that button (brighter for bigger), 0 for off, and + or -
# to hold VOL+ or VOL- for half a second: the remote sends repeat codes while it is held, and each one steps again.
# Clicking the receiver's card sends the remote's next button.
#
# The receiver's OUT is on pin 2, its VCC on 5V. Its output is LOW while a burst of infrared light arrives, HIGH
# between bursts; the board reads the marks and spaces as the IRremote library does (funground_circuits.infrared).
# The LED is on pin 9 (PWM) through 220 ohms.
#
# On a real board this sketch's firmware side is not there yet: fg_link has no command for infrared (DEV-28).
import funground as f
import funground_circuits as circuits
from funground_circuits.infrared import KIT_REMOTE, Remote

c = circuits.Circuit("An infrared remote lamp")
uno = circuits.Uno(c)
receiver = c.ir_receiver("D2", name="receiver")
c.resistor("D9", "lamp", 220, name="R lamp")
c.led("lamp", "GND", color="yellow", name="lamp")
uno.sync()

remote = Remote().aim(receiver)
ir = uno.ir_receiver(2)
bench = circuits.Bench(uno, columns=4)
level, message, keys_down = 0, "press 1 to 9, 0, + or - on the keyboard", set()
COMMANDS = {command: name for name, command in KIT_REMOTE.items()}
KEYS = {str(d): str(d) for d in range(10)}
KEYS.update({"+": "VOL+", "=": "VOL+", "-": "VOL-"})


def setup():
    f.size(1280, 800)


def set_level(value):
    global level
    level = max(0, min(255, value))
    uno.analog_write(9, level)


def draw():
    global message
    for key, button in KEYS.items():                   # a key just pressed presses the remote's button
        down = f.key_down(key)
        if down and key not in keys_down:
            remote.press(button, hold=0.5 if button.startswith("VOL") else 0.0)
            keys_down.add(key)
        elif not down:
            keys_down.discard(key)
    bench.update()
    if ir.decode():
        code = ir.decoded
        button = COMMANDS.get(code.command, "?") if code.protocol == "NEC" else None
        if button is None:
            message = "a code the lamp does not know: %s" % code
        elif button == "0":
            set_level(0)
        elif button.isdigit():
            set_level(round(int(button) * 255 / 9))
        elif button == "VOL+":
            set_level(level + 16)
        elif button == "VOL-":
            set_level(level - 16)
        if button is not None:
            message = "heard %s (%s): the lamp is at %d of 255" % (button, code, level)
        ir.resume()
    elif ir.problem:
        message = ir.problem
    bench.draw()
    f.fill(40)
    f.text_size(18)
    f.text(message, 16, 780)


f.run()
