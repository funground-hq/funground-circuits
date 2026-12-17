"""FC-S-061 (IR): a VS1838B infrared receiver, a kit remote that sends NEC codes, and an IRremote-style decoder on
the board."""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import infrared as ir
from funground_circuits import parts as P


def lamp(vcc="5V"):
    """The example's wiring: the receiver's OUT on pin 2."""
    c = circuits.Circuit("ir")
    uno = circuits.Uno(c)
    rx = c.ir_receiver("D2", vcc=vcc, name="receiver")
    uno.sync()
    remote = ir.Remote().aim(rx)
    return c, uno, rx, remote, uno.ir_receiver(2)


def listen(uno, reader, seconds, step=0.004):
    """Move the board on in frames of ``step``, decoding and resuming as a sketch would; what was heard."""
    heard = []
    for _ in range(round(seconds / step)):
        uno.advance(step)
        if reader.decode():
            heard.append(reader.decoded)
            reader.resume()
    return heard


# --- the NEC code, by its timings ------------------------------------------------------------------------------------

def test_an_nec_code_is_a_leader_32_bits_and_a_stop_mark():
    code = ir.nec_code(0x00, 0x1C)
    assert code[:2] == [(9e-3, True), (4.5e-3, False)] and code[-1] == (562.5e-6, True)
    assert len(code) == 2 + 64 + 1
    spaces = [s for s, mark in code[2:-1] if not mark]
    bits = [1 if s > 1e-3 else 0 for s in spaces]
    word = sum(b << i for i, b in enumerate(bits))                 # least significant bit first
    assert word == 0x00 | 0xFF << 8 | 0x1C << 16 | 0xE3 << 24       # address, ~address, command, ~command
    assert sum(s for s, _ in code) == pytest.approx(9e-3 + 4.5e-3 + 16 * 1.125e-3 + 16 * 2.25e-3 + 562.5e-6)


def test_a_repeat_code_and_bad_numbers():
    assert ir.repeat_code() == [(9e-3, True), (2.25e-3, False), (562.5e-6, True)]
    with pytest.raises(ValueError):
        ir.nec_code(0, 0x100)
    with pytest.raises(ValueError):
        ir.nec_code(0x10000, 0)


# --- the receiver, in the circuit ------------------------------------------------------------------------------------

def test_the_receiver_s_out_is_low_during_a_burst_and_high_between():
    c, uno, rx, remote, reader = lamp()
    start = remote.press("1")
    uno.advance(start + 0.004)                                     # inside the 9 ms leader mark
    assert rx.active and uno.digital_read(2) == 0 and uno.volts("D2") < 0.1
    uno.advance(0.0075)                                            # 11.5 ms: in the 4.5 ms space
    assert not rx.active and uno.digital_read(2) == 1 and uno.volts("D2") > 4.9
    assert rx.hearing()


def test_a_press_is_decoded_as_its_address_and_command():
    c, uno, rx, remote, reader = lamp()
    remote.press("5")
    heard = listen(uno, reader, 0.15)
    assert [(d.protocol, d.address, d.command, d.repeat) for d in heard] == [("NEC", 0x00, 0x1C, False)]
    assert len(heard[0].raw) == 67 and heard[0].raw[:2] == [180, 90]   # 50 µs ticks, as IRremote counts them


def test_a_code_is_not_whole_until_5_ms_of_high_follow_it():
    c, uno, rx, remote, reader = lamp()
    remote.press("2")
    uno.advance(remote.busy_until() + 0.001)
    assert not reader.decode()
    uno.advance(0.005)
    assert reader.decode() and reader.decoded.command == 0x18


def test_holding_a_button_sends_repeat_codes_every_108_ms():
    c, uno, rx, remote, reader = lamp()
    remote.press("VOL+", hold=0.35)
    heard = listen(uno, reader, 0.5)
    assert [d.repeat for d in heard] == [False, True, True, True]
    assert {d.command for d in heard} == {0x46}
    starts = sorted({a for a, b in rx.bursts if b - a > 8e-3})     # the leaders
    assert [round(b - a, 6) for a, b in zip(starts, starts[1:])] == [0.108] * 3


def test_presses_queue_one_after_another_and_an_extended_address_is_kept():
    c, uno, rx, remote, reader = lamp()
    remote.address = 0x1234                                        # 16 bits: no inverse
    for button in ("1", "2", "3"):
        remote.press(button)
    heard = listen(uno, reader, 0.4)
    assert [(d.address, d.command) for d in heard] == [(0x1234, 0x0C), (0x1234, 0x18), (0x1234, 0x5E)]


def test_a_code_arriving_before_resume_is_missed():
    c, uno, rx, remote, reader = lamp()
    remote.press("1")
    remote.press("2")
    uno.advance(0.3)
    assert reader.decode() and reader.decoded.command == 0x0C
    uno.advance(0.1)
    assert not reader.decode()                                     # not resumed: nothing more
    reader.resume()
    uno.advance(0.1)
    assert not reader.decode()                                     # "2" came while it was not listening


def test_a_repeat_with_nothing_before_it_and_a_broken_code_are_unknown():
    c, uno, rx, remote, reader = lamp()
    rx.bursts += ir.bursts(ir.repeat_code(), 0.01)
    assert listen(uno, reader, 0.05)[0].protocol == "UNKNOWN"
    code = ir.nec_code(0, 0x0C)
    code[40] = (code[40][0] * 2, False)                            # a space twice too long
    rx.bursts += ir.bursts(code, uno.circuit.time + 0.01)
    heard = listen(uno, reader, 0.1)
    assert heard[0].protocol == "UNKNOWN" and "UNKNOWN" in str(heard[0])


# --- what stops it being heard ---------------------------------------------------------------------------------------

def test_a_strong_pull_down_on_out_is_refused():
    c, uno, rx, remote, reader = lamp()
    c.resistor("D2", "GND", 10000)                                 # against its own 30 kilohms: about 1.25 V
    remote.press("1")
    assert listen(uno, reader, 0.15) == []
    assert "under the 3.0 V the board reads as HIGH" in reader.problem


def test_no_supply_hears_nothing():
    c, uno, rx, remote, reader = lamp(vcc="nowhere")
    remote.press("1")
    assert listen(uno, reader, 0.15) == [] and "under the 2.7 V" in reader.problem


def test_on_3v3_it_still_works_and_its_out_reads_high():
    c, uno, rx, remote, reader = lamp(vcc="3V3")
    remote.press("9")
    assert [d.command for d in listen(uno, reader, 0.15)] == [0x4A] and reader.problem is None


def test_out_through_a_series_resistor_is_found_and_a_wrong_pin_is_named():
    c = circuits.Circuit()
    uno = circuits.Uno(c)
    rx = c.ir_receiver("o")
    c.resistor("o", "D4", 1000)
    remote = ir.Remote().aim(rx)
    remote.press("3")
    assert [d.command for d in listen(uno, uno.ir_receiver(4), 0.15)] == [0x5E]
    other = uno.ir_receiver(5)
    assert not other.decode() and other.problem == "no infrared receiver has its OUT on D5"


def test_the_remote_refuses_unknown_buttons_and_aiming_at_other_parts():
    c, uno, rx, remote, reader = lamp()
    with pytest.raises(ValueError, match="no 'X' button"):
        remote.press("X")
    with pytest.raises(TypeError):
        ir.Remote().aim(c.resistor("D3", "GND", 1000))
    with pytest.raises(RuntimeError):
        ir.Remote().press("1")


# --- the part's record, the document, the explanation, the bench -----------------------------------------------------

def test_its_record_is_traced_and_its_explanation_says_what_it_hears():
    c, uno, rx, remote, reader = lamp()
    assert rx.record().untraced() == []
    assert P.KINDS["vs1838b"] is P.IRReceiver
    text = uno.result.explain("receiver")
    assert "hears nothing now" in text and "1.5 mA" in text


def test_the_document_keeps_the_receiver():
    c, uno, rx, remote, reader = lamp()
    again = circuits.Circuit.from_dict(c.to_dict())
    assert isinstance(again["receiver"], P.IRReceiver) and again["receiver"].nodes == rx.nodes


def test_the_bench_labels_the_receiver_and_a_click_presses_the_next_button():
    pytest.importorskip("funground")
    from funground_circuits import bench as B            # drawn by the example, in test_examples
    c, uno, rx, remote, reader = lamp()
    assert B._value_label(rx) == "nothing sent yet" and B._kind_label(rx) == "infrared receiver"
    assert remote.press_next() == "POWER" and remote.press_next() == "VOL+"
    assert B._value_label(rx) == "last sent: VOL+"
    remote.press("9")
    assert remote.press_next() == "POWER"                # round again after the last button
