// Tests of control.h on a PC. No board and no parts are needed. Values follow the default config.
#include <stdio.h>
#include "../include/config.h"
#include "../include/control.h"

int failed = 0;
void check(const char *name, bool ok) {
  printf("%s %s\n", ok ? "PASS" : "FAIL", name);
  if (!ok) failed++;
}
bool near(float a, float b, float most) { return fabsf(a - b) <= most; }

struct Bench {
  Supply s;
  uint32_t now = 1000;
  Reading r = {true, 0, 0, 15000, 25, true};
  Output o = {false, 0, 0};
  Output step(uint32_t ms = 5) { return o = s.update(now += ms, r); }
  const char *say(const char *text) { return s.command(parse(text), now); }
  // An ideal output: the voltage follows the DAC.
  void follow(int steps) {
    for (int i = 0; i < steps; i++) {
      step();
      r.outMv = o.enable ? o.voltageCode * 0.5f * V_GAIN - V_BIAS_MV : 0;
    }
  }
  void start(const char *volts = "V 5000", const char *amps = "I 500") {
    step();
    say(volts);
    say(amps);
    say("ON");
    follow(200);
  }
};

void testScaling() {
  check("Zero volt gives DAC code zero", voltageCode(0) == 0 && currentCode(0, 0) == 0);
  check("10 V fits in the DAC and comes back within 5 mV", voltageCode(10000) < DAC_MAX && near(voltageCode(10000) * 0.5f * V_GAIN - V_BIAS_MV, 10000, 5));
  check("1 A fits in the DAC, with the current of the board added", currentCode(1000, 10000) < DAC_MAX && currentCode(1000, 10000) > currentCode(1000, 0));
  check("Too much asked stops at the top of the DAC, it does not wrap", voltageCode(99999) == DAC_MAX && currentCode(99999, 0) == DAC_MAX);
  check("ADC of the output reads 10 V", near(outputMv((int16_t)(10000 / V_DIVIDER / 0.125f)), 10000, 2));
  check("ADC of the current reads 1 A and never less than zero", near(outputMa((int16_t)(1000 * SENSE_MV_PER_MA / 0.125f), 0), 1000, 1) && outputMa(0, 10000) == 0);
  check("Heat sensor reads 25 C and 75 C", near(sinkC((int16_t)(1650 / 0.125f)), 25, 0.5f) && near(sinkC((int16_t)(423 / 0.125f)), 75, 1));
  check("A loose or shorted heat sensor is no number", isnan(sinkC((int16_t)(3300 / 0.125f))) && isnan(sinkC(0)) && isnan(sinkC(-5)));
}

void testCommands() {
  check("Good commands are read", parse("V 5000").command == Command::SetVoltage && parse("V 5000").value == 5000 && parse("I 100").value == 100 && parse("ON").command == Command::On);
  const char *const bad[] = {"", " ", "V", "V ", "V5000", "V -5", "V 5.0", "V 5000 ", "V  5000", "v 5000", "V 5000x", "V 0x10", "ONN", "ON ", "V 99999999999999999999", "I 1e3", "W 5000"};
  bool all = parse(nullptr).command == Command::Bad;
  for (const char *text : bad) all = all && parse(text).command == Command::Bad;
  check("Bad commands are refused as a whole", all);
  check("Values outside the limits are refused, not cut", parse("V 10001").command == Command::Bad && parse("V 499").command == Command::Bad && parse("I 1001").command == Command::Bad && parse("I 99").command == Command::Bad);
  Bench b;
  b.start();
  b.say("V 99999");
  check("A bad command changes nothing", b.s.voltage() == 5000 && b.s.state() == State::On);
}

void testStart() {
  Bench b;
  check("The output is off at the start", !b.step().enable && b.o.voltageCode == 0 && b.o.currentCode == 0 && b.s.state() == State::Off);
  check("ON needs V and I first", b.say("ON") != nullptr && !b.step().enable);
  b.say("V 5000");
  b.say("I 500");
  check("Setting V and I does not start the output", !b.step().enable);
  b.say("ON");
  float most = 0, before = 0;
  bool over = false;
  for (int i = 0; i < 300; i++) {
    b.follow(1);
    most = fmaxf(most, b.r.outMv - before);
    before = b.r.outMv;
    over = over || b.r.outMv > 5010;
  }
  check("The voltage ramps up to the set value without passing it", most <= 5 * RAMP_MV_PER_MS + 6 && near(before, 5000, 6) && !over && b.s.state() == State::On);
  Bench c;
  c.step();
  c.say("V 5000");
  c.say("I 500");
  c.r.outMv = 3000;
  c.step();
  check("ON is refused when something else drives the output", c.say("ON") != nullptr && !c.step().enable);
  Bench d;
  check("ON is refused before the first reading", (d.say("V 5000"), d.say("I 500"), d.say("ON")) != nullptr);
}

void testStop() {
  Bench b;
  b.start();
  b.say("OFF");
  check("OFF stops at once", !b.step().enable && b.o.voltageCode == 0);
  Bench c;
  c.start();
  c.r.switchOn = false;
  check("The hand switch stops the output", !c.step().enable && c.s.state() == State::Off);
  c.r.switchOn = true;
  c.follow(100);
  check("Closing the switch again does not start the output", !c.o.enable && c.s.state() == State::Off);
}

void testFaults() {
  struct { const char *name; void (*make)(Reading &); Fault fault; int samples; } const cases[] = {
      {"Heat sink at 75 C stops at once", [](Reading &r) { r.sink = 75; }, Fault::Hot, 1},
      {"A dead chip stops at once", [](Reading &r) { r.ok = false; }, Fault::Reading, 1},
      {"A loose heat sensor stops at once", [](Reading &r) { r.sink = NAN; }, Fault::Reading, 1},
      {"Input too low stops at once", [](Reading &r) { r.inMv = 12000; }, Fault::Input, 1},
      {"Input too high stops at once", [](Reading &r) { r.inMv = 17000; }, Fault::Input, 1},
      {"Current above the limit stops after 3 readings", [](Reading &r) { r.outMa = 650; }, Fault::OverCurrent, 3},
      {"Voltage above the set value stops after 3 readings", [](Reading &r) { r.outMv = 5700; }, Fault::OverVoltage, 3}};
  for (const auto &one : cases) {
    Bench b;
    b.start();
    const Reading good = b.r;
    one.make(b.r);
    bool early = false;
    for (int i = 1; i < one.samples; i++) early = early || !b.step().enable;
    b.step();
    bool ok = !early && !b.o.enable && b.o.voltageCode == 0 && b.s.state() == State::Fault && b.s.fault() == one.fault;
    b.r = good;
    b.r.outMv = b.r.outMa = 0;
    b.follow(400);
    ok = ok && !b.o.enable && b.say("ON") != nullptr && !b.step().enable;  // no restart by itself, and none without CLEAR
    ok = ok && !b.say("CLEAR") && !b.step().enable;                        // CLEAR alone does not start it
    ok = ok && !b.say("ON") && b.step().enable;
    check(one.name, ok);
  }
  Bench b;
  b.start();
  b.r.sink = 80;
  b.step();
  b.r.sink = 65;
  b.step();
  check("CLEAR is refused until the heat sink is below 60 C", b.say("CLEAR") != nullptr && (b.r.sink = 55, b.step(), b.say("CLEAR")) == nullptr);
  Bench c;
  c.start();
  c.r.outMa = 650;
  c.step();
  c.step();
  c.r.outMa = 400;
  c.step();
  c.r.outMa = 650;
  c.step();
  check("One noisy reading does not trip", c.step().enable);
}

void testLimitAndTrim() {
  Bench b;
  b.start();
  b.r.outMa = 500;
  b.r.outMv = 1200;
  const int before = b.o.voltageCode;
  for (int i = 0; i < 1000; i++) b.step();
  check("In current limit the output stays on and the voltage is not pushed up", b.o.enable && b.s.limiting() && b.o.voltageCode == before);
  Bench c;
  c.start();
  for (int i = 0; i < 1000; i++) {  // a DAC that gives 2 % too little
    c.step();
    c.r.outMv = 0.98f * (c.o.voltageCode * 0.5f * V_GAIN - V_BIAS_MV);
  }
  check("The slow correction takes out an error of 2 %", near(c.r.outMv, 5000, 15));
  c.r.outMv = 4750;  // still inside what a bad DAC can do
  for (int i = 0; i < 5000; i++) c.step();
  check("The slow correction has an end", c.o.voltageCode <= voltageCode(5000 * (1 + TRIM_SHARE) + TRIM_MV + 1));
  Bench d;
  d.start("V 10000");
  d.say("V 2000");
  bool on = true;
  for (int i = 0; i < 1500; i++) {  // a big capacitor at the output goes down slower than the ramp
    d.step();
    on = on && d.o.enable;
    d.r.outMv = fmaxf(2000, d.r.outMv - 10);
  }
  check("Going down with a big capacitor is not a fault", on);
  Bench e;
  e.now = 0xFFFFFF00u;
  e.start();
  check("The clock may wrap while the output is on", e.o.enable && e.s.state() == State::On && near(e.r.outMv, 5000, 6));
}

void testVoltageWhileOff() {
  Bench b;
  b.r.outMv = 14800;  // a shorted pass transistor, the output was never on
  for (int i = 0; i < 20; i++) b.step();
  check("A short time of voltage while off is no fault yet", b.s.state() == State::Off);
  for (int i = 0; i < 400; i++) b.step();
  check("Voltage that stays while off is a fault with its own name", b.s.state() == State::Fault && !strcmp(b.s.name(), "VOLTAGE WHILE OFF") && !b.o.enable);
  check("Its text says to pull the adapter plug, and does not blame the transistor alone", b.s.advice() && strstr(b.s.advice(), "Pull the adapter plug") && strstr(b.s.advice(), "something outside"));
  check("CLEAR is refused while the voltage is there", b.say("CLEAR") != nullptr && b.s.state() == State::Fault);
  b.r.outMv = 0;
  b.follow(400);
  check("It stays shown after the voltage is gone, until CLEAR", b.s.state() == State::Fault && !b.say("CLEAR") && b.s.state() == State::Off && !b.s.advice());
  Bench c;
  c.start();
  c.r.outMv = 14800;
  for (int i = 0; i < 400; i++) c.step();
  check("After a trip or OFF the same fault takes over", !strcmp(c.s.name(), "VOLTAGE WHILE OFF"));
  Bench d;
  d.start("V 10000");
  d.say("OFF");
  bool quiet = true;
  for (int i = 0; i < 6000; i++) {  // 10000 uF through the resistors of the board
    d.r.outMv *= expf(-0.005f / (BLEED_OHM * 0.01f));
    d.step();
    quiet = quiet && d.s.state() == State::Off;
  }
  check("A big capacitor that empties is no fault", quiet);
  Bench e;
  e.r.outMv = 14800;
  for (int i = 0; i < 1000; i++) {
    e.r.outMv = i / 150 % 2 ? 14000 : 14800;  // a load that switches
    e.step();
  }
  check("A changing load does not hide the voltage", !strcmp(e.s.name(), "VOLTAGE WHILE OFF"));
  Bench f;
  f.r.ok = false;
  f.step();
  check("Off without a reading does not just say OFF", strcmp(f.s.name(), "OFF") != 0);
}

void testWeakLimit() {
  struct { const char *volts, *amps; float mv, ma; } const cases[] = {{"V 5000", "I 100", 2000, 78}, {"V 10000", "I 1000", 6000, 927}};
  for (const auto &one : cases) {  // offsets of the parts put the real limit below the set one
    Bench b;
    b.start(one.volts, one.amps);
    b.r.outMv = one.mv;
    b.r.outMa = one.ma;
    const int before = b.o.voltageCode;
    for (int i = 0; i < 5000; i++) b.step();
    char name[80];
    snprintf(name, sizeof(name), "A limit that really sits at %.0f mA is seen and winds nothing up", one.ma);
    check(name, b.s.limiting() && !strcmp(b.s.name(), "LIMIT") && b.o.voltageCode == before);
    b.r.outMv = b.s.voltage() - 60;  // only just in the limit
    for (int i = 0; i < 5000; i++) b.step();
    snprintf(name, sizeof(name), "Just at %.0f mA it says near the limit and corrects nothing", one.ma);
    check(name, !strcmp(b.s.name(), "NEAR LIMIT") && b.o.voltageCode == before);
  }
}

int main() {
  testScaling();
  testCommands();
  testStart();
  testStop();
  testFaults();
  testLimitAndTrim();
  testVoltageWhileOff();
  testWeakLimit();
  printf(failed ? "RESULT %d FAILED\n" : "RESULT OK\n", failed);
  return failed ? 1 : 0;
}
