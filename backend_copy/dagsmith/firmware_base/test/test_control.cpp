// Runs on a PC. Tests the pump decisions with the project's own limits. It does not test any hardware.
#include <stdio.h>
#include "../include/config.h"
#include "../include/control.h"

static int failures = 0;
static void check(const char *name, bool ok) {
  printf("%s %s\n", ok ? "PASS" : "FAIL", name);
  if (!ok) failures++;
}
static const ControlConfig CFG = {DRY_PERCENT, WET_PERCENT, MAX_RUN_MS, REST_MS, MAX_FAILED_RUNS, MAX_DAY_MS};
static const ControlConfig NO_DAY_LIMIT = {DRY_PERCENT, WET_PERCENT, MAX_RUN_MS, REST_MS, MAX_FAILED_RUNS, UINT32_MAX};
static const uint32_t DAY = 24 * 3600000UL;
static const uint32_t STEP = 200;

int main() {
  const int dry = DRY_PERCENT, wet = WET_PERCENT;
  {
    PumpControl p(CFG);
    check("stays off while soil is wet enough", !p.update(0, dry + 1));
    check("starts when soil is dry", p.update(STEP, dry));
    check("keeps running between the two limits", p.update(2 * STEP, wet - 1));
    check("stops when soil is wet", !p.update(3 * STEP, wet));
    check("rests before the next run", !p.update(3 * STEP + REST_MS - 1, 0));
    check("runs again after the rest", p.update(3 * STEP + REST_MS, 0));
  }
  {
    PumpControl p(CFG);
    p.update(0, 0);
    check("never runs longer than the limit", p.update(MAX_RUN_MS - 1, 0) && !p.update(MAX_RUN_MS, 0));
  }
  {
    PumpControl p(CFG);
    uint32_t t = 0;
    for (int i = 0; i < MAX_FAILED_RUNS; i++) {
      p.update(t, 0);
      p.update(t += MAX_RUN_MS, 0);
      t += REST_MS;
    }
    check("locks when watering does not help", !p.update(t, 0) && p.state() == PumpState::Locked && !p.update(t + REST_MS, 0));
    p.resume(t);
    check("a person can clear the lock, rest still applies", !p.update(t + 1, 0) && p.update(t + REST_MS, 0));
  }
  {
    PumpControl p(NO_DAY_LIMIT);  // a big pot: every run helps a little, none reaches the wet limit
    uint32_t t = 0;
    bool ran = true;
    for (int i = 0; i < MAX_FAILED_RUNS + 2; i++) {
      ran = ran && p.update(t, 2 * i);
      p.update(t += MAX_RUN_MS, 2 * i);
      t += REST_MS;
    }
    check("slow but useful watering never locks", ran && p.state() != PumpState::Locked);
  }
  {
    PumpControl p(CFG);
    p.update(0, 0);
    check("a sensor fault stops the pump at once", !p.update(STEP, -1) && p.state() == PumpState::SensorFault);
    check("a flickering sensor cannot skip the rest", !p.update(2 * STEP, 0));
  }
  {
    PumpControl p(CFG);
    uint32_t t = 0;
    for (int i = 0; i < MAX_FAILED_RUNS; i++) {
      p.update(t, 0);
      p.update(t += STEP, -1);
      t += REST_MS;
    }
    check("runs cut off by a sensor fault count as failed", !p.update(t, 0) && p.state() == PumpState::Locked);
    check("a lock is remembered over a restart", !p.automatic());
  }
  {
    PumpControl on(CFG), off(CFG);
    on.boot(true, 0, 0);
    off.boot(false, 0, 0);
    check("rests first after a restart", !on.update(0, 0) && !on.update(REST_MS - 1, 0) && on.update(REST_MS, 0) && on.automatic());
    check("a stopped pump stays off after a restart", !off.update(0, 0) && !off.update(2 * REST_MS, 0) && !off.automatic());
  }
  {
    // A leak: every run looks useful, but the soil is dry again soon after.
    ControlConfig cfg = CFG;
    cfg.restMs = 60000;
    PumpControl p(cfg);
    uint32_t t = 0, on = 0;
    for (; t < DAY && p.state() != PumpState::Locked; t += STEP)
      if (p.update(t, p.state() == PumpState::Resting ? dry + MIN_RISE : dry)) on += STEP;
    check("a leak locks the pump at the daily limit", p.state() == PumpState::Locked && p.dayLimitReached() && on <= MAX_DAY_MS);
    check("the daily limit stays locked the next day", !p.update(t + 2 * DAY, 0) && !p.automatic());
    p.resume(t + 2 * DAY);
    check("a person starts the day's count again", p.dayMs() == 0 && p.update(t + 2 * DAY + cfg.restMs, 0));
  }
  {
    PumpControl p(CFG), full(CFG);
    p.boot(true, 0, MAX_DAY_MS - STEP);
    full.boot(true, 0, MAX_DAY_MS);
    p.update(0, 0);
    check("pumping before a restart still counts", p.update(REST_MS, 0) && !p.update(REST_MS + STEP, 0) && p.state() == PumpState::Locked);
    check("a restart cannot clear a full day", !full.update(0, 0) && full.state() == PumpState::Locked);
  }
  {
    PumpControl p(CFG);
    p.boot(true, 0, MAX_DAY_MS - STEP);
    p.update(DAY - 1, wet);
    const uint32_t before = p.dayMs();
    p.update(DAY + 3600000UL, wet);
    check("pumping counts for a full day, then is forgotten", before == MAX_DAY_MS - STEP && p.dayMs() == 0);
  }
  {
    PumpControl p(CFG);
    p.update(0, 0);
    p.stop();
    check("stop stays stopped", !p.update(STEP, 0) && !p.update(STEP + REST_MS * 2, 0));
  }
  {
    PumpControl p(CFG);
    const uint32_t start = UINT32_MAX - MAX_RUN_MS / 2;  // millis() wraps during this run
    p.update(start, 0);
    check("time limit survives the 49-day clock wrap", p.update(start + MAX_RUN_MS - 1, 0) && !p.update(start + MAX_RUN_MS, 0));
  }
  {
    Calibration none, swapped, good;
    swapped.dryRaw = 1200, swapped.wetRaw = 2800;
    good.dryRaw = 2800, good.wetRaw = 1200;
    check("no watering without calibration", moisturePercent(2000, none) == -1 && moisturePercent(2000, swapped) == -1);
    check("percent follows the calibration", moisturePercent(2800, good) == 0 && moisturePercent(1200, good) == 100 && moisturePercent(2000, good) == 50);
    check("loose or shorted sensor is a fault", moisturePercent(4095, good) == -1 && moisturePercent(0, good) == -1);
    Calibration close, loose, wide;
    close.dryRaw = 2000, close.wetRaw = 1700;
    loose.dryRaw = 2800, loose.wetRaw = 0;
    wide.dryRaw = 3900, wide.wetRaw = 100;
    check("useless calibration is refused", !close.valid() && !loose.valid());
    check("a loose wire is a fault with any calibration", moisturePercent(0, wide) == -1 && moisturePercent(4095, wide) == -1);
    SoilFilter f;
    int low = 100, high = 0;
    for (int i = 0; i < 400; i++) {
      const int percent = f.percent(2000 + (i % 2 ? 160 : -160), good);  // 10 percent up and down
      if (i >= 100) low = percent < low ? percent : low, high = percent > high ? percent : high;
    }
    check("noise is averaged away", low >= 49 && high <= 51);
    check("the average never hides a fault", f.percent(0, good) == -1);
  }
  {
    // Made-up soil: gains water while the pump runs, dries slowly. Checks the loop, not real soil.
    PumpControl p(NO_DAY_LIMIT);
    double soil = wet;
    uint32_t on = 0, runs = 0, longest = 0;
    bool was = false, bounded = true;
    const double gain = 2.0 * (wet - dry) * STEP / MAX_RUN_MS, loss = (wet - dry) * STEP / (4.0 * REST_MS);
    for (uint32_t t = 0; t < 40 * REST_MS && t < 4000000000u; t += STEP) {
      const bool run = p.update(t, (int)soil);
      soil += run ? gain : -loss;
      if (soil < dry - 5 || soil > wet + 5) bounded = false;
      if (run && !was) runs++, on = 0;
      if (run) on += STEP;
      if (on > longest) longest = on;
      was = run;
    }
    check("simulated soil stays between the limits over many cycles", bounded && runs >= 3 && longest <= MAX_RUN_MS + STEP);
  }
  printf("%s\n", failures ? "RESULT FAILED" : "RESULT OK");
  return failures ? 1 : 0;
}
