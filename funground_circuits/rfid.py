"""An MFRC522 card reader chip at register level, the cards it talks to, and a port of the Arduino library that
drives it (FC-S-060, SPI).

::

    board ──SPI──▶ MFRC522 registers ──13.56 MHz radio──▶ card (MIFARE Classic, a 4-byte UID)
          bytes:   CommandReg, FIFODataReg, ...           REQA → ATQA, anticollision → UID, SELECT → SAK, HLTA

The board speaks to the chip a byte at a time on SPI (``board.spi_transfer``): the first byte names a register and
whether it is read or written, the rest carry the data. A program never talks to a card itself: it puts bytes in the
chip's FIFO, tells the chip to Transceive, and polls its interrupt register until the card's answer is in the FIFO,
or the chip's timer runs out because no card answered. ``MFRC522`` below does exactly that, as the Arduino library
(MFRC522 by Miguel Balboa) does; ``Chip`` is the other side, and answers as an MFRC522 would.

Each card here is a MIFARE Classic 1K: ATQA 04 00, SAK 08, a 4-byte UID. Reading its blocks needs MIFARE
authentication, which is not modelled; an access-control project reads only the UID, as this does.
"""
from __future__ import annotations

# --- the chip's registers (MFRC522 datasheet, section 9) ------------------------------------------------------------
COMMAND, COM_IEN, DIV_IEN, COM_IRQ, DIV_IRQ, ERROR, STATUS1, STATUS2 = 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08
FIFO_DATA, FIFO_LEVEL, CONTROL, BIT_FRAMING, COLL = 0x09, 0x0A, 0x0C, 0x0D, 0x0E
MODE, TX_MODE, RX_MODE, TX_CONTROL, TX_ASK = 0x11, 0x12, 0x13, 0x14, 0x15
CRC_RESULT_H, CRC_RESULT_L, MOD_WIDTH = 0x21, 0x22, 0x24
T_MODE, T_PRESCALER, T_RELOAD_H, T_RELOAD_L = 0x2A, 0x2B, 0x2C, 0x2D
VERSION = 0x37

# Commands (CommandReg) and the bits of ComIrqReg and DivIrqReg.
IDLE, CALC_CRC, TRANSCEIVE, SOFT_RESET = 0x00, 0x03, 0x0C, 0x0F
TX_IRQ, RX_IRQ, IDLE_IRQ, ERR_IRQ, TIMER_IRQ = 0x40, 0x20, 0x10, 0x02, 0x01
CRC_IRQ = 0x04

# Card commands (ISO/IEC 14443-3) and a MIFARE Classic 1K's answers.
REQA, WUPA, SEL_CL1, HLTA = 0x26, 0x52, 0x93, 0x50
ATQA, SAK = bytes([0x04, 0x00]), 0x08

TIMING = {
    "spi_byte_seconds": 2e-6,     # the library's 4 MHz SPI clock: 8 bits in 2 µs
    "rf_bit_seconds": 128 / 13.56e6,   # datasheet: 106 kbit/s, 128 cycles of the 13.56 MHz carrier a bit
    "frame_delay_seconds": 91e-6,      # ISO/IEC 14443-3: a card answers about 1236 carrier cycles after it hears
    "crystal_hertz": 13.56e6,          # datasheet: the clock the timer counts
    "version": 0x92,                   # datasheet: VersionReg of an MFRC522 version 2.0
}

_RESET = {COMMAND: 0x20, COM_IEN: 0x80, COM_IRQ: 0x14, DIV_IRQ: 0x00, MODE: 0x3F, TX_CONTROL: 0x80, TX_ASK: 0x00,
          MOD_WIDTH: 0x26, T_MODE: 0x00, T_PRESCALER: 0x00, T_RELOAD_H: 0x00, T_RELOAD_L: 0x00,
          CRC_RESULT_H: 0xFF, CRC_RESULT_L: 0xFF, VERSION: TIMING["version"]}


def crc_a(data):
    """ISO/IEC 14443-3's CRC_A of ``data``, as the two bytes sent after it, low first.

    crc_a(b"\\x50\\x00") is 57 CD: the end of a HLTA."""
    crc = 0x6363
    for byte in data:
        byte ^= crc & 0xFF
        byte = (byte ^ (byte << 4)) & 0xFF
        crc = ((crc >> 8) ^ (byte << 8) ^ (byte << 3) ^ (byte >> 4)) & 0xFFFF
    return bytes([crc & 0xFF, crc >> 8])


def bcc(uid):
    """The check byte after a UID in the anticollision answer: every UID byte XORed together."""
    out = 0
    for byte in uid:
        out ^= byte
    return out


class Card:
    """A MIFARE Classic card's state machine (ISO/IEC 14443-3): IDLE, READY, ACTIVE, HALT."""

    def __init__(self, uid):
        self.uid, self.state = bytes(uid), "IDLE"

    def hear(self, data, bits):
        """The card's answer to ``data`` (``bits`` of it valid in the last byte; 0 means all 8), or None (silent)."""
        if bits == 7 and len(data) == 1 and data[0] in (REQA, WUPA):
            if self.state == "IDLE" or (data[0] == WUPA and self.state == "HALT"):
                self.state = "READY"
                return ATQA
            return None
        if bits:
            return None
        if self.state == "READY" and data == bytes([SEL_CL1, 0x20]):
            return self.uid + bytes([bcc(self.uid)])
        if (self.state == "READY" and len(data) == 9 and data[:2] == bytes([SEL_CL1, 0x70])
                and data[2:7] == self.uid + bytes([bcc(self.uid)]) and data[7:] == crc_a(data[:7])):
            self.state = "ACTIVE"
            return bytes([SAK]) + crc_a(bytes([SAK]))
        if (self.state == "ACTIVE" and len(data) == 4 and data[:2] == bytes([HLTA, 0x00])
                and data[2:] == crc_a(data[:2])):
            self.state = "HALT"
            return None
        if self.state in ("READY", "ACTIVE"):
            self.state = "IDLE"                          # anything it does not understand sends it back to IDLE
        return None


class Chip:
    """An MFRC522's registers, FIFO, CRC unit and timer, answering SPI bytes. Owned by a ``parts.CardReader``."""

    def __init__(self, reader):
        self.reader = reader
        self.miso_level = None                           # None: MISO let go (the chip is not chosen)
        self.card = None
        self._card_key = None
        self.reset()

    def reset(self):
        self.regs = [0] * 64
        for reg, value in _RESET.items():
            self.regs[reg] = value
        self.fifo = []
        self.pending = None                              # (time it ends, answer or None) for a Transceive under way
        self.powered = True

    # --- what is on the antenna ---------------------------------------------------------------------------------------
    def _card(self):
        """The card on the antenna (a new one starts IDLE when it is put there), or None."""
        uid = self.reader.card
        key = (self.reader.present, uid)
        if key != self._card_key:
            self._card_key = key
            self.card = Card(uid) if uid is not None else None
        return self.card

    def _timer_seconds(self):
        prescaler = (self.regs[T_MODE] & 0x0F) << 8 | self.regs[T_PRESCALER]
        reload = self.regs[T_RELOAD_H] << 8 | self.regs[T_RELOAD_L]
        return (reload + 1) * (2 * prescaler + 1) / TIMING["crystal_hertz"]

    # --- time ---------------------------------------------------------------------------------------------------------
    def update(self, now):
        """Finish a Transceive whose time has come: its answer in the FIFO, or the timer's interrupt."""
        if self.pending is None or now < self.pending[0]:
            return
        _, answer, bits = self.pending
        self.pending = None
        if answer is None:
            self.regs[COM_IRQ] |= TX_IRQ | TIMER_IRQ     # nobody answered: the timer ran out
            return
        self.fifo = list(answer)
        self.regs[CONTROL] = (self.regs[CONTROL] & ~0x07) | bits
        self.regs[ERROR] = 0
        self.regs[COM_IRQ] |= TX_IRQ | RX_IRQ | IDLE_IRQ
        self.regs[COMMAND] = (self.regs[COMMAND] & 0xF0) | IDLE

    def _start(self, now):
        """Send the FIFO to the card, if the antenna is on; its answer, or silence, comes later."""
        sent = bytes(self.fifo)
        self.fifo = []
        bits = self.regs[BIT_FRAMING] & 0x07
        tx_bits = len(sent) * 9 - ((8 - bits) if bits else 0)       # 8 bits and a parity bit a byte
        card = self._card() if self.regs[TX_CONTROL] & 0x03 else None    # the antenna is off: nothing is heard
        answer = card.hear(sent, bits) if card is not None else None
        took = tx_bits * TIMING["rf_bit_seconds"]
        if answer is None:
            self.pending = (now + took + self._timer_seconds(), None, 0)
        else:                                                   # every answer here is whole bytes
            took += TIMING["frame_delay_seconds"] + len(answer) * 9 * TIMING["rf_bit_seconds"]
            self.pending = (now + took, answer, 0)
        self.regs[BIT_FRAMING] &= 0x7F                          # StartSend clears itself

    # --- registers ----------------------------------------------------------------------------------------------------
    def read(self, reg, now):
        self.update(now)
        if reg == FIFO_DATA:
            return self.fifo.pop(0) if self.fifo else 0
        if reg == FIFO_LEVEL:
            return len(self.fifo)
        return self.regs[reg]

    def write(self, reg, value, now):
        self.update(now)
        value &= 0xFF
        if reg == FIFO_DATA:
            if len(self.fifo) < 64:
                self.fifo.append(value)
        elif reg == FIFO_LEVEL:
            if value & 0x80:
                self.fifo = []                            # FlushBuffer
        elif reg in (COM_IRQ, DIV_IRQ):
            marked = value & 0x7F
            if value & 0x80:
                self.regs[reg] |= marked                  # Set1: set the marked bits
            else:
                self.regs[reg] &= ~marked                 # clear them
        elif reg == COMMAND:
            command = value & 0x0F
            if command == SOFT_RESET:
                self.reset()
                return
            self.regs[COMMAND] = value & 0x3F
            if command == IDLE:
                self.pending = None
            elif command == CALC_CRC:
                result = crc_a(bytes(self.fifo))
                self.fifo = []
                self.regs[CRC_RESULT_L], self.regs[CRC_RESULT_H] = result[0], result[1]
                self.regs[DIV_IRQ] |= CRC_IRQ
                self.regs[COMMAND] = (self.regs[COMMAND] & 0xF0) | IDLE
        elif reg == BIT_FRAMING:
            self.regs[reg] = value
            if value & 0x80 and (self.regs[COMMAND] & 0x0F) == TRANSCEIVE:
                self._start(now)
        elif reg == VERSION:
            pass                                          # read only
        else:
            self.regs[reg] = value

    def spi(self, data, now):
        """One SPI exchange while the chip is chosen: the bytes it sends back on MISO, one for each byte in."""
        if not data:
            return b""
        first = data[0]
        reg = (first >> 1) & 0x3F
        if first & 0x80:                                  # reading: each byte in names the next register to read
            out = [0]
            for byte in data[1:]:
                out.append(self.read(reg, now))
                reg = (byte >> 1) & 0x3F
            return bytes(out)
        for value in data[1:]:                            # writing: every byte after the first goes to that register
            self.write(reg, value, now)
        return bytes(len(data))


# --- the program's side: a port of the Arduino MFRC522 library ------------------------------------------------------
class StatusCode:
    OK, ERROR, COLLISION, TIMEOUT, NO_ROOM, INTERNAL_ERROR, INVALID, CRC_WRONG = range(8)


class MFRC522:
    """The Arduino MFRC522 library (Miguel Balboa's), in Python, on a simulated board: every call is register reads
    and writes over ``board.spi_transfer``, as the library makes them.

        rfid = MFRC522(uno, ss=10, rst=9)
        rfid.pcd_init()
        if rfid.picc_is_new_card_present() and rfid.picc_read_card_serial():
            print(rfid.uid.hex())                     # 'deadbeef'
            rfid.picc_halt_a()

    One change from the library: while it waits for the chip it polls the interrupt register every
    ``poll_seconds`` (0.5 ms) of the board's time, where the library polls as fast as it can, so this sees an answer up
    to half a millisecond later. It keeps the simulation quick."""

    poll_seconds = 0.5e-3
    deadline_seconds = 0.036                              # the library's own: 36 ms

    def __init__(self, board, ss=10, rst=9):
        self.board, self.ss, self.rst = board, board._check(ss), (board._check(rst) if rst is not None else None)
        self.uid = b""
        self.sak = None

    # --- registers ----------------------------------------------------------------------------------------------------
    def pcd_write_register(self, reg, *values):
        self.board.spi_transfer(self.ss, bytes([(reg << 1) & 0x7E, *values]))

    def pcd_read_register(self, reg):
        return self.board.spi_transfer(self.ss, bytes([0x80 | ((reg << 1) & 0x7E), 0]))[1]

    def pcd_read_register_n(self, reg, count):
        if count == 0:
            return b""
        address = 0x80 | ((reg << 1) & 0x7E)
        return self.board.spi_transfer(self.ss, bytes([address] * count + [0]))[1:]

    def pcd_set_register_bit_mask(self, reg, mask):
        self.pcd_write_register(reg, self.pcd_read_register(reg) | mask)

    def pcd_clear_register_bit_mask(self, reg, mask):
        self.pcd_write_register(reg, self.pcd_read_register(reg) & ~mask & 0xFF)

    # --- the reader ---------------------------------------------------------------------------------------------------
    def pcd_init(self):
        """As PCD_Init(): a hard reset through RST (or a soft one), the timer for 25 ms, 100 % ASK, the antenna on."""
        b = self.board
        b.write(self.ss, 1)                               # SPI.begin(): SS an output, HIGH (not chosen)
        b.write(13, 0)
        b.write(11, 0)
        if self.rst is not None:
            b.write(self.rst, 0)
            b.advance(2e-6)
            b.write(self.rst, 1)
            b.advance(0.05)                               # the library waits 50 ms for the oscillator
        else:
            self.pcd_reset()
        for reg, value in ((TX_MODE, 0x00), (RX_MODE, 0x00), (MOD_WIDTH, 0x26), (T_MODE, 0x80), (T_PRESCALER, 0xA9),
                           (T_RELOAD_H, 0x03), (T_RELOAD_L, 0xE8), (TX_ASK, 0x40), (MODE, 0x3D)):
            self.pcd_write_register(reg, value)
        self.pcd_antenna_on()

    def pcd_reset(self):
        self.pcd_write_register(COMMAND, SOFT_RESET)
        self.board.advance(0.05)

    def pcd_antenna_on(self):
        value = self.pcd_read_register(TX_CONTROL)
        if value & 0x03 != 0x03:
            self.pcd_write_register(TX_CONTROL, value | 0x03)

    def version(self):
        """VersionReg: 0x92 for an MFRC522 version 2.0; 0x00 or 0xFF when nothing answers on SPI."""
        return self.pcd_read_register(VERSION)

    def pcd_calculate_crc(self, data):
        self.pcd_write_register(COMMAND, IDLE)
        self.pcd_write_register(DIV_IRQ, CRC_IRQ)
        self.pcd_write_register(FIFO_LEVEL, 0x80)
        self.pcd_write_register(FIFO_DATA, *data)
        self.pcd_write_register(COMMAND, CALC_CRC)
        end = self.board.circuit.time + 0.089
        while self.board.circuit.time < end:
            if self.pcd_read_register(DIV_IRQ) & CRC_IRQ:
                self.pcd_write_register(COMMAND, IDLE)
                low, high = self.pcd_read_register(CRC_RESULT_L), self.pcd_read_register(CRC_RESULT_H)
                return StatusCode.OK, bytes([low, high])
            self.board.advance(self.poll_seconds)
        return StatusCode.TIMEOUT, b""

    def pcd_transceive_data(self, send, valid_bits=0, check_crc=False):
        """As PCD_TransceiveData: (status, answer bytes, valid bits in the last byte)."""
        self.pcd_write_register(COMMAND, IDLE)
        self.pcd_write_register(COM_IRQ, 0x7F)
        self.pcd_write_register(FIFO_LEVEL, 0x80)
        self.pcd_write_register(FIFO_DATA, *send)
        self.pcd_write_register(BIT_FRAMING, valid_bits)
        self.pcd_write_register(COMMAND, TRANSCEIVE)
        self.pcd_set_register_bit_mask(BIT_FRAMING, 0x80)          # StartSend
        end = self.board.circuit.time + self.deadline_seconds
        while True:
            n = self.pcd_read_register(COM_IRQ)
            if n & (RX_IRQ | IDLE_IRQ):
                break
            if n & TIMER_IRQ:
                return StatusCode.TIMEOUT, b"", 0
            if self.board.circuit.time >= end:
                return StatusCode.TIMEOUT, b"", 0
            self.board.advance(self.poll_seconds)
        error = self.pcd_read_register(ERROR)
        if error & 0x13:
            return StatusCode.ERROR, b"", 0
        back = self.pcd_read_register_n(FIFO_DATA, self.pcd_read_register(FIFO_LEVEL))
        bits = self.pcd_read_register(CONTROL) & 0x07
        if error & 0x08:
            return StatusCode.COLLISION, back, bits
        if check_crc:
            if len(back) < 3:
                return StatusCode.CRC_WRONG, back, bits
            status, crc = self.pcd_calculate_crc(back[:-2])
            if status != StatusCode.OK or crc != back[-2:]:
                return StatusCode.CRC_WRONG, back, bits
        return StatusCode.OK, back, bits

    # --- cards --------------------------------------------------------------------------------------------------------
    def picc_request_a(self):
        """REQA, 7 bits: an IDLE card answers with its ATQA (2 bytes)."""
        self.pcd_clear_register_bit_mask(COLL, 0x80)
        status, back, bits = self.pcd_transceive_data(bytes([REQA]), valid_bits=7)
        if status == StatusCode.OK and (len(back) != 2 or bits):
            return StatusCode.ERROR
        return status

    def picc_is_new_card_present(self):
        """As PICC_IsNewCardPresent(): a card that is IDLE (not halted) answers REQA."""
        for reg, value in ((TX_MODE, 0x00), (RX_MODE, 0x00), (MOD_WIDTH, 0x26)):
            self.pcd_write_register(reg, value)
        return self.picc_request_a() in (StatusCode.OK, StatusCode.COLLISION)

    def picc_select(self):
        """Cascade level 1 (a 4-byte UID): anticollision for the UID, then SELECT. (status, uid, sak)."""
        self.pcd_clear_register_bit_mask(COLL, 0x80)
        status, back, _ = self.pcd_transceive_data(bytes([SEL_CL1, 0x20]))
        if status != StatusCode.OK:
            return status, b"", None
        if len(back) != 5 or bcc(back[:4]) != back[4]:
            return StatusCode.ERROR, b"", None
        uid = back[:4]
        frame = bytes([SEL_CL1, 0x70]) + back
        status, crc = self.pcd_calculate_crc(frame)
        if status != StatusCode.OK:
            return status, b"", None
        status, back, _ = self.pcd_transceive_data(frame + crc, check_crc=True)
        if status != StatusCode.OK:
            return status, b"", None
        return StatusCode.OK, uid, back[0]

    def picc_read_card_serial(self):
        """As PICC_ReadCardSerial(): select the card that answered; its UID in ``uid``."""
        status, uid, sak = self.picc_select()
        if status == StatusCode.OK:
            self.uid, self.sak = uid, sak
        return status == StatusCode.OK

    def picc_halt_a(self):
        """As PICC_HaltA(): the card goes to HALT and will not answer REQA again until it is taken away."""
        status, crc = self.pcd_calculate_crc(bytes([HLTA, 0x00]))
        if status != StatusCode.OK:
            return status
        status, _, _ = self.pcd_transceive_data(bytes([HLTA, 0x00]) + crc)
        return StatusCode.OK if status == StatusCode.TIMEOUT else StatusCode.ERROR   # silence is the right answer
