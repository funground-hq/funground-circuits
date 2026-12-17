# A weather station: a DHT11 temperature and humidity sensor on pin 2 (FC-S-046, CIR-5).
#
#   python examples/28_weather.py
#
# Ask it, check its answer, and turn five bytes into degrees and percent, as Arduino's DHT libraries do.
import funground_circuits as circuits

c = circuits.Circuit("Weather")
uno = circuits.Uno(c, onboard_led=False)
dht = c.dht11("5V", "D2", "GND", name="DHT1")              # a three-pin module: VCC, DATA to pin 2, GND


def read():
    r = uno.dht_read(2)
    if r is None:
        return "no answer: " + uno.dht_problem
    humidity, _, celsius, _, checksum = r
    ok = (r[0] + r[1] + r[2] + r[3]) & 0xFF == checksum       # the low byte of the four, added up
    return "bytes %s -> %d C, %d %% humidity, checksum %s" % (r, celsius, humidity, "good" if ok else "BAD")


print("straight after power:", read())
uno.advance(1.0)                                            # a second to settle: delay(1000) in a sketch
print("a second later:      ", read())
print("again at once:       ", read())
for celsius, humidity in ((24.6, 50), (31.2, 72.4), (8, 35)):
    uno.advance(2.0)                                        # most sketches wait 2 s between readings
    dht.celsius, dht.humidity = celsius, humidity
    print("feels %4.1f C %4.1f %%: " % (celsius, humidity), read())
