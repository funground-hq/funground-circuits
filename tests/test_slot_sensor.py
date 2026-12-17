"""FC-S-050 (CIR-5): a slotted optical sensor and the board's pulse counter (attachInterrupt on pins 2 and 3).

A module of this kind (FC-03, HC-020K) gives OUT HIGH while its beam is blocked and LOW while it gets through; with a
20-slot wheel, OUT goes LOW 20 times a turn. An ATmega328P has external interrupts on pins 2 and 3 only.
"""
from __future__ import annotations

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.circuit import Circuit


def wheel(**kw):
    c = Circuit("slot")
    uno = circuits.Uno(c, onboard_led=False)
    c.slot_sensor("5V", "GND", "D2", name="U1", **kw)
    return c, uno, c["U1"]


def test_out_is_high_when_blocked_and_low_when_the_beam_gets_through():
    c, uno, s = wheel()
    assert s.blocked and uno.digital_read(2) == 1
    s.blocked = False
    assert uno.digital_read(2) == 0 and uno.volts("D2") < 0.1
    assert "getting through a slot, so OUT is LOW" in uno.now().explain("U1")


def test_it_counts_every_pulse_however_fast():
    c, uno, s = wheel(turns_per_second=5)                          # 100 pulses a second
    uno.count_pulses(2)
    for _ in range(50):
        uno.advance(0.02)
    assert uno.pulses(2) == 100
    s.turns_per_second = 50                                        # 1000 a second
    uno.advance(0.5)
    assert uno.pulses(2) == 600


def test_polling_in_step_with_the_wheel_sees_nothing():
    c, uno, s = wheel(turns_per_second=5)
    last, polled = uno.digital_read(2), 0
    for _ in range(50):                                            # 50 reads a second, of 100 pulses a second
        uno.advance(0.02)
        level = uno.digital_read(2)
        polled += last == 1 and level == 0
        last = level
    assert polled == 0


def test_rising_change_and_backwards():
    c, uno, s = wheel(turns_per_second=1)
    uno.count_pulses(2, "CHANGE")
    uno.advance(1.0)
    assert uno.pulses(2) == 40
    uno.count_pulses(2, "RISING")
    s.turns_per_second = -1
    uno.advance(1.0)
    assert uno.pulses(2) == 20


def test_a_wheel_moved_by_hand_and_a_flag_through_the_slot_count():
    c, uno, s = wheel()
    uno.count_pulses(2)
    for _ in range(3):
        s.blocked = False
        uno.now()
        s.blocked = True
        uno.now()
    assert uno.pulses(2) == 3


def test_only_pins_2_and_3_can_count():
    c, uno, s = wheel()
    try:
        uno.count_pulses(4)
    except ValueError as e:
        assert "only pins 2 and 3 have an interrupt" in str(e)
    else:
        raise AssertionError("pin 4 counted")
    try:
        uno.pulses(3)
    except ValueError as e:
        assert "call count_pulses" in str(e)
    else:
        raise AssertionError("pin 3 was not counting")


def test_unpowered_it_makes_no_pulses():
    c = Circuit("slot")
    uno = circuits.Uno(c, onboard_led=False)
    c.battery("B", "GND", 2.0, name="BAT1")
    c.slot_sensor("B", "GND", "D2", turns_per_second=5, name="U1")
    uno.count_pulses(2)
    uno.advance(1.0)
    assert uno.pulses(2) == 0 and "too little to work" in uno.now().explain("U1")


def test_its_record_and_document():
    c, uno, s = wheel(slots=12, turns_per_second=2.5)
    assert s.record().untraced() == []
    assert s.to_dict() == {"kind": "slot_sensor", "name": "U1", "nodes": {"vcc": "5V", "gnd": "GND", "out": "D2"},
                           "params": {"slots": 12, "turns_per_second": 2.5, "phase": 0.75}}
    assert P.KINDS["slot_sensor"] is P.SlotSensor
    assert "turns 2.5 times a second: 30 pulses a second" in uno.now().explain("U1")


def test_a_flag_moved_just_before_time_moves_on_is_counted_and_stop_returns_the_count():
    c = circuits.Circuit("flag")
    uno = circuits.Uno(c, onboard_led=False)
    s = c.slot_sensor("5V", "GND", "D2", name="U1")
    uno.count_pulses(2, "CHANGE")
    for blocked in (False, True, False):
        s.blocked = blocked
        uno.advance(0.01)                       # no read in between: advance must still see each change
    assert uno.stop_counting(2) == 3
    assert uno.stop_counting(2) == 0
