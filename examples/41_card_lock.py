# A card lock (FC-S-060): an RC522 card reader on SPI and a servo that draws the bolt. Hold a card on the reader
# by clicking its card: DEADBEEF opens the lock for three seconds; 12345678 is not known.
#
# The RC522 is a 3.3 V part: its VCC is on 3V3, and each line the Uno drives at 5 V (SDA on pin 10, SCK on 13, MOSI on
# 11, RST on 9) comes down through a divider of 1 kilohm and 2 kilohms, to 3.3 V. MISO (pin 12) needs none: 3.3 V
# reads HIGH on the Uno. The servo's signal is on pin 3.
#
# The program speaks to the reader's registers as the Arduino MFRC522 library does (funground_circuits.rfid): a REQA
# to find a card, anticollision and SELECT for its UID, a HLTA so it stays quiet until it is taken away.
#
# On a real board this sketch's firmware side is not there yet: fg_link has no command for SPI or servos (DEV-28).
import funground as f
import funground_circuits as circuits
from funground_circuits.rfid import MFRC522

ALLOWED = {"DEADBEEF"}
LOCKED, OPEN = 0, 90                                   # the servo's angles: bolt across, bolt drawn back

c = circuits.Circuit("A card lock")
uno = circuits.Uno(c)
for pin, net in ((10, "sda"), (13, "sck"), (11, "mosi"), (9, "rst")):
    c.resistor("D%d" % pin, net, 1000, name="R %s top" % net)     # 5 V x 2k / (1k + 2k) = 3.33 V
    c.resistor(net, "GND", 2000, name="R %s bottom" % net)
reader = c.card_reader("sda", "sck", "mosi", "D12", "rst", uids="DEADBEEF 12345678", name="reader")
c.servo("5V", "GND", "D3", angle=LOCKED, name="bolt")

rfid = MFRC522(uno, ss=10, rst=9)
rfid.pcd_init()
bolt = uno.servo(3)
bolt.write(LOCKED)
bench = circuits.Bench(uno, columns=5)
message, open_until, next_look = "hold a card on the reader", None, 0.0


def setup():
    f.size(1280, 800)


def draw():
    global message, open_until, next_look
    bench.update()
    if c.time >= next_look:                            # look for a card five times a second
        next_look = c.time + 0.2
        if rfid.picc_is_new_card_present() and rfid.picc_read_card_serial():
            uid = rfid.uid.hex().upper()
            if uid in ALLOWED:
                bolt.write(OPEN)
                open_until = c.time + 3.0
                message = "card %s: welcome, the lock is open" % uid
            else:
                message = "card %s is not known: the lock stays shut" % uid
            rfid.picc_halt_a()                         # quiet until it is taken away and held again
    if open_until is not None and c.time >= open_until:
        bolt.write(LOCKED)
        open_until, message = None, "locked again"
    bench.draw()
    f.fill(40)
    f.text_size(18)
    f.text(message, 16, 780)


f.run()
