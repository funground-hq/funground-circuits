"""FC-S-047 (CIR-5): a 74HC595 shift register, driven by the board's pins and its shift_out.

Its behaviour is the 74HC595 datasheet's function table: a rise of SRCLK shifts SER into Q0's place; a rise of RCLK
copies the shift register to the outputs; OE HIGH lets the outputs go; SRCLR LOW empties the shift register; Q7S is
the shift register's last bit. Its absolute maximum through VCC or GND is 70 mA.
"""
from __future__ import annotations

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit

DATA, CLOCK, LATCH = 11, 12, 8


def chip(leds=True, **kw):
    c = Circuit("595")
    uno = circuits.Uno(c, onboard_led=False)
    c.shift_register("5V", "GND", "D11", "D12", "D8", ["q%d" % k for k in range(8)], name="U1", **kw)
    if leds:
        for k in range(8):
            c.resistor("q%d" % k, "l%d" % k, 1000, name="R%d" % k)
            c.led("l%d" % k, "GND", name="LED%d" % k)
    uno.write(CLOCK, 0)
    uno.write(LATCH, 0)
    return c, uno, c["U1"]


def send(uno, value, bit_order="MSBFIRST"):
    uno.shift_out(DATA, CLOCK, value, bit_order)
    uno.write(LATCH, 1)
    uno.write(LATCH, 0)


def lit(c, uno):
    return "".join("1" if uno.volts("q%d" % k) > 2.5 else "0" for k in range(7, -1, -1))


def test_bits_wait_in_the_shift_register_until_the_latch():
    c, uno, sr = chip()
    before = sr.outputs
    uno.shift_out(DATA, CLOCK, 0b10110001)
    assert format(sr.shift, "08b") == "10110001" and sr.outputs == before    # nothing shows yet
    uno.write(LATCH, 1)
    assert sr.outputs == "10110001" == lit(c, uno)


def test_lsb_first_sends_the_bits_the_other_way_round():
    c, uno, sr = chip()
    send(uno, 0b00000011, "LSBFIRST")
    assert sr.outputs == "11000000"


def test_one_clock_rise_moves_every_bit_along_one_place():
    c, uno, sr = chip()
    send(uno, 0b00000001)
    uno.write(DATA, 0)
    uno.write(CLOCK, 1)
    uno.write(CLOCK, 0)
    uno.write(LATCH, 1)
    assert sr.outputs == "00000010"


def test_output_enable_high_lets_the_outputs_go():
    c, uno, sr = chip(oe="D9")
    uno.write(9, 0)
    send(uno, 0xFF)
    assert lit(c, uno) == "11111111"
    uno.write(9, 1)
    assert sr.outputs == "--------" and lit(c, uno) == "00000000"
    assert "OE is HIGH" in uno.now().explain("U1")


def test_clear_empties_the_shift_register():
    c, uno, sr = chip(srclr="D10")
    uno.write(10, 1)
    uno.shift_out(DATA, CLOCK, 0xAA)
    uno.write(10, 0)
    assert sr.shift == 0
    uno.write(LATCH, 1)
    assert sr.outputs == "00000000"


def test_two_chained_chips_take_sixteen_bits():
    c = Circuit("two")
    uno = circuits.Uno(c, onboard_led=False)
    c.shift_register("5V", "GND", "D11", "D12", "D8", [], q7s="chain", name="U1")
    c.shift_register("5V", "GND", "chain", "D12", "D8", [], name="U2")
    uno.write(CLOCK, 0)
    uno.write(LATCH, 0)
    uno.shift_out(DATA, CLOCK, 0xA5)                                   # the first byte ends in the second chip
    uno.shift_out(DATA, CLOCK, 0x3C)
    uno.write(LATCH, 1)
    assert (c["U2"].outputs, c["U1"].outputs) == ("10100101", "00111100")


def test_eight_leds_at_once_are_too_much_for_it():
    c = Circuit("595")
    uno = circuits.Uno(c, onboard_led=False)
    c.shift_register("5V", "GND", "D11", "D12", "D8", ["q%d" % k for k in range(8)], name="U1")
    for k in range(8):
        c.resistor("q%d" % k, "l%d" % k, 220, name="R%d" % k)
        c.led("l%d" % k, "GND", name="LED%d" % k)
    uno.write(CLOCK, 0)
    uno.write(LATCH, 0)
    send(uno, 0xFF)
    r = uno.now()
    assert P.report(c["U1"], r.solution)["amps"] > 0.070
    assert any(q.kind == "over_rating" and q.part == "U1" and "70 mA" in str(q) for q in r.problems)


def test_unwired_outputs_are_not_a_problem_but_a_floating_input_is():
    c, uno, sr = chip(leds=False)
    assert not [q for q in uno.now().problems if q.part == "U1"]
    c2 = Circuit("595")
    circuits.Uno(c2, onboard_led=False)
    c2.shift_register("5V", "GND", "D11", "D12", "nowhere", [], name="U1")
    assert any(q.kind == "floating" and q.part == "nowhere" for q in c2.solve().problems)


def test_without_power_it_does_nothing():
    c = Circuit("595")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("B", "GND", 1.5, name="BAT1")
    c.shift_register("B", "GND", "D11", "D12", "D8", [], name="U1")
    uno.write(LATCH, 0)
    assert c["U1"].outputs == "--------" and "too little on its VCC" in uno.now().explain("U1")


def test_its_record_and_document():
    c, uno, sr = chip()
    assert sr.record().untraced() == []
    d = sr.to_dict()
    assert d["kind"] == "74hc595" and d["nodes"]["oe"] == "GND" and d["nodes"]["srclr"] == "5V"
    assert P.KINDS["74hc595"] is P.ShiftRegister
    fresh, again, other = P.ShiftRegister("U1"), P.ShiftRegister("U1"), P.ShiftRegister("U2")
    assert (fresh.shift, fresh.storage) == (again.shift, again.storage)     # power-up: the same pattern each run
    assert (fresh.shift, fresh.storage) != (other.shift, other.storage)     # and another for another name


def test_an_output_wired_back_to_its_own_enable_never_settles_and_says_so():
    """Q0 to OE, with a pull-down: Q0 HIGH lets the outputs go, so Q0 falls, so they drive again, so Q0 rises..."""
    from funground_circuits.circuit import LOGIC_ROUNDS
    c = Circuit("loop")
    uno = circuits.Uno(c, onboard_led=False)
    c.shift_register("5V", "GND", "D11", "D12", "D8", ["q0"], oe="q0", name="U1")
    c.resistor("q0", "GND", 10000, name="R1")
    uno.write(CLOCK, 0)
    uno.write(LATCH, 0)
    assert not [q for q in uno.now().problems if q.kind == "logic_not_settling"]
    send(uno, 0b00000001)                                            # Q0 HIGH: the loop starts
    r = uno.now()
    found = [q for q in r.problems if q.kind == "logic_not_settling"]
    assert len(found) == 1 and found[0].part == "U1"
    assert "keep changing" in str(found[0]) and "%d solves" % LOGIC_ROUNDS in str(found[0])


def test_outputs_it_changes_reach_a_circuit_with_a_capacitor():
    """A capacitor keeps the engine's run going between solves; the chip's new outputs must start a new one, or the
    circuit goes on solving with the outputs from before (found by the integration check, #45)."""
    c, uno, sr = chip(leds=False)
    c.resistor("q0", "x", 1000, name="R1")
    c.capacitor("x", "GND", 1e-6, name="C1")                       # an RC on Q0: 1 ms
    for value in (1, 0, 1):
        uno.write(LATCH, 0)
        uno.shift_out(DATA, CLOCK, value, "MSBFIRST")
        uno.write(LATCH, 1)                                         # left HIGH, as most sketches end
        uno.advance(0.02)
        assert sr.outputs[-1] == str(value)
        assert abs(uno.volts("x") - 5.0 * value) < 0.05
