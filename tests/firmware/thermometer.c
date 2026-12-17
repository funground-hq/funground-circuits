/* thermometer: starts one conversion of the chip's internal temperature sensor, which the simulation does not model.
 * The simulated chip must report it as a notice ("temperature"). Bare avr-libc: built by build.sh. */
#include <avr/io.h>

int main(void) {
    ADMUX = _BV(REFS1) | _BV(REFS0) | 0x08;           /* 1.1 V reference, channel 8: the temperature sensor */
    ADCSRA = _BV(ADEN) | _BV(ADSC) | 0x07;            /* enable, start, clock / 128 */
    while (ADCSRA & _BV(ADSC)) {}
    for (;;) {}
}
