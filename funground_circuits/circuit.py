"""A circuit: parts joined at named nets, kept apart from any picture of it.

A net is just a name: every terminal given the same name is joined. ``"GND"`` is the reference (0 V). The circuit can
be saved as a plain dictionary (JSON) and loaded again, and solved by any backend that takes it.
"""
from __future__ import annotations

import math

from . import engines
from . import parts as P
from .instruments import flow, rating_known, unknown_rating_note
from .solver import GROUND_NAMES, AveragedSolution, SolveError, solve
from .time_constants import describe, time_constants

SCHEMA = "funground-circuits/1"

# Time steps (docs/developer/Time_Steps.md). After anything changes, a tiny backward Euler step, then trapezoidal
# steps sized so each one's error estimate stays under REL_TOL of the voltage plus ABS_TOL.
FIRST_STEP = 1e-7        # seconds: the first step after a change, far shorter than any hobby circuit's time constant
MIN_STEP = 1e-9          # a step is never rejected below this
MAX_STEP = 1.0           # seconds
REL_TOL, ABS_TOL = 1e-3, 1e-4
GROW, SHRINK = 4.0, 0.25 # the most a step may grow or shrink at once


LOGIC_ROUNDS = 10                # the most solves in a row that logic chips may change (Circuit._logic)


class Circuit:
    """A circuit document. Add parts with the helpers (``resistor``, ``led``, ...); then ``solve()`` or ``run()``."""

    def __init__(self, name="circuit"):
        self.name = name
        self.parts: list[P.Part] = []
        self.time = 0.0
        self._x = None
        self._junctions = {}
        self.last = None
        self.board = None                 # a simulated board wired in (board.Nano), if any
        self._in_logic = False            # while logic chips act on an answer (_logic)
        self.revision = 0                 # counts parts added and removed, so a board knows its answer is stale
        self._stepping = None             # what run() remembers between calls: see _start_or_continue
        self.engine = engines.make()      # what solves it: native or repath (docs/developer/Repath_Engine.md)

    # --- building -----------------------------------------------------------------------------------------------
    def add(self, part, *nodes):
        if nodes:
            part.nodes = tuple(nodes)
        if len(part.nodes) != len(part.terminals):
            raise ValueError("%s %r needs %d ends (%s), got %d"
                             % (part.kind, part.name, len(part.terminals), ", ".join(part.terminals), len(part.nodes)))
        if any(p.name == part.name for p in self.parts):
            raise ValueError("there is already a part called %r" % part.name)
        self.parts.append(part)
        self._x = None
        self.revision += 1
        if hasattr(part, "watch"):                     # a part that moves with time (a servo) is told of it
            self.__dict__.setdefault("watchers", []).append(part)
        return part

    def _auto(self, prefix):
        n = 1
        names = {p.name for p in self.parts}
        while "%s%d" % (prefix, n) in names:
            n += 1
        return "%s%d" % (prefix, n)

    def resistor(self, a, b, ohms, name=None):
        return self.add(P.Resistor(name or self._auto("R"), ohms=ohms), a, b)

    def led(self, anode, cathode, color="red", forward_volts=None, name=None):
        return self.add(P.LED(name or self._auto("LED"), color=color, forward_volts=forward_volts), anode, cathode)

    def motor(self, plus, minus, load_torque=0.0, stalled=False, name=None):
        """A small DC motor (130-size): its winding, its back-EMF and its speed over time. Repath only."""
        return self.add(P.Motor(name or self._auto("M"), load_torque=load_torque, stalled=stalled), plus, minus)

    def relay(self, coil_a, coil_b, com, no, nc, name=None):
        """A 5 V relay (SRD-05VDC-SL-C): a coil from coil_a to coil_b that, with about 71 mA in it, joins COM to NO
        instead of NC. Repath only. Drive its coil through a transistor, with a diode across it."""
        return self.add(P.Relay(name or self._auto("K")), coil_a, coil_b, com, no, nc)

    def relay_module(self, vcc, gnd, signal, com, no, nc, name=None):
        """A one-channel relay module, as the blue boards are built: the relay (``K1``), an NPN (``QK1``, 2N3904)
        switching its coil from the module's VCC, a 1 kilohm base resistor (``RK1``) from ``signal``, and a 1N4148
        (``DK1``) across the coil, on the nets ``K1_coil`` and ``K1_base``. HIGH on ``signal`` throws it. Returns the
        relay. Repath only."""
        k = P.Relay(name or self._auto("K"))
        coil, base = k.name + "_coil", k.name + "_base"
        self.add(k, vcc, coil, com, no, nc)
        self.diode(coil, vcc, name="D" + k.name)
        self.resistor(signal, base, 1000, name="R" + k.name)
        self.npn(coil, base, gnd, name="Q" + k.name)
        return k

    def soil_probe(self, a, b, moisture=0.5, name=None):
        """A soil moisture probe: two prongs whose resistance falls as the soil gets wetter (``moisture``, 0 to 1)."""
        return self.add(P.SoilProbe(name or self._auto("S"), moisture=moisture), a, b)

    def motion_sensor(self, vcc, out, gnd, motion=False, name=None):
        """A PIR motion sensor module (HC-SR501): OUT goes to 3.3 V while ``motion`` is set."""
        return self.add(P.MotionSensor(name or self._auto("PIR"), motion=motion), vcc, out, gnd)

    def sound_sensor(self, vcc, out, gnd, loud=False, low_when_loud=True, name=None):
        """A sound sensor module (LM393): its OUT changes while it hears a sound over its setting (``loud``)."""
        return self.add(P.SoundSensor(name or self._auto("MIC"), loud=loud, low_when_loud=low_when_loud), vcc, out, gnd)

    def inductor(self, a, b, henries, start_amps=0.0, name=None):
        """A coil: steady it is a wire; switched off, its current carries on and forces a spike. Repath only."""
        return self.add(P.Inductor(name or self._auto("L"), henries=henries, start_amps=start_amps), a, b)

    def diode(self, anode, cathode, model="1N4148", name=None):
        """A diode: a 1N4148 for small signals, or a 1N4007 (1 A) across a motor's or a relay's coil."""
        return self.add(_model(P.DIODE_MODELS, model, "diode")(name or self._auto("D")), anode, cathode)

    def battery(self, plus, minus, volts, ohms=0.0, name=None, mah=None):
        return self.add(P.VoltageSource(name or self._auto("B"), volts=volts, ohms=ohms, mah=mah), plus, minus)

    def switch(self, a, b, closed=False, name=None, bounce_ms=0.0, seed=0):
        """A switch; ``bounce_ms`` above 0 makes its contact bounce for that long after each change (FC-S-063)."""
        return self.add(P.Switch(name or self._auto("S"), closed=closed, bounce_ms=bounce_ms, seed=seed), a, b)

    def button(self, a, b, name=None, bounce_ms=0.0, seed=0):
        """A push button: a switch that is closed only while it is held (on the bench, while the mouse holds it).
        ``bounce_ms`` above 0 makes its contact bounce for that long each time it is pressed or let go, as a real
        one's does: 5 is typical (FC-S-063)."""
        return self.add(P.Switch(name or self._auto("BTN"), momentary=True, bounce_ms=bounce_ms, seed=seed), a, b)

    def light_sensor(self, a, b, lux=300.0, name=None):
        return self.add(P.LightSensor(name or self._auto("LDR"), lux=lux), a, b)

    def mpu6050(self, vcc, gnd, sda, scl, pitch=0.0, roll=0.0, ad0=False, name=None):
        """An MPU-6050 motion sensor module (GY-521) at I2C address 0x68 (0x69 with ``ad0``): tilt it with ``pitch``
        and ``roll`` (degrees), turn it with ``part.turn`` (degrees a second about x, y, z). It starts asleep."""
        return self.add(P.MotionSensor6050(name or self._auto("IMU"), pitch=pitch, roll=roll, ad0=ad0),
                        vcc, gnd, sda, scl)

    def oled(self, vcc, gnd, sda, scl, sa0=False, name=None):
        """An SSD1306 OLED display module, 128 by 64 pixels, at I2C address 0x3C (0x3D with ``sa0``). It starts dark;
        ``part.picture()`` and ``part.lit(x, y)`` show what it shows."""
        return self.add(P.OledDisplay(name or self._auto("OLED"), sa0=sa0), vcc, gnd, sda, scl)

    def clock_module(self, vcc, gnd, sda, scl, time="2026-01-01 00:00:00", name=None):
        """A DS3231 real-time clock module at I2C address 0x68, holding ``time`` ("YYYY-MM-DD hh:mm:ss") now. Its
        SDA and SCL go to the board's A4 and A5; read and set it with ``board.i2c_read`` and ``board.i2c_write``."""
        return self.add(P.RealTimeClock(name or self._auto("RTC"), time=time, set_at=self.time), vcc, gnd, sda, scl)

    def lcd_backpack(self, vcc, gnd, sda, scl, address=0x27, contrast=0.85, name=None):
        """A 16x2 LCD with an I2C backpack (a PCF8574) at ``address`` (0x27, or 0x3F for the PCF8574A kind). SDA and
        SCL go to the board's A4 and A5; drive it with ``LiquidCrystal_I2C`` (funground_circuits.liquid_crystal_i2c).
        ``contrast`` is the backpack's trimmer, the share of VCC on the glass."""
        return self.add(P.LcdBackpack(name or self._auto("LCD"), address=address, contrast=contrast),
                        vcc, gnd, sda, scl)

    def dht11(self, vcc, data, gnd, celsius=22.0, humidity=45.0, module=True, name=None):
        """A DHT11 temperature and humidity sensor (``DHT1``, ...), on a module with a 10 kilohm pull-up on DATA
        (``module=False``: the bare sensor). Read it with ``board.dht_read(pin)``; it is powered from now."""
        return self.add(P.HumiditySensor(name or self._auto("DHT"), celsius=celsius, humidity=humidity, module=module,
                                         powered_at=self.time), vcc, data, gnd)

    def slot_sensor(self, vcc, gnd, out, slots=20, turns_per_second=0.0, name=None):
        """A slotted optical sensor module (``U1``, ...) with a wheel of ``slots`` slots turning in it at
        ``turns_per_second`` (with a board, it turns as the board's time goes on). OUT is LOW while the beam gets
        through a slot, HIGH while it is blocked. Count its pulses with ``board.count_pulses(pin)``."""
        return self.add(P.SlotSensor(name or self._auto("U"), slots=slots, turns_per_second=turns_per_second),
                        vcc, gnd, out)

    def line_sensor(self, vcc, gnd, do, ao=None, over="white", trip=0.5, name=None):
        """A line sensor module (``U1``, ...) looking down at the floor: ``over`` is "white" or "black" (or set its
        ``reflectance``, 0 to 1). DO is LOW over white and HIGH over a black line; AO is low over white, high over
        black. ``trip`` is its knob. Leave ``ao`` out if nothing uses it."""
        p = P.LineSensor(name or self._auto("U"), trip=trip)
        p.over = over
        return self.add(p, vcc, gnd, do, ao or p.name + " AO")

    def shift_register(self, vcc, gnd, ser, srclk, rclk, q, oe="GND", srclr=None, q7s=None, name=None):
        """A 74HC595 (``U1``, ...): eight outputs from three pins. ``q`` is the eight nets of Q0 to Q7 (None for one
        left unwired). OE is tied to GND and SRCLR to VCC unless given, as most circuits wire them."""
        name = name or self._auto("U")
        q = list(q) + [None] * (8 - len(q))
        outs = [n if n is not None else "%s.Q%d" % (name, k) for k, n in enumerate(q[:8])]
        return self.add(P.ShiftRegister(name), vcc, gnd, ser, srclk, rclk, oe, srclr or vcc, *outs,
                        q7s or "%s.Q7S" % name)

    def gates(self, chip, vcc, gnd, gates, name=None):
        """A 74HC00 (NAND), 74HC08 (AND), 74HC32 (OR) or 74HC86 (XOR) (``U1``, ...): four gates of two inputs. ``gates``
        is up to four (a, b, y) nets, gate 1 first; a gate left out has its inputs tied to GND, as a real circuit's
        unused gates should, and its output unwired (CIR-14)."""
        name = name or self._auto("U")
        gates = list(gates)
        if len(gates) > 4:
            raise ValueError("a %s has four gates, not %d" % (chip.upper(), len(gates)))
        nets = []
        for k in range(4):
            a, b, y = gates[k] if k < len(gates) else (gnd, gnd, None)
            nets.append((a, b, y or "%s.%dY" % (name, k + 1)))
        ins = [n for a, b, _ in nets for n in (a, b)]
        return self.add(P.GateChip(name, chip=chip), vcc, gnd, *ins, *(y for _, _, y in nets))

    def schmitt(self, vcc, gnd, inverters, name=None):
        """A 74HC14 (``U1``, ...): six inverters with Schmitt-trigger inputs. ``inverters`` is up to six (a, y) nets,
        inverter 1 first; one left out has its input tied to GND and its output unwired (FC-S-063)."""
        name = name or self._auto("U")
        inverters = list(inverters)
        if len(inverters) > 6:
            raise ValueError("a 74HC14 has six inverters, not %d" % len(inverters))
        pairs = [inverters[k] if k < len(inverters) else (gnd, None) for k in range(6)]
        return self.add(P.SchmittInverter(name), vcc, gnd, *(a for a, _ in pairs),
                        *(y or "%s.%dY" % (name, k + 1) for k, (_, y) in enumerate(pairs)))

    def flip_flops(self, vcc, gnd, flops, name=None):
        """A 74HC74 (``U1``, ...): two D flip-flops. ``flops`` is up to two dicts of nets, ``d``, ``cp`` (its clock),
        ``q``, and if wanted ``qn`` (Q̄), ``sd`` (set, LOW to set) and ``rd`` (reset, LOW to reset). Set and reset are
        tied to VCC unless given; a flip-flop left out has D and CP tied to GND (CIR-14)."""
        name = name or self._auto("U")
        flops = list(flops)
        if len(flops) > 2:
            raise ValueError("a 74HC74 has two flip-flops, not %d" % len(flops))
        ins, outs = [], []
        for k in range(2):
            f = dict(flops[k]) if k < len(flops) else {"d": gnd, "cp": gnd}
            unknown = sorted(set(f) - {"d", "cp", "sd", "rd", "q", "qn"})
            if unknown:
                raise ValueError("a 74HC74's flip-flop has no %s: give d, cp, q, qn, sd and rd" % ", ".join(unknown))
            ins += [f["d"], f["cp"], f.get("sd") or vcc, f.get("rd") or vcc]
            outs += [f.get("q") or "%s.%dQ" % (name, k + 1), f.get("qn") or "%s.%dQN" % (name, k + 1)]
        return self.add(P.FlipFlop(name), vcc, gnd, *ins, *outs)

    def counter(self, vcc, gnd, cp, q, mr=None, second=None, name=None):
        """A 74HC393 (``U1``, ...): two 4-bit counters, each counting the falls of its clock. ``q`` is the first's four
        nets, Q0 (the 1s) first, None for one left unwired; ``mr`` its reset (HIGH holds it at 0), tied to GND unless
        given. ``second`` is the other counter's (cp, q, mr), or None to leave it with CP and MR tied to GND (CIR-14)."""
        name = name or self._auto("U")

        def nets(k, cp, q, mr):
            q = list(q) + [None] * (4 - len(q))
            return [cp, mr or gnd], [n or "%s.%dQ%d" % (name, k, b) for b, n in enumerate(q[:4])]

        ins1, outs1 = nets(1, cp, q, mr)
        ins2, outs2 = nets(2, *(second if second else (gnd, [], gnd)))
        return self.add(P.Counter(name), vcc, gnd, *ins1, *ins2, *outs1, *outs2)

    def decoder(self, vcc, gnd, d, segments, le=None, bl=None, lt=None, name=None):
        """A 74HC4511 (``U1``, ...): a number in binary to a seven-segment digit. ``d`` is the four nets of D0 (the
        1s) to D3; ``segments`` the nets of its outputs a to g, a dict or a list of seven (None for one left unwired).
        LE is tied to GND (let the number through) and B̄L and L̄T to VCC (neither blank nor test) unless given
        (CIR-14)."""
        name = name or self._auto("U")
        if len(d) != 4:
            raise ValueError("a 74HC4511 takes four inputs, D0 to D3, not %d" % len(d))
        if isinstance(segments, dict):
            segments = [segments.get(s) for s in "abcdefg"]
        segments = list(segments) + [None] * (7 - len(segments))
        outs = [n or "%s.%s" % (name, s) for s, n in zip("abcdefg", segments)]
        return self.add(P.Decoder(name), vcc, gnd, *d, le or gnd, bl or vcc, lt or vcc, *outs)

    def motor_driver(self, vcc1, vcc2, gnd, en12, a1, a2, y1, y2, en34="GND", a3="GND", a4="GND", y3=None, y4=None,
                     name=None):
        """An L293D (``U1``, ...): VCC1 its logic's 5 V, VCC2 the motors' supply; Y1 and Y2 follow A1 and A2 while EN12
        is HIGH. The second pair's inputs are tied to GND unless given, and its outputs left unwired."""
        name = name or self._auto("U")
        return self.add(P.MotorDriver(name), vcc1, vcc2, gnd, en12, en34, a1, a2, a3, a4, y1, y2,
                        y3 or "%s.Y3" % name, y4 or "%s.Y4" % name)

    def uln2003(self, gnd, com, inputs, outputs, name=None):
        """A ULN2003 (``U1``, ...): ``inputs`` and ``outputs`` are lists of up to seven nets, IN1/OUT1 first. Inputs
        left out are tied to GND, outputs left out are unwired; COM goes to the loads' supply."""
        name = name or self._auto("U")
        ins = list(inputs) + ["GND"] * (7 - len(inputs))
        outs = [n or "%s.OUT%d" % (name, k + 1) for k, n in enumerate(list(outputs) + [None] * (7 - len(outputs)))]
        return self.add(P.DarlingtonArray(name), gnd, com, *ins, *outs)

    def stepper(self, common, a, b, c, d, name=None):
        """A 28BYJ-48 stepper motor (``M1``, ...): its red common wire, then coils A to D (blue, pink, yellow,
        orange), as a ULN2003 board's OUT1 to OUT4 take them. ``part.position`` counts half steps."""
        return self.add(P.Stepper(name or self._auto("M")), common, a, b, c, d)

    def lcd(self, rs, e, data, vss="GND", vdd="5V", vo="GND", rw="GND", backlight=("5V", "GND"), name=None):
        """A 16x2 character LCD (``LCD1``, ...). ``data`` is D4 to D7's nets (4-bit mode, D0 to D3 left unwired) or D0
        to D7's (8-bit). R/W is tied to GND (write only) and VO to GND (full contrast) unless given; give VO a knob's
        wiper to set the contrast. ``backlight`` is (A, K)'s nets, or None for none: a blue LED behind the module's
        100 ohm resistor."""
        name = name or self._auto("LCD")
        data = list(data)
        if len(data) == 4:
            data = ["%s.D%d" % (name, k) for k in range(4)] + data
        if len(data) != 8:
            raise ValueError("data is D4 to D7 (4 nets) or D0 to D7 (8 nets), not %d nets" % len(data))
        lcd = self.add(P.CharacterLcd(name), vss, vdd, vo, rs, rw, e, *data)
        if backlight:
            a, k = backlight
            self.resistor(a, "%s.LED" % name, 100, name="%s R8" % name)
            self.add(P.LED("%s backlight" % name, color="blue",
                           rating=P.Rating(max_current=0.030, source="a 1602 module's backlight (assumed)")),
                     "%s.LED" % name, k)
        return lcd

    def potentiometer(self, a, wiper, b, ohms=10000, turn=0.5, name=None):
        return self.add(P.Potentiometer(name or self._auto("POT"), ohms=ohms, turn=turn), a, wiper, b)

    def capacitor(self, a, b, farads, start_volts=0.0, name=None):
        return self.add(P.Capacitor(name or self._auto("C"), farads=farads, start_volts=start_volts), a, b)

    def npn(self, collector, base, emitter, model="2N3904", name=None):
        """An NPN transistor: a small base current switches a larger one from collector to emitter. ``model``: a
        2N3904 (200 mA), a 2N2222 (600 mA) or a TIP120 Darlington (5 A)."""
        return self.add(_model(P.NPN_MODELS, model, "NPN transistor")(name or self._auto("Q")), collector, base, emitter)

    def nmos(self, drain, gate, source, threshold=2.1, name=None):
        """An N-channel MOSFET (2N7000-like): a gate voltage above ``threshold`` switches drain to source."""
        return self.add(P.NMOS(name or self._auto("M"), threshold=threshold), drain, gate, source)

    def regulator(self, inp, gnd, out, volts=5.0, name=None):
        """A linear regulator (7805-like): holds ``out`` at ``volts`` above ``gnd`` while ``inp`` is high enough."""
        return self.add(P.Regulator(name or self._auto("U"), volts=volts), inp, gnd, out)

    def piezo(self, a, b, farads=20e-9, name=None):
        """A passive piezo buzzer (a 27 mm disc): play it with ``board.tone(pin, hertz)``."""
        return self.add(P.Piezo(name or self._auto("PZ"), farads=farads), a, b)

    def servo(self, plus, gnd, signal, load="moving", angle=90.0, name=None):
        """A hobby servo (SG90-like) as a load: ``load`` is "idle", "moving" or "stalled"; its arm at ``angle``. Turn
        it with ``board.servo_write(pin, degrees)`` (or ``board.servo(pin)``): its arm turns as the board's time
        goes on."""
        return self.add(P.Servo(name or self._auto("SERVO"), load=load, angle=angle), plus, gnd, signal)

    def tmp36(self, vs, out, gnd, celsius=25.0, name=None):
        """A TMP36 temperature sensor: ``out`` is 0.5 V plus 10 mV per degree Celsius."""
        return self.add(P.TMP36(name or self._auto("TEMP"), celsius=celsius), vs, out, gnd)

    def ultrasonic(self, vcc, trig, echo, gnd, distance_cm=100.0, name=None):
        """An HC-SR04 ultrasonic distance sensor; time its echo with ``board.pulse_in(echo)``."""
        return self.add(P.Ultrasonic(name or self._auto("US"), distance_cm=distance_cm), vcc, trig, echo, gnd)

    def i2c_lcd(self, vcc, gnd, sda, scl, address=0x27, pullups=True, name=None):
        """A 16x2 display with an I2C backpack at ``address``; on an Uno, ``sda`` is A4 and ``scl`` A5. A compiled
        sketch drives it (``firmware.run``)."""
        return self.add(P.I2cLcd(name or self._auto("LCD"), address=address, pullups=pullups), vcc, gnd, sda, scl)

    def rotary_encoder(self, vcc, gnd, clk, dt, sw, name=None):
        """A rotary encoder module: VCC, GND, and its CLK (A), DT (B) and SW (push) pins. ``.turn(clicks)`` turns it."""
        return self.add(P.RotaryEncoder(name or self._auto("K")), vcc, gnd, clk, dt, sw)

    def ds18b20(self, vdd, dq, gnd, celsius=22.0, module=False, name=None):
        """A DS18B20 temperature sensor (``T1``, ...). Many can share one DQ wire; it needs a 4.7 kilohm pull-up from DQ
        to VDD (``module=True``: on a breakout board that has one). Read it with ``board.ds18b20_request(pin)`` and
        ``board.ds18b20_read(pin, which)``."""
        return self.add(P.TemperatureProbe(name or self._auto("T"), celsius=celsius, module=module), vdd, dq, gnd)

    def touch_plate(self, plate, gnd="GND", touched=False, name=None):
        """A touch sensor made of foil (``F1``, ...) on net ``plate``: a small capacitor to ``gnd`` that grows when
        touched. Join it to a pin, and that pin to another through a resistor of 1 megohm or more; read it with
        ``board.capacitive_sense(send, receive)``. ``.touched`` puts a finger on it."""
        return self.add(P.TouchPlate(name or self._auto("F"), touched=touched), plate, gnd)

    def pixel_ring(self, vdd, din, gnd="GND", count=16, name=None):
        """A ring of ``count`` WS2812B colour pixels (``RING1``, ...): VDD and GND power it, DIN takes colours from a
        pin (through a resistor of a few hundred ohms, as is usual). Drive it with ``board.neopixel(pin, count)``."""
        return self.add(P.PixelRing(name or self._auto("RING"), count=count), vdd, din, gnd)

    def card_reader(self, sda, sck, mosi, miso, rst, vcc="3V3", gnd="GND", uids="DEADBEEF", name=None):
        """An RC522 card reader module (``RFID1``, ...) on SPI, powered at 3.3 V; ``uids`` the cards it knows (8 hex
        digits each). Drive it with ``rfid.MFRC522(board, ss, rst)``; ``.hold(card)`` puts a card on it."""
        return self.add(P.CardReader(name or self._auto("RFID"), uids=uids), vcc, gnd, sda, sck, mosi, miso, rst)

    def ir_receiver(self, out, vcc="5V", gnd="GND", name=None):
        """An infrared receiver module (``IR1``, ...), a VS1838B: OUT goes LOW for each burst of 38 kHz light. Aim an
        ``infrared.Remote`` at it, and read it with ``board.ir_receiver(pin)``."""
        return self.add(P.IRReceiver(name or self._auto("IR")), out, gnd, vcc)

    def records(self, board=False):
        """Every part's record (``Part.record``); the board's own parts too with ``board=True``."""
        return [p.record() for p in self.parts if board or not getattr(p, "board_part", False)]

    def card(self, board=False):
        """The parts' records as text, for printing: each value, where it came from, and what is not known."""
        return "\n\n".join(str(r) for r in self.records(board))

    def __getitem__(self, name):
        for p in self.parts:
            if p.name == name:
                return p
        raise KeyError(name)

    def remove(self, name):
        part = self[name]
        self.parts.remove(part)
        if part in getattr(self, "watchers", ()):
            self.watchers.remove(part)
        self._x = None
        self.revision += 1

    @property
    def nets(self):
        found = []
        for p in self.parts:
            for n in p.nodes:
                if n not in found:
                    found.append(n)
        return found

    # --- the document -------------------------------------------------------------------------------------------
    def to_dict(self):
        data = {"schema": SCHEMA, "name": self.name,
                "parts": [p.to_dict() for p in self.parts if not getattr(p, "board_part", False)]}
        if self.board is not None:
            data["board"] = self.board.to_dict()
        return data

    @classmethod
    def from_dict(cls, data):
        if data.get("schema") != SCHEMA:
            raise ValueError("not a %s document: %r" % (SCHEMA, data.get("schema")))
        c = cls(data.get("name", "circuit"))
        for d in data["parts"]:
            kind = P.KINDS[d["kind"]]
            part = kind(d["name"], **d.get("params", {}))
            c.add(part, *(d["nodes"][t] for t in kind.terminals))
        if "board" in data:
            from .board import BOARDS                  # here, not at the top: board imports this module
            board = BOARDS.get(data["board"].get("type"))
            if board is None:
                raise ValueError("unknown board %r: known boards are %s" % (data["board"].get("type"),
                                                                            ", ".join(sorted(BOARDS))))
            board.from_dict(c, data["board"])
        return c

    # --- solving --------------------------------------------------------------------------------------------------
    def _check_before_solving(self):
        """Problems that make the equations meaningless, found from the wiring alone."""
        problems = []
        if not any(n in GROUND_NAMES for n in self.nets):
            problems.append(Problem("no_ground", None, "Nothing is joined to GND, so no voltage has a reference."))
        for p in self.parts:
            if isinstance(p, P.VoltageSource) and p.ohms == 0 and self._joined(p.nodes[0], p.nodes[1], without=p):
                problems.append(Problem(
                    "short", p.name, "%s is shorted: its two ends are joined by wire or a closed switch, so an ideal "
                    "source would push an unlimited current. A real battery would get hot and its voltage would "
                    "fall." % p.name))
        return problems

    def _joined(self, a, b, without=None):
        """Are nets a and b joined by (almost) zero-ohm paths: closed switches?"""
        links = {}
        for p in self.parts:
            if p is not without and isinstance(p, P.Switch) and p.conducting:
                x, y = p.nodes
                links.setdefault(x, set()).add(y)
                links.setdefault(y, set()).add(x)
        if a == b or (a in GROUND_NAMES and b in GROUND_NAMES):
            return True
        seen, todo = {a}, [a]
        while todo:
            n = todo.pop()
            for m in links.get(n, ()):
                if m == b or (m in GROUND_NAMES and b in GROUND_NAMES):
                    return True
                if m not in seen:
                    seen.add(m)
                    todo.append(m)
        return False

    def floating_nets(self):
        """Nets with no path for direct current to GND: their voltage is not decided by the circuit."""
        links = {}
        for p in self.parts:
            for a, b in p.dc_paths():
                links.setdefault(a, set()).add(b)
                links.setdefault(b, set()).add(a)
        reached = set()
        todo = [g for g in GROUND_NAMES if g in self.nets]
        reached.update(todo)
        while todo:
            n = todo.pop()
            for m in links.get(n, ()):
                if m not in reached:
                    reached.add(m)
                    todo.append(m)
        return [n for n in self.nets if n not in reached and n not in GROUND_NAMES]

    def solve(self):
        """The steady state (what the meters settle on, with capacitors fully charged or left as they are).

        With a switching pin (PWM) it is the average over one period, as a meter shows it.
        """
        problems = self._check_before_solving()
        if any(p.kind in ("short", "no_ground") for p in problems):
            return Result(self, None, problems)
        try:
            sol = self.engine.steady(self)
        except SolveError as e:
            return Result(self, None, problems + [Problem(e.kind, None, str(e))])
        self.last = Result(self, sol, problems)
        return self._logic(self.last, self.solve)

    def _logic(self, result, again):
        """Let the logic chips (a 74HC595) see this answer: each reads its inputs, and all then act together, so two
        clocked by one pin each use what the other held before. If any output changed, solve again with ``again``,
        until nothing changes. A clock's rise is seen when one answer finds it HIGH after another found it LOW. After
        ``LOGIC_ROUNDS`` solves that all changed something, it stops and says so: a "logic_not_settling" problem."""
        chips = [p for p in self.parts if hasattr(p, "sense")]
        if not chips or self._in_logic or not result.ok:
            return result
        self._in_logic = True
        for p in chips:
            if hasattr(p, "begin"):                    # a 74HC gate chip remembers its states in this settling
                p.begin()
        try:
            if any([p.see(self) for p in chips if hasattr(p, "see")]):   # PWM pins on its inputs: solve with them
                result = again()
            for _ in range(LOGIC_ROUNDS):
                changed = [p.name for p in chips if p.sense(result.solution)]
                for p in chips:
                    p.commit()
                if not changed:
                    return result
                result = again()
            result.problems.append(Problem(
                "logic_not_settling", changed[0],
                "The outputs of %s keep changing: after %d solves in a row they had not settled. An output may be "
                "wired back into one of its own inputs (or another chip's) so that each change causes the next; "
                "the answer shown is where it stopped." % (" and ".join(changed), LOGIC_ROUNDS)))
        finally:
            self._in_logic = False
        return result

    def _native_steady(self):
        sol = self._averaged() if self._switching() else solve(self.parts, None, self._x, self.time, self._junctions)
        self._x = sol.x
        return sol

    def now(self):
        """Solve for this instant without moving time: capacitors hold their charge (a 1 ns step), nothing is kept.

        A switching pin is taken as it is at this instant when capacitors remember the past; without capacitors
        nothing does, and the answer is the average over a period, as for ``solve()``.
        """
        if not any(_remembers(p) for p in self.parts):
            return self.solve()
        problems = self._check_before_solving()
        if any(p.kind in ("short", "no_ground") for p in problems):
            return Result(self, None, problems)
        try:
            sol = self.engine.instant(self)
        except SolveError as e:
            return Result(self, None, problems + [Problem(e.kind, None, str(e))])
        self.last = Result(self, sol, problems)
        return self._logic(self.last, self.now)

    def _native_instant(self):
        for p in self._switching():
            p.forced = p.high_at(self.time)
        sol = solve(self.parts, 1e-9, self._x, self.time, self._junctions)
        self._x = sol.x
        return sol

    def run(self, seconds, step=None):
        """Move the circuit on by ``seconds`` of its own time. Returns the last Result.

        Capacitors charge. With no capacitor it is the same as ``solve()``. The steps are chosen from the circuit
        (short while things change fast, long once they settle; docs/developer/Time_Steps.md). Give ``step`` to force
        equal steps of that size instead. With a switching pin (PWM) the run stops at every edge, and the Result is
        the average over the run, as a meter shows it.
        """
        problems = self._check_before_solving()
        if any(p.kind in ("short", "no_ground") for p in problems):
            return Result(self, None, problems)
        caps = [p for p in self.parts if _remembers(p)]
        if not caps:                                   # nothing remembers the past: one steady state is the answer
            self.time += max(0.0, seconds)
            return self.solve()
        if seconds <= 0:                               # no time passes: the answer for now, and nothing remembered
            return self.now()
        try:
            sol = self.engine.run(self, seconds, step)
        except SolveError as e:
            return Result(self, None, problems + [Problem(e.kind, None, str(e))])
        if sol is None:
            return self.now()
        self.last = Result(self, sol, problems)
        return self._logic(self.last, self.now)

    def _native_run(self, seconds, step):
        """The native engine's ``run``: our own steps (Time_Steps.md) and PWM edges (PWM.md). Returns the Solution for
        the run (an average with a switching pin), or None when no step was taken."""
        caps = [p for p in self.parts if hasattr(p, "accept")]
        switching = self._switching()
        st = self._start_or_continue(caps)
        end = self.time + seconds
        cache = {}                                     # nothing is rewired during one run: reuse the fixed equations
        sol, pieces = None, []
        fixed = step is not None
        if fixed:
            count = max(1, round(seconds / step))
            st["h"] = seconds / count
        while end - self.time > 1e-12 * max(1.0, abs(end)):
            left = end - self.time
            h = min(st["h"], left, MAX_STEP)
            if left - h < 1e-3 * h:                # do not leave a sliver for the last step
                h = left
            edge = min((p.next_edge(self.time) for p in switching), default=None)
            at_edge = edge is not None and edge - self.time <= h * (1 + 1e-9)
            if at_edge:
                h = edge - self.time               # stop exactly at the edge: the pin switches there
            for p in switching:                    # each pin as it is through this step (taken at its middle)
                p.forced = p.high_at(self.time + h / 2)
            method = "trap" if len(st["history"]) > 1 else "be"
            sol = solve(self.parts, h, self._x, self.time + h, self._junctions, cache=cache, method=method)
            volts = [_cap_volts(sol, c) for c in caps]
            ratio = _error_ratio(st["history"], self.time + h, volts) if method == "trap" and not fixed else None
            if ratio is not None and ratio > 1.0 and h > MIN_STEP * 1.001:   # at the floor, accept what it gives
                st["h"] = max(MIN_STEP, h * max(SHRINK, 0.9 * ratio ** (-1 / 3)))   # too big: try again smaller
                continue
            self.time += h
            self._x = sol.x
            for c in caps:
                c.accept(sol)
            if switching:                          # the step's average: its start and end, as trapezoids do
                state = tuple(p.forced for p in switching)
                start = st.get("end")
                if start is not None and start[1] == state:
                    pieces += [(h / 2, start[0]), (h / 2, sol)]
                else:                              # just after an edge: the step is 0.1 µs; its end will do
                    pieces.append((h, sol))
                st["end"] = (sol, state)
            st["steps"] += 1
            if at_edge:                            # the pin switches: a change, as between runs
                st["history"] = [(self.time, volts)]
                for c in caps:
                    c.amps = 0.0
                if not fixed:
                    st["h"] = FIRST_STEP
                continue
            st["history"] = (st["history"] + [(self.time, volts)])[-3:]
            if fixed:
                continue
            if len(st["history"]) == 2:            # just after a change: guess the next step from where it is going
                st["h"] = self._step_after_change(caps, st["history"], h)
            elif h >= st["h"]:                     # a step cut short by the end of the run says nothing new
                grow = 2.0 if ratio is None else min(GROW, 0.9 * max(ratio, 1e-12) ** (-1 / 3))
                st["h"] = min(MAX_STEP, max(MIN_STEP, h * grow))
        st["signature"] = self._signature()
        if sol is None:
            return None
        if pieces:
            total = sum(w for w, _ in pieces)
            sol = AveragedSolution([(w / total, piece) for w, piece in pieces])
        return sol

    def model_note(self, part):
        """What ``part``'s model assumes, as this circuit's engine solves it: the part's own words, unless the engine
        solves that kind differently (engines.NativeEngine.assumptions). The model a learner is told about is the model
        that made the numbers."""
        return getattr(self.engine, "assumptions", {}).get(part.kind, part.assumptions)

    def _switching(self):
        """Parts that switch by themselves as time passes (a pin doing PWM)."""
        return [p for p in self.parts if getattr(p, "duty", None) is not None]

    def _averaged(self, solve_state=None):
        """The steady state averaged over the switching: one solve for each different combination of on and off,
        weighted by how much of the time it holds. Exact when nothing remembers the past.

        ``solve_state(remembered)`` solves one combination (the pins' ``forced`` are set); the native solver's by default.

        Pins at the same frequency start each period together (as one timer drives them), so their combinations come
        from walking one period's edges. Pins at different frequencies (a Nano's timers run at 976.5625 and 490.196 Hz,
        255 : 128) drift past each other, so they are taken as independent: the weights multiply.
        """
        switching = self._switching()
        groups = {}
        for i, p in enumerate(switching):
            groups.setdefault(round(p.hertz, 6), []).append(i)
        weights = {(): 1.0}
        for members in groups.values():
            pins = [switching[i] for i in members]
            period = pins[0].period
            cuts = sorted({0.0, period, *[p.duty * period for p in pins]})
            local = {}
            for a, b in zip(cuts, cuts[1:]):
                state = tuple(p.high_at((a + b) / 2) for p in pins)
                local[state] = local.get(state, 0.0) + (b - a) / period
            weights = {old + tuple(zip(members, state)): w * v for old, w in weights.items()
                       for state, v in local.items()}
        pieces, x = [], {}
        remembered = getattr(self, "_x_by_state", {})
        for combo, weight in weights.items():
            if weight <= 0:
                continue
            state = tuple(high for _, high in sorted(combo))
            for p, high in zip(switching, state):
                p.forced = high
            if solve_state is None:
                sol = solve(self.parts, None, remembered.get(state), self.time, self._junctions)
            else:
                sol = solve_state(remembered.get(state))
            x[state] = sol.x
            pieces.append((weight, sol))
        self._x_by_state = x
        for p in switching:
            p.forced = None
        return AveragedSolution(pieces)

    def _step_after_change(self, caps, history, h):
        """The step after the first tiny one: a tenth of the shortest time constant, estimated as how far each
        capacitor still has to go (to the steady state) over how fast it is moving now. Trapezoidal steps of a tenth
        of a time constant err by about 0.01 % each; the error estimate takes over two steps later."""
        (t0, v0), (t1, v1) = history
        try:
            settled = solve(self.parts, None, self._x, self.time, self._junctions)
        except SolveError:
            return 2.0 * h
        tau = MAX_STEP * 10
        for c, a, b in zip(caps, v0, v1):
            to_go = abs(_cap_volts(settled, c) - b)
            speed = abs(b - a) / (t1 - t0)
            if to_go > ABS_TOL and speed > 0:
                tau = min(tau, to_go / speed)
        return min(MAX_STEP, max(2.0 * h, tau / 10))

    def _signature(self):
        """Everything a learner or a sketch can change: when it differs from the last run's, a step starts afresh."""
        return (self.revision, tuple((p.name, p.nodes, repr(sorted(p.params().items())), p.state(), self._driving(p))
                                     for p in self.parts))

    @staticmethod
    def _driving(p):
        """A logic chip's outputs are its own choice, not its params: what it puts on the circuit now (its resistors),
        so outputs it changes on a solve start a new run instead of the old one going on with the outputs before."""
        return tuple(p.resistors()) if hasattr(p, "commit") and hasattr(p, "resistors") else None

    def _start_or_continue(self, caps):
        """The stepping state, kept between runs while nothing changes; started afresh when anything has changed."""
        st = self._stepping
        if st is None or st["signature"] != self._signature():
            st = self._stepping = {"signature": None, "h": FIRST_STEP, "steps": 0, "end": None,
                                   "history": [(self.time, [c.volts for c in caps])]}
            for c in caps:
                c.amps = 0.0                           # the old current is not the new one: backward Euler first
        return st


DROPOUT_SAG = 0.05     # volts: a regulator whose output is this far below its own is said to have dropped out


def _remembers(p):
    """Whether a part carries something from one moment to the next: a capacitor its charge, a coil its current."""
    return hasattr(p, "accept") or isinstance(p, P.COILS)


def _over_voltage(p, r, circuit):
    """A part pushed past the voltage it breaks down at: now, or in a spike since the circuit last changed (a coil
    switched off). The spike is the simplified model's own number; the words say why a real part never reaches it."""
    rt = p.rating
    steady, peak = abs(r["volts"]), p.peak_volts or 0.0
    if peak > rt.max_volts and peak > steady * 1.01:
        coils = [q.name for q in circuit.parts if isinstance(q, P.COILS)]
        return [Problem("over_voltage", p.name, "%s saw %s across it when the current in %s was cut off. That is what "
                        "this simplified model computes, with nothing in the circuit to stop it: a coil's current "
                        "carries on and forces the voltage up as far as its stored energy takes it. A real %s never "
                        "gets there: at about %s it breaks down (%s), and the coil's energy goes into it instead, "
                        "which can destroy it. A flyback diode across %s gives that current a way round: this is why "
                        "the diode is there." % (p.name, _si(peak, "V"), " and ".join(coils) or "a coil",
                                                 p.model_name or p.kind,
                                                 _si(rt.max_volts, "V"), rt.source, " and ".join(coils) or "the coil"))]
    if steady > rt.max_volts:
        return [Problem("over_voltage", p.name, "%s has %s across it, more than the %s it breaks down at (%s)."
                        % (p.name, _si(steady, "V"), _si(rt.max_volts, "V"), rt.source))]
    return []


def _across_a_load(diode, circuit):
    """Whether a plain diode sits across another part, cathode to the supply side: a flyback diode across a motor's or
    a relay's coil, reverse biased on purpose until the coil is switched off. An LED is never one."""
    if isinstance(diode, P.LED):
        return False
    return _flyback_load(diode, circuit) is not None


def _coil_ends(part):
    """The two nets a part's coil (or its whole body) sits between: a relay's coil ends, else all its ends."""
    return set(part.nodes[:2]) if isinstance(part, P.Relay) else set(part.nodes)


def _flyback_load(diode, circuit):
    """The part a plain diode sits across (see ``_across_a_load``), or None."""
    ends = set(diode.nodes)
    return next((q for q in circuit.parts if q is not diode and _coil_ends(q) == ends), None)


def _model(table, model, what):
    try:
        return table[str(model).upper()]
    except KeyError:
        raise ValueError("there is no %s %r here: choose one of %s" % (what, model, ", ".join(table))) from None


class Problem:
    """Something worth telling the learner, with the kind kept separate from the words."""

    def __init__(self, kind, part, message):
        self.kind, self.part, self.message = kind, part, message

    def __repr__(self):
        return "Problem(%r, %r)" % (self.kind, self.part)

    def __str__(self):
        return self.message


def _si(value, unit):
    """12.2 mA, 4.5 V, 23.2 kΩ, 5 pA: a number with the prefix that keeps it between 1 and 1000, three figures."""
    a = abs(value)
    if a < 1e-12:                                      # below a picoamp or picovolt: rounding, not a reading
        return "0 %s" % unit
    for factor, prefix in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")):
        if a >= factor * 0.9995:
            return "%.3g %s%s" % (value / factor, prefix, unit)
    return "%.3g f%s" % (value / 1e-15, unit)


def _driver(circuit, net):
    """The board's pin on ``net``, or None."""
    return next((q for q in circuit.parts if q.kind == "pin" and q.nodes[0] == net), None)


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(hertz):
    """The nearest note to ``hertz`` (A4 is 440 Hz), as "A4"."""
    midi = round(69 + 12 * math.log2(hertz / 440.0))
    return "%s%d" % (NOTE_NAMES[midi % 12], midi // 12 - 1)


def _explain_piezo(p, circuit, peak):
    nets = set(p.nodes)                        # its own nets, and those one resistor away (a series resistor)
    nets |= {n for q in circuit.parts if isinstance(q, P.Resistor) and nets & set(q.nodes) for n in q.nodes}
    pins = [q for q in (_driver(circuit, n) for n in sorted(nets)) if q is not None and q.duty is not None]
    if not pins:
        return ("%s is still: nothing switches it, so it is silent. Play it with tone(pin, hertz) on the pin it is "
                "joined to." % p.name)
    q = pins[0]
    return ("%s is driven by %s at %s, so it sounds near %s; each edge charges or empties its %s, a spike of up "
            "to %s." % (p.name, q.name, _si(q.hertz, "Hz"), note_name(q.hertz), _si(p.farads, "F"),
                        _si(peak, "A")))


def _explain_servo(p, r, circuit):
    q = _driver(circuit, p.nodes[2])
    angle = P.servo_angle(q)
    told = ("%s's pulses tell it to turn to %d degrees" % (q.name, round(angle)) if angle is not None else
            "nothing sends it servo pulses, so it holds where it is")
    turning = ", turning to %.0f" % p.target if p.moving and p.target is not None else ""
    arm = "Its arm is at %.0f degrees%s." % (p.angle, turning)
    return ("%s is %s: %s. %s It draws %s from its %s supply." % (p.name, p.load, told, arm, _si(r["amps"], "A"),
                                                                 _si(r["volts"], "V")))


def _explain_switch(p, r):
    """A transistor or a MOSFET in words: off, fully on (a closed switch), or in between."""
    on = abs(r["amps"]) >= 1e-6
    if isinstance(p, (P.NPN, P.Darlington)):
        held = "%s into its base (%s across base and emitter)" % (_si(r["base_amps"], "A"), _si(r["base_volts"], "V"))
        if not on:
            return "%s is off: with %s, nothing flows from collector to emitter." % (p.name, held)
        if isinstance(p, P.Darlington) and r["volts"] < r["base_volts"]:   # its first transistor saturated
            return ("%s is switched fully on by %s: %s flows from collector to emitter, and the load, not the "
                    "transistor, sets the current. A Darlington keeps about a base-emitter drop across it even fully "
                    "on (here %s), so it turns %s into heat." % (p.name, held, _si(r["amps"], "A"),
                                                                 _si(r["volts"], "V"), _si(r["watts"], "W")))
        if not isinstance(p, P.Darlington) and r["volts"] < 0.3:
            return ("%s is switched fully on (saturated) by %s: %s flows from collector to emitter with only %s "
                    "across it, so the load, not the transistor, sets the current." % (p.name, held,
                                                                                       _si(r["amps"], "A"),
                                                                                       _si(r["volts"], "V")))
        return ("%s is part-way on: %s lets %s flow from collector to emitter, %d times the base current, with %s "
                "across it." % (p.name, held, _si(r["amps"], "A"), round(r["amps"] / r["base_amps"]),
                                _si(r["volts"], "V")))
    gate = "%s on its gate (its threshold is %s)" % (_si(r["gate_volts"], "V"), _si(p.threshold, "V"))
    if not on:
        return "%s is off: with %s, nothing flows from drain to source." % (p.name, gate)
    return ("%s is on with %s: %s flows from drain to source with %s across it, as if it were %s."
            % (p.name, gate, _si(r["amps"], "A"), _si(r["volts"], "V"), _si(r["volts"] / r["amps"], "Ω")))


class Result:
    """What the solver found, and what it means: voltages, currents, power, problems and explanations."""

    def __init__(self, circuit, solution, problems):
        self.circuit, self.solution = circuit, solution
        self.problems = list(problems)
        self.ok = solution is not None
        if self.ok:
            self.problems += self._diagnose()

    def v(self, net):
        """The voltage at a net, measured from GND."""
        return self.solution.v(net)

    def volts(self, a, b="GND"):
        """A voltmeter between two nets (an ideal one: it draws no current)."""
        return self.solution.v(a) - self.solution.v(b)

    def part(self, name):
        """The volts across, amps through and watts in one part."""
        return P.report(self.circuit[name], self.solution)

    def amps(self, name):
        """An ammeter in series with one part (an ideal one: no resistance of its own)."""
        return self.part(name)["amps"]

    def flow(self, name):
        """Which way the current through one part flows, from which net to which, and how much (instruments.Flow)."""
        return flow(self.circuit[name], self.solution)

    def _diagnose(self):
        found = []
        ends = {}
        for p in self.circuit.parts:
            for t, n in zip(p.terminals, p.nodes):
                ends.setdefault(n, []).append((p, t))
        for n, touching in ends.items():
            if (len(touching) == 1 and n not in GROUND_NAMES and not getattr(touching[0][0], "board_part", False)
                    and touching[0][1] not in getattr(touching[0][0], "outputs_may_be_unused", ())):
                p, t = touching[0]
                if isinstance(p, P.Relay) and t in ("no", "nc"):
                    continue                           # a contact left unused: most projects use only one of the two
                if isinstance(p, P.NMOS) and t == "gate":
                    found.append(Problem("open", p.name, "The gate of %s (net %s) is joined to nothing, so nothing "
                                         "sets its voltage: a real MOSFET left like this turns on or off by itself, "
                                         "from whatever charge it picks up. Join the gate to a pin, with a resistor "
                                         "from it to GND." % (p.name, n)))
                    continue
                found.append(Problem("open", p.name, "The %s end of %s (net %s) is not joined to anything, so no "
                                     "current can flow through %s (an open circuit)." % (t, p.name, n, p.name)))
        floating = set(self.circuit.floating_nets())
        for n in sorted(floating):
            chips = ["%s's %s" % (p.name, t.upper()) for p, t in ends.get(n, ())
                     if isinstance(p, P._LogicChip) and t in p.inputs]
            found.append(Problem("floating", n, "%s is not joined to anything that sets its voltage (an open "
                                                "circuit). A meter there reads whatever it picks up." % n + (
                " It is %s, %s: a real one left like this reads HIGH or LOW by itself, and can change when a hand "
                "comes near. Give the net a resistor to GND (or to 5V), so that it has a level when nothing else "
                "drives it." % (", ".join(chips), "each a logic input" if len(chips) > 1 else "a logic input")
                if chips else "")))
        switching = hasattr(self.solution, "pieces")
        for p in self.circuit.parts:
            r = P.report(p, self.solution)
            if not r:
                continue
            amps, watts = abs(r["amps"]), abs(r["watts"])
            rt = p.rating
            peak = P.peak_amps(p, self.solution) if switching else amps
            if switching and rt.absolute_current and peak > rt.absolute_current >= amps:
                found.append(Problem("over_rating", p.name, "%s carries %s while a switching pin is on (%s on "
                                     "average), more than its absolute maximum of %s (%s). Ratings are for the "
                                     "current at any moment, not the average." % (p.name, _si(peak, "A"),
                                     _si(amps, "A"), _si(rt.absolute_current, "A"), rt.source)))
            elif rt.absolute_current and amps > rt.absolute_current:
                rated = " the %s it is rated for and" % _si(rt.max_current, "A") if rt.max_current else ""
                found.append(Problem("over_rating", p.name, "%s carries %s, more than%s its absolute maximum of %s "
                                     "(%s). A real one would likely be damaged; this model does not show the damage."
                                     % (p.name, _si(amps, "A"), rated, _si(rt.absolute_current, "A"), rt.source)))
            elif rt.max_current and amps > rt.max_current:
                found.append(Problem("over_rating", p.name, "%s carries %s, more than the %s it is rated for (%s)."
                                     % (p.name, _si(amps, "A"), _si(rt.max_current, "A"), rt.source)))
            if rt.max_power and watts > rt.max_power:
                found.append(Problem("over_rating", p.name, "%s turns %s into heat, more than its %s rating (%s)."
                                     % (p.name, _si(watts, "W"), _si(rt.max_power, "W"), rt.source)))
            if (isinstance(p, P.VoltageSource) and p.ohms > 0 and not getattr(p, "board_part", False)
                    and self.circuit._joined(p.nodes[0], p.nodes[1], without=p)):
                found.append(Problem("short", p.name, "%s is shorted: its two ends are joined by wire or a closed "
                                     "switch, so only its own %s limits the current, %s. A real battery would get "
                                     "hot, and its voltage would fall." % (p.name, _si(p.ohms, "Ω"), _si(amps, "A"))))
            if rt.max_volts and not getattr(p, "board_part", False):
                found += _over_voltage(p, r, self.circuit)
            if (isinstance(p, P.Diode) and not isinstance(p, P.Segment) and r["volts"] < -1.0
                    and not (set(p.nodes) & floating)
                    and not _across_a_load(p, self.circuit)):
                found.append(Problem("reversed", p.name, "%s is reverse biased: its cathode is %s above its anode, "
                                     "so only %s flows. %s conducts only from anode (+) to cathode (-)."
                                     % (p.name, _si(-r["volts"], "V"), _si(abs(r["amps"]), "A"),
                                        "An LED" if p.kind == "led" else "A diode")))
            if isinstance(p, P.TMP36) and not P.TMP36_RANGE[0] <= r["supply_volts"] <= P.TMP36_RANGE[1]:
                low = r["supply_volts"] < P.TMP36_RANGE[0]
                found.append(Problem("unpowered" if low else "over_rating", p.name, "%s has %s on its supply; it "
                                     "works from %s to %s (its datasheet). %s" % (
                                         p.name, _si(r["supply_volts"], "V"), _si(P.TMP36_RANGE[0], "V"),
                                         _si(P.TMP36_RANGE[1], "V"),
                                         "A real one would give no useful reading: this model's reading is not "
                                         "what it would give." if low else "A real one would likely be damaged.")))
            if isinstance(p, P.Regulator) and r["in_volts"] > 0 and p.volts - r["volts"] > DROPOUT_SAG:
                found.append(Problem("dropout", p.name, "%s gives only %s, not %s: its input is %s, less than %s "
                                     "above its output (its dropout), so it cannot hold the output up. Give it a "
                                     "higher input." % (p.name, _si(r["volts"], "V"), _si(p.volts, "V"),
                                                        _si(r["in_volts"], "V"), _si(p.dropout, "V"))))
        from . import i2c                              # here: i2c imports this module's Problem
        bus = i2c.bus_problems(self.circuit, self.solution)
        weak = {q.part for q in bus if q.kind == "i2c_weak_pullups"}   # said better there: no pull-up on the bus
        found = [q for q in found if not (q.kind == "floating" and q.part in weak)] + bus
        for p in self.circuit.parts:                   # what a part says about itself (a 3.3 V part's inputs)
            if hasattr(p, "warnings"):
                found += [Problem(kind, p.name, message) for kind, message in p.warnings(self.solution)]
        return found

    def explain(self, name):
        """One or two sentences about a part, made from the numbers in this result."""
        p = self.circuit[name]
        r = P.report(p, self.solution)
        if isinstance(p, P.Resistor):
            text = ("%s (%s) has %s across it, so %s flows through it (I = V / R), turning %s into heat."
                    % (name, _si(p.ohms, "Ω"), _si(r["volts"], "V"), _si(r["amps"], "A"), _si(r["watts"], "W")))
        elif isinstance(p, P.LED):
            text = ("%s drops %s and carries %s: %d%% of its rated current." % (
                name, _si(r["volts"], "V"), _si(r["amps"], "A"), round(100 * p.brightness(self.solution))))
        elif isinstance(p, P.VoltageSource):
            text = "%s gives %s into the circuit at %s." % (name, _si(r["amps"], "A"), _si(r["volts"], "V"))
        elif isinstance(p, P.RealTimeClock):
            moment, weekday = p.now(self.circuit.time)
            sda, scl = p.nodes[2:4]
            text = ("%s, a DS3231 at I2C address 0x68, holds %s (day %d of the week). It is powered with %s and draws "
                    "%s, its pull-ups included." % (name, moment.isoformat(sep=" "), weekday, _si(r["volts"], "V"),
                                                    _si(r["amps"], "A")))
            if (sda, scl) != ("A4", "A5"):
                text += (" Its SDA is on %s and its SCL on %s, so a board cannot reach it: they go to A4 and A5."
                         % (sda, scl))
        elif isinstance(p, P.MotionSensor6050):
            ax, ay, az, _, gx, gy, gz = p.raw()
            if p.asleep:
                text = ("%s, an MPU-6050 at I2C address 0x%02X, is asleep, as it starts: every measurement reads 0 "
                        "until a program writes 0 to its register 0x6B." % (name, p.address))
            else:
                text = ("%s, an MPU-6050 at I2C address 0x%02X, is tilted %g° nose up and %g° right side down, so "
                        "gravity reads %d, %d and %d along its x, y and z axes; it is turning at %g, %g and %g °/s."
                        % (name, p.address, p.pitch, p.roll, ax, ay, az, *p.turn))
            if tuple(p.nodes[2:4]) != ("A4", "A5"):
                text += (" Its SDA is on %s and its SCL on %s, so a board cannot reach it: they go to A4 and A5."
                         % tuple(p.nodes[2:4]))
        elif isinstance(p, P.OledDisplay):
            if p.dark:
                text = "%s, an SSD1306 OLED at I2C address 0x%02X, is dark: %s." % (name, p.address, p.dark)
            else:
                shown = sum(map(sum, p.pixels()))
                text = ("%s, an SSD1306 OLED at I2C address 0x%02X, is on and shows %d of its %d pixels lit."
                        % (name, p.address, shown, P.OLED_WIDTH * P.OLED_HEIGHT))
                if not (p.mirror_x and p.mirror_y):
                    text += (" It is not mirrored both ways (0xA1 and 0xC8), so its picture is %s."
                             % ("upside down" if not (p.mirror_x or p.mirror_y) else "mirrored"))
            if tuple(p.nodes[2:4]) != ("A4", "A5"):
                text += (" Its SDA is on %s and its SCL on %s, so a board cannot reach it: they go to A4 and A5."
                         % tuple(p.nodes[2:4]))
        elif isinstance(p, P.LcdBackpack):
            shade = p.shade(r["volts"])
            text = ("%s, a 16x2 LCD with an I2C backpack at address 0x%02X, has %s on VCC and its backlight %s."
                    % (name, p.address, _si(r["volts"], "V"), "on" if p.backlight else "off"))
            if r["volts"] < p.min_volts:
                text += " That is too little to work: it needs %g V." % p.min_volts
            elif shade < 0.5:
                text += (" Its contrast trimmer gives the glass too little (%s), so nothing shows: turn the trimmer "
                         "on its back." % _si(r["volts"] * p.contrast, "V"))
            elif p.screen().overdriven:
                text += (" Its LCD has not been started (it is in the 1-line mode it powers up in), so the first line "
                         "shows a row of dark boxes: init() or begin() has not run.")
            elif not p.controller.display_on:
                text += " Its display is switched off."
            else:
                shown = [line.rstrip() for line in p.controller.text()]
                text += (" It shows %s." % " and ".join('"%s"' % line for line in shown if line) if any(shown)
                         else " It shows nothing: it has been started but nothing written.")
            if p.controller.ignored:
                text += (" %d instruction%s or character%s arrived while it was still busy and were lost."
                         % (p.controller.ignored, "s" * (p.controller.ignored > 1), "s" * (p.controller.ignored > 1)))
            if tuple(p.nodes[2:4]) != ("A4", "A5"):
                text += (" Its SDA is on %s and its SCL on %s, so a board cannot reach it: they go to A4 and A5."
                         % tuple(p.nodes[2:4]))
        elif isinstance(p, P.HumiditySensor):
            h, _, c, _, _ = p.reading()
            text = ("%s, a DHT11 with DATA on %s, feels %g °C and %g %% humidity, so it would send %d °C and %d %%. It "
                    "is powered with %s and draws %s%s." % (name, p.nodes[1], p.celsius, p.humidity, c, h,
                                                           _si(r["volts"], "V"), _si(r["amps"], "A"),
                                                           ", its pull-up included" if p.module else ""))
            if r["volts"] < p.min_volts:
                text += " That is too little to work: it needs %g V." % p.min_volts
        elif isinstance(p, P.SlotSensor):
            text = ("%s, a slotted optical sensor, has its beam %s, so OUT is %s. Its wheel of %d slots %s."
                    % (name, "blocked" if p.blocked else "getting through a slot", "HIGH" if p.blocked else "LOW",
                       p.slots, ("turns %g times a second%s: %g pulses a second on OUT"
                                 % (abs(p.turns_per_second), " backwards" * (p.turns_per_second < 0), abs(p.rate)))
                       if p.turns_per_second else "is still"))
            if r["volts"] < p.min_volts:
                text += " It has %s on VCC, too little to work: it needs %g V." % (_si(r["volts"], "V"), p.min_volts)
        elif isinstance(p, P.LineSensor):
            text = ("%s, a line sensor, gets %d%% of its light back from the floor, so AO is %d%% of VCC: %s its "
                    "knob's %d%%, so it sees %s and DO is %s."
                    % (name, round(100 * p.reflectance), round(100 * p.share), "under" if p.sees_white else "over",
                       round(100 * p.trip), p.over, "LOW" if p.sees_white else "HIGH"))
            if r["volts"] < p.min_volts:
                text += " It has %s on VCC, too little to work: it needs %g V." % (_si(r["volts"], "V"), p.min_volts)


        elif isinstance(p, P.CharacterLcd):
            lit, unlit = p.contrast()
            screen = p.screen()
            text = "%s, a 16x2 LCD, has %s on VDD" % (name, _si(r["volts"], "V"))
            if not p.powered:
                text += ": too little to work (it needs %g V)." % P.LCD["min_volts"]
            else:
                text += " and VO %s below it: %s." % (
                    _si(p.drive, "V"), "its dots show clearly" + (", and its unlit dots faintly too" if unlit else "")
                    if lit >= 1 else "its dots show only faintly: turn the contrast knob towards GND" if lit > 0
                    else "nothing shows at all: VO is too near VDD, turn the contrast knob towards GND")
                if screen.overdriven:
                    text += (" Its controller has not been started (it is in the 1-line mode it powers up in), so the "
                             "first line %s a row of dark boxes: begin() has not run, or its wiring is wrong."
                             % ("shows" if lit > 0 else "would show, with the contrast right,"))
                elif not p.controller.display_on:
                    text += " Its display is switched off."
                else:
                    shown = [line.rstrip() for line in p.controller.text()]
                    text += " It shows %s." % " and ".join('"%s"' % line for line in shown if line) if any(shown) \
                        else " It shows nothing: it has been started but nothing written."
                if p.controller.ignored:
                    text += (" %d instruction%s or character%s arrived while it was still busy and %s lost: wait "
                             "longer between them." % (p.controller.ignored, "s" * (p.controller.ignored > 1),
                                                     "s" * (p.controller.ignored > 1),
                                                     "were" if p.controller.ignored > 1 else "was"))
        elif isinstance(p, P.ShiftRegister):
            text = ("%s, a 74HC595, holds %s in its shift register" % (name, format(p.shift, "08b")))
            if set(p.outputs) == {"-"}:
                text += (", but its outputs drive nothing: %s." % ("OE is HIGH, so they are let go" if p._levels and
                         p._levels["powered"] else "it has too little on its VCC to work"))
            else:
                text += (" and shows %s on Q7 to Q0 (the last it latched). It puts out %s at VCC and takes %s at "
                         "GND." % (p.outputs, _si(r["source_amps"], "A"), _si(r["sink_amps"], "A")))
        elif isinstance(p, P._LogicChip):
            text = _explain_logic(p, r, name)
        elif isinstance(p, P.MotorDriver):
            outs = p.outputs()
            words = {"H": "HIGH (to VCC2)", "L": "LOW (to GND)", "-": "let go"}
            text = "%s, an L293D, has %s on VCC2." % (name, _si(r["volts"], "V"))
            if not (p._levels and p._levels["powered"]):
                text += " It drives nothing: it needs %g V on both VCC1 and VCC2." % P.L293D["min_volts"]
            else:
                for pair in (0, 2):
                    a, b = outs[pair], outs[pair + 1]
                    y = "Y%d and Y%d" % (pair + 1, pair + 2)
                    en = "EN12" if pair == 0 else "EN34"
                    pwm = p.pwm.get(en.lower())
                    if a == b == "-" and not pwm:
                        how = "are let go (%s is LOW): a motor between them coasts" % en
                    elif pwm:
                        how = ("are switched on %d%% of the time by PWM on %s: a motor between them gets that share"
                               % (round(100 * pwm.duty), en))
                    elif a == b:
                        how = "are both %s: a motor between them is braked" % words[a]
                    else:
                        how = ("are %s and %s: current flows from Y%d to Y%d"
                               % (words[a], words[b], pair + 1 if a == "H" else pair + 2,
                                  pair + 2 if a == "H" else pair + 1))
                    text += " %s %s, carrying %s." % (y, how, _si(max(abs(r["y%d_amps" % (pair + 1)]),
                                                                       abs(r["y%d_amps" % (pair + 2)])), "A"))

        elif isinstance(p, P.DarlingtonArray):
            on = [k + 1 for k, v in enumerate(p.on()) if v]
            text = ("%s, a ULN2003, has %s on, joining %s to GND; the most any one takes is %s."
                    % (name, ("OUT" + ", OUT".join(map(str, on))) if on else "no output",
                       "them" if len(on) > 1 else "it" if on else "nothing", _si(r["amps"], "A")))
        elif isinstance(p, P.Stepper):
            on = "".join(k for k, v in zip("ABCD", p.coils(self.solution)) if v)
            text = ("%s, a 28BYJ-48 stepper, has %s, and has turned %d half steps (%.1f° at its shaft) from where it "
                    "started." % (name, ("coil%s %s on" % ("s" if len(on) > 1 else "", " and ".join(on))) if on
                                  else "no coil on, so it holds nothing", p.position, p.degrees))
            if p.missed:
                text += (" It has missed %d step%s: its coils moved more than two half steps ahead of it, so it lost "
                         "its place. Step more slowly: at least 2 ms between steps." % (p.missed, "s" * (p.missed > 1)))
        elif isinstance(p, P.LightSensor):
            text = ("%s sees %g lux, so its resistance is %s; %s flows through it with %s across it."
                    % (name, p.lux, _si(p.ohms, "Ω"), _si(r["amps"], "A"), _si(r["volts"], "V")))
        elif isinstance(p, P.Potentiometer):
            text = ("%s is turned %d%% of the way; its wiper sits at %s." % (name, round(100 * p.turn),
                                                                            _si(r["wiper_volts"], "V")))
        elif isinstance(p, P.RotaryEncoder):
            a, b = p.contacts
            text = ("%s is %d click%s from where it started (%d changes); A is %s, B is %s, and it is %s."
                    % (name, p.clicks, "" if abs(p.clicks) == 1 else "s", p.steps, "closed" if a else "open",
                       "closed" if b else "open", "pressed" if p.pressed else "not pressed"))
        elif isinstance(p, P.TemperatureProbe):
            text = ("%s, a DS18B20 (address %s) with DQ on %s, feels %g °C; at %d bits a conversion would give %g °C "
                    "(steps of %g °C), and it last converted %g °C. It is powered with %s and draws %s%s."
                    % (name, p.address_text, p.nodes[1], p.celsius, p.bits, p.measure(), p.step, p.converted,
                       _si(r["volts"], "V"), _si(r["amps"], "A"), ", its pull-up included" if p.module else ""))
            if r["volts"] < p.min_volts:
                text += " That is too little to work: it needs %g V." % p.min_volts
        elif isinstance(p, P.TouchPlate):
            text = ("%s, a foil touch plate, is %s: %s to its surroundings (%s of foil and wire%s), with %s on it."
                    % (name, "touched" if p.touched else "not touched", _si(p.farads, "F"), _si(p.plate_farads, "F"),
                       (", %s of body" % _si(p.body_farads, "F")) if p.touched else "", _si(r["volts"], "V")))
        elif isinstance(p, P.PixelRing):
            lit = sum(1 for rgb in p.pixels if any(rgb))
            text = ("%s, a ring of %d colour pixels, has %d lit and draws %s from its supply at %s."
                    % (name, p.count, lit, _si(r["amps"], "A"), _si(r["volts"], "V")))
        elif isinstance(p, P.CardReader):
            card = p.card
            text = ("%s, an RC522 card reader, has %s on it and draws %s at %s."
                    % (name, ("card %s" % card.hex().upper()) if card else "no card", _si(r["amps"], "A"),
                       _si(r["volts"], "V")))
        elif isinstance(p, P.IRReceiver):
            text = ("%s, an infrared receiver, %s: its OUT is at %s; it draws %s."
                    % (name, "is hearing a burst" if p.active else "hears nothing now", _si(r["out_volts"], "V"),
                       _si(r["amps"], "A")))
        elif isinstance(p, P.Switch):
            text = "%s is %s: %s flows through it." % (name, "closed" if p.conducting else "open", _si(r["amps"], "A"))
            if p.bouncing:
                text += (" Its contact is still bouncing: it was %s, and it breaks and makes again before it settles."
                         % ("pressed" if p.closed else "let go"))
        elif isinstance(p, P.SoilProbe):
            text = ("%s is in soil %d%% of the way from dry to standing in water, so its prongs have %s between them; "
                    "%s flows with %s across it. Wetter soil, less resistance."
                    % (name, round(100 * p.moisture), _si(p.ohms, "Ω"), _si(r["amps"], "A"), _si(r["volts"], "V")))
        elif isinstance(p, P.MotionSensor):
            text = ("%s %s, so its OUT is at %s. It is powered with %s and draws %s."
                    % (name, "sees motion" if p.motion else "sees nothing moving", _si(r["out"], "V"),
                       _si(r["volts"], "V"), _si(r["amps"], "A")))
            if p.motion and r["out"] < 3.0:
                text += " That is below the 3 V an Uno needs to read HIGH: something is loading its OUT."
        elif isinstance(p, P.SoundSensor):
            low = p.loud == p.low_when_loud
            text = ("%s %s, so its comparator %s and OUT is at %s. This module's OUT goes %s on a sound; some go the "
                    "other way, so check yours." % (
                        name, "hears a sound over its setting" if p.loud else "hears nothing over its setting",
                        "pulls OUT down" if low else "lets its pull-up hold OUT up", _si(r["out"], "V"),
                        "LOW" if p.low_when_loud else "HIGH"))
        elif isinstance(p, P.Relay):
            held = r["energised"]
            text = ("%s's coil has %s across it and %s in it, so its contacts are %s: COM is joined to %s, carrying "
                    "%s." % (name, _si(r["volts"], "V"), _si(r["amps"], "A"), "thrown" if held else "at rest",
                             "NO" if held else "NC", _si(abs(r["contact_amps"]), "A")))
            if held and r["amps"] * p.ohms < p.pull_in:
                text += (" Its coil's current is below what throws it (%s) but above what lets it go (%s), so it "
                         "stays as it was." % (_si(p.pull_in / p.ohms, "A"), _si(p.drop_out / p.ohms, "A")))
            elif not held and r["amps"] > 1e-6:
                text += (" It needs %s in its coil to throw (%s across %s)." % (
                    _si(p.pull_in / p.ohms, "A"), _si(p.pull_in, "V"), _si(p.ohms, "Ω")))
        elif isinstance(p, P.Motor):
            stall = abs(r["volts"]) / p.ohms
            if p.stalled or abs(r["rpm"]) < 1.0:
                text = ("%s is not turning%s: with no back-EMF, only its %s winding limits the current, so %s flows "
                        "(%s across it). That is what any driver must survive every time it starts."
                        % (name, " (held still)" if p.stalled else "", _si(p.ohms, "Ω"), _si(r["amps"], "A"),
                           _si(r["volts"], "V")))
            else:
                text = ("%s turns at %d rpm. Turning, it makes %s of back-EMF against the %s across it, so only %s "
                        "flows. Held still it would take %s (%s / %s), the current it draws at every start."
                        % (name, round(r["rpm"]), _si(r["back_emf"], "V"), _si(r["volts"], "V"),
                           _si(r["amps"], "A"), _si(stall, "A"), _si(abs(r["volts"]), "V"), _si(p.ohms, "Ω")))
        elif (isinstance(p, P.Diode) and _across_a_load(p, self.circuit) and p.rating.max_current
              and r["amps"] > p.rating.max_current):        # a flyback diode turned round: it shorts its load
            load = _flyback_load(p, self.circuit)
            text = ("%s is across %s the wrong way round for a flyback diode: it conducts whenever %s is on, %s "
                    "through it, so it short-circuits %s. Turn it round, its stripe (cathode) to the + side."
                    % (name, load.name, load.name, _si(r["amps"], "A"), load.name))
        elif isinstance(p, P.Diode) and _across_a_load(p, self.circuit) and r["volts"] < 0:
            load = _flyback_load(p, self.circuit)
            coil = ("%s is a coil, so its current carries on for a moment when it is switched off; " % load.name
                    if isinstance(load, P.COILS) else
                    "If %s were a coil (a motor or a relay), its current would carry on for a moment when switched "
                    "off; " % load.name)
            text = ("%s is across %s, backwards on purpose: with %s across it, it carries almost nothing (%s). %s%s "
                    "gives it a way round, instead of a spike of many volts across the switch."
                    % (name, load.name, _si(-r["volts"], "V"), _si(abs(r["amps"]), "A"), coil, name))
        elif isinstance(p, (P.NPN, P.Darlington, P.NMOS)):
            text = _explain_switch(p, r)
        elif isinstance(p, P.Piezo):
            text = _explain_piezo(p, self.circuit, P.peak_amps(p, self.solution))
        elif isinstance(p, P.Servo):
            text = _explain_servo(p, r, self.circuit)
        elif isinstance(p, P.TMP36):
            text = ("%s is at %g °C, so its output is %s (0.5 V and 10 mV a degree); it draws %s from its %s supply."
                    % (name, p.celsius, _si(r["volts"], "V"), _si(r["amps"], "A"), _si(r["supply_volts"], "V")))
        elif isinstance(p, P.Ultrasonic):
            seen = ("sees something %g cm away" % p.distance_cm if p.distance_cm is not None and
                    P.ULTRASONIC["range_cm"][0] <= p.distance_cm <= P.ULTRASONIC["range_cm"][1] else
                    "sees nothing in its range of 2 to 400 cm")
            text = ("%s %s, so after a trig pulse its echo stays HIGH for %s (58 µs a centimetre: there and back at "
                    "343 m/s). It draws %s from its %s supply." % (name, seen, _si(p.echo_seconds(), "s"),
                                                                   _si(r["amps"], "A"), _si(r["volts"], "V")))
        elif isinstance(p, P.Regulator):
            text = ("%s takes %s at %s and gives %s at %s; the difference, %s, becomes heat in it."
                    % (name, _si(r["in_amps"], "A"), _si(r["in_volts"], "V"), _si(r["amps"], "A"),
                       _si(r["volts"], "V"), _si(r["watts"], "W")))
        else:
            text = "%s: %s across, %s through." % (name, _si(r["volts"], "V"), _si(r["amps"], "A"))
        notes = [str(q) for q in self.problems if q.part == name]
        unknown = unknown_rating_note(p) if not getattr(p, "board_part", False) else ""
        return " ".join([text] + notes + ([unknown] if unknown else []))

    def battery_life(self, name=None):
        """How long a battery lasts at this result's draw: a ``power.BatteryLife`` (``str()`` it to read it)."""
        from .power import battery_life
        return battery_life(self, name)

    def table(self):
        """Every part's volts, amps and watts as a text table, for printing when there is no bench to look at."""
        if not self.ok:
            return "Not solved: " + "; ".join(str(q) for q in self.problems)
        rows = [("part", "kind", "volts", "amps", "watts")]
        for p in self.circuit.parts:
            if getattr(p, "board_part", False) and not p.kind == "pin":
                continue
            r = P.report(p, self.solution)
            rows.append((p.name, p.kind, _si(r["volts"], "V"), _si(r["amps"], "A"), _si(r["watts"], "W")))
        widths = [max(len(row[k]) for row in rows) for k in range(5)]
        lines = ["  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip() for row in rows]
        lines.insert(1, "  ".join("-" * w for w in widths))
        lines += ["! " + str(q) for q in self.problems]
        unrated = [p.name for p in self.circuit.parts if not getattr(p, "board_part", False) and not rating_known(p)]
        if unrated:
            lines.append("? No rating is known for %s, so nothing warns if %s pushed too far."
                         % (", ".join(unrated), "it is" if len(unrated) == 1 else "they are"))
        return "\n".join(lines)

    def assumptions(self):
        """Every simplification behind this result, one line per kind of part, then one per capacitor: its time
        constant, τ = R × C (time_constants.py)."""
        seen = {}
        for p in self.circuit.parts:
            said = self.circuit.model_note(p)
            if said and p.kind not in seen:
                seen[p.kind] = "%s (%s): %s" % (p.kind, p.fidelity, said)
        return list(seen.values()) + ["time constant, " + describe(tc, _si) for tc in self.time_constants()]

    def time_constants(self):
        """Each capacitor's time constant as the circuit stands now: [TimeConstant(capacitor, farads, ohms, seconds,
        left_out)]. See time_constants.py for how R is found."""
        return time_constants(self.circuit, self.solution.time if self.ok else 0.0)


def _cap_volts(sol, cap):
    a, b = cap.nodes
    return (0.0 if a in GROUND_NAMES else sol.v(a)) - (0.0 if b in GROUND_NAMES else sol.v(b))


def _error_ratio(history, t, volts):
    """The trapezoidal step's error estimate over what is allowed (above 1: too big), or None without four points.

    The error of a trapezoidal step of length h is about h³/12 times the third derivative of the voltage; the third
    divided difference of the last four points is about a sixth of that derivative, so the error is h³ · |dd3| / 2.
    """
    if len(history) < 3:
        return None
    points = history[-3:] + [(t, volts)]
    h = t - points[-2][0]
    worst = 0.0
    for k in range(len(volts)):
        ts = [p[0] for p in points]
        vs = [p[1][k] for p in points]
        d1 = [(vs[i + 1] - vs[i]) / (ts[i + 1] - ts[i]) for i in range(3)]
        d2 = [(d1[i + 1] - d1[i]) / (ts[i + 2] - ts[i]) for i in range(2)]
        d3 = (d2[1] - d2[0]) / (ts[3] - ts[0])
        error = h ** 3 * abs(d3) / 2.0
        allowed = REL_TOL * max(abs(vs[-1]), abs(vs[-2])) + ABS_TOL
        worst = max(worst, error / allowed)
    return worst


def _explain_logic(p, r, name):
    """A 74HC gate chip, flip-flop, counter or decoder (CIR-14): what it holds and what its outputs drive."""
    if p._levels is not None and not p._levels["powered"]:
        return ("%s, a %s, has %s on its VCC: too little to work (it needs %g V), so its outputs drive nothing."
                % (name, p.kind.upper() if p.kind != "gates" else p.chip.upper(), _si(r["volts"], "V"),
                   P.HC["min_volts"]))
    bits = lambda outs: "".join(str(p.bit(o)) if p.bit(o) is not None else "-" for o in outs)
    if isinstance(p, P.GateChip):
        rule = {"NAND": "LOW only when both inputs are HIGH", "AND": "HIGH only when both inputs are HIGH",
                "OR": "HIGH when either input is HIGH", "XOR": "HIGH when its inputs differ"}[p.gate]
        text = ("%s, a %s, has four %s gates: each output is %s. Outputs 1Y to 4Y are %s."
                % (name, p.chip.upper(), p.gate, rule, bits(p.outputs)))
    elif isinstance(p, P.SchmittInverter):
        text = ("%s, a 74HC14, has six inverters with Schmitt-trigger inputs: an input goes HIGH above %s and LOW below "
                "%s (on its %s VCC), and keeps its level in between. Outputs 1Y to 6Y are %s."
                % (name, _si(p.thresholds[0] * r["volts"], "V"), _si(p.thresholds[1] * r["volts"], "V"),
                   _si(r["volts"], "V"), bits(p.outputs)))
    elif isinstance(p, P.FlipFlop):
        each = []
        for k in "12":
            q, qn = p.bit(k + "q"), p.bit(k + "qn")
            each.append("flip-flop %s's Q is %d and its Q-bar %d%s" % (
                k, q, qn, " (set and reset both LOW: not a bit at all)" if q == qn == 1 else ""))
        text = "%s, a 74HC74, holds two bits: %s." % (name, "; ".join(each))
    elif isinstance(p, P.Counter):
        text = ("%s, a 74HC393, has counted to %d on its first counter (Q3 to Q0 %s) and %d on its second (%s)."
                % (name, p.count(1), bits(("1q3", "1q2", "1q1", "1q0")), p.count(2),
                   bits(("2q3", "2q2", "2q1", "2q0"))))
    else:
        held = p.number
        lit = p.lit
        shows = ("every segment (lamp test: L-bar-T is LOW)" if lit == "abcdefg" and p._levels and not p._levels["lt"]
                 else "nothing (blanked: B-bar-L is LOW)" if p._levels and not p._levels["bl"]
                 else "nothing: %d is more than 9" % held if held > 9 else "segments %s, a %d" % (lit, held))
        text = "%s, a 74HC4511, holds %d (binary %s) and lights %s." % (name, held, format(held, "04b"), shows)
    flows = [what % _si(r[key], "A") for what, key in (("puts out %s at VCC", "source_amps"),
                                                         ("takes %s at GND", "sink_amps")) if r[key] >= 1e-6]
    return text + (" It %s." % " and ".join(flows) if flows else " Nothing draws current from its outputs.")
