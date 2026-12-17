# Two DS18B20 temperature sensors on one wire (FC-S-055): indoors and outdoors, both on pin 2 of an Uno, with one
# 4.7 kilohm pull-up from the wire to 5 V. Drag each card's slider to warm it up or cool it down.
#
# The sketch asks both to measure, carries on drawing while they convert (750 ms at 12 bits), and reads them once
# they are done, as DallasTemperature's setWaitForConversion(false) lets a real sketch do.
#
# On a real board this sketch's firmware side is not there yet: fg_link has no command for 1-Wire (DEV-28).
import funground as f
import funground_circuits as circuits

c = circuits.Circuit("Indoors and out")
uno = circuits.Uno(c)
c.resistor("5V", "D2", 4700, name="R pull-up")         # one pull-up for the whole wire
indoors = c.ds18b20("5V", "D2", "GND", celsius=21.0, name="indoors")
outdoors = c.ds18b20("5V", "D2", "GND", celsius=4.0, name="outdoors")
uno.sync()
bench = circuits.Bench(uno)

order = uno.onewire_search(2)                           # their addresses, in the order the search finds them
names = {indoors.address_text: "indoors", outdoors.address_text: "outdoors"}
shown = {}
ready_at = uno.circuit.time + uno.ds18b20_request(2, wait=False)


def setup():
    f.size(960, 600)


def draw():
    global ready_at
    bench.update()
    if uno.circuit.time >= ready_at:                    # both done: read them, and ask again
        for address in order:
            shown[names[address]] = uno.ds18b20_read(2, address)
        ready_at = uno.circuit.time + uno.ds18b20_request(2, wait=False)
    bench.draw()
    f.fill(40)
    f.text_size(24)
    for k, (name, celsius) in enumerate(sorted(shown.items())):
        f.text("%-9s %7.3f °C" % (name, celsius), 40, 470 + 32 * k)


f.run()
