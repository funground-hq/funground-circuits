/* blink_and_echo: the FC-S-025 test program, for an ATmega328P at 16 MHz (an Uno's chip).
 * Prints "hi\n" at 115200 baud, then toggles pin 13 (PB5) every 2 ms. Every byte it receives, it sends back plus one
 * ('a' comes back as 'b'). Bare avr-libc, no Arduino core: built by build.sh. */
#define F_CPU 16000000UL
#include <avr/io.h>
#include <util/delay.h>

static void put(char c) {
    while (!(UCSR0A & _BV(UDRE0))) {}
    UDR0 = c;
}

int main(void) {
    UBRR0H = 0;
    UBRR0L = 16;                       /* with U2X0: 16 MHz / (8 * 17) = 117 647 baud, 2.1 % from 115 200 */
    UCSR0A = _BV(U2X0);
    UCSR0B = _BV(TXEN0) | _BV(RXEN0);
    DDRB |= _BV(5);
    for (const char *m = "hi\n"; *m; m++) put(*m);
    for (;;) {
        PORTB ^= _BV(5);
        for (int i = 0; i < 200; i++) {  /* 200 x 10 us = 2 ms, looking for a byte every 10 us */
            _delay_us(10);
            if (UCSR0A & _BV(RXC0)) put(UDR0 + 1);
        }
    }
}
