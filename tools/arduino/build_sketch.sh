#!/bin/sh
# build_sketch.sh SKETCH.ino OUT.hex: an Arduino Uno sketch compiled the way the Arduino IDE compiles it, without the
# IDE or arduino-cli (whose download host our build containers cannot reach). Story FC-S-026; design note
# docs/developer/AVR_Device.md.
#
# Needs avr-gcc, avr-libc and binutils-avr (Ubuntu or Debian: apt-get install gcc-avr avr-libc binutils-avr) and git.
# The core is ArduinoCore-avr from GitHub, at the commit pinned below, fetched once into $ARDUINO_CORE_DIR (default:
# ~/.cache/funground-circuits/ArduinoCore-avr-<commit>). The flags are the core's platform.txt and boards.txt for
# "uno": ATmega328P, 16 MHz, ARDUINO=10819, -Os, LTO, section garbage collection.
set -eu

CORE_COMMIT=11b9130371e8447920edb65a75706a6c951e51fc   # ArduinoCore-avr main, 1 Jul 2026 (platform.txt 1.8.8)
CORE_URL=https://github.com/arduino/ArduinoCore-avr

[ $# -eq 2 ] || { echo "usage: $0 SKETCH.ino OUT.hex" >&2; exit 2; }
INO=$1
OUT=$2
CORE=${ARDUINO_CORE_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/funground-circuits/ArduinoCore-avr-$CORE_COMMIT}

if [ ! -f "$CORE/cores/arduino/Arduino.h" ]; then
    mkdir -p "$CORE"
    git -C "$CORE" init -q
    git -C "$CORE" fetch -q --depth 1 "$CORE_URL" "$CORE_COMMIT"
    git -C "$CORE" checkout -q FETCH_HEAD
fi
[ "$(git -C "$CORE" rev-parse HEAD)" = "$CORE_COMMIT" ] || { echo "$CORE is not at $CORE_COMMIT" >&2; exit 1; }

W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
FLAGS="-mmcu=atmega328p -DF_CPU=16000000L -DARDUINO=10819 -DARDUINO_AVR_UNO -DARDUINO_ARCH_AVR
       -Os -ffunction-sections -fdata-sections -flto"
INC="-I$CORE/cores/arduino -I$CORE/variants/standard"
CXX="-std=gnu++11 -fpermissive -fno-exceptions -fno-threadsafe-statics -Wno-error=narrowing"

for f in "$CORE"/cores/arduino/*.c; do
    avr-gcc -c -std=gnu11 -fno-fat-lto-objects $FLAGS $INC "$f" -o "$W/$(basename "$f").o"
done
for f in "$CORE"/cores/arduino/*.cpp; do
    avr-g++ -c $CXX -fno-fat-lto-objects $FLAGS $INC "$f" -o "$W/$(basename "$f").o"
done
avr-gcc -c -x assembler-with-cpp $FLAGS $INC "$CORE/cores/arduino/wiring_pulse.S" -o "$W/wiring_pulse.S.o"
# A sketch that includes Wire.h gets the core's own Wire library (I2C, FC-S-038), as the IDE adds it.
if grep -q '#include <Wire.h>' "$INO"; then
    WIRE="$CORE/libraries/Wire/src"
    INC="$INC -I$WIRE -I$WIRE/utility"
    avr-gcc -c -std=gnu11 -fno-fat-lto-objects $FLAGS $INC "$WIRE/utility/twi.c" -o "$W/twi.c.o"
    avr-g++ -c $CXX -fno-fat-lto-objects $FLAGS $INC "$WIRE/Wire.cpp" -o "$W/Wire.cpp.o"
fi
avr-gcc-ar rcs "$W/core.a" "$W"/*.o

# What the IDE does to a sketch: include Arduino.h first. (The IDE also writes prototypes for the sketch's functions;
# keep test sketches' functions above their first use, so none are needed.)
{ echo '#include <Arduino.h>'; echo "#line 1 \"$(basename "$INO")\""; cat "$INO"; } > "$W/sketch.cpp"
avr-g++ -c $CXX $FLAGS $INC "$W/sketch.cpp" -o "$W/sketch.o"
avr-gcc -Os -flto -fuse-linker-plugin -Wl,--gc-sections -mmcu=atmega328p -o "$W/sketch.elf" "$W/sketch.o" "$W/core.a" -lm
avr-objcopy -O ihex -R .eeprom "$W/sketch.elf" "$OUT"
avr-size "$W/sketch.elf" | tail -1
