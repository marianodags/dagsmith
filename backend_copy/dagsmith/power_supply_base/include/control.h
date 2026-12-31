// Power supply decisions only: no hardware calls, so the same code runs on the ESP32 and in tests on a PC. Needs config.h first.
#pragma once
#include <math.h>
#include <stdint.h>
#include <string.h>

// --- scaling. The factors come from the resistors of the circuit, see config.h ---

const int DAC_MAX = 4095;
inline int clampCode(float code) { return code < 0 ? 0 : code > DAC_MAX ? DAC_MAX : (int)lroundf(code); }
// Half a millivolt for each step of the DAC. The small bias in both loops holds the output at zero when the DAC gives zero.
inline int voltageCode(float mv) { return mv <= 0 ? 0 : clampCode((mv + V_BIAS_MV) / (0.5f * V_GAIN)); }
// The sense resistor also carries what the resistors on the board take, so the limit is set that much higher.
inline float boardMa(float outMv) { return outMv <= 0 ? 0 : outMv / BLEED_OHM; }
inline int currentCode(float ma, float outMv) { return ma <= 0 ? 0 : clampCode(((ma + boardMa(outMv)) * SENSE_MV_PER_MA + I_BIAS_MV) / (0.5f * I_GAIN)); }

inline float adcMv(int16_t raw) { return raw * 0.125f; }  // the range is 4.096 V
inline float outputMv(int16_t raw) { return adcMv(raw) * V_DIVIDER; }
inline float inputMv(int16_t raw) { return adcMv(raw) * IN_DIVIDER; }
inline float outputMa(int16_t raw, float outMv) {
  const float ma = adcMv(raw) / SENSE_MV_PER_MA - boardMa(outMv);
  return ma < 0 ? 0 : ma;
}
// Degrees of the heat sink. A loose or shorted sensor gives NAN, never a normal temperature.
inline float sinkC(int16_t raw) {
  const float mv = adcMv(raw);
  if (mv < 100 || mv > 3150) return NAN;
  const float ohm = NTC_SERIES_OHM * mv / (3300 - mv);
  return 1 / (1 / 298.15f + logf(ohm / 10000) / NTC_BETA) - 273.15f;
}

// --- commands ---

enum class Command { Bad, SetVoltage, SetCurrent, On, Off, Clear, Status };
struct Parsed {
  Command command;
  int value;  // mV or mA
};

// Exactly "V 5000", "I 500", "ON", "OFF", "CLEAR" or "STATUS". Anything else is refused as a whole, never read as something near it.
inline Parsed parse(const char *text) {
  const Parsed bad = {Command::Bad, 0};
  if (!text) return bad;
  if (!strcmp(text, "ON")) return {Command::On, 0};
  if (!strcmp(text, "OFF")) return {Command::Off, 0};
  if (!strcmp(text, "CLEAR")) return {Command::Clear, 0};
  if (!strcmp(text, "STATUS")) return {Command::Status, 0};
  if ((text[0] != 'V' && text[0] != 'I') || text[1] != ' ' || !text[2]) return bad;
  long value = 0;
  for (const char *p = text + 2; *p; p++) {
    if (*p < '0' || *p > '9' || p - text > 7) return bad;
    value = value * 10 + (*p - '0');
  }
  const bool volts = text[0] == 'V';
  if (value < (volts ? MIN_MV : MIN_MA) || value > (volts ? MAX_MV : MAX_MA)) return bad;
  return {volts ? Command::SetVoltage : Command::SetCurrent, (int)value};
}

// --- the supply ---

enum class State { Off, Ramp, On, Fault };
enum class Fault { None, Reading, Hot, OverCurrent, OverVoltage, Input, WhileOff };

struct Reading {
  bool ok;         // false when a chip on the bus did not answer
  float outMv, outMa, inMv, sink;
  bool switchOn;  // the hand switch, read behind the switch
};
struct Output {
  bool enable;
  int voltageCode, currentCode;
};

class Supply {
 public:
  // Call for each new set of readings. Unsigned subtraction keeps time correct when millis() wraps.
  Output update(uint32_t now, const Reading &r) {
    const uint32_t passed = started ? now - last : 0;
    last = now;
    started = true;
    seen = r;
    const Fault found = check(r);
    if (state_ == State::Off || state_ == State::Fault) return staysUp(now, r) ? trip(Fault::WhileOff) : off();
    upReadings = 0;
    if (found != Fault::None) return trip(found);
    if (now - onAt > 50 && !r.switchOn) {  // the switch was opened: closing it again must not start the output
      state_ = State::Off;
      return off();
    }
    ramp(passed);
    trimSlowly(now, r);
    return {true, voltageCode(rampMv + trimMv), currentCode(setMa, rampMv)};
  }

  // Returns null when it was done, or the reason why not.
  const char *command(const Parsed &c, uint32_t now) {
    switch (c.command) {
      case Command::SetVoltage: setMv = c.value; return nullptr;
      case Command::SetCurrent: setMa = c.value; return nullptr;
      case Command::Off:
        if (state_ != State::Fault) state_ = State::Off;  // a fault stays visible until CLEAR
        return nullptr;
      case Command::Clear:
        if (state_ != State::Fault) return "There is no fault";
        if (check(seen, COOL_C) != Fault::None || (fault_ == Fault::WhileOff && seen.outMv > FOREIGN_MV)) return "The cause of the fault is still there";
        state_ = State::Off;  // never back to on by itself
        fault_ = Fault::None;
        return nullptr;
      case Command::On:
        if (state_ == State::Fault) return "Send CLEAR first";
        if (state_ != State::Off) return nullptr;
        if (!started || check(seen) != Fault::None) return "The readings are not good";
        if (!setMv || !setMa) return "Set V and I first";
        if (seen.outMv > FOREIGN_MV) return "There is already a voltage on the output";
        state_ = State::Ramp;
        onAt = now;
        rampMv = trimMv = 0;
        many = 0;
        return nullptr;
      case Command::Status: return nullptr;
      default: return "Commands: V 500 to 10000, I 100 to 1000, ON, OFF, CLEAR, STATUS";
    }
  }

  State state() const { return state_; }
  Fault fault() const { return fault_; }
  int voltage() const { return setMv; }
  int current() const { return setMa; }
  bool limiting() const { return (state_ == State::On || state_ == State::Ramp) && nearLimit(seen) && tooLow(seen, rampMv); }
  // What a person must do at once, or null.
  const char *advice() const {
    return fault_ == Fault::WhileOff ? "The output is off but there is voltage on it. Pull the adapter plug now, and take everything off the output. "
                                       "The pass transistor may be dead, or something outside feeds the output"
                                     : nullptr;
  }
  const char *name() const {
    static const char *const faults[] = {"FAULT", "FAULT READING", "FAULT HOT", "FAULT CURRENT", "FAULT VOLTAGE", "FAULT INPUT", "VOLTAGE WHILE OFF"};
    return state_ == State::Fault ? faults[(int)fault_] : state_ == State::Off ? (seen.ok ? "OFF" : "OFF NO READING") : limiting() ? "LIMIT" : nearLimit(seen) ? "NEAR LIMIT" : state_ == State::Ramp ? "RAMP" : "ON";
  }

 private:
  static Output off() { return {false, 0, 0}; }
  Output trip(Fault why) {
    state_ = State::Fault;
    fault_ = why;
    return off();
  }

  // Heat, input and a dead chip count at once. Current and voltage must be wrong three times in a row, so one noisy reading does not trip.
  Fault check(const Reading &r, float hot = HOT_C) {
    if (!r.ok || !isfinite(r.outMv) || !isfinite(r.outMa) || !isfinite(r.inMv) || !isfinite(r.sink)) return Fault::Reading;
    if (r.sink >= hot) return Fault::Hot;
    if (r.inMv < IN_LOW_MV || r.inMv > IN_HIGH_MV) return Fault::Input;
    if (state_ != State::Ramp && state_ != State::On) return Fault::None;
    const bool current = r.outMa > setMa + OVER_MA;
    const bool voltage = r.outMv > rampMv + OVER_MV && r.outMv > lastMv - 2;  // a big capacitor at the output may still be going down
    lastMv = r.outMv;
    many = current || voltage ? many + 1 : 0;
    return many < 3 ? Fault::None : current ? Fault::OverCurrent : Fault::OverVoltage;
  }

  // True when a voltage stays on the output that is off: in one second it did not fall by 2 %. A capacitor that empties falls faster.
  bool staysUp(uint32_t now, const Reading &r) {
    if (!r.ok || !(r.outMv > FOREIGN_MV)) {
      upReadings = 0;
      return false;
    }
    if (!upReadings++ || now - upAt >= 1000) {
      const bool stays = upReadings > 3 && r.outMv > 0.98f * upMv;
      upReadings = 1;
      upAt = now;
      upMv = r.outMv;
      return stays;
    }
    return false;
  }

  // The offsets of the parts can put the real limit this far below the set one, so from here on the limit may be at work.
  bool nearLimit(const Reading &r) const { return r.outMa > (1 - LIMIT_SHARE) * setMa - LIMIT_MA; }
  // Lower than the worst DAC can explain.
  static bool tooLow(const Reading &r, float wanted) { return r.outMv < wanted * (1 - TRIM_SHARE) - TRIM_MV; }

  void ramp(uint32_t passed) {
    const float step = RAMP_MV_PER_MS * (passed > 100 ? 100 : passed), left = setMv - rampMv;
    if (fabsf(left) <= step) {
      rampMv = setMv;
      state_ = State::On;
    } else {
      rampMv += left > 0 ? step : -step;
      state_ = State::Ramp;
    }
  }

  // The ADC is more exact than the DAC, so it corrects the DAC slowly and by a small amount at most. Not while the current limit may hold the voltage down.
  void trimSlowly(uint32_t now, const Reading &r) {
    if (state_ != State::On || nearLimit(r) || tooLow(r, setMv)) trimAt = now;
    if (now - trimAt < 100) return;
    trimAt = now;
    float step = (setMv - r.outMv) / 4;
    step = step > 10 ? 10 : step < -10 ? -10 : step;
    const float most = TRIM_SHARE * setMv + TRIM_MV;
    trimMv = trimMv + step > most ? most : trimMv + step < -most ? -most : trimMv + step;
  }

  State state_ = State::Off;
  Fault fault_ = Fault::None;
  Reading seen = {false, 0, 0, 0, NAN, false};
  int setMv = 0, setMa = 0, many = 0, upReadings = 0;
  float rampMv = 0, trimMv = 0, lastMv = 0, upMv = 0;
  uint32_t last = 0, onAt = 0, trimAt = 0, upAt = 0;
  bool started = false;
};
