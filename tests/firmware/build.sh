#!/bin/sh
# Rebuilds the test firmware (FC-S-025). Needs avr-gcc and avr-libc; on Ubuntu or Debian:
#   apt-get install gcc-avr avr-libc binutils-avr
# The .hex files are committed, so the tests need none of this. Built with avr-gcc 7.3.0 and avr-libc 2.0.0
# (Ubuntu's gcc-avr 1:7.3.0+Atmel3.7.0-1, avr-libc 1:2.0.0+Atmel3.7.0-1).
set -eu
cd "$(dirname "$0")"
for name in blink_and_echo thermometer; do
    avr-gcc -mmcu=atmega328p -Os -o "$name.elf" "$name.c"
    avr-objcopy -O ihex "$name.elf" "$name.hex"
    rm "$name.elf"
done
