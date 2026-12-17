// Test sketch for FC-S-038: "Hello, world!" on a 16x2 LCD behind a PCF8574 I2C backpack at 0x27, through Arduino's
// own Wire library. The few lines that drive the LCD are here, not a library: they send the same bytes as
// LiquidCrystal_I2C, for the backpack's usual wiring (P0 = RS, P1 = R/W, P2 = E, P3 = backlight, P4..P7 = D4..D7).
// Pin 13 says how the bus answered: HIGH if the LCD acknowledged its address, LOW if nothing did.
#include <Wire.h>

const uint8_t LCD = 0x27;
const uint8_t RS = 0x01, E = 0x04, BACKLIGHT = 0x08;
uint8_t answered = 1;

void expander(uint8_t value) {
  Wire.beginTransmission(LCD);
  Wire.write(value | BACKLIGHT);
  if (Wire.endTransmission() != 0) answered = 0;   // 2: nobody acknowledged the address
}

void nibble(uint8_t high4, uint8_t rs) {
  expander(high4 | rs | E);                        // data on D4..D7 with E high...
  delayMicroseconds(1);
  expander(high4 | rs);                            // ...and taken in as E falls
  delayMicroseconds(50);
}

void send(uint8_t value, uint8_t rs) {
  nibble(value & 0xF0, rs);
  nibble((value << 4) & 0xF0, rs);
}

void command(uint8_t value) { send(value, 0); }

void text(const char *s) {
  while (*s) send(*s++, RS);
}

void setup() {
  pinMode(13, OUTPUT);
  Wire.begin();
  delay(50);                                       // the HD44780 needs 40 ms after power-up
  expander(0);
  nibble(0x30, 0); delay(5);                       // the datasheet's reset by instruction: 8-bit, three times
  nibble(0x30, 0); delayMicroseconds(150);
  nibble(0x30, 0);
  nibble(0x20, 0);                                 // then 4-bit
  command(0x28);                                   // 4-bit, two lines, 5x8 dots
  command(0x0C);                                   // display on, no cursor
  command(0x01); delay(2);                         // clear
  command(0x06);                                   // write left to right
  text("Hello, world!");
  command(0x80 | 0x40);                            // the second line starts at 0x40
  text("funground 1602");
  digitalWrite(13, answered);
}

void loop() {}
