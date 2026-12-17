# Follow a line: two line sensors either side of a strip of black tape (FC-S-051, CIR-5).
#
#   python examples/33_line_follower.py
#
# Each sensor looks down at the floor. Over white its DO is LOW; over the black tape, HIGH. The two sit 24 mm apart,
# either side of 19 mm tape, so while the robot is on the line both see white. When the line drifts under one of
# them, the program steers towards that side.
import math

import funground_circuits as circuits

TAPE_MM, SENSOR_MM = 19.0, 12.0                 # the tape's width; each sensor's distance from the robot's middle
STEER_MM_A_SECOND = 60.0                        # how fast the robot can move sideways while it drives on

c = circuits.Circuit("Line follower")
uno = circuits.Uno(c, onboard_led=False)
left = c.line_sensor("5V", "GND", "D4", "A0", name="LEFT")
right = c.line_sensor("5V", "GND", "D5", "A1", name="RIGHT")

# 1. Set the knob on the real floor: read AO over the floor and over the tape, and trip half way between.
print("AO over each surface (0 to 1023):")
for surface, reflects in (("white paper", 0.8), ("light wood", 0.3), ("black tape", 0.05)):
    left.reflectance = reflects
    print("  %-11s reflects %3d%%: A0 reads %3d" % (surface, round(100 * reflects), uno.analog_read("A0")))
print()


def over_tape(sensor_mm, line_mm):
    return abs(sensor_mm - line_mm) < TAPE_MM / 2


def drive(steer, seconds=3.0, dt=0.02):
    """The line curves under a robot driving forward; returns how many of its looks lost the line."""
    robot, lost = 0.0, 0
    for k in range(int(seconds / dt) + 1):
        t = k * dt
        line = 25.0 * math.sin(2 * math.pi * t / 3.0)           # where the tape's middle is, across the robot
        left.over = "black" if over_tape(robot - SENSOR_MM, line) else "white"
        right.over = "black" if over_tape(robot + SENSOR_MM, line) else "white"
        l, r = uno.digital_read(4), uno.digital_read(5)          # HIGH: that sensor is over the tape
        action = "steer left" if l and not r else "steer right" if r and not l else "straight"
        if steer and action != "straight":
            robot += (-1 if action == "steer left" else 1) * STEER_MM_A_SECOND * dt
        off = abs(robot - line) > SENSOR_MM + TAPE_MM / 2        # the tape is outside both sensors: lost
        lost += off
        if k % 15 == 0:
            row = [" "] * 41
            row[max(0, min(40, round(20 + line / 2.5)))] = "#"
            row[max(0, min(40, round(20 + robot / 2.5)))] = "^"
            print("  %.1f s  |%s|  L=%d R=%d  %s" % (t, "".join(row), l, r, "LOST" if off else action if steer else "(%s)" % action))
        uno.advance(dt)
    return lost


print("# is the tape, ^ the robot's middle, seen from above as it drives on.")
print("Steering by the two sensors:")
print("  looks with the line lost: %d" % drive(True))
print()
print("Not steering at all (what it would do in brackets):")
print("  looks with the line lost: %d" % drive(False))
print()
print(uno.now().explain("LEFT").split(" No rating")[0])
