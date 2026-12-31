// Runs on a PC. Tests the protocol and every decision with the project's own numbers. It does not test any hardware.
// With "codec" as argument it reads lines in hex and prints what it makes of them, so the Python side can be compared.
#include <math.h>
#include <stdio.h>
#include <string>
#include <vector>
#include "../include/config.h"
#include "../include/control.h"

static int failures = 0;
static void check(const std::string &name, bool ok) {
  printf("%s %s\n", ok ? "PASS" : "FAIL", name.c_str());
  if (!ok) failures++;
}

struct Heard {
  Kind kind;
  uint32_t seq;
  std::vector<std::string> field;
};

struct Probe {  // the only way past the public side of Control
  static void put(Control &c, State s) { c.state_ = s; }
  static void go(Control &c, State s) { c.go(s); }
  static void fail(Control &c, Code code) { c.fail(code, "test"); }
  static bool belt(const Control &c) { return c.belt_; }
};

static std::string line(Kind kind, uint32_t seq, const std::string &payload) {
  char out[MAX_FRAME + 1];
  return std::string(out, encodeFrame(out, kind, seq, payload.c_str()));
}
static Reason decoded(const std::string &text, Frame &f) { return decodeFrame(text.data(), text.size(), f); }
static std::string sealed(const std::string &body) {  // any body with a good checksum
  char sum[8];
  snprintf(sum, sizeof(sum), "*%04X", crc16(body.data(), body.size()));
  return "~" + body + sum;
}

// The machine around the controller, as simple as it can be, and a host that behaves unless a test tells it not to.
struct Rig {
  Control c;
  Inputs in;
  uint32_t now, seq = 0, boot = 7, beat = 0;
  double pulses = 0, x = -1000, y = -1000, factor = 1;  // x and y: where the object and a second one lie, 0 is the entry beam
  bool alive = true, acks = true, turns = true, ghost = false;
  std::string rx, reply = "red", percent = "99";
  std::vector<Heard> got;
  int requests = 0;

  explicit Rig(uint32_t start = 1000, Boot reason = Boot::PowerOn) : now(start) {
    clean();
    beat = now - 1000;
    c.begin(now, reason, boot);
  }
  void clean() {
    in.entry = 2800;
    for (int &b : in.bin) b = 2800;
    in.supplyMv = 12000;
    in.stopClosed = in.railOn = true;
    in.button = false;
  }
  void say(Kind kind, const std::string &payload) { rx += line(kind, ++seq, payload); }
  std::string result(const std::string &category, const std::string &sure) const {
    return std::to_string(boot) + "," + std::to_string(requests) + "," + category + "," + sure;
  }
  void tick(uint32_t ms = STEP_MS) {
    for (uint32_t t = 0; t < ms; t += STEP_MS) {
      now += STEP_MS;
      if (alive && now - beat >= 250) {
        beat = now;
        say(Kind::Status, "1");
      }
      const double mm = turns && c.out.duty ? SPEED_MM_S * factor * STEP_MS / 1000.0 : 0;
      pulses += mm * 1e6 / NM_PER_PULSE;
      in.pulses = (uint32_t)pulses;
      if (x > -1000 || y > -1000) {
        in.entry = ghost ? 1000 : 2800;
        for (int &b : in.bin) b = 2800;
        for (double *o : {&x, &y}) {
          if (*o <= -1000) continue;
          *o += *o > CAMERA_MM + 200 ? 3 : mm;  // past the end of the belt it falls
          if (fabs(*o) < OBJECT_MM / 2) in.entry = 1000;
          for (int n = 0; n < BINS; n++)
            if (*o > CAMERA_MM + 200 && *o < CAMERA_MM + 206 && c.out.angle == BIN_ANGLES[n]) in.bin[n] = 1000;
          if (*o >= CAMERA_MM + 206) *o = -1000;
        }
      }
      in.received = rx.data();
      in.receivedLength = rx.size();
      const Outputs &out = c.step(now, in);
      rx.clear();
      LineReader reader;
      for (size_t n = 0; n < out.txLength; n++)
        if (reader.push(out.tx[n])) hear(std::string(reader.line, reader.length));
    }
  }
  void hear(const std::string &text) {
    Frame f;
    if (decoded(text, f) != Reason::None) {
      check("the controller sends only good frames", false);
      return;
    }
    Heard h = {f.kind, f.seq, {}};
    for (int n = 0; n < f.count; n++) h.field.push_back(f.field[n]);
    got.push_back(h);
    const bool wants = f.kind == Kind::Ready || f.kind == Kind::ClassificationRequest || f.kind == Kind::Fault || (f.kind == Kind::Status && h.field[0] == "COMPLETED");
    if (wants && acks && alive) say(Kind::Ack, std::to_string(f.seq));
    if (f.kind == Kind::ClassificationRequest) {
      requests = atoi(h.field[1].c_str());
      if (!reply.empty()) say(Kind::ClassificationResult, result(reply, percent));
    }
  }
  void press() {
    in.button = true;
    tick(100);
    in.button = false;
    tick(100);
  }
  void arm() {
    tick(100);
    press();
  }
  bool until(State s, uint32_t most = 20000) {
    for (uint32_t t = 0; t < most && c.state() != s; t += STEP_MS) tick();
    return c.state() == s;
  }
  int count(Kind kind, const std::string &first = "", const std::string &second = "") const {
    int n = 0;
    for (const Heard &h : got) n += h.kind == kind && (first.empty() || h.field[0] == first) && (second.empty() || h.field[1] == second);
    return n;
  }
  bool off() const { return !c.out.duty && !c.out.servo && !c.out.lamp; }
  bool is(State s, Code code = Code::None) const { return c.state() == s && c.code() == code; }
};

static void codec() {
  Frame f;
  std::string text = line(Kind::ClassificationResult, 4294967295u, "7,3,red,98");
  check("a frame comes back as it was sent", text.back() == '\n' && decoded(text.substr(0, text.size() - 1), f) == Reason::None && f.kind == Kind::ClassificationResult && f.seq == 4294967295u && f.count == 4 && f.is(2, "red") && f.is(3, "98"));
  check("the checksum is CRC-16/CCITT-FALSE", crc16("123456789", 9) == 0x29B1);
  text = line(Kind::Status, 1, "1");
  bool caught = true;
  for (size_t n = 0; n + 1 < text.size(); n++)
    for (int bit = 0; bit < 8; bit++) {
      std::string bad = text.substr(0, text.size() - 1);
      bad[n] = (char)(bad[n] ^ 1 << bit);
      caught = caught && decoded(bad, f) != Reason::None;
    }
  check("every single flipped bit is caught", caught);
  check("a wrong checksum is refused as damaged", decoded("~1|STATUS|1|1|1*0000", f) == Reason::Damaged && f.seq == 0);
  check("another version is refused", decoded(sealed("2|STATUS|1|1|1"), f) == Reason::Version && decoded(sealed(""), f) == Reason::Version);
  check("an unknown type is refused, and its number is known", decoded(sealed("1|MOTOR|5|3|100"), f) == Reason::Unknown && f.seq == 5);
  check("a wrong length is refused", decoded(sealed("1|STATUS|5|2|1"), f) == Reason::Length && decoded(sealed("1|STATUS|5|01|1"), f) == Reason::Length);
  check("a wrong number of fields is refused", decoded(sealed("1|STATUS|5|3|1,1"), f) == Reason::Length && decoded(sealed("1|ACK|5|0|"), f) == Reason::Length);
  check("a number of 0 or above 32 bits is refused", decoded(sealed("1|STATUS|0|1|1"), f) == Reason::Damaged && decoded(sealed("1|STATUS|4294967296|1|1"), f) == Reason::Damaged);
  const std::string most = sealed("1|FAULT|1|75|," + std::string(74, 'a')), over = sealed("1|FAULT|1|77|," + std::string(76, 'a'));
  check("96 bytes are the longest line", most.size() == 94 && decoded(most, f) == Reason::None && over.size() == 96 && decoded(over, f) == Reason::Length);
  std::string nul = "1|FAULT|1|3|a,b";
  nul[12] = 0;
  check("an embedded NUL is refused", decoded(sealed(nul), f) == Reason::Damaged);
  char out[MAX_FRAME + 1];
  check("nothing that would not be a good frame is written", !encodeFrame(out, Kind::Fault, 1, "a|b,c") && !encodeFrame(out, Kind::Fault, 0, "a,b") && !encodeFrame(out, Kind::Ack, 1, "1,2") &&
                                                             !encodeFrame(out, Kind::Fault, 1, ("a," + std::string(90, 'x')).c_str()));

  LineReader reader;
  std::vector<Reason> found;
  auto feed = [&](const std::string &bytes) {
    for (char c : bytes)
      if (reader.push(c)) found.push_back(decodeFrame(reader.line, reader.length, f));
  };
  const std::string good = line(Kind::Status, 1, "1");
  feed(good.substr(0, 7));
  check("a split frame waits for its end", found.empty());
  feed(good.substr(7));
  check("a split frame is read when its end comes", found.size() == 1 && found[0] == Reason::None);
  found.clear();
  feed(good + good + "noise" + good + "\n\n");
  check("glued frames and noise are told apart", found.size() == 4 && found[0] == Reason::None && found[1] == Reason::None && found[2] == Reason::Damaged && found[3] == Reason::None);
  found.clear();
  feed("~" + std::string(5000, 'x') + "\n" + good);
  check("an endless line is refused as too long, and the next frame is read", found.size() == 2 && found[0] == Reason::Length && found[1] == Reason::None);
}

static void link() {
  {
    Rig r;
    r.acks = false;
    r.tick(2050);
    check("READY is sent again every 500 ms until it is acknowledged", r.count(Kind::Ready, "7", FIRMWARE_VERSION) == 5);
    bool rising = true;
    for (size_t n = 1; n < r.got.size(); n++) rising = rising && r.got[n].seq == r.got[n - 1].seq + 1;
    check("the numbers of the frames rise by one", rising);
    uint32_t second = 0;
    int seen = 0;
    for (const Heard &h : r.got)
      if (h.kind == Kind::Ready && ++seen == 2) second = h.seq;
    r.say(Kind::Ack, std::to_string(second));
    r.tick(500);
    const int before = r.count(Kind::Ready);
    r.tick(3000);
    check("an acknowledgment of any of the last four ends it", r.count(Kind::Ready) == before);
  }
  {
    Rig r;
    r.tick(5000);
    const int beats = r.count(Kind::Status, "IDLE");
    check("a STATUS comes every 250 ms as a sign of life", beats >= 19 && beats <= 21);
    r.got.clear();
    r.say(Kind::ResetRequest, "");
    const std::string asked = std::to_string(r.seq);
    r.tick();
    check("a reset over the cable is refused: only a person may do it", r.count(Kind::Nack, asked, "PRESS_BUTTON") == 1 && r.is(State::Idle));
    r.got.clear();
    r.rx += "~1|STATUS|999|1|1*0000\n" + sealed("1|MOTOR|9001|3|100") + "\n" + sealed("3|STATUS|9002|1|1") + "\n" + line(Kind::Status, 1, "1") + line(Kind::Ready, r.seq + 50, "1,x");
    r.tick();
    check("damaged, unknown, foreign and old frames are refused by name", r.count(Kind::Nack, "0", "DAMAGED") == 1 && r.count(Kind::Nack, "9001", "UNKNOWN") == 1 && r.count(Kind::Nack, "0", "VERSION") == 1 &&
                                                                              r.count(Kind::Nack, "1", "OLD") == 1 && r.count(Kind::Nack, std::to_string(r.seq + 50), "UNKNOWN") == 1);
    r.tick(300);
    check("a refused number does not block the next good frame", r.c.linked());
    r.got.clear();
    r.rx += "~1|ACK|99|1|5*0000\n" + line(Kind::Nack, r.seq + 1, "1,OLD") + line(Kind::Ack, 1, "1");
    r.tick();
    check("an ACK or NACK is never answered", r.count(Kind::Nack) == 1 && r.count(Kind::Ack) == 0);  // the damaged one cannot be known as an ACK
  }
  {
    Rig r;
    r.arm();
    check("a host that is there and a press lead to READY", r.is(State::Ready) && r.c.out.lamp);
    r.alive = false;
    r.tick(LINK_LOST_MS - 300);
    const bool still = r.is(State::Ready);
    r.tick(400);
    check("a silent host is a fault after 1 s", still && r.is(State::Fault, Code::Link) && r.off());
    r.seq = 0;  // the host program was started again
    r.alive = true;
    r.got.clear();
    r.tick(1500);
    check("a restarted host may count from 1 again, but the fault stays", r.c.linked() && r.is(State::Fault, Code::Link) && r.count(Kind::Nack) == 0);
  }
  {
    Rig r;
    r.arm();
    r.alive = false;
    for (int n = 0; n < 8; n++) {
      r.say(Kind::Status, "0");
      r.tick(250);
    }
    check("a host that says it does not work counts as silent", r.is(State::Fault, Code::Link));
  }
}

static void sorting() {
  static const State PATH[] = {State::Ready, State::ObjectDetected, State::InspectionRequested, State::ClassificationReceived, State::Sorting, State::Transporting, State::Verifying, State::Completed, State::Ready};
  for (int n = 0; n < BINS; n++) {
    Rig r;
    r.reply = BIN_NAMES[n];
    r.arm();
    r.x = 0;
    std::vector<State> seen = {r.c.state()};
    for (int t = 0; t < 1200; t++) {
      r.tick();
      if (r.c.state() != seen.back()) seen.push_back(r.c.state());
    }
    bool all = seen.size() == 9;
    for (size_t s = 0; all && s < 9; s++) all = seen[s] == PATH[s];
    int records = 0;
    for (const Heard &h : r.got) records += h.kind == Kind::Status && h.field == std::vector<std::string>{"COMPLETED", "1", BIN_NAMES[n], BIN_NAMES[n]};
    check(std::string("an object for bin ") + BIN_NAMES[n] + " goes through every state, and is recorded once", all && records == 1);
  }
  {
    Rig r;
    r.reply = "green";
    r.percent = std::to_string(SURE_PERCENT - 1);
    r.arm();
    r.x = 0;
    r.until(State::Sorting);
    const bool unsure = r.c.out.angle == ANGLE_UNKNOWN;
    Rig s;
    s.reply = "green";
    s.percent = std::to_string(SURE_PERCENT);
    s.arm();
    s.x = 0;
    s.until(State::Sorting);
    check("a colour that is not sure enough goes to the unknown bin", unsure && s.c.out.angle == ANGLE_GREEN);
  }
  {
    Rig r;
    r.reply = "";
    r.arm();
    r.x = 0;
    r.until(State::InspectionRequested);
    r.tick(300);
    const int asked = r.requests;
    r.got.clear();
    r.say(Kind::ClassificationResult, "6," + std::to_string(asked) + ",red,99");
    r.say(Kind::ClassificationResult, "7," + std::to_string(asked + 1) + ",red,99");
    r.tick();
    check("an answer for another start or request is refused as stale", r.count(Kind::Nack, "", "STALE") == 2 && r.is(State::InspectionRequested));
    r.got.clear();
    for (const char *bad : {"purple,99", "red,101", "red,-1", "red,", "red,1e2"}) r.say(Kind::ClassificationResult, "7," + std::to_string(asked) + "," + bad);
    r.tick();
    check("a colour or number that does not exist is refused", r.count(Kind::Nack, "", "UNKNOWN") == 5 && r.is(State::InspectionRequested));
    r.got.clear();
    r.say(Kind::ClassificationResult, r.result("blue", "90"));
    const uint32_t used = r.seq;
    r.say(Kind::ClassificationResult, r.result("red", "99"));
    r.tick();
    check("only the first answer counts, and it is acknowledged", r.count(Kind::Ack, std::to_string(used)) == 1 && r.count(Kind::Nack, std::to_string(used + 1), "STATE") == 1);
    r.until(State::Sorting);
    check("the second answer changed nothing", r.c.out.angle == ANGLE_BLUE);
    r.got.clear();
    r.say(Kind::ClassificationResult, r.result("red", "99"));
    r.tick();
    r.until(State::Ready);
    r.say(Kind::ClassificationResult, r.result("red", "99"));
    r.tick(500);
    check("an answer that is repeated later starts nothing", r.count(Kind::Nack, "", "STATE") == 2 && r.is(State::Ready) && r.c.object() == 1 && !r.c.out.duty);
  }
  {
    Rig r;
    r.reply = "";
    r.arm();
    r.x = 0;
    r.until(State::InspectionRequested);
    const uint32_t from = r.now;
    r.until(State::Fault);
    check("three requests without an answer are a fault", r.is(State::Fault, Code::VisionTimeout) && r.requests == REQUESTS && r.now - from >= (uint32_t)REQUESTS * ANSWER_MS && r.now - from <= (uint32_t)REQUESTS * (ANSWER_MS + 50));
  }
  {
    Rig r;
    r.acks = false;
    r.reply = "";
    r.arm();
    r.x = 0;
    r.until(State::InspectionRequested);
    r.got.clear();
    r.tick(ANSWER_MS - 100);
    check("a request without acknowledgment is sent again with the same request number", r.count(Kind::ClassificationRequest, "7", "1") == 1 && r.requests == 1);
  }
  {
    Rig r;
    r.arm();
    r.x = 0;
    r.until(State::Verifying);
    r.acks = false;
    r.got.clear();
    r.until(State::Fault);
    check("a record that nobody confirms is repeated and then a fault", r.is(State::Fault, Code::Link) && r.count(Kind::Status, "COMPLETED", "1") == RECORD_TRIES + 1);
    r.press();
    r.press();
    r.tick(600);
    const bool kept = r.c.state() == State::Idle && r.count(Kind::Status, "COMPLETED", "1") > RECORD_TRIES + 1;
    r.acks = true;
    r.tick(600);
    r.press();
    check("it does not start before that record is confirmed", kept && r.is(State::Ready));
  }
  {
    Rig r;
    r.arm();
    r.x = 0;
    r.until(State::Sorting);
    r.ghost = true;
    r.tick(200);
    r.ghost = false;
    const bool done = r.until(State::Completed);
    check("a false pulse at the entry is not a second object", done && r.c.object() == 1 && r.c.ignored() == 1);
  }
  {
    Rig r;
    r.arm();
    r.in.entry = 1000;
    r.tick(BAD_MS - 20);
    r.in.entry = 2800;
    r.tick(200);
    check("a flicker shorter than 50 ms is no object", r.is(State::Ready) && r.c.object() == 0);
  }
}

static void second() {
  {
    bool all = true;
    int early = 0;
    for (uint32_t wait = 300; wait <= 8000; wait += 50) {
      Rig r;
      r.arm();
      r.x = 0;
      r.tick(wait);
      const bool ready = r.is(State::Ready);
      r.y = 0;
      r.tick(ready ? 5000 : 12000);
      int first = 0, records = r.count(Kind::Status, "COMPLETED");
      for (const Heard &h : r.got) first += h.kind == Kind::Status && h.field == std::vector<std::string>{"COMPLETED", "1", "red", "red"};
      const bool good = ready ? first == 1 && records == 2 && r.c.code() == Code::None : first == 1 && records == 1 && r.is(State::Fault, Code::Sort);
      if (!good) printf("# second object after %lu ms: %s %s, %d records\n", (unsigned long)wait, STATE_NAMES[(int)r.c.state()], CODE_NAMES[(int)r.c.code()], records);
      all = all && good;
      early += !ready;
    }
    check("a second object that comes too early ends in E_SORT and never gets a record, whenever it comes", all && early > 80);
  }
  {
    Rig r;
    r.arm();
    r.x = 0;
    r.until(State::Completed);
    r.x = -1000;
    r.clean();
    r.tick(BAD_MS + 20);
    const bool one = r.is(State::Completed);
    r.in.bin[0] = 1000;  // it rolled off the belt right behind the first one
    r.tick();
    check("a bin that sees two objects in a row is a fault, and only the first has a record", one && r.is(State::Fault, Code::Sort) && r.count(Kind::Status, "COMPLETED") == 1);
  }
  auto emptying = [](Rig &r) {  // a false pulse, and then the belt runs empty
    r.arm();
    r.x = 0;
    r.until(State::Sorting);
    r.ghost = true;
    r.tick(200);
    r.ghost = false;
    r.until(State::Emptying);
    r.x = -1000;
    r.clean();
  };
  {
    Rig r;
    emptying(r);
    const bool still = !r.c.out.duty && r.c.out.angle == ANGLE_UNKNOWN;
    r.tick(CHUTE_MS + 100);
    const double from = r.pulses;
    const bool runs = r.c.out.duty && r.c.out.servo && !r.c.out.lamp;
    const bool ready = r.until(State::Ready);
    const double mm = (r.pulses - from) * NM_PER_PULSE / 1e6;
    check("after a false pulse the chute turns to the unknown bin, the belt runs empty for a full length, and it goes on", still && runs && ready && !r.c.out.duty && mm > EMPTY_MM - 30 && mm < EMPTY_MM + 10);
    r.x = 0;
    check("the next object after it is sorted as usual", r.until(State::Completed) && r.until(State::Ready, 1000) && r.c.object() == 2);
  }
  {
    Rig r;
    emptying(r);
    r.tick(CHUTE_MS + 3500);
    r.in.entry = 1000;
    r.tick(100);
    r.in.entry = 2800;
    r.tick(3500);
    const bool longer = r.is(State::Emptying);
    check("one more pulse during the empty run starts its length again", longer && r.until(State::Ready, 1000));
  }
  {
    Rig r;
    emptying(r);
    r.tick(CHUTE_MS + 100);
    r.in.entry = 1000;
    const uint32_t from = r.now;
    r.until(State::Fault);
    check("an entry beam that stays blocked ends the empty run with a fault", r.is(State::Fault, Code::EntryStuck) && r.off() && r.now - from <= 2000u * EMPTY_MM / SPEED_MM_S + 200);
  }
  {
    Rig r;
    emptying(r);
    r.tick(CHUTE_MS + 500);
    r.turns = false;
    r.tick(STALL_MS + 100);
    Rig s;
    emptying(s);
    s.tick(CHUTE_MS + 500);
    const bool ran = s.c.out.duty > 0;
    s.in.stopClosed = s.in.railOn = false;
    s.tick();
    check("a stuck belt and the emergency stop end the empty run at once", r.is(State::Fault, Code::Stall) && r.off() && ran && s.is(State::EmergencyStop, Code::Stop) && s.off());
  }
}

static void transitions() {
  bool all = true;
  for (int from = 0; from < STATES; from++)
    for (int to = 0; to < STATES; to++) {
      Rig r;
      Probe::put(r.c, (State)from);
      Probe::go(r.c, (State)to);
      const bool stopped = r.c.state() == (from == (int)State::EmergencyStop ? State::EmergencyStop : State::Fault);
      const bool good = ALLOWED[from][to] ? r.c.state() == (State)to : stopped && !Probe::belt(r.c) && (from >= (int)State::Fault || r.c.code() == Code::Program);
      if (!good) printf("# %s to %s\n", STATE_NAMES[from], STATE_NAMES[to]);
      all = all && good;
    }
  check("all 144 pairs of states: the allowed ones happen, the others are a fault", all);
  int moving = 0;
  for (int from = 0; from < STATES; from++) moving += ALLOWED[from][(int)State::Ready];
  check("only IDLE, COMPLETED and EMPTYING lead to READY", moving == 3 && ALLOWED[0][1] && ALLOWED[(int)State::Completed][1] && ALLOWED[(int)State::Emptying][1]);
  bool ends = true;
  for (int to = 0; to < STATES; to++) ends = ends && ALLOWED[(int)State::EmergencyStop][to] == (to == (int)State::Idle);
  check("the emergency stop leads only to IDLE", ends);
}

static void faults() {
  struct Case { Code code; const char *name; };
  auto stays = [](Rig &r, Code code, const char *name) {
    const bool off = r.is(State::Fault, code) && r.off();
    r.clean();
    r.turns = true;
    r.alive = r.acks = true;
    r.x = -1000;
    bool held = true;
    for (int t = 0; t < 1000; t++) {
      r.tick();
      held = held && r.is(State::Fault, code) && r.off();
    }
    const bool told = r.count(Kind::Fault, CODE_NAMES[(int)code]) >= 1;
    r.press();
    const bool idle = r.is(State::Idle) && r.off();
    r.tick(3000);
    const bool waits = r.is(State::Idle) && r.off();
    r.press();
    check(std::string(name) + " stays when all readings are good again, until a person presses", off && held && told && idle && waits && r.is(State::Ready));
  };
  { Rig r; r.arm(); r.in.entry = 0; r.tick(200); stays(r, Code::Sensor, "E_SENSOR"); }
  { Rig r; r.arm(); r.in.bin[2] = 4000; r.tick(200); const bool named = strstr(r.c.detail(), "bin blue"); check("a broken bin sensor is named", named && r.is(State::Fault, Code::Sensor)); }
  { Rig r; r.arm(); r.in.entry = 0; r.tick(BAD_MS - 20); r.in.entry = 2800; r.tick(100); check("one bad reading stops nothing", r.is(State::Ready)); }
  {
    Rig r;
    r.arm();
    r.x = 0;
    r.until(State::Transporting);
    r.x = -1000;
    r.in.bin[1] = 0;
    r.tick(200);
    check("a bin sensor that is unplugged on the way is no object in that bin", r.is(State::Fault, Code::Sensor) && r.count(Kind::Status, "COMPLETED") == 0);
  }
  { Rig r; r.arm(); r.in.entry = 1000; r.tick(3000); stays(r, Code::EntryStuck, "E_ENTRY_STUCK"); }
  { Rig r; r.arm(); r.turns = false; r.x = 0; r.tick(1000); stays(r, Code::Stall, "E_STALL"); }
  { Rig r; r.arm(); r.x = 0; r.until(State::Transporting); r.x = -1000; r.tick(4000); stays(r, Code::Jam, "E_JAM"); }
  {
    Rig r; r.arm(); r.x = 0; r.until(State::Transporting); r.x = -1000; r.in.bin[1] = 1000; r.tick(50);
    int records = 0;
    for (const Heard &h : r.got) records += h.field == std::vector<std::string>{"COMPLETED", "1", "red", "green"};
    check("a wrong bin is recorded as what it is", records == 1 && !strcmp(r.c.detail(), "Object 1 fell into bin green instead of red"));
    stays(r, Code::Sort, "E_SORT");
  }
  { Rig r; r.arm(); r.in.bin[0] = 1000; r.tick(); check("an object in a bin that nobody sent is a fault", r.is(State::Fault, Code::Sort)); }
  { Rig r; r.reply = "none"; r.arm(); r.x = 0; r.until(State::Fault); stays(r, Code::Lost, "E_LOST"); }
  { Rig r; r.reply = "failed"; r.arm(); r.x = 0; r.until(State::Fault); stays(r, Code::Camera, "E_CAMERA"); }
  { Rig r; r.reply = ""; r.arm(); r.x = 0; r.until(State::Fault); stays(r, Code::VisionTimeout, "E_VISION_TIMEOUT"); }
  { Rig r; r.arm(); r.x = 0; r.until(State::ObjectDetected); r.alive = false; r.tick(1300); stays(r, Code::Link, "E_LINK"); }
  { Rig r; r.arm(); r.in.supplyMv = 9000; r.tick(200); stays(r, Code::Power, "E_POWER at 9 V"); }
  { Rig r; r.arm(); r.in.supplyMv = 14000; r.tick(200); stays(r, Code::Power, "E_POWER at 14 V"); }
  { Rig r; r.arm(); r.in.railOn = false; r.tick(STOP_SETTLE_MS + 100); stays(r, Code::Power, "E_POWER without 12 V behind the stop"); }
  { Rig r(1000, Boot::Watchdog); r.tick(100); stays(r, Code::Watchdog, "E_WATCHDOG after a restart"); }
  { Rig r(1000, Boot::Brownout); r.tick(100); stays(r, Code::Power, "E_POWER after a power dip"); }
  { Rig r; Probe::fail(r.c, Code::Program); r.tick(100); stays(r, Code::Program, "E_PROGRAM"); }
  {
    Rig r(1000, Boot::PinsFailed);
    r.tick(500);
    r.press();
    check("a signal that did not start cannot be reset away", r.is(State::Fault, Code::Program) && r.off() && r.count(Kind::Fault, "E_PROGRAM") >= 2);
  }
  {
    Rig r;
    r.acks = false;
    r.arm();
    r.in.entry = 0;
    r.tick(2100);
    const int told = r.count(Kind::Fault, "E_SENSOR");
    r.in.supplyMv = 9000;
    r.tick(200);
    check("a fault is sent again until it is acknowledged, and the first cause stays", told >= 4 && r.is(State::Fault, Code::Sensor));
  }
}

static void person() {
  {
    Rig r;
    r.tick(60000);
    check("after the start it stays in IDLE with everything off, however long", r.is(State::Idle) && r.off());
    r.x = 0;
    r.tick(3000);
    check("an object does not start a machine in IDLE", r.is(State::Idle) && r.off() && r.c.object() == 0);
  }
  {
    Rig r;
    r.in.button = true;  // stuck, or held while the power comes
    r.tick(5000);
    const bool nothing = r.is(State::Idle);
    r.in.button = false;
    r.tick(100);
    r.press();
    check("a button that is held from the start does nothing until it was released", nothing && r.is(State::Ready));
  }
  {
    Rig r;
    r.arm();
    r.in.button = true;
    r.tick(200);
    r.in.entry = 0;
    r.tick(100);
    r.in.entry = 2800;
    r.tick(5000);
    check("a stuck button resets no fault", r.is(State::Fault, Code::Sensor));
  }
  {
    Rig r;
    r.tick(100);
    for (int n = 0; n < 20; n++) {
      r.in.button = !r.in.button;
      r.tick(BUTTON_MS - 10);
    }
    check("a bouncing contact is no press", r.is(State::Idle));
  }
  {
    Rig r;
    r.alive = false;
    r.tick(100);
    r.press();
    int refused = 0;
    for (const Heard &h : r.got) refused += h.kind == Kind::Fault && h.field[0] == "E_LINK" && h.field[1].rfind("Refused:", 0) == 0;
    check("it does not start without a host, and says so once", r.is(State::Idle) && refused == 1);
  }
  struct Unsafe { const char *name; void (*break_)(Rig &); };
  static const Unsafe CASES[] = {{"a sensor is broken", [](Rig &r) { r.in.bin[3] = 100; }}, {"the supply is low", [](Rig &r) { r.in.supplyMv = 9000; }}, {"the entry beam is blocked", [](Rig &r) { r.in.entry = 1000; }},
                                 {"a bin beam is blocked", [](Rig &r) { r.in.bin[0] = 1000; }}, {"the host is gone", [](Rig &r) { r.alive = false; }}, {"12 V are missing behind the stop", [](Rig &r) { r.in.railOn = false; }}};
  for (const Unsafe &u : CASES) {
    Rig r;
    r.arm();
    Probe::fail(r.c, Code::Jam);
    u.break_(r);
    r.tick(1200);
    r.press();
    check(std::string("a press resets nothing while ") + u.name, r.is(State::Fault, Code::Jam) && r.off());
  }
}

static void stop() {
  bool all = true;
  for (int s = 0; s < STATES; s++) {
    Rig r;
    r.arm();
    if (s >= (int)State::ObjectDetected && s <= (int)State::Transporting) {
      r.x = 0;
      r.until((State)s);
    }
    if ((State)s == State::Fault) Probe::fail(r.c, Code::Jam);
    else Probe::put(r.c, (State)s);
    r.in.stopClosed = r.in.railOn = false;
    r.tick();
    const bool same_step = r.c.state() == State::EmergencyStop && r.off();
    r.press();
    const bool pressed = r.c.state() == State::EmergencyStop && r.off();
    r.clean();
    r.x = -1000;
    bool held = true;
    for (int t = 0; t < 1000; t++) {
      r.tick();
      held = held && r.c.state() == State::EmergencyStop && r.off();
    }
    r.press();
    const bool good = same_step && pressed && held && r.is(State::Idle) && r.off();
    if (!good) printf("# %s\n", STATE_NAMES[s]);
    all = all && good;
  }
  check("the emergency stop in every state: off in the same step, no reset while pressed, no start after the release", all);
  {
    Rig r;
    r.arm();
    r.in.stopClosed = false;  // the rail stays on: the contact is welded
    r.tick(STOP_SETTLE_MS - 100);
    const bool early = r.is(State::EmergencyStop, Code::Stop);
    r.tick(300);
    const bool seen = r.is(State::EmergencyStop, Code::StopWeld) && r.count(Kind::Fault, "E_STOP_WELD") >= 1;
    r.in.stopClosed = true;
    r.tick(5000);
    r.press();
    check("a welded stop contact is reported after 2 s and cannot be reset away", early && seen && r.is(State::EmergencyStop, Code::StopWeld));
  }
  {
    Rig r(1000, Boot::Watchdog);
    r.in.stopClosed = r.in.railOn = false;
    r.tick(20);
    check("a restart with the stop pressed reports both", r.is(State::EmergencyStop, Code::Stop) && r.count(Kind::Fault, "E_WATCHDOG") == 1 && r.count(Kind::Fault, "E_STOP") == 1);
  }
}

static void timing() {
  {
    bool all = true;
    for (uint32_t before = 0; before < 9000; before += 450) {  // the clock starts over at another moment each time
      Rig r(UINT32_MAX - before);
      r.arm();
      r.x = 0;
      r.tick(100);
      const bool done = r.until(State::Completed) && r.until(State::Ready);
      r.alive = false;
      r.tick(1300);
      if (!done || !r.is(State::Fault, Code::Link)) printf("# %lu ms before\n", (unsigned long)before);
      all = all && done && r.is(State::Fault, Code::Link);
    }
    check("the clock may start over after 49 days at any moment", all);
  }
  {
    Rig r;
    r.arm();
    r.pulses = 4294967296.0 - 300;  // the encoder's count starts over while the belt runs
    r.tick(20);
    r.x = 0;
    check("the encoder's count may start over", r.until(State::Completed));
  }
  bool all = true;
  for (double free : {0.8 * 0.95, 1.0, 1.2}) {  // the slowest motor at the lowest supply, a usual one, the fastest
    // Made-up motor: follows its share of the time with a delay of 0.1 s. It checks the control, not a real motor.
    Control c;
    Inputs in;
    in.entry = 2800;
    for (int &b : in.bin) b = 2800;
    in.supplyMv = 12000;
    in.stopClosed = in.railOn = true;
    c.begin(0, Boot::PowerOn, 1);
    double speed = 0, pulses = 0, high = 0;
    const double full = SPEED_MM_S * 1000.0 / MOTOR_DUTY * free;
    LineReader reader;
    uint32_t seq = 0;
    std::string rx;
    double last = 0;
    for (uint32_t now = 10; now < 5000; now += 10) {
      rx = now % 200 == 0 ? line(Kind::Status, ++seq, "1") : "";
      in.received = rx.data();
      in.receivedLength = rx.size();
      in.button = now > 500 && now < 600;
      in.entry = now > 1000 && now < 1200 ? 1000 : 2800;
      in.pulses = (uint32_t)pulses;
      const Outputs &out = c.step(now, in);
      speed += (full * out.duty / 1000 - speed) * 0.1;
      pulses += speed * 0.01 * 1e6 / NM_PER_PULSE;
      if (out.duty) last = speed;
      if (speed > high) high = speed;
    }
    const bool good = high <= SPEED_MM_S * 1.25 && fabs(last - SPEED_MM_S) <= SPEED_MM_S * 0.12;
    if (!good) printf("# motor %.2f: last %.0f, highest %.0f mm/s\n", free, last, high);
    all = all && good;
  }
  check("a slow, a usual and a fast motor reach the belt speed under the camera, within 12 %", all);
}

int main(int argc, char **argv) {
  if (argc > 1 && !strcmp(argv[1], "codec")) {
    static char text[1024];
    while (fgets(text, sizeof(text), stdin)) {
      std::string bytes;
      unsigned value;
      for (size_t n = 0; sscanf(text + 2 * n, "%2x", &value) == 1; n++) bytes += (char)value;
      Frame f;
      const Reason bad = decoded(bytes, f);
      printf("%s", bad == Reason::None ? "OK" : REASON_NAMES[(int)bad]);
      if (bad == Reason::None) {
        std::string payload;
        for (int n = 0; n < f.count; n++) payload += (n ? "," : "") + std::string(f.field[n]);
        printf(" %s %lu %s| %s", KIND_NAMES[(int)f.kind], (unsigned long)f.seq, payload.c_str(), line(f.kind, f.seq, payload).c_str());
      } else {
        printf("\n");
      }
    }
    return 0;
  }
  codec();
  link();
  sorting();
  second();
  transitions();
  faults();
  person();
  stop();
  timing();
  printf("%s\n", failures ? "RESULT FAILED" : "RESULT OK");
  return failures ? 1 : 0;
}
