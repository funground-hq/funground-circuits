// blink_read: the FC-S-026 test sketch, an ordinary Arduino Uno sketch.
// Blinks pin 13 (100 ms on, 100 ms off), writes PWM 128 of 255 on pin 9, and prints A0's reading after each blink.
// Built by tools/arduino/build_sketch.sh; the .hex beside it is the result (see NOTICE).

void setup() {
  Serial.begin(115200);
  pinMode(13, OUTPUT);
  analogWrite(9, 128);
  Serial.println("ready");
}

void loop() {
  digitalWrite(13, HIGH);
  delay(100);
  digitalWrite(13, LOW);
  delay(100);
  Serial.println(analogRead(A0));
}
