# 23. Tilt with an MPU-6050

**The new idea:** a motion sensor feels **gravity**. Which way gravity pulls, seen from the sensor, tells you how it
is tilted. It reports that as numbers in its registers, which you read over I2C as in lesson 22.

**Open it:** [the example, `26_tilt.py`](../../examples/26_tilt.py) · **Time:** about 25 minutes ·
**You need:** [lesson 22](22_a_clock_on_i2c.md) (I2C, registers, hexadecimal)

## Words for this lesson

| Word | What it means |
|---|---|
| **accelerometer** | A sensor that feels force along its three axes, x, y and z. Lying still, the only force is gravity: 1 **g**. |
| **g** | The pull of gravity at the Earth's surface. Lying flat, the sensor feels 1 g along its z axis. |
| **gyroscope** | A sensor that feels how fast it is turning about each axis, in degrees a second (°/s). |
| **pitch / roll** | Tilt nose up (about the y axis) and tilt to one side (about the x axis). |
| **signed 16-bit** | A number from −32768 to 32767, sent as two bytes, high byte first. |
| **full scale** | The biggest reading it can give. At ±2 g, 1 g is 16384 counts. |
| **bias** | A small offset every real sensor has: it reads a little off even when still. |

## The circuit

The same four wires as the clock: VCC to 5V, GND, SDA to A4, SCL to A5.

```python
imu = c.mpu6050("5V", "GND", "A4", "A5")      # a GY-521 module, at address 0x68
imu.pitch, imu.roll = 0, 30                     # tilt it
imu.turn = (0, 0, 90)                           # turn it: 90 °/s about z
```

## Step 1: wake it up

It starts **asleep**. Every reading is 0 until a program writes 0 to register **0x6B** (power management):

```python
uno.i2c_write(0x68, [0x6B, 0])
```

Every MPU-6050 program starts with this line. Forget it, and you read zeros and wonder why.

## Step 2: read fourteen bytes

From register **0x3B**, seven signed 16-bit numbers: acceleration x, y, z, the temperature, then turning x, y, z.

```python
r = uno.i2c_read(0x68, 14, register=0x3B)
ax = signed(r[0], r[1])                        # high byte, low byte
```

## Step 3: turn gravity into angles

Lying flat, gravity is all along z: 16384 counts, which is 1 g. Tilt it 30° to one side, and gravity splits between y
and z: 16384 × sin 30° = 8192 on y, and 16384 × cos 30° = 14189 on z. Work the angle back out with `atan2`:

```python
roll = math.degrees(math.atan2(ay, az))
pitch = math.degrees(math.atan2(-ax, math.hypot(ay, az)))
```

```
tilted pitch    0 roll   30 -> reads x      0 y   8192 z  14189 -> roll   30.0 pitch    0.0
tilted pitch  -45 roll    0 -> reads x  11585 y      0 z  11585 -> roll    0.0 pitch  -45.0
```

## Two at one address

A DS3231 clock (lesson 22) is at **0x68** too. Put both on the bus, and every transfer goes to both. A read mixes
their answers: wherever one sends a 0, the line reads 0. The board says so in `uno.i2c_problem`. The fix is the
MPU-6050's **AD0** pin: HIGH moves it to 0x69 (`c.mpu6050(..., ad0=True)`).

## How true is it?

`imu.record()` says what is left out, and it matters more here than for the clock:

- **No noise and no bias.** A real MPU-6050 reads a little off, and differently every time. Real programs average
  many readings and **calibrate**: read it lying still, and subtract what it shows. Here, flat reads exactly 16384.
- **Gravity only.** Shaking it or braking in a car adds force a real one feels. This one feels only tilt.
- **No drift.** A real gyroscope's reading wanders, so turning it into an angle over time drifts. That is why
  self-balancing robots mix both sensors.
- Its filters, sample rate, interrupts and FIFO are not modelled. Their registers keep what you write.

## Try this

1. Change the full scale: write `0x18` to register `0x1C` (±16 g). What does lying flat read now?
2. Tilt it with `pitch = 90`. Which axis feels gravity, and with which sign?
3. Put a DS3231 on the bus too, read `WHO_AM_I` (0x75), and read the problem. Then set `ad0=True`.

## Summary

- Wake it first (0 to register 0x6B). Read 14 bytes from 0x3B. Each pair is a signed 16-bit number.
- Gravity's share on each axis gives the tilt: `atan2` turns it back into degrees.
- Two parts at one address both answer. Give one a different address.
