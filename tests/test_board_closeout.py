"""FC-S-029: CIR-11 (the Nano) closed out against the Uno work (FC-S-021). CIR-11 promised that a sketch drives the
pins, PWM dims an LED, and time does not depend on the frame rate. Each is tested for the Nano elsewhere
(test_board.py, test_lesson_sketches.py, test_clock_domain.py); the lesson and frame-rate tests now run on both boards.
These are the PWM promises on the Uno, where its L light adds a buffer that follows pin 13.
"""
import pytest

import funground_circuits as circuits


@pytest.fixture(params=[circuits.Nano, circuits.Uno], ids=["nano", "uno"])
def board(request):
    return request.param(circuits.Circuit("dimming"))


def led_on_pin_9(board):
    board.circuit.resistor("D9", "a", 220)
    board.circuit.led("a", "GND", name="mine")
    return board


@pytest.mark.parametrize("value", [0, 64, 128, 255])
def test_pwm_dims_an_led_by_its_share_of_on_time(board, value):
    led_on_pin_9(board)
    board.write(9, 1)
    on = board.circuit.solve().amps("mine")
    board.analog_write(9, value)
    assert board.circuit.solve().amps("mine") == pytest.approx(on * value / 255, rel=1e-6, abs=1e-12)


def test_the_same_dimming_gives_the_same_current_on_both_boards():
    currents = []
    for make in (circuits.Nano, circuits.Uno):
        b = led_on_pin_9(make(circuits.Circuit("same")))
        b.analog_write(9, 100)
        currents.append(b.circuit.solve().amps("mine"))
    assert currents[0] == pytest.approx(currents[1], rel=1e-9)


def test_on_an_uno_l_follows_pin_13_on_and_off_and_pin_13_cannot_do_pwm():
    # Pin 13 is not a PWM pin on an Uno (nor on a Nano): L follows its level, and analog_write on it is refused in
    # the board's own words.
    c = circuits.Circuit("L")
    uno = circuits.Uno(c)
    uno.write(13, True)
    full = c.solve().amps("L")
    assert full > 1e-3
    uno.write(13, False)
    assert c.solve().amps("L") < 1e-9
    with pytest.raises(ValueError, match="cannot do PWM on an Uno"):
        uno.analog_write(13, 128)


def test_a_sketch_driving_the_pins_frame_by_frame_does_not_depend_on_the_frame_rate():
    """A draw()-style loop that toggles pin 9 by the circuit's own time, run at 30 and at 144 frames a second, leaves
    the capacitor at the same voltage: time comes from the circuit, never from counting frames."""
    def run(fps):
        c = circuits.Circuit("blink")
        uno = circuits.Uno(c)
        c.resistor("D9", "A0", 10_000)
        c.capacitor("A0", "GND", 100e-6)
        frames = round(3.0 * fps)
        for _ in range(frames):
            uno.write(9, int(c.time // 0.5) % 2 == 0)        # on for 0.5 s, off for 0.5 s, by circuit time
            c.run(1 / fps)
        return c.time, c.solve().v("A0")
    t30, v30 = run(30)
    t144, v144 = run(144)
    assert t30 == pytest.approx(3.0) and t144 == pytest.approx(3.0)
    assert v30 == pytest.approx(v144, abs=0.05)              # 1 % of 5 V: the toggles land within one frame
