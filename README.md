# funground-circuits

**Circuits you can code with.** Build a circuit in a few lines of Python, wire it to a simulated Arduino Nano, and
watch it on a live bench: LEDs glow with the current the solver found, meters show volts, amps and watts, arrows
show which way each current flows, a voltmeter goes between any two nets, a scope draws voltages over time with a
cursor to read them, and when something is wrong it tells you what and why, with the numbers. When a part's limits
are not known, it says that too. Your
[funground](https://github.com/funground-hq/funground) sketch drives the pins and reads them back, exactly as it would
a real board.

![The night light on the bench: a light sensor and a 10 kilohm resistor make 1.22 V on A0, which reads 250; the code
decides it is dark and drives pin 9, so the yellow LED glows with 11.8 mA. A scope on the right shows A0 and the
LED's anode.](docs/images/night_light.png)

```python
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("Night light")
nano = circuits.Nano(c)
c.light_sensor("5V", "A0", lux=300)       # more light, less resistance, higher A0
c.resistor("A0", "GND", 10_000)
c.resistor("D9", "a", 220)
c.led("a", "GND", color="yellow")
bench = circuits.Bench(nano, scope=["A0", "a"])


def setup():
    f.size(960, 600)


def draw():
    nano.write(9, nano.analog_read("A0") < 512)   # dark? light the LED
    bench.update()
    bench.draw()


f.run()
```

## What makes it different

- **Every number is solved, never drawn.** The circuit is solved by [Repath](https://github.com/Agustin-Delgado/repath),
  a SPICE-style circuit simulator (the kind engineers use), every time something changes. An LED with no resistor is not "broken" by a
  rule; the solver finds 115 mA through it, and the bench says that is more than its 20 mA rating.
- **Pins are electrical.** A pin set HIGH is 5 V behind 25 Ω, so it sags under load; an input has a pull-up of
  35 kΩ; `analog_read` turns a solved voltage into 0 to 1023 as the ATmega328P does.
- **Honest about its models.** Each part says how far to trust it (`ideal`, `simplified`, `typical`) and what it
  leaves out; nothing claims to predict real hardware exactly.
- **Same file, computer or browser.** Repath runs as a compiled module on a computer and as WebAssembly (333 KB) in
  funground's Play; the Python around it is the same. funground is needed only for the bench.
- **funground's board lessons run on it unchanged.** `circuits.plug_in(nano)` makes the lessons' serial cable lead
  to the simulated board.
- **Checked twice.** The tests solve the same circuits in ngspice, and again with the project's own first solver (the
  spike's, kept as a reference: `FUNGROUND_CIRCUITS_ENGINE=native`).

## Install

Not on PyPI yet: 0.1.0 is built and tested, and waits for the maintainer's PyPI set-up
([Releasing](docs/developer/Releasing.md)). Until then, from this repository. funground-circuits needs Repath, so
build Repath first, on your computer (it needs [Rust](https://rustup.rs); the repository pins the version):

```sh
git clone https://github.com/funground-hq/funground-circuits
cd funground-circuits
python -m pip install maturin==1.16.0
maturin build --release --locked -m rust/funground_circuits_repath/Cargo.toml -o dist
python -m pip install --no-index --find-links dist funground-circuits-repath
python -m pip install -e ".[bench]"
```

(`[bench]` brings funground for the drawn bench; leave it out for circuits alone.) Once published,
`pip install "funground-circuits[bench]"` is all it takes, with ready-made Repath wheels for Windows, macOS and Linux
and no Rust. Without Repath, a circuit tells you how to get it;
`FUNGROUND_CIRCUITS_ENGINE=native` runs the spike's own solver instead, which needs nothing.

## Start here

| You are | Read |
|---|---|
| learning electronics, or teaching it | [The circuits lessons](docs/learn/README.md): ten short lessons, from Ohm's law to capacitors, mistakes and PWM |
| writing sketches | [API reference](docs/reference/API.md) · [Parts and their models](docs/reference/Parts_and_Models.md) · [The Nano and line_link](docs/reference/Nano_and_line_link.md) |
| building on it, or reviewing it | [Architecture](docs/developer/Architecture.md) · [Backends](docs/developer/Backends.md) · [Adding a part](docs/developer/Adding_a_part.md) · [Part records](docs/developer/Part_Records.md) · [Instruments](docs/developer/Instruments.md) · [Releasing](docs/developer/Releasing.md) · [Simulation clock](docs/developer/Simulation_Clock.md) · [Testing](docs/developer/Testing.md) · [The circuit document](docs/reference/Circuit_Document.md) |
| building on it, or reviewing it | [Architecture](docs/developer/Architecture.md) · [Backends](docs/developer/Backends.md) · [Adding a part](docs/developer/Adding_a_part.md) · [Instruments](docs/developer/Instruments.md) · [Releasing](docs/developer/Releasing.md) · [Simulation clock](docs/developer/Simulation_Clock.md) · [AVR device (design note)](docs/developer/AVR_Device.md) · [Real Uno timing](docs/developer/Real_Uno_Timing.md) · [Testing](docs/developer/Testing.md) · [The circuit document](docs/reference/Circuit_Document.md) |
| building on it, or reviewing it | [Architecture](docs/developer/Architecture.md) · [Backends](docs/developer/Backends.md) · [Adding a part](docs/developer/Adding_a_part.md) · [Part records](docs/developer/Part_Records.md) · [Instruments](docs/developer/Instruments.md) · [Releasing](docs/developer/Releasing.md) · [Simulation clock](docs/developer/Simulation_Clock.md) · [AVR device (design note)](docs/developer/AVR_Device.md) · [I2C (design note)](docs/developer/I2C.md) · [Testing](docs/developer/Testing.md) · [The circuit document](docs/reference/Circuit_Document.md) |

## Examples

| | Example | Shows |
|---|---|---|
| 1 | [`01_first_circuit.py`](examples/01_first_circuit.py) | a battery, a resistor and an LED solved and explained, in the console |
| 2 | [`02_bench_led.py`](examples/02_bench_led.py) | an LED on pin 9, blinking from code, on the bench |
| 3 | [`03_knob_colour.py`](examples/03_knob_colour.py) | a knob into A0 turned into a colour |
| 4 | [`04_night_light.py`](examples/04_night_light.py) | a light sensor deciding when an LED comes on |
| 5 | [`05_button_counter.py`](examples/05_button_counter.py) | a push button with the internal pull-up, counted |
| 6 | [`06_capacitor_scope.py`](examples/06_capacitor_scope.py) | a capacitor charging and emptying on the scope |
| 7 | [`07_mistakes.py`](examples/07_mistakes.py) | no resistor, an LED backwards, a loose wire: found and explained |
| 8 | [`08_board_lesson_simulated.py`](examples/08_board_lesson_simulated.py) | funground's board lesson 4 on a simulated Nano |
| 9 | [`09_fade.py`](examples/09_fade.py) | a knob dimming an LED with PWM (`analog_write`) |

| | |
|---|---|
| ![An LED blinking on pin 9; the scope shows pin 9 and the LED's anode as square waves.](docs/images/bench_led.png) | ![A 100 microfarad capacitor charging and emptying through 10 kilohms; the scope shows the curves.](docs/images/capacitor.png) |
| ![Three mistakes: the LED with no resistor glows red with a red border; the reversed LED and the loose wire have amber borders; the problems are listed with their numbers.](docs/images/mistakes.png) | ![A knob on A0 at 72 percent; a coloured circle drawn by the sketch grows with the reading.](docs/images/knob.png) |

## What it does not do (yet)

Inductors, transistors, motors and op-amps (Repath has them; they are not wired in yet); breadboard or schematic drawing (the bench shows cards); Arduino C
programs. See [Architecture § 9](docs/developer/Architecture.md#9-what-is-deliberately-not-here-yet).

## Licence and credits

LGPL-2.1-only, as funground (the examples' own licence is still to be decided). funground-circuits is made by
Samir Joshi; how AI assistants are used across the funground projects is in funground's
[AI-USAGE.md](https://github.com/funground-hq/funground/blob/main/AI-USAGE.md) and
[CREDITS.md](https://github.com/funground-hq/funground/blob/main/CREDITS.md). The numbers behind the models come from
the ATmega328P datasheet, typical 5 mm LED and GL5528 light-sensor datasheets, and SPICE's diode equations; ngspice is
used only to check them. Circuits are solved by [Repath](https://github.com/Agustin-Delgado/repath) (MIT), vendored
in `third_party/repath` with its licence.
