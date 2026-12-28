// Pump decisions only: no hardware calls, so the same code runs on the ESP32 and in tests on a PC.
#pragma once
#include <stdint.h>

struct ControlConfig {
  int dryPercent;         // start watering at or below this
  int wetPercent;         // stop watering at or above this
  uint32_t maxRunMs;      // longest single run
  uint32_t restMs;        // shortest pause between runs, so water can soak in
  int maxFailedRuns;      // runs in a row that did not make the soil wetter before the pump locks
};

// Two readings taken by the user: sensor in dry soil and in wet soil.
struct Calibration {
  int dryRaw = 0;
  int wetRaw = 0;
  bool valid() const { return dryRaw - wetRaw >= 200; }  // this sensor reads lower when wetter
};

// Returns 0 to 100, or -1 when the reading cannot be trusted.
inline int moisturePercent(int raw, const Calibration &cal) {
  if (!cal.valid()) return -1;
  const int span = cal.dryRaw - cal.wetRaw;
  // Far outside the calibrated range means a loose wire, a short, or a sensor that fell out.
  if (raw > cal.dryRaw + span / 4 || raw < cal.wetRaw - span / 4) return -1;
  const int percent = (int)((long)(cal.dryRaw - raw) * 100 / span);
  return percent < 0 ? 0 : percent > 100 ? 100 : percent;
}

// Percent the soil must gain for a run to count as helpful. Judged after the rest, when water had time to soak in.
const int MIN_RISE = 2;

enum class PumpState { Idle, Watering, Resting, SensorFault, Locked, Stopped };

class PumpControl {
 public:
  explicit PumpControl(const ControlConfig &config) : cfg(config) {}

  // Call often. Returns true while the pump should run. Unsigned subtraction keeps time correct when millis() wraps.
  bool update(uint32_t now, int percent) {
    if (state_ == PumpState::Stopped || state_ == PumpState::Locked) return false;
    if (percent < 0) {
      if (state_ == PumpState::Watering) stoppedAt = now, hasRun = true;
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

  // Only a person clears a stop or a lock. The rest time still counts from this moment.
  void resume(uint32_t now) {
    state_ = PumpState::Idle;
    failedRuns = 0;
    judge = false;
    stoppedAt = now;
    hasRun = true;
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
  ControlConfig cfg;
  PumpState state_ = PumpState::Idle;
  uint32_t startedAt = 0, stoppedAt = 0;
  bool hasRun = false, judge = false;
  int failedRuns = 0, startPercent = 0;
};
