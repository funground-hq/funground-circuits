"""FC-S-060 (SPI): an RC522 card reader at register level, driven over SPI by a port of the Arduino MFRC522 library,
and a servo that turns in the circuit's own time. Together, a card lock."""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits import rfid
from funground_circuits.engines import chosen

# The servo is #26's (FC-S-035), with FC-S-060's motion folded in: Repath solves it, the native engine refuses it.
repath = pytest.mark.skipif(chosen() == "native", reason="the servo is solved by the repath engine")


def lock(divider=True, uids="DEADBEEF 12345678"):
    """The example's wiring: each 5 V line to the reader through 1 kilohm over 2 kilohms (or straight, if not)."""
    c = circuits.Circuit("lock")
    uno = circuits.Uno(c)
    nets = {}
    for pin, net in ((10, "sda"), (13, "sck"), (11, "mosi"), (9, "rst")):
        if divider:
            c.resistor("D%d" % pin, net, 1000)
            c.resistor(net, "GND", 2000)
            nets[net] = net
        else:
            nets[net] = "D%d" % pin
    reader = c.card_reader(nets["sda"], nets["sck"], nets["mosi"], "D12", nets["rst"], uids=uids)
    m = rfid.MFRC522(uno, ss=10, rst=9)
    m.pcd_init()
    return c, uno, reader, m


# --- the card's side, by the standard -------------------------------------------------------------------------------

def test_crc_a_and_bcc_are_the_standard_s():
    assert rfid.crc_a(b"\x50\x00") == bytes([0x57, 0xCD])          # HLTA's, as ISO/IEC 14443-3 gives it
    assert rfid.crc_a(b"\x93\x70\xDE\xAD\xBE\xEF\x22") == rfid.crc_a(bytes([0x93, 0x70, 0xDE, 0xAD, 0xBE, 0xEF, 0x22]))
    assert rfid.bcc(bytes.fromhex("DEADBEEF")) == 0xDE ^ 0xAD ^ 0xBE ^ 0xEF == 0x22


def test_a_card_answers_reqa_anticollision_select_and_goes_quiet_after_hlta():
    card = rfid.Card(bytes.fromhex("12345678"))
    assert card.hear(bytes([rfid.REQA]), 7) == bytes([0x04, 0x00]) and card.state == "READY"
    assert card.hear(bytes([0x93, 0x20]), 0) == bytes.fromhex("12345678") + bytes([0x08])   # UID and BCC
    select = bytes([0x93, 0x70]) + bytes.fromhex("1234567808")
    answer = card.hear(select + rfid.crc_a(select), 0)
    assert answer[0] == 0x08 and card.state == "ACTIVE"              # SAK 08: a MIFARE Classic 1K
    assert card.hear(bytes([0x50, 0x00, 0x57, 0xCD]), 0) is None and card.state == "HALT"
    assert card.hear(bytes([rfid.REQA]), 7) is None                 # REQA does not wake a halted card
    assert card.hear(bytes([rfid.WUPA]), 7) == bytes([0x04, 0x00])  # WUPA does


# --- the chip, through the library -----------------------------------------------------------------------------------

def test_the_chip_answers_its_version_over_spi():
    c, uno, reader, m = lock()
    assert m.version() == 0x92 and uno.spi_problem is None


def test_no_card_waits_for_the_chip_s_timer_25_ms():
    c, uno, reader, m = lock()
    start = c.time
    assert not m.picc_is_new_card_present()
    assert 0.025 <= c.time - start <= 0.027                          # TPrescaler 0xA9, TReload 0x3E8: 25 ms


def test_a_card_is_found_read_and_halted_and_another_after_it():
    c, uno, reader, m = lock()
    reader.hold("DEADBEEF")
    start = c.time
    assert m.picc_is_new_card_present() and m.picc_read_card_serial()
    assert m.uid == bytes.fromhex("DEADBEEF") and m.sak == 0x08
    assert c.time - start < 0.005                                    # a few milliseconds, not the timer's 25
    assert m.picc_halt_a() == rfid.StatusCode.OK
    assert not m.picc_is_new_card_present()                         # halted: quiet while it stays on
    reader.hold(1)
    assert m.picc_is_new_card_present() and m.picc_read_card_serial() and m.uid.hex() == "12345678"
    reader.hold(None)
    reader.hold(1)                                                   # taken away and held again: it answers
    assert m.picc_is_new_card_present()


def test_the_chip_s_crc_matches_the_standard():
    c, uno, reader, m = lock()
    status, crc = m.pcd_calculate_crc(b"\x50\x00")
    assert status == rfid.StatusCode.OK and crc == bytes([0x57, 0xCD])


def test_a_soft_reset_brings_back_the_reset_values():
    c, uno, reader, m = lock()
    m.pcd_write_register(rfid.T_PRESCALER, 0x12)
    m.pcd_reset()
    assert m.pcd_read_register(rfid.T_PRESCALER) == 0x00 and m.version() == 0x92


def test_with_rst_low_the_chip_is_powered_down_and_says_nothing():
    c, uno, reader, m = lock()
    uno.write(9, 0)
    assert m.version() == 0 and "RST is LOW" in uno.spi_problem
    uno.write(9, 1)
    assert m.version() == 0x92


# --- the wiring and the voltages ----------------------------------------------------------------------------------------

def test_five_volt_lines_straight_into_the_reader_are_over_its_inputs_limit():
    c, uno, reader, m = lock(divider=False)
    assert m.version() == 0x92                                      # it still answers (for now)
    said = [q.message for q in uno.result.problems if q.part == "RFID1"]
    assert {s.split("'s ")[1].split(" ")[0] for s in said} == {"SDA", "SCK", "MOSI", "RST"}
    assert all("more than its VCC + 0.5 V" in s for s in said)


def test_with_dividers_nothing_is_over_and_the_lines_still_read_high():
    c, uno, reader, m = lock(divider=True)
    assert [q for q in uno.result.problems if q.part == "RFID1"] == []
    assert reader.high_seen["SCK"] == pytest.approx(5 * 2 / 3, abs=0.05)   # 3.3 V: over 0.7 x VCC


def test_a_divider_too_low_is_refused_and_nothing_answers():
    c, uno, reader, m = lock(divider=False)
    c.remove("RFID1")
    c.resistor("D13", "sck", 1000)
    c.resistor("sck", "GND", 470)                                   # 1.6 V: under 0.7 x 3.3 V
    c.card_reader("D10", "sck", "D11", "D12", "D9")
    assert m.version() == 0 and "cannot read it" in uno.spi_problem


def test_a_reader_on_five_volts_is_over_its_supply_limit_and_one_unwired_is_said():
    c, uno, reader, m = lock(divider=False)
    c.remove("RFID1")
    c.card_reader("D10", "D13", "D11", "D12", "D9", vcc="5V")
    assert any("more than the 3.6 V" in q.message for q in uno.result.problems)
    assert "no card reader has its SDA (chip select) on D8" in (uno.spi_transfer(8, b"\x00\x00") and uno.spi_problem)


def test_a_reader_unpowered_answers_nothing():
    c, uno, reader, m = lock()
    c.remove("RFID1")
    c.card_reader("sda", "sck", "mosi", "D12", "rst", vcc="A0")    # A0: an input, nothing on it
    assert m.version() == 0 and "under the 2.5 V" in uno.spi_problem


# --- the servo ---------------------------------------------------------------------------------------------------------

@repath
def test_a_servo_turns_at_its_own_speed_and_draws_more_while_it_turns():
    c = circuits.Circuit()
    uno = circuits.Uno(c)
    s = c.servo("5V", "GND", "D3", angle=0)
    out = uno.servo(3)
    out.write(90)
    assert out.microseconds == pytest.approx(544 + 1856 / 2) and out.read() == 90
    uno.advance(0.1)
    assert s.angle == pytest.approx(60) and s.moving
    assert s.load == "moving" and uno.result.amps("SERVO1") == pytest.approx(0.25, rel=0.01)
    uno.advance(0.1)
    assert s.angle == pytest.approx(90)
    uno.advance(0.1)
    assert not s.moving and s.load == "idle" and uno.result.amps("SERVO1") == pytest.approx(0.01, rel=0.01)


@repath
def test_a_servo_without_pulses_or_power_stays_where_it_is():
    c = circuits.Circuit()
    uno = circuits.Uno(c)
    s = c.servo("5V", "GND", "D3", angle=30)
    uno.advance(0.5)
    assert s.angle == 30                                            # no pulses
    weak = c.servo("3V3", "GND", "D5", angle=30)
    uno.servo(5).write(150)
    uno.advance(0.5)
    assert weak.angle == 30                                         # 3.3 V: under the 4 V it turns at
    out = uno.servo(3)
    out.write(2400)                                                 # 544 and over: microseconds
    out.detach()
    uno.advance(0.5)
    assert s.angle == 30


def test_the_parts_come_back_from_a_document_and_explain_themselves():
    c, uno, reader, m = lock()
    reader.hold(0)
    again = circuits.Circuit.from_dict(c.to_dict())
    assert again["RFID1"].card == bytes.fromhex("DEADBEEF")
    assert uno.result.explain("RFID1").startswith("RFID1, an RC522 card reader, has card DEADBEEF on it and draws 26")


@repath
def test_the_servo_comes_back_from_a_document_and_explains_its_arm():
    c, uno, reader, m = lock()
    c.servo("5V", "GND", "D3", angle=45, name="bolt")
    again = circuits.Circuit.from_dict(c.to_dict())
    assert again["bolt"].angle == 45 and again["bolt"] in again.watchers
    assert "Its arm is at 45 degrees." in uno.result.explain("bolt")


def test_the_bench_cycles_the_cards_with_a_click(monkeypatch):
    monkeypatch.setenv("FUNGROUND_HEADLESS", "1")
    pytest.importorskip("funground")
    from funground_circuits.bench import _kind_label, _value_label
    c, uno, reader, m = lock()
    bench = circuits.Bench(uno)
    assert reader in bench.cards()
    assert (_kind_label(reader), _value_label(reader)) == ("RC522 card reader", "no card")
    reader.hold(1)
    assert _value_label(reader) == "card 12345678"
    assert _value_label(P.Servo("S", load="idle", angle=12.4)) == "SG90 · idle · arm 12°"
