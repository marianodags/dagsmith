// Pump decisions only: no hardware calls, so the same code runs on the ESP32 and in tests on a PC.
#pragma once
#include <stdint.h>

struct ControlConfig {
  int dryPercent;         // start watering at or below this
  int wetPercent;         // stop watering at or above this
  uint32_t maxRunMs;      // longest single run
  uint32_t restMs;        // shortest pause between runs, so water can soak in
  int maxFailedRuns;      // runs in a row that did not make the soil wetter before the pump locks
  uint32_t maxDayMs;      // most pumping in any 24 hours before the pump locks, so a leak cannot run on
};

// The wiring pulls a loose sensor wire to zero, and a short to 3.3 V reads as full scale. No real soil gives either.
const int RAW_LOW = 50, RAW_HIGH = 4080;

// Two readings taken by the user: sensor in dry soil and in wet soil.
struct Calibration {
  int dryRaw = 0;
  int wetRaw = 0;
  // This sensor reads lower when wetter. A smaller difference would let noise pass for wetter soil.
  bool valid() const { return dryRaw - wetRaw >= 400 && wetRaw > RAW_LOW && dryRaw < RAW_HIGH; }
};

// Returns 0 to 100, or -1 when the reading cannot be trusted.
inline int moisturePercent(int raw, const Calibration &cal) {
  if (!cal.valid() || raw <= RAW_LOW || raw >= RAW_HIGH) return -1;
  const int span = cal.dryRaw - cal.wetRaw;
  // Far outside the calibrated range means a loose wire, a short, or a sensor that fell out.
  if (raw > cal.dryRaw + span / 4 || raw < cal.wetRaw - span / 4) return -1;
  const int percent = (int)((long)(cal.dryRaw - raw) * 100 / span);
  return percent < 0 ? 0 : percent > 100 ? 100 : percent;
}

// Averages about 16 readings, so noise neither starts the pump nor makes a useless run look helpful.
class SoilFilter {
 public:
  int percent(int raw, const Calibration &cal) {
    if (moisturePercent(raw, cal) < 0) {  // a fault never waits for the average
      sum = 0;
      return -1;
    }
    sum = sum ? sum + raw - sum / 16 : raw * 16;
    return moisturePercent(sum / 16, cal);
  }

 private:
  int sum = 0;
};

// Percent the soil must gain for a run to count as helpful. Judged after the rest, when water had time to soak in.
const int MIN_RISE = 2;

enum class PumpState { Idle, Watering, Resting, SensorFault, Locked, Stopped };

class PumpControl {
 public:
  explicit PumpControl(const ControlConfig &config) : cfg(config) {}

  // Call often. Returns true while the pump should run. Unsigned subtraction keeps time correct when millis() wraps.
  bool update(uint32_t now, int percent) {
    countDay(now);
    if (state_ == PumpState::Stopped || state_ == PumpState::Locked) return false;
    if (dayLimitReached()) {
      state_ = PumpState::Locked;
      return false;
    }
    if (percent < 0) {
      if (state_ == PumpState::Watering) stoppedAt = now, hasRun = judge = true;  // a cut-off run counts too
      state_ = PumpState::SensorFault;
      return false;
    }
    if (state_ == PumpState::Watering) {
      const bool wetEnough = percent >= cfg.wetPercent;
      if (!wetEnough && now - startedAt < cfg.maxRunMs) return true;
      stoppedAt = now;
      hasRun = true;
      judge = !wetEnough;
      if (wetEnough) failedRuns = 0;
      state_ = PumpState::Resting;
      return false;
    }
    if (hasRun && now - stoppedAt < cfg.restMs) {
      state_ = PumpState::Resting;
      return false;
    }
    hasRun = false;  // the pause is over; forget it, or it would come back when millis() wraps
    if (judge) {
      judge = false;
      failedRuns = percent >= startPercent + MIN_RISE ? 0 : failedRuns + 1;
      if (failedRuns >= cfg.maxFailedRuns) {
        state_ = PumpState::Locked;
        return false;
      }
    }
    if (percent <= cfg.dryPercent) {
      state_ = PumpState::Watering;
      startPercent = percent;
      startedAt = now;
      return true;
    }
    state_ = PumpState::Idle;
    return false;
  }

  void stop() { state_ = PumpState::Stopped; }

  // After any restart: rest first if it was watering by itself, else stay off until a person says RUN.
  // Nobody knows how long the power was off, so the saved pumping time counts as just now.
  void boot(bool wasAutomatic, uint32_t now, uint32_t savedDayMs) {
    wasAutomatic ? resume(now) : stop();
    hours[0] = dayMs_ = savedDayMs;
  }
  // Kept in flash, so a restart cannot undo a stop or a lock.
  bool automatic() const { return state_ != PumpState::Stopped && state_ != PumpState::Locked; }

  // Pumping time in the last 24 hours, up to 25.
  uint32_t dayMs() const { return dayMs_; }
  bool dayLimitReached() const { return dayMs_ >= cfg.maxDayMs; }

  // Only a person clears a stop, a lock or the day's count. The rest time still counts from this moment.
  void resume(uint32_t now) {
    state_ = PumpState::Idle;
    failedRuns = 0;
    judge = false;
    stoppedAt = now;
    hasRun = true;
    for (uint32_t &h : hours) h = 0;
    dayMs_ = 0;
  }

  PumpState state() const { return state_; }
  const char *name() const {
    switch (state_) {
      case PumpState::Watering: return "WATERING";
      case PumpState::Resting: return "RESTING";
      case PumpState::SensorFault: return "CHECK SENSOR";
      case PumpState::Locked: return "LOCKED";
      case PumpState::Stopped: return "STOPPED";
      default: return "IDLE";
    }
  }

 private:
  static const uint32_t HOUR_MS = 3600000;
  static const int HOURS = 25;  // the oldest hour is only partly inside the last 24, so one more is kept

  void countDay(uint32_t now) {
    while (now - hourStart >= HOUR_MS) {
      hourStart += HOUR_MS;
      hour = (hour + 1) % HOURS;
      dayMs_ -= hours[hour];
      hours[hour] = 0;
    }
    if (state_ == PumpState::Watering) hours[hour] += now - lastUpdate, dayMs_ += now - lastUpdate;
    lastUpdate = now;
  }

  ControlConfig cfg;
  PumpState state_ = PumpState::Idle;
  uint32_t startedAt = 0, stoppedAt = 0;
  bool hasRun = false, judge = false;
  int failedRuns = 0, startPercent = 0;
  uint32_t hours[HOURS] = {}, hourStart = 0, lastUpdate = 0, dayMs_ = 0;
  int hour = 0;
};
