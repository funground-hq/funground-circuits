"""Every example runs: the console one prints, and each bench sketch draws frames with no window (needs funground)."""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

import pytest

from funground_circuits.engines import chosen

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
BENCH = sorted(p for p in EXAMPLES.glob("0*.py") if p.name not in ("01_first_circuit.py",
                                                                  "08_board_lesson_simulated.py"))
BENCH += [EXAMPLES / "ladder" / "night_light_fade.py"]          # the learner ladder's one drawn sketch (FC-S-020)
BENCH += [EXAMPLES / "15_smoothing_pwm.py"]                     # lesson 14: an RC filter, a scope time base (FC-S-028)
BENCH += [EXAMPLES / "36_rotary_encoder.py"]                    # a rotary encoder (FC-S-054)
BENCH += [EXAMPLES / "37_two_thermometers.py"]                  # two DS18B20s on one wire (FC-S-055)
BENCH += [EXAMPLES / "38_touch_lamp.py"]                        # a foil touch plate (FC-S-056)
BENCH += [EXAMPLES / "39_four_digit_display.py"]               # a multiplexed display (FC-S-058)
BENCH += [EXAMPLES / "40_pixel_ring.py"]                        # a WS2812B ring (FC-S-059)
BENCH += [EXAMPLES / "41_card_lock.py"]                         # an RC522 and a servo (FC-S-060)
BENCH += [EXAMPLES / "42_ir_lamp.py"]                           # an infrared receiver and remote (FC-S-061)


def test_first_circuit_prints_explanations(capsys):
    runpy.run_path(str(EXAMPLES / "01_first_circuit.py"))
    out = capsys.readouterr().out
    assert "14.4 mA" in out and "rated" in out


def test_transistor_switches_print_what_each_does_to_the_pin(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("transistors are solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "18_transistor_switches.py"))
    out = capsys.readouterr().out
    assert "pin D9 gives 54.45 mA" in out and "more than the 20 mA" in out
    assert "pin D9 gives 4.11 mA" in out and "fully on (saturated)" in out
    assert "pin D9 gives 0.50 mA" in out and "part-way on" in out and "becomes heat" in out


def test_project_parts_example_reads_points_and_warns(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("the servo and the TMP36 are solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "19_project_parts.py"))
    out = capsys.readouterr().out
    assert "A0 reads 153" in out and "near A5" in out and "500 mA" in out


def test_distance_example_measures_and_shows_the_mistakes(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("the HC-SR04 is solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "20_distance.py"))
    out = capsys.readouterr().out
    assert "the sketch says 42.2 cm" in out and "lasts 38000 µs" in out and "pulse_in gives 0" in out


def test_big_loads_example_switches_a_lamp_and_explains_the_diode(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("transistors are solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "22_big_loads.py"))
    out = capsys.readouterr().out
    assert "941 mA flows" in out and "backwards on purpose" in out and "Pin D9 gives 3.6 mA" in out
    assert "more than its 2 W rating" in out and "more than the 600 mA" in out


def test_the_motor_example_starts_stalls_and_kicks(capsys):
    if chosen() == "native":
        return                                         # the motor is solved by the repath engine only
    runpy.run_path(str(EXAMPLES / "23_motor.py"))
    out = capsys.readouterr().out
    assert "after  1000 ms:  9652 rpm, 0.13 A" in out and "the current it draws at every start" in out
    assert "A real TIP120 never gets there: at about 60 V" in out
    assert "Q1's collector reached 6.8 V." in out


def test_the_modules_example_runs_a_fan_a_light_and_a_probe(capsys):
    if chosen() == "native":
        return                                         # the relay is solved by the repath engine only
    runpy.run_path(str(EXAMPLES / "24_modules.py"))
    out = capsys.readouterr().out
    assert "3 ms after motion:           PIR 1  relay off" in out          # its coil still charging
    assert "half a second of motion:     PIR 1  relay on" in out
    assert "3 ms after it stops:         PIR 0  relay on" in out           # held by the current its diode keeps going
    assert "30 ms later:                 PIR 0  relay off" in out
    assert "LED on" in out.split("after a clap:")[1].splitlines()[0]
    assert "A0 reads   28  (water it)" in out and "A0 reads  682" in out


def test_hello_lcd_example_shows_the_screen_and_the_three_mistakes(capsys):
    if os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("the chip and the display are solved by the repath engine only")
    runpy.run_path(str(EXAMPLES / "21_hello_lcd.py"))
    out = capsys.readouterr().out
    assert "|Hello, world!   |" in out and "|funground 1602  |" in out
    assert "nothing on the bus answered (LCD1 at 0x3F)" in out and "they are swapped" in out
    assert "together 1.18 kΩ" in out


@pytest.mark.parametrize("path", BENCH, ids=lambda p: p.name)
def test_bench_examples_draw(path):
    funground = pytest.importorskip("funground")
    if path.name == "41_card_lock.py" and os.environ.get("FUNGROUND_CIRCUITS_ENGINE") == "native":
        pytest.skip("its servo (#26's, FC-S-035) is solved by the repath engine only")
    from funground import api

    os.environ["FUNGROUND_HEADLESS"] = "1"
    namespace = {"__name__": "__sketch__", "__file__": str(path)}
    original = funground.run
    funground.run = lambda **_: api.active_sketch().run_namespace(namespace, fps=1000, max_frames=20)
    try:
        exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), namespace)
    finally:
        funground.run = original
    bench = namespace["bench"]
    assert bench.result is not None and bench.result.ok
    sys.modules.pop("serial", None)


def test_find_the_fault_example_answers_one_case_and_saves_the_log(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(EXAMPLES / "17_find_the_fault.py"))
    out = capsys.readouterr().out
    assert "Right: LED1, backwards." in out and "me: 1 of 3 cases found and explained" in out
    assert (tmp_path / "find_the_fault.json").exists()


def test_battery_life_example_prints_hours_days_and_problems(capsys):
    runpy.run_path(str(EXAMPLES / "16_battery_life.py"))
    out = capsys.readouterr().out
    assert "lasts about 29.6 hours" in out and "lasts about 5.71 days" in out
    assert "capacity is not known" in out and "! B1 is shorted" in out and "No rating is known for B1" in out


def test_the_clock_example_reads_sets_and_rolls_over(capsys):
    runpy.run_path(str(EXAMPLES / "25_clock.py"))
    out = capsys.readouterr().out
    assert "raw registers 0 to 6: ['0x55', '0x59', '0x23', '0x01', '0x31', '0x12', '0x26']" in out
    assert "10 s later:      Fri 2027-01-01 00:00:05" in out and "90 s later:      Wed 2026-06-17 07:31:30" in out
    assert "nothing answers at address 0x57 (a NACK)" in out


def test_the_tilt_example_wakes_the_sensor_and_gets_its_angles_back(capsys):
    runpy.run_path(str(EXAMPLES / "26_tilt.py"))
    out = capsys.readouterr().out
    assert "who am I: ['0x68']" in out and "asleep, it reads: (0, 0, 0)" in out
    assert "tilted pitch   20 roll  -60 -> reads x  -5604 y -13333 z   7698 -> roll  -60.0 pitch   20.0" in out
    assert "'90.0 deg/s'" in out and "temperature: 25.00 C" in out


def test_the_oled_example_writes_words_and_a_bar(capsys):
    runpy.run_path(str(EXAMPLES / "27_oled.py"))
    out = capsys.readouterr().out
    assert "as it starts, it is dark: its display is off" in out and "pixels of noise lit" in out
    assert "#...#.#####.#.....#......###." + "." * 99 in out                          # the top row of HELLO
    assert "#" * 63 + "." * 65 in out                                                # a bar half way: A0 reads 511
    assert "is on and shows 535 of its 8192 pixels lit" in out


def test_the_i2c_lcd_clock_example_scans_finds_and_shows_the_time(capsys):
    """FC-S-053: a DS3231 and an LCD backpack on one bus; the scanner, a wrong address, then the clock."""
    runpy.run_path(str(EXAMPLES / "35_lcd_i2c_clock.py"))
    out = capsys.readouterr().out
    assert "1. I2C scanner: found 0x27, 0x68" in out
    assert "acknowledged False: nothing answers at address 0x3F (a NACK)" in out
    assert "3. init() and the first line took 1065 ms of the board's time" in out
    assert "  |Clock on I2C    |\n  |09:30:04        |" in out
    assert "It draws 21.5 mA with its backlight on." in out


def test_the_weather_example_waits_reads_and_checks(capsys):
    runpy.run_path(str(EXAMPLES / "28_weather.py"))
    out = capsys.readouterr().out
    assert "straight after power: no answer: DHT1 was powered only 0.00 s ago" in out
    assert "a second later:       bytes [45, 0, 22, 0, 67] -> 22 C, 45 % humidity, checksum good" in out
    assert "needs 1 s between readings" in out and "bytes [72, 0, 31, 0, 103]" in out


def test_wheel_speed_counts_what_polling_misses(capsys):
    """FC-S-050: the interrupt counts every slot; slow polling sees none or a few (aliasing)."""
    runpy.run_path(str(EXAMPLES / "32_wheel_speed.py"))
    out = capsys.readouterr().out
    assert "turning 5.0 turns/s: interrupt counted 100 pulses ->   5.0 turns/s,  300 RPM" in out
    assert "polling   50 times a second saw   0 of 100 pulses" in out
    assert "polling   70 times a second saw  30 of 100 pulses" in out
    assert "polling 1000 times a second saw 100 of 100 pulses" in out
    assert "100 pulses a second on OUT" in out


def test_line_follower_stays_on_the_line_only_when_it_steers(capsys):
    """FC-S-051: two line sensors either side of the tape; steering keeps the line between them."""
    runpy.run_path(str(EXAMPLES / "33_line_follower.py"))
    out = capsys.readouterr().out
    assert "white paper reflects  80%: A0 reads 113" in out and "black tape  reflects   5%: A0 reads 682" in out
    assert "  looks with the line lost: 0\n" in out and "  looks with the line lost: 52\n" in out
    assert "so it sees white and DO is LOW" in out


def test_the_shift_register_example_latches_and_counts(capsys):
    runpy.run_path(str(EXAMPLES / "29_shift_register.py"))
    out = capsys.readouterr().out
    assert "shifted, not latched:  ...##...  shift register holds 10110001" in out
    assert "latched:               #.##...#" in out and "count 5: .....#.#" in out
    assert "all eight: ########" in out and "puts out 23.8 mA at VCC" in out


def test_the_motor_driver_example_runs_both_ways_and_at_a_share(capsys):
    runpy.run_path(str(EXAMPLES / "30_motor_driver.py"))
    out = capsys.readouterr().out
    assert "forward (1A H, 2A L)    +7.38 V across the motor,   369 mA  FWD" in out
    assert "reverse (1A L, 2A H)    -7.38 V across the motor,   369 mA  REV" in out
    assert "coast (EN L)            +0.00 V" in out and "forward, EN at 128/255  +3.70 V" in out


def test_the_stepper_example_turns_by_half_steps_and_misses_when_rushed(capsys):
    runpy.run_path(str(EXAMPLES / "31_stepper.py"))
    out = capsys.readouterr().out
    assert "8 half steps, 2 ms apart:      8 half steps, shaft at 0.703°, missed 0" in out
    assert "512 half steps, shaft at 45.0° (an eighth of a turn)" in out and "256 half steps, shaft at 22.5°" in out
    assert "64 more with no delay:      moved 1, missed 24" in out


def test_the_lcd_example_shows_text_and_the_three_classic_faults(capsys):
    """FC-S-052: LiquidCrystal on six pins; the contrast knob, a missing begin(), and sending too fast."""
    runpy.run_path(str(EXAMPLES / "34_lcd.py"))
    out = capsys.readouterr().out
    assert "1. Working: begin() took 62 ms of the board's time; all of it took 69 ms." in out
    assert "  |Temp: 21.5?C    |\n  |I ? Arduino     |" in out
    assert "nothing shows at all: VO is too near VDD" in out
    assert "Its controller has not been started" in out
    assert "4. No waits after begin(): 8 of 9 instructions and characters were lost." in out


def test_the_gates_example_prints_four_truth_tables_and_the_floating_input(capsys):
    """CIR-14, lesson 40: AND, OR, XOR, NAND and a NOT from a NAND; a half adder; an input with no resistor."""
    runpy.run_path(str(EXAMPLES / "43_logic_gates.py"))
    out = capsys.readouterr().out
    assert " 0 0 |  0    0    0    1   |   1" in out and " 1 1 |  1    1    0    0   |   0" in out
    assert "  1 + 1 = 10" in out and "LED and drops 1.94 V and carries 2.97 mA" in out
    assert "B is not joined to anything" in out and "each a logic input" in out


def test_the_memory_bit_example_holds_races_and_flips(capsys):
    """CIR-14, lesson 41: a NAND latch remembers; both let go is a race; a D flip-flop takes D at the rise."""
    runpy.run_path(str(EXAMPLES / "44_memory_bit.py"))
    out = capsys.readouterr().out
    assert "SET let go (it remembers):       Q 1  Q-bar 0  LED on" in out
    assert "both held (not a bit at all):    Q 1  Q-bar 1  LED on" in out
    assert "D goes to 1, no rise:    Q 0" in out and "clock rises:             Q 1   (now it takes the 1)" in out
    assert "after each of 8 rises: 1 0 1 0 1 0 1 0" in out


def test_the_counter_example_counts_in_binary_wraps_and_reaches_200(capsys):
    """CIR-14, lesson 42: a 74HC393 on four LEDs, then both its counters chained."""
    runpy.run_path(str(EXAMPLES / "45_counter.py"))
    out = capsys.readouterr().out
    assert "pin 2 rises:   ....  count 0 (a rise does nothing)" in out and "pulse 15:      ####  count 15" in out
    assert "pulse 16:      ....  count  0" in out and "together 11001000 = 200" in out


def test_the_number_display_example_counts_0_to_9_on_one_digit(capsys):
    """CIR-14, lesson 43: counter, decoder and digit; an AND gate resets at 10; lamp test."""
    runpy.run_path(str(EXAMPLES / "46_number_display.py"))
    out = capsys.readouterr().out
    assert "0     1     2     3     4     5     6     7     8     9     0     1     2" in out
    assert "11    12    13    14    15    0     1     2" in out
    assert "holds 2 (binary 0010) and lights segments abdeg, a 2" in out
    assert "lights every segment (lamp test: L-bar-T is LOW)" in out


def test_the_debounce_example_shows_the_bounce_and_counts_44_then_5(capsys):
    """FC-S-063, lesson 44: a bouncing button on a counter, then through an RC and a 74HC14."""
    runpy.run_path(str(EXAMPLES / "47_debounce.py"))
    out = capsys.readouterr().out
    assert "five presses, the button straight on the counter: it counted 44" in out
    assert "five presses through the RC and the 74HC14: it counted 5" in out
    assert "‾‾‾‾‾‾‾‾------_____" in out and "goes HIGH above 2.65 V and LOW below 1.55 V" in out
