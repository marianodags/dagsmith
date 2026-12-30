// Smart irrigation for ESP32. Pins and limits come from config.h, decisions from control.h.
// Serial commands (115200 baud, end with Enter): DRY, WET, STOP, RUN, STATUS
// It sends one CSV line a second. Lines that start with # are messages.
#include <Arduino.h>
#include <Preferences.h>
#include <esp_timer.h>
#include "config.h"
#include "control.h"
#if HAS_OLED
#include <Adafruit_SSD1306.h>
#include <Wire.h>
Adafruit_SSD1306 display(128, 64, &Wire, -1);
bool displayReady = false;
#endif

Preferences store;
Calibration cal;
PumpControl pump({DRY_PERCENT, WET_PERCENT, MAX_RUN_MS, REST_MS, MAX_FAILED_RUNS, MAX_DAY_MS});
SoilFilter soil;
bool savedAutomatic = false;
char line[16];
size_t lineLength = 0;

int readRaw() {
  long sum = 0;
  for (int i = 0; i < 16; i++) sum += analogRead(PIN_SOIL);
  return sum / 16;
}

void setPump(bool on) { digitalWrite(PIN_PUMP, on ? HIGH : LOW); }

void saveCalibration(const char *key, int &slot) {
  slot = readRaw();
  store.putInt(key, slot);
  Serial.printf("# %s saved: %d. %s\n", key, slot, cal.valid() ? "Calibration ready" : "Both DRY and WET are needed, and must differ by 400 or more");
}

// Remembers across restarts and power cuts whether the pump may work by itself.
void saveMode() {
  if (pump.automatic() == savedAutomatic) return;
  savedAutomatic = pump.automatic();
  if (!store.putBool("AUTO", savedAutomatic)) Serial.println("# This could not be saved. After a restart it is forgotten");
  if (pump.dayLimitReached()) Serial.println("# Locked: the pumping time for 24 hours is used up. Look for a leak, then send RUN");
}

// Remembers the day's pumping time. A run that starts is saved as a full one, so a power cut in it cannot hide it.
void saveDay() {
  const uint32_t ms = pump.dayMs() + (pump.state() == PumpState::Watering ? MAX_RUN_MS : 0);
  if (!store.putUInt("DAY", ms)) Serial.println("# The day's pumping time could not be saved");
}

void runCommand(const char *cmd) {
  if (!strcmp(cmd, "STOP")) {
    pump.stop();
    setPump(false);
    Serial.println("# Pump stopped until RUN");
  } else if (!strcmp(cmd, "RUN")) {
    pump.resume(millis());
    saveDay();
    Serial.println("# Automatic watering on, after the rest time");
  } else if (!strcmp(cmd, "DRY") || !strcmp(cmd, "WET")) {
    pump.stop();  // no watering while the readings change
    setPump(false);
    saveCalibration(cmd, cmd[0] == 'D' ? cal.dryRaw : cal.wetRaw);
    Serial.println("# Pump stopped. Send RUN when calibration is done");
  } else if (strcmp(cmd, "STATUS")) {
    Serial.println("# Commands: DRY, WET, STOP, RUN, STATUS");
  }
}

void readSerial() {
  while (Serial.available()) {
    const char c = Serial.read();
    if (c == '\n' || c == '\r') {
      line[lineLength] = 0;
      if (lineLength) runCommand(line);
      lineLength = 0;
    } else if (lineLength < sizeof(line) - 1) {
      line[lineLength++] = toupper(c);
    }
  }
}

void report(int raw, int percent) {
  // Seconds since the board started, from a clock that does not start over after 49 days as millis() does.
  // A reading that cannot be trusted leaves its column empty.
  Serial.printf("%lu,%d,%s,%s\n", (unsigned long)(esp_timer_get_time() / 1000000), raw, percent < 0 ? "" : String(percent).c_str(), cal.valid() ? pump.name() : "NOT CALIBRATED");
#if HAS_OLED
  if (!displayReady) return;
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(3);
  display.setCursor(0, 8);
  if (percent < 0) display.print("--");
  else display.print(percent);
  display.print("%");
  display.setTextSize(1);
  display.setCursor(0, 48);
  display.print(cal.valid() ? pump.name() : "NOT CALIBRATED");
  display.display();
#endif
}

void setup() {
  digitalWrite(PIN_PUMP, LOW);  // off before the pin becomes an output
  pinMode(PIN_PUMP, OUTPUT);
  Serial.begin(115200);
  Serial.println("\nseconds,raw,moisture_percent,state");
  store.begin("irrigation");
  cal.dryRaw = store.getInt("DRY", 0);
  cal.wetRaw = store.getInt("WET", 0);
#if HAS_OLED
  Wire.begin(PIN_SDA, PIN_SCL);
  for (uint8_t address : {0x3C, 0x3D}) {  // the display module can be set to either
    Wire.beginTransmission(address);
    if (Wire.endTransmission() == 0) {
      displayReady = display.begin(SSD1306_SWITCHCAPVCC, address, true, false);
      break;
    }
  }
  if (!displayReady) Serial.println("# Display not found, continuing without it");
#endif
  savedAutomatic = store.getBool("AUTO", false);
  pump.boot(savedAutomatic, millis(), store.getUInt("DAY", 0));
  Serial.println(savedAutomatic ? "# Restarted. Watering goes on after the rest time" : "# Pump stopped until RUN");
  enableLoopWDT();  // restarts the board, with the pump off, if the program hangs
}

void loop() {
  static uint32_t lastRead = 0, lastReport = 0;
  static int raw = 0, percent = -1;
  static bool wasOn = false;
  readSerial();
  const uint32_t now = millis();
  if (now - lastRead >= 200) {
    lastRead = now;
    raw = readRaw();
    percent = soil.percent(raw, cal);
    const bool on = pump.update(now, percent);
    if (!on) setPump(false);
    if (on != wasOn) saveDay();  // before the pump starts: its start is when the power is most likely to fail
    wasOn = on;
    setPump(on);
  }
  saveMode();
  if (now - lastReport >= 1000) {
    lastReport = now;
    report(raw, percent);
  }
  delay(5);
}
