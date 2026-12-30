// Sorting machine for ESP32. Pins and numbers come from config.h, every decision from control.h, the talk with the PC from protocol.h.
// This file only moves values between the pins and control.h. The PC listens at J12, not at the board's USB plug.
#include <Arduino.h>
#include <esp_random.h>
#include <esp_system.h>
#include <esp_task_wdt.h>
#include "config.h"
#include "control.h"

Control control;
HardwareSerial &host = Serial2;
volatile uint32_t pulses = 0;

static const int MOTOR_BITS = 10, SERVO_BITS = 16;
static const uint32_t SERVO_PERIOD_US = 20000;

void IRAM_ATTR onPulse() { pulses = pulses + 1; }

// Calibrated, and as counts of 3.3 V / 4095, because raw readings differ from board to board.
int millivolts(int pin) {
  uint32_t sum = 0;
  for (int n = 0; n < 4; n++) sum += analogReadMilliVolts(pin);
  return (int)(sum / 4);
}
int counts(int pin) { return millivolts(pin) * 4095 / 3300; }

void drive(const Outputs &o) {
  ledcWrite(PIN_MOTOR, (uint32_t)o.duty * ((1 << MOTOR_BITS) - 1) / 1000);
  const uint32_t us = SERVO_MIN_US + (uint32_t)o.angle * (SERVO_MAX_US - SERVO_MIN_US) / 180;
  ledcWrite(PIN_SERVO, o.servo ? (uint32_t)((uint64_t)us * (1 << SERVO_BITS) / SERVO_PERIOD_US) : 0);  // 0 is no pulse at all
  digitalWrite(PIN_LAMP, o.lamp ? HIGH : LOW);
}

Boot bootReason() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON:
    case ESP_RST_EXT: return Boot::PowerOn;
    case ESP_RST_BROWNOUT: return Boot::Brownout;
    default: return Boot::Watchdog;  // this program never restarts itself, so anything else was a crash or a hang
  }
}

void setup() {
  for (int pin : {PIN_MOTOR, PIN_SERVO, PIN_LAMP}) {
    digitalWrite(pin, LOW);  // off before the pin becomes an output
    pinMode(pin, OUTPUT);
  }
  // Channels 0 and 2 have timers of their own. Neighbours would share one, and the servo needs another frequency.
  const bool good = ledcAttachChannel(PIN_MOTOR, PWM_HZ, MOTOR_BITS, 0) && ledcAttachChannel(PIN_SERVO, 1000000 / SERVO_PERIOD_US, SERVO_BITS, 2);
  for (int pin : {PIN_STOP_OK, PIN_RAIL_OK, PIN_RESET, PIN_ENC}) pinMode(pin, INPUT);  // the board has their resistors
  attachInterrupt(digitalPinToInterrupt(PIN_ENC), onPulse, RISING);
  host.setRxBufferSize(512);
  host.setTxBufferSize(2048);
  host.begin(115200, SERIAL_8N1, PIN_RX, PIN_TX);
  uint32_t boot = esp_random();
  if (!boot) boot = 1;
  control.begin(millis(), good ? bootReason() : Boot::PinsFailed, boot);
  // If the program hangs, the chip restarts and the resistors on the board hold motor and servo off.
  const esp_task_wdt_config_t watchdog = {.timeout_ms = WATCHDOG_MS, .idle_core_mask = 0, .trigger_panic = true};
  if (esp_task_wdt_reconfigure(&watchdog) != ESP_OK) ESP_ERROR_CHECK(esp_task_wdt_init(&watchdog));
  ESP_ERROR_CHECK(esp_task_wdt_add(nullptr));
}

void loop() {
  static uint32_t last = millis();
  static char received[256];
  const uint32_t now = millis();
  if (now - last < STEP_MS) {
    delay(1);
    return;
  }
  last = now;
  Inputs in;
  in.entry = counts(PIN_ENTRY);
  in.bin[0] = counts(PIN_RED);
  in.bin[1] = counts(PIN_GREEN);
  in.bin[2] = counts(PIN_BLUE);
  in.bin[3] = counts(PIN_UNKNOWN);
  in.supplyMv = (int)((int64_t)millivolts(PIN_SUPPLY) * (SUPPLY_TOP_OHM + SUPPLY_BOTTOM_OHM) / SUPPLY_BOTTOM_OHM);
  in.pulses = pulses;
  in.stopClosed = digitalRead(PIN_STOP_OK) == HIGH;
  in.railOn = digitalRead(PIN_RAIL_OK) == HIGH;
  in.button = digitalRead(PIN_RESET) == LOW;
  while (host.available() && in.receivedLength < sizeof(received)) received[in.receivedLength++] = (char)host.read();
  in.received = received;
  const Outputs &out = control.step(now, in);
  drive(out);
  // Never wait for the cable: what does not fit now is dropped, and control.h sends again what matters.
  if (out.txLength && host.availableForWrite() >= (int)out.txLength) host.write((const uint8_t *)out.tx, out.txLength);
  esp_task_wdt_reset();
}
