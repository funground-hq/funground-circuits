# Lesson 30: Following a line

*20 minutes. You will read a line sensor two ways, set its knob for your floor, and steer a robot along a strip
of black tape.*

A **line sensor** module looks down at the floor from a few millimetres up. It has an infrared light (one your eyes
cannot see) and a light sensor side by side. White paper sends most of the light back; black tape sends almost none.
The module gives you two pins:

- **AO** (analogue out): a voltage that is low over white and high over black. Read it with `analog_read`.
- **DO** (digital out): LOW over white, HIGH over black. Read it with `digital_read`. A small light on the module
  comes on while DO is LOW.

```
python examples/33_line_follower.py
```

## Words

| Word | What it means |
|---|---|
| **reflectance** | How much of the light a surface sends back, from 0 (none) to 1 (all). White paper about 0.8, black tape about 0.05. |
| **infrared** | Light just too red for your eyes to see. Many sensors use it so room light bothers them less. |
| **comparator** | A chip that compares two voltages and says which is bigger, as HIGH or LOW. Here it compares AO with the knob's voltage. |
| **threshold** (the knob) | The voltage where DO changes over. Here a share of VCC: half, with the knob in the middle. |
| **calibrate** | Measure on the real floor and set the threshold from what you measured. |

## The picture

```
          VCC                      VCC
           │                        │
         10 kΩ                    10 kΩ
           │                        │
  AO ──────┤               DO ──────┤
           │                        │
     light sensor      comparator: is AO under the knob's share of VCC?
   (less resistance         yes ─▶ DO pulled LOW  (sees white, light on)
    the more light)         no  ─▶ DO stays HIGH  (sees black)
           │
          GND
```

## Set the knob on your floor

The example reads AO over three surfaces:

```
AO over each surface (0 to 1023):
  white paper reflects  80%: A0 reads 113
  light wood  reflects  30%: A0 reads 255
  black tape  reflects   5%: A0 reads 682
```

With the knob in the middle, DO changes at about 512, so wood and paper both count as "white" and the tape as
"black". On a darker floor the floor's reading might be over 512 too, and DO would call the whole floor the line.
**Calibrate:** read the floor and the tape, and set the knob half way between them. In the simulator that is
`sensor.trip = 0.4` (a share of VCC); on a real module you turn the little screw while you watch its light.

**Explain:** set `left.trip = 0.2`. Which of the three surfaces now counts as the line?

## Two sensors, one line

Put two sensors 24 mm apart, either side of 19 mm tape. On the line, both see white. When the line drifts under
one sensor, that sensor sees black, and the robot steers towards it:

| LEFT (D4) | RIGHT (D5) | Do this |
|---|---|---|
| LOW (white) | LOW (white) | straight on |
| HIGH (black) | LOW | steer left |
| LOW | HIGH (black) | steer right |
| HIGH | HIGH | a crossing, or the tape is too wide |

```
# is the tape, ^ the robot's middle, seen from above as it drives on.
Steering by the two sensors:
  0.3 s  |                         ^#              |  L=0 R=1  steer right
  ...
  looks with the line lost: 0

Not steering at all (what it would do in brackets):
  0.6 s  |                    ^         #          |  L=0 R=0  LOST
  ...
  looks with the line lost: 52
```

Look at "LOST" with both pins LOW: from the sensors' point of view that looks just like being on the line. Two
sensors cannot tell "between us" from "gone". That is why many robots add a third in the middle.

## How true is it?

- The sensor here is a resistance that follows the floor at once. A real one also depends on its height (best at
  about 2 to 10 mm), the floor's shine, and room light, so a real module always needs calibrating on the real floor.
- DO switches cleanly. A real comparator can flicker as the edge of the tape passes under it.
- The draw (about 20 mA, mostly the infrared light) is an assumption from typical modules, as are the pull-ups.
- Below 3 V the module does not work, and the explanation says so.

## Try this

- In the example, make the line bend faster (`2 * math.pi * t / 1.5`). Does the robot still keep it? What would
  you change: steering speed, or how far apart the sensors are?
- Add a third sensor in the middle on D6, and print "LOST" only when all three see white.
- On the bench, drag a sensor's slider from white to black and find where DO changes over. Then change `trip`.

![The bench: two line sensors, one over white and one over the tape, with AO on the scope](../images/bench_line_sensor.png)

**Done when** you can set the knob from two readings, and explain why two sensors both seeing white can mean
"on the line" or "lost".

## Summary

- A line sensor's AO is low over white and high over black. DO is the same idea as LOW or HIGH, decided by a knob.
- Calibrate: read the floor and the line, and set the knob half way.
- Two sensors either side of the line steer a robot. Both white means on the line, or lost.
