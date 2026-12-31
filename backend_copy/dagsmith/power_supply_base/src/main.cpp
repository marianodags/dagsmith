// Programmable DC power supply for ESP32. Pins and factors come from config.h, decisions from control.h.
// Commands (115200 baud, end with Enter) come through the isolated serial adapter at J6: V 5000, I 500, ON, OFF, CLEAR, STATUS
#include <Arduino.h>
#include <Wire.h>
#include "config.h"
#include "control.h"
#include "font.h"

Supply supply;
HardwareSerial &console = Serial2;
char line[16];
size_t length = 0;
bool tooLong = false, displayReady = false;

bool send(uint8_t address, const uint8_t *bytes, size_t count) {
  Wire.beginTransmission(address);
  Wire.write(bytes, count);
  return Wire.endTransmission() == 0;
}

// MCP4728, Multi-Write: its own memory is never written. When off, both outputs are pulled to ground by 1 kOhm inside the chip.
bool writeDac(const Output &o) {
  const int codes[2] = {o.voltageCode, o.currentCode};
  uint8_t bytes[6];
  for (int i = 0; i < 2; i++) {
    bytes[3 * i] = 0x40 | i << 1;                                          // channel A, then B, shown at once
    bytes[3 * i + 1] = 0x80 | (o.enable ? 0 : 1) << 5 | codes[i] >> 8;  // inner reference of 2.048 V, gain 1
    bytes[3 * i + 2] = codes[i] & 0xFF;
  }
  return send(DAC_ADDRESS, bytes, 6);
}

// ADS1115, one conversion of one input against ground: range 4.096 V, 860 a second.
bool readAdc(int input, int16_t &raw) {
  const uint16_t config = 0x8000 | (4 + input) << 12 | 1 << 9 | 1 << 8 | 7 << 5 | 3;
  const uint8_t start[3] = {1, (uint8_t)(config >> 8), (uint8_t)config}, result = 0;
  if (!send(ADC_ADDRESS, start, 3)) return false;
  for (int tries = 0;; tries++) {
    delayMicroseconds(tries ? 100 : 1200);
    if (Wire.requestFrom(ADC_ADDRESS, 2) != 2) return false;
    const uint8_t high = Wire.read();
    Wire.read();
    if (high & 0x80) break;  // done
    if (tries == 20) return false;
  }
  if (!send(ADC_ADDRESS, &result, 1) || Wire.requestFrom(ADC_ADDRESS, 2) != 2) return false;
  const uint8_t high = Wire.read();
  raw = (int16_t)(high << 8 | Wire.read());
  return true;
}

Reading readAll() {
  int16_t raw[4] = {0, 0, 0, 0};
  Reading r = {true, 0, 0, 0, NAN, digitalRead(PIN_SWITCH) == HIGH};
  for (int i = 0; i < 4; i++) r.ok = r.ok && readAdc(i, raw[i]);
  r.outMv = outputMv(raw[0]);
  r.outMa = outputMa(raw[1], r.outMv);
  r.sink = sinkC(raw[2]);
  r.inMv = inputMv(raw[3]);
  return r;
}

// SSD1306 with 128 x 64 dots. Four lines of 21 letters are enough, so no library is needed.
void startDisplay() {
  const uint8_t setup[] = {0x00, 0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14, 0x20, 0x02, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0x7F, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6, 0xAF};
  displayReady = send(OLED_ADDRESS, setup, sizeof(setup));
}

void show(int page, const char *text) {
  const uint8_t place[] = {0x00, (uint8_t)(0xB0 | page), 0x00, 0x10};
  if (!displayReady || !send(OLED_ADDRESS, place, 4)) return;
  for (int i = 0; i < 21; i++) {
    uint8_t dots[7] = {0x40};
    if (*text) memcpy(dots + 1, glyph(*text++), 5);
    if (!send(OLED_ADDRESS, dots, 7)) return;
  }
}

void report(const Reading &r) {
  char text[4][22];
  snprintf(text[0], 22, "%6.2f V   SET %5.2f", r.outMv / 1000, supply.voltage() / 1000.0);
  snprintf(text[1], 22, "%6.3f A   SET %5.3f", r.outMa / 1000, supply.current() / 1000.0);
  if (supply.advice()) snprintf(text[2], 22, "PULL ADAPTER PLUG NOW");
  else snprintf(text[2], 22, "SINK %3.0f C IN %4.1f V", r.sink, r.inMv / 1000);
  snprintf(text[3], 22, "%s", supply.name());
  for (int i = 0; i < 4; i++) show(2 * i, text[i]);
}

void status(const Reading &r) {
  console.printf("state=%s set=%dmV,%dmA out=%.0fmV,%.0fmA in=%.0fmV sink=%.0fC\n", supply.name(), supply.voltage(), supply.current(), r.outMv, r.outMa, r.inMv, r.sink);
  if (supply.advice()) console.println(supply.advice());
}

void readCommands(const Reading &r) {
  while (console.available()) {
    const char c = console.read();
    if (c != '\n' && c != '\r') {
      if (length < sizeof(line) - 1) line[length++] = toupper(c);
      else tooLong = true;  // a cut-off line must not pass for a shorter command
      continue;
    }
    line[length] = 0;
    if (length) {
      const char *no = supply.command(tooLong ? Parsed{Command::Bad, 0} : parse(line), millis());
      if (no) console.println(no);
      else status(r);
    }
    length = 0;
    tooLong = false;
  }
}

void setup() {
  digitalWrite(PIN_ENABLE, LOW);  // off before the pin becomes an output
  pinMode(PIN_ENABLE, OUTPUT);
  pinMode(PIN_SWITCH, INPUT);
  console.begin(115200, SERIAL_8N1, PIN_RX, PIN_TX);
  Wire.begin(PIN_SDA, PIN_SCL, 400000);
  Wire.setTimeOut(20);
  writeDac({false, 0, 0});
  startDisplay();
  console.println("Started. The output is off until you set V and I and send ON");
  enableLoopWDT();  // restarts the board, with the output off, if the program hangs
}

void loop() {
  static uint32_t lastReport = 0;
  static State before = State::Off;
  static Fault beforeFault = Fault::None;
  static bool dacGood = false;
  Reading r = readAll();
  r.ok = r.ok && (dacGood || supply.state() == State::Off || supply.state() == State::Fault);
  const Output o = supply.update(millis(), r);
  if (!o.enable) digitalWrite(PIN_ENABLE, LOW);  // first of all, and also when the bus is dead
  dacGood = writeDac(o);
  if (o.enable && dacGood) digitalWrite(PIN_ENABLE, HIGH);
  readCommands(r);
  if (supply.state() != before || supply.fault() != beforeFault) {  // one fault can take over from another
    before = supply.state();
    beforeFault = supply.fault();
    status(r);
  }
  if (millis() - lastReport >= 500) {
    lastReport = millis();
    report(r);
  }
}
