// Runs on a PC. Closes the loop around the project's own control.h with an invented pot of soil. It simulates no circuit.
// Lines it prints: ASSUME name|value|unit|meaning, SCENARIO id, P time moisture reading pump_seconds, STAT ..., PASS/FAIL text, RESULT.
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <vector>
#include "config.h"
#include "control.h"

static const uint32_t STEP = 200;          // main.cpp reads the sensor this often
static const int POINTS = 200;             // per scenario, whatever its length
static const double HOUR = 3600000.0;

// Everything here is an assumption, and every value is printed.
static const double START_ABOVE_DRY = 5, ML_FOR_FULL_RANGE = 500, PUMP_ML_PER_S = 100.0 / 60, DRY_PER_HOUR = 0.5, FAST_DRY_PER_HOUR = 50;
static const double SOAK_SECONDS = 120, TANK_ML = 60;
static const int HELPFUL_RISE = 2;         // percent, the firmware's own rule written again so a change there is noticed
static const int RAW_DRY = 2800, RAW_WET = 1200, RAW_NOISE = 8, RAW_UNPLUGGED = 0;

static void assume(const char *name, double value, const char *unit, const char *meaning) { printf("ASSUME %s|%g|%s|%s\n", name, value, unit, meaning); }

struct Scenario {
  const char *id;
  double hours, start;  // start: moisture in percent
  double dryPerHour = DRY_PER_HOUR;
  double tankMl = 1e9;
  bool blocked = false, unplug = false, stuckDry = false;
  uint32_t clock = 0;  // millis() when it starts
};

struct Outcome {
  uint32_t worstDay = 0, longest = 0, onMs = 0, runs = 0, onAfterUnplug = 0;
  bool rested = true, startedDry = true, trusted = true, stoppedWet = true, gaveUp = true, tankEmpty = false, unplugged = false;
  double ml = 0;
  PumpState end = PumpState::Idle;
  const char *endName = "";
  std::vector<uint32_t> switches;  // times since the start, to compare two runs
};

static int failures = 0;
static void check(bool ok, const char *text) {
  printf("%s %s\n", ok ? "PASS" : "FAIL", text);
  if (!ok) failures++;
}

static Outcome play(const Scenario &s, bool print) {
  Calibration cal;
  cal.dryRaw = RAW_DRY, cal.wetRaw = RAW_WET;
  PumpControl pump({DRY_PERCENT, WET_PERCENT, MAX_RUN_MS, REST_MS, MAX_FAILED_RUNS, MAX_DAY_MS});
  SoilFilter soil;
  Outcome o;
  double water = s.start, sensed = s.start, tank = s.tankMl;  // sensed follows water while it soaks in
  uint32_t seed = 1, on = 0, stopped = 0, bucketOn = 0;
  int failed = 0, startPercent = 0;
  bool was = false, judge = false;
  const uint64_t steps = (uint64_t)(s.hours * HOUR / STEP), bucket = steps / POINTS + 1;
  std::vector<uint32_t> minutes((size_t)(s.hours * 60) + 1);  // pumping time in each minute
  for (uint64_t i = 0; i < steps; i++) {
    const uint32_t t = (uint32_t)(i * STEP);
    seed = seed * 1103515245u + 12345u;
    const int noise = (int)(seed >> 16) % (2 * RAW_NOISE + 1) - RAW_NOISE;
    int raw = (int)(RAW_DRY - sensed * (RAW_DRY - RAW_WET) / 100) + noise;
    if (s.unplug && was && on >= 1000) o.unplugged = true;
    if (o.unplugged) raw = RAW_UNPLUGGED;
    if (s.stuckDry) raw = RAW_DRY;
    const int percent = soil.percent(raw, cal);
    const bool run = pump.update(s.clock + t, percent);

    // The checks measure the pump from outside. They never ask the firmware what it thinks.
    if (run != was) o.switches.push_back(t);
    if (judge && percent >= 0 && t - stopped >= REST_MS) {
      judge = false;
      failed = percent >= startPercent + HELPFUL_RISE ? 0 : failed + 1;
    }
    if (run && !was) {
      startPercent = percent;
      if (o.runs++ && t - stopped < REST_MS) o.rested = false;
      if (percent > DRY_PERCENT) o.startedDry = false;
      if (failed >= MAX_FAILED_RUNS) o.gaveUp = false;
      on = 0;
    }
    if (run) {
      minutes[t / 60000] += STEP;
      on += STEP, o.onMs += STEP, bucketOn += STEP;
      if (on > o.longest) o.longest = on;
      if (percent < 0) o.trusted = false;
      if (percent >= WET_PERCENT) o.stoppedWet = false;
      if (o.unplugged) o.onAfterUnplug += STEP;
    } else if (was) {
      stopped = t;
      if (percent >= WET_PERCENT) failed = 0;
      else judge = true;
    }
    was = run;

    if (run && !s.blocked && tank > 0) {
      const double ml = PUMP_ML_PER_S * STEP / 1000;
      tank -= ml, o.ml += ml, water += 100 * ml / ML_FOR_FULL_RANGE;
    }
    if (tank <= 0) o.tankEmpty = true;
    water -= s.dryPerHour * STEP / HOUR;
    water = water < 0 ? 0 : water > 100 ? 100 : water;
    sensed += (water - sensed) * STEP / (SOAK_SECONDS * 1000);
    if ((i + 1) % bucket == 0 || i + 1 == steps) {
      if (print) printf("P %.0f %.1f %d %.1f\n", (t + STEP) / 1000.0, water, percent, bucketOn / 1000.0);
      bucketOn = 0;
    }
  }
  uint32_t day = 0;
  for (size_t m = 0; m < minutes.size(); m++) {
    day += minutes[m] - (m >= 1440 ? minutes[m - 1440] : 0);
    if (day > o.worstDay) o.worstDay = day;
  }
  o.end = pump.state(), o.endName = pump.name();
  return o;
}

static Outcome show(const Scenario &s) {
  printf("SCENARIO %s\n", s.id);
  const Outcome o = play(s, true);
  printf("STAT hours=%g runs=%u pump_s=%.1f longest_s=%.1f water_ml=%.0f end=%s\n", s.hours, (unsigned)o.runs, o.onMs / 1000.0, o.longest / 1000.0, o.ml, o.endName);
  check(o.longest <= MAX_RUN_MS, "No single pump run is longer than the limit");
  check(o.rested, "The pump always rests long enough between runs");
  check(o.startedDry, "The pump starts only when the soil reads dry");
  check(o.trusted, "The pump never runs on a reading that cannot be trusted");
  check(o.stoppedWet, "The pump stops as soon as the soil reads wet");
  check(o.gaveUp, "The pump never runs again after too many failed runs");
  check(o.worstDay <= MAX_DAY_MS, "The pump never runs longer than the daily limit in any 24 hours");
  return o;
}

int main() {
  assume("start_above_dry", START_ABOVE_DRY, "%", "Moisture above the dry limit when normal watering starts");
  assume("range_water", ML_FOR_FULL_RANGE, "mL", "Water that moves this pot from the dry reading to the wet reading");
  assume("pump_flow", PUMP_ML_PER_S * 60, "mL/min", "Pump flow, the same at every moment");
  assume("drying", DRY_PER_HOUR, "%/hour", "Moisture lost in normal drying");
  assume("fast_drying", FAST_DRY_PER_HOUR, "%/hour", "Moisture lost with a leaking pot or fast drying");
  assume("soak", SOAK_SECONDS, "s", "Time constant for water to reach the sensor");
  assume("tank", TANK_ML, "mL", "Water left in the nearly empty tank");
  assume("raw_dry", RAW_DRY, "counts", "Sensor reading saved for dry soil");
  assume("raw_wet", RAW_WET, "counts", "Sensor reading saved for wet soil");
  assume("raw_noise", RAW_NOISE, "counts", "Random sensor noise, plus or minus");
  assume("raw_unplugged", RAW_UNPLUGGED, "counts", "Reading of an unplugged sensor, held at zero by its resistor. Without one it can read anything");

  const double dry = DRY_PERCENT - 1, cycle = (MAX_RUN_MS + REST_MS) / HOUR, giveUp = (MAX_FAILED_RUNS + 2) * cycle;
  auto locked = [](const Outcome &o) { return o.end == PumpState::Locked && o.runs == MAX_FAILED_RUNS; };
  {
    const Outcome o = show({"normal", 168, DRY_PERCENT + START_ABOVE_DRY});
    check(o.runs > 0, "The pump waters when the soil gets dry");
  }
  {
    Scenario s{"pump_blocked", giveUp, dry};
    s.blocked = true;
    check(locked(show(s)), "It locks after the allowed number of failed runs");
  }
  {
    Scenario s{"tank_empty", 168, dry};
    s.tankMl = TANK_ML;
    const Outcome o = show(s);
    check(o.tankEmpty || o.end == PumpState::Locked, "The tank ran empty, or the pump locked before that");
    check(o.end == PumpState::Locked, "It ends locked instead of running dry again and again");
  }
  {
    Scenario s{"sensor_unplugged", 2 * cycle, dry};
    s.unplug = true;
    const Outcome o = show(s);
    check(o.unplugged && o.onAfterUnplug == 0 && o.end == PumpState::SensorFault, "The pump stops at the first bad reading and stays off");
  }
  {
    Scenario s{"sensor_stuck_dry", giveUp, dry};
    s.stuckDry = true;
    const Outcome o = show(s);
    check(locked(o) && o.onMs <= MAX_FAILED_RUNS * MAX_RUN_MS, "It locks, so a stuck sensor cannot empty the tank");
  }
  {
    Scenario s{"fast_drying", 24, dry};
    s.dryPerHour = FAST_DRY_PER_HOUR;
    check(show(s).runs > 0, "The pump waters when the soil gets dry");
  }
  {
    Scenario s{"clock_wrap", giveUp, dry};
    s.blocked = true;
    const std::vector<uint32_t> plain = play(s, false).switches;
    s.clock = 0u - (MAX_RUN_MS + REST_MS / 2);  // wraps in the first rest
    const bool inRest = play(s, false).switches == plain;
    s.clock = 0u - MAX_RUN_MS / 2;  // wraps in the first run
    const Outcome o = show(s);
    check(inRest && o.switches == plain, "It behaves the same when the 49-day clock starts over in a run or a rest");
  }
  printf("%s\n", failures ? "RESULT FAILED" : "RESULT OK");
  return failures ? 1 : 0;
}
