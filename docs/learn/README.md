# Learn circuits with funground-circuits

These lessons teach you how electricity moves through a circuit, and how a small board like an Arduino can read and
control it. You build each circuit in Python, a solver works out what the electricity does, and a funground sketch
draws it live on a **bench**: every part is a card with its own meters.

You need **no board and no parts**. Everything is simulated: the computer works it out from the laws of electricity.
When you have a real board later, the ideas are the same.

![The bench for lesson 2. Five white cards show a resistor, a red LED that glows, pin D9 set to HIGH, pin D13 and the board's own light L. Each card lists its voltage, current and power. On the right, a dark scope shows two square waves: D9 jumping between 0 and 4.69 V, and the LED's anode between 0 and 2.01 V.](../images/bench_led.png)

## What you need

- A computer with Python 3.11 or newer
- **funground**, the creative-coding library you may know already (it draws the bench)
- **funground-circuits**, this package

## Install it

funground-circuits is **not on PyPI yet**, so for now you install it from a copy of its repository, which the
lessons need anyway for their example files. Its simulator, Repath, is built on your computer first, which needs
[Rust](https://rustup.rs). Follow the steps under **Install** in the [project README](../../README.md#install).
Once it is on PyPI, `python -m pip install "funground-circuits[bench]"` will be enough, with no Rust.

## Run an example

From inside the `funground-circuits` folder:

```
python examples/01_first_circuit.py
```

Lesson 1 prints its answers in the terminal. From lesson 2 on, each example opens a window with the bench. Point at
a card to read what that part is doing and why. Press **Space** to pause the circuit's time, and again to go on.

## The lessons

Take them in order. Each one adds one idea.

Short of time, or want a goal? [The learner ladder](ladder/README.md) takes one night light through 30 minutes,
3 hours and 3 days, each ending with something you can show.

| # | Lesson | The new idea | Minutes |
|---|---|---|---|
| 1 | [Your first circuit](01_your_first_circuit.md) | Voltage, current, resistance and Ohm's law | 15 |
| 2 | [An LED on a pin](02_an_led_on_a_pin.md) | A pin is a small power supply; an LED needs a resistor | 20 |
| 3 | [A knob on A0](03_a_knob_on_a0.md) | A voltage divider, and turning volts into a number | 15 |
| 4 | [A night light](04_a_night_light.md) | Circuit to code to circuit: code decides from a measurement | 20 |
| 5 | [Buttons and pull-ups](05_buttons_and_pull_ups.md) | Floating inputs, and why LOW can mean pressed | 20 |
| 6 | [Capacitors take time](06_capacitors_take_time.md) | Charging curves and the time constant | 20 |
| 7 | [When things go wrong](07_when_things_go_wrong.md) | The six kinds of problem the solver reports | 20 |
| 8 | [Board lessons without a board](08_board_lessons_without_a_board.md) | funground's board lessons on a simulated Nano | 20 |
| 9 | [How true is it?](09_how_true_is_it.md) | What the models leave out, and why that is fine | 15 |
| 10 | [Dimming with PWM](10_dimming_with_pwm.md) | Switching fast to dim an LED; averages and peaks | 20 |
| 11 | [Measuring](11_measuring.md) | Current arrows, a voltmeter, the scope's cursor; measuring τ | 20 |
| 12 | [Nano or Uno](12_nano_or_uno.md) | The same chip on a bigger board: what changes, and a wiring picture | 10 |
| 13 | [Is my program right?](13_is_my_program_right.md) | Checks the simulator runs: which failed, and when | 15 |
| 14 | [Smoothing PWM](14_smoothing_pwm.md) | An RC filter: an average from a fast switch; τ = R × C on the scope's time base | 20 |
| 16 | [Find the fault](16_find_the_fault.md) | Diagnose three broken circuits with meters, and say why | 25 |
| 15 | [Power and safety](15_power_and_safety.md) | How long a battery lasts; shorts, too much current, unknown ratings | 15 |
| 17 | [A pin is too weak](17_a_pin_is_too_weak.md) | A transistor or a MOSFET switches what a pin cannot; a regulator | 25 |
| 18 | [Sense, sound and move](18_sense_sound_and_move.md) | A temperature sensor, a buzzer and a servo: a thermometer with a dial and an alarm | 20 |
| 20 | [A motor kicks back](20_a_motor_kicks_back.md) | Back-EMF, stall current, and the spike a flyback diode stops | 25 |
| 21 | [Modules](21_modules.md) | A relay, a motion sensor, a sound sensor and a soil probe: known parts on one board | 25 |
| 22 | [A clock on I2C](22_a_clock_on_i2c.md) | Talking to a part over a bus: addresses, registers and BCD | 25 |
| 23 | [Tilt with an MPU-6050](23_tilt_with_an_mpu6050.md) | Gravity on three axes, signed 16-bit readings, and angles from atan2 | 25 |
| 24 | [Words on an OLED](24_words_on_an_oled.md) | A screen as memory: commands, pages, and letters made of bits | 30 |
| 32 | [An LCD on two wires](32_an_lcd_on_two_wires.md) | An I2C backpack: one byte sets the LCD's pins; scanning for an address | 20 |
| 25 | [A weather station with a DHT11](25_a_weather_station.md) | A sensor that sends bytes on one wire: start signal, checksum, settling | 20 |
| 29 | [Counting fast pulses](29_counting_fast_pulses.md) | A slotted sensor, interrupts on pins 2 and 3, and what polling misses | 20 |
| 30 | [Following a line](30_following_a_line.md) | A line sensor's AO and DO, setting its knob, and two sensors steering a robot | 20 |
| 26 | [Eight LEDs from three pins](26_eight_leds_from_three_pins.md) | A 74HC595: shifting, latching, chaining, and the chip's total current | 25 |
| 27 | [Both ways, and how fast: an L293D](27_both_ways_with_an_l293d.md) | An H-bridge: direction, brake and coast, PWM speed, and the chip's drop | 25 |
| 28 | [Turning by steps](28_turning_by_steps.md) | A stepper through a ULN2003: coil patterns, half steps, counting, and missed steps | 25 |
| 31 | [A 16×2 LCD](31_a_16x2_lcd.md) | Words on an LCD from six pins: RS, E, 4-bit mode, and why a first one shows nothing | 25 |
| 19 | [A display that talks](19_a_display_that_talks.md) | A compiled sketch writes on a 16×2 I2C display; three ways to get a blank one | 20 |
| 33 | [A knob that turns forever](33_a_knob_that_turns_forever.md) | A rotary encoder: which way it turns, counting on interrupts, and what polling gets wrong | 20 |
| 34 | [Temperatures on one wire](34_temperatures_on_one_wire.md) | Two DS18B20s on one wire: the pull-up, addresses, and fine or fast readings | 20 |
| 35 | [A touch lamp from foil](35_a_touch_lamp_from_foil.md) | A foil plate as a capacitor: timing it through a resistor, baselines, and bigger resistors | 20 |
| 36 | [Four digits on twelve pins](36_four_digits_on_twelve_pins.md) | A seven-segment display, multiplexed: one digit at a time, flicker, and one pin carrying a whole digit | 25 |
| 37 | [A ring of colour pixels](37_a_ring_of_colour_pixels.md) | WS2812B pixels: a frame down one wire, GRB, latching, and the power budget | 25 |
| 38 | [A card lock](38_a_card_lock.md) | An RC522 reader over SPI, register by register; 5 V into a 3.3 V part; a servo | 30 |
| 39 | [An infrared remote](39_an_infrared_remote.md) | A VS1838B receiver, the NEC code, decoding and repeats; a remote lamp | 25 |
| 40 | [Logic gates](40_logic_gates.md) | AND, OR, XOR and NAND chips: truth tables, a NOT from a NAND, adding two bits, a floating input | 25 |
| 41 | [A memory bit](41_a_memory_bit.md) | A latch from two NANDs, the race when both let go, and a 74HC74 D flip-flop | 25 |
| 42 | [Counting in binary](42_counting_in_binary.md) | A 74HC393: counting falls, overflow at 16, reset, and eight bits from two counters | 20 |
| 43 | [A number on one digit](43_a_number_on_one_digit.md) | A 74HC4511 decoder on one digit; an AND gate makes the counter stop at 9; lamp test | 25 |
| 44 | [A button that bounces](44_a_button_that_bounces.md) | Contact bounce on a counter; an RC and a 74HC14 Schmitt trigger count each press once | 20 |

## Words you will meet

Each word is explained again in the lesson where it first comes up.

| Word | What it means |
|---|---|
| **circuit** | A whole loop that electricity can travel round, from a source, through parts, and back. |
| **voltage** (volts, V) | The push that makes electricity move. Always measured between two places. |
| **current** (amps, A; milliamps, mA) | How much electricity flows past a point each second. 1 mA is a thousandth of an amp. |
| **resistance** (ohms, Ω; kilohms, kΩ) | How hard a part makes it for current to flow. 1 kΩ is 1000 Ω. |
| **power** (watts, W; milliwatts, mW) | How fast a part turns electricity into something else, mostly heat. Volts × amps. |
| **Ohm's law** | For a resistor: V = I × R. Know two of the three, and you can work out the third. |
| **ground** (GND) | The place we call 0 V. Every other voltage is measured from it. |
| **net** (or **node**) | A set of ends joined by wire. In code, a net is just a name, like `"a"` or `"D9"`. |
| **series** | Parts one after another on a single path. The same current goes through each. |
| **parallel** | Parts side by side between the same two nets. Each has the same voltage across it. |
| **short circuit** | Two nets joined by (almost) nothing, so a huge current can flow. |
| **open circuit** | A gap in the path, so no current can flow. |
| **rating** | The most a part should carry. Beyond its **absolute maximum**, damage is likely. |
| **LED** | A light-emitting diode: a part that glows when current goes through it the right way. |
| **diode** | A part that lets current through in one direction only. |
| **anode / cathode** | The two ends of a diode or LED. Current goes in at the anode (+) and out at the cathode (−). |
| **forward voltage** | The voltage an LED takes for itself when it is lit: about 2 V for red, 3 V for blue. |
| **reverse biased** | A diode or LED put in the wrong way round, so it blocks. |
| **pin** | One of the board's metal legs. Code can make it an output (it pushes) or an input (it measures). |
| **HIGH / LOW** | An output pin at 5 V (HIGH, 1) or 0 V (LOW, 0). An input reads HIGH or LOW from its voltage. |
| **potentiometer** | A knob: a resistor with a third end, the **wiper**, that slides along it. |
| **voltage divider** | Two resistances in series. The voltage between them is a fraction of the whole. |
| **ADC** | The analogue-to-digital converter: it turns a voltage from 0 to 5 V into a number from 0 to 1023. |
| **light sensor** (LDR) | A light-dependent resistor: the more light on it, the lower its resistance. |
| **back-EMF** | The voltage a turning motor makes, pushing back against its supply. Stopped, it has none, so it takes its **stall current**. |
| **module** | A small ready-made board: a part and the few parts it needs, with pins for VCC, GND and its signal. |
| **relay** | A switch thrown by a coil: COM joins NC at rest and NO while the coil is on. |
| **I2C** | A two-wire bus (SDA and SCL, on A4 and A5) shared by parts that each answer at their own address. |
| **register** | A numbered byte inside a part, read or written over a bus. |
| **lux** | How much light falls on something. About 1 in a dark room, 300 at a desk. |
| **floating** | A net joined to nothing that sets its voltage. A meter there reads nonsense. |
| **pull-up resistor** | A resistor from an input up to 5 V, so the input reads HIGH when nothing else pulls it down. |
| **capacitor** (farads, F; microfarads, µF) | A part that stores electricity and lets it out, so voltages change over time, not at once. |
| **time constant** (τ, "tau") | R × C: the time a capacitor takes to charge about 63 % of the way. |
| **scope** | Short for oscilloscope: a graph of voltage against time. |
| **cursor** | A line on the scope that reads every trace at one moment. |
| **voltmeter** | A meter that reads the voltage between its two leads, + and −. |
| **conventional current** | Current drawn from plus to minus, as the bench's arrows show it. Electrons go the other way. |
| **line_link** | The plain-text language that funground's board lessons use to talk to a board. |
| **model** | The simplified description of a part that the solver uses. |
| **transistor** (NPN) | A part with three legs, **collector**, **base** and **emitter**: a small current into the base lets a larger one flow from collector to emitter. |
| **β** ("beta", gain) | How many times the base current a transistor lets through, when it is not fully on. About 400 for a 2N3904. |
| **saturated** | A transistor switched fully on: almost no voltage across it, so the load sets the current. |
| **MOSFET** | A transistor worked by a voltage: a voltage on its **gate**, above its **threshold**, lets current flow from **drain** to **source**. The gate takes no current. |
| **low-side switch** | A switch between a load and GND, so the load stays joined to the supply. |
| **regulator** | A part that makes a steady voltage, such as 5 V, from a higher one that may change. |
| **tone** | A square wave at one frequency: played on a buzzer, it is a note. A4 is 440 Hz. |
| **piezo buzzer** | A thin disc that bends a little with every change of voltage, and so makes a sound at a tone's frequency. |
| **servo** | A small motor that turns its arm to the angle its signal's pulses ask for, from 0 to 180 degrees. |
| **stall** | A motor held so it cannot turn: it draws the most current it ever does. |
| **logic gate** | A small circuit whose output is HIGH or LOW by a fixed rule of its inputs: AND, OR, XOR, NAND, NOT. |
| **truth table** | A gate's rule written out: every way its inputs can be, and its output for each. |
| **flip-flop** | One bit of memory: it takes its input at the rise of its clock, and holds it until the next. |
| **binary** | Numbers in bits, each place worth twice the one to its right: `1011` is 8 + 2 + 1 = 11. |
| **decoder** | A chip that turns a code into outputs: a 74HC4511 turns a number in binary into the segments that draw it. |
| **contact bounce** | A switch's contacts making and breaking a few times, for a few milliseconds, as they close or open. |
| **Schmitt trigger** | An input with two thresholds, one to go HIGH and a lower one to go LOW, so a slow or wobbly voltage changes it once. |
| **dropout** | How far above its output a regulator's input must be, about 2 V for a 7805, for it to hold the output. |

## How true is it?

The solver gets the big things right: which way current goes, roughly how much, when a part is pushed past its
rating, and how fast a capacitor charges. But every part is a **model**, a simplified version of the real thing,
with typical numbers from datasheets. A real LED or board will differ a little, and the simulation never shows heat,
smoke or a part breaking. [Lesson 9](09_how_true_is_it.md) says exactly what each model leaves out.
