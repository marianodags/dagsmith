// Every decision of the sorting machine. No Arduino, no heap and no waiting, so a PC can test exactly this code.
// Call step() every 10 ms with what the sensors say. It answers with what the pins must do now.
// The emergency stop button cuts motor and servo itself. What this file does with the stop signal comes on top and replaces nothing.
#pragma once
#include "config.h"
#include "protocol.h"

static_assert(MOTOR_DUTY >= DUTY_MIN && MOTOR_DUTY <= 1000 && NM_PER_PULSE > 0 && NM_PER_PULSE < 1000000, "The motor numbers make no sense");
static_assert(VALID_LOW < BLOCKED_BELOW && BLOCKED_BELOW < VALID_HIGH && VALID_HIGH <= 4095 && SUPPLY_LOW_MV < SUPPLY_HIGH_MV, "The sensor limits make no sense");
static_assert(CAMERA_MM > STUCK_MM && STUCK_MM > OBJECT_MM && EMPTY_MM > JAM_MM && SURE_PERCENT > 0 && SURE_PERCENT <= 100 && REQUESTS > 0 && ANSWER_MS > 0, "The sorting numbers make no sense");

enum class State : uint8_t { Idle, Ready, ObjectDetected, InspectionRequested, ClassificationReceived, Sorting, Transporting, Verifying, Completed, Emptying, Fault, EmergencyStop };
static const int STATES = 12;
static const char *const STATE_NAMES[STATES] = {"IDLE", "READY", "OBJECT_DETECTED", "INSPECTION_REQUESTED", "CLASSIFICATION_RECEIVED", "SORTING",
                                                "TRANSPORTING", "VERIFYING", "COMPLETED", "EMPTYING", "FAULT", "EMERGENCY_STOP"};

enum class Code : uint8_t { None, Sensor, EntryStuck, Stall, Jam, Sort, Lost, Camera, VisionTimeout, Link, Power, Watchdog, Stop, StopWeld, Program };
static const int CODES = 15;
static const char *const CODE_NAMES[CODES] = {"", "E_SENSOR", "E_ENTRY_STUCK", "E_STALL", "E_JAM", "E_SORT", "E_LOST", "E_CAMERA", "E_VISION_TIMEOUT",
                                              "E_LINK", "E_POWER", "E_WATCHDOG", "E_STOP", "E_STOP_WELD", "E_PROGRAM"};

static const int BINS = 4, UNKNOWN_BIN = 3;
static const char *const BIN_NAMES[BINS] = {"red", "green", "blue", "unknown"};
static const int BIN_ANGLES[BINS] = {ANGLE_RED, ANGLE_GREEN, ANGLE_BLUE, ANGLE_UNKNOWN};

// The row says where it is, the column where it may go. Anything else is refused and becomes a fault.
static const uint8_t ALLOWED[STATES][STATES] = {
    // Idle Ready Object Inspect Class Sort Transp Verify Compl Empty Fault Stop
    {0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1},  // IDLE: only a person's press leads to READY
    {0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1},  // READY
    {0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1, 1},  // OBJECT_DETECTED
    {0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 1},  // INSPECTION_REQUESTED
    {0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 1},  // CLASSIFICATION_RECEIVED
    {0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 1},  // SORTING
    {0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 1},  // TRANSPORTING
    {0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 1, 1},  // VERIFYING
    {0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1},  // COMPLETED
    {0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1},  // EMPTYING: a second object may lie on the belt
    {1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1},  // FAULT: a press leads to IDLE, and a second one to READY
    {1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0},  // EMERGENCY_STOP
};

enum class Boot : uint8_t { PowerOn, Watchdog, Brownout, PinsFailed };

struct Inputs {
  int entry = 0;        // counts, 0 to 4095 for 0 to 3.3 V
  int bin[BINS] = {};   // the same, in the order of BIN_NAMES
  uint32_t pulses = 0;  // encoder, counts up only
  int supplyMv = 0;
  bool stopClosed = false;  // second contact of the emergency stop: false when it is pressed or its wire is cut
  bool railOn = false;      // 12 V behind the first contact
  bool button = false;      // true while the reset button is held
  const char *received = nullptr;
  size_t receivedLength = 0;
};

struct Outputs {
  int duty = 0;  // motor, 0 to 1000
  bool servo = false;
  int angle = ANGLE_UNKNOWN;
  bool lamp = false;
  char tx[1024];
  size_t txLength = 0;
};

class Control {
 public:
  // `boot` must differ after every start. It keeps answers to an earlier run from counting in this one.
  void begin(uint32_t now, Boot reason, uint32_t boot) {
    *this = Control();
    now_ = since_ = acceptedAt_ = now;
    beatAt_ = now;
    boot_ = boot;
    char text[32];
    snprintf(text, sizeof(text), "%lu,%s", (unsigned long)boot, FIRMWARE_VERSION);
    keep(Kind::Ready, text);
    if (reason == Boot::Watchdog) fail(Code::Watchdog, "Restarted by the watchdog or after a crash");
    if (reason == Boot::Brownout) fail(Code::Power, "Restarted after a power dip");
    if (reason == Boot::PinsFailed) {
      fail(Code::Program, "The motor or servo signal did not start");
      locked_ = true;
    }
  }

  const Outputs &step(uint32_t now, const Inputs &i) {
    const uint32_t passed = now - now_ < 1000 ? now - now_ : 1000;
    now_ = now;
    if (!fresh_) out.txLength = 0;  // what begin() wrote goes out with the first step
    fresh_ = false;
    listen(i);
    const bool lost = linked_ && now - heardAt_ > LINK_LOST_MS;
    if (lost) {
      linked_ = false;
      char text[32];
      snprintf(text, sizeof(text), "%lu,%s", (unsigned long)boot_, FIRMWARE_VERSION);
      keep(Kind::Ready, text);
    }
    if (now - acceptedAt_ > LINK_LOST_MS) {
      lastSeq_ = 0;  // a host that was restarted counts from 1 again
      acceptedAt_ = now;
    }
    const bool pressed = buttonPressed(i.button, passed);
    char why[DETAIL];
    const Code trouble = health(i, passed, why);
    if (!i.stopClosed && state_ != State::EmergencyStop) fail(Code::Stop, "The emergency stop is pressed", State::EmergencyStop);
    else if (state_ == State::Fault || state_ == State::EmergencyStop) waitForPerson(i, pressed);
    else if (trouble != Code::None) fail(trouble, why);
    else if (lost && state_ != State::Idle) fail(Code::Link, "No sign of life from the host for 1 s");
    else work(i, pressed, passed);
    if (weldMs_ >= STOP_SETTLE_MS && code_ != Code::StopWeld) {
      code_ = Code::StopWeld;
      snprintf(detail_, DETAIL, "12 V stays on with the stop pressed. Unplug it");
      locked_ = true;
      report();
    }
    repeat();
    if (now - beatAt_ >= BEAT_MS && state_ != State::Completed) status();
    pins(i);
    return out;
  }

  State state() const { return state_; }
  Code code() const { return code_; }
  const char *detail() const { return detail_; }
  bool linked() const { return linked_; }
  uint32_t object() const { return object_; }
  uint32_t ignored() const { return ignored_; }  // entry beam blocked again while an object was in work
  Outputs out;

 private:
  friend struct Probe;  // the tests look inside
  static const size_t DETAIL = 49;  // the longest that fits a frame with the longest code
  struct Kept {
    Kind kind = Kind::Ack;
    bool used = false;
    char payload[72];
    uint32_t seqs[4] = {};  // of the last four sendings, any of them can be acknowledged
    uint32_t at = 0;
    int times = 0;
  };

  // --- sending ---

  uint32_t send(Kind kind, const char *payload) {
    char line[MAX_FRAME + 1];
    if (++seq_ == 0) seq_ = 1;
    const size_t length = encodeFrame(line, kind, seq_, payload);
    if (out.txLength + length <= sizeof(out.tx)) {  // what does not fit is dropped. What matters is kept and sent again
      memcpy(out.tx + out.txLength, line, length);
      out.txLength += length;
    }
    return seq_;
  }
  void answer(Kind kind, uint32_t seq, Reason reason = Reason::None) {
    char text[32];
    if (kind == Kind::Ack) snprintf(text, sizeof(text), "%lu", (unsigned long)seq);
    else snprintf(text, sizeof(text), "%lu,%s", (unsigned long)seq, REASON_NAMES[(int)reason]);
    send(kind, text);
  }
  void sendKept(Kept &k) {
    k.seqs[k.times++ & 3] = send(k.kind, k.payload);
    k.at = now_;
  }
  void keep(Kind kind, const char *payload) {
    Kept *place = nullptr;
    if (kind != Kind::Fault)  // of these there is only one at a time
      for (Kept &k : kept_)
        if (k.used && k.kind == kind) place = &k;
    for (Kept &k : kept_)
      if (!place && !k.used) place = &k;
    if (!place) {  // all taken: the oldest fault makes room
      for (Kept &k : kept_)
        if (k.kind == Kind::Fault && (!place || (int32_t)(k.at - place->at) < 0)) place = &k;
    }
    *place = Kept();
    place->used = true;
    place->kind = kind;
    snprintf(place->payload, sizeof(place->payload), "%s", payload);
    sendKept(*place);
  }
  void forget(Kind kind) {
    for (Kept &k : kept_)
      if (k.kind == kind) k.used = false;
  }
  const Kept *keptOf(Kind kind) const {
    for (const Kept &k : kept_)
      if (k.used && k.kind == kind) return &k;
    return nullptr;
  }
  void repeat() {
    for (Kept &k : kept_)
      if (k.used && now_ - k.at >= REPEAT_MS) sendKept(k);
  }
  void statusText(char *text, size_t size, State state) const {
    snprintf(text, size, "%s,%lu,%s,%s", STATE_NAMES[(int)state], (unsigned long)object_, wanted_ < 0 ? "-" : BIN_NAMES[wanted_], landed_ < 0 ? "-" : BIN_NAMES[landed_]);
  }
  void status() {
    char text[72];
    statusText(text, sizeof(text), state_);
    send(Kind::Status, text);
    beatAt_ = now_;
  }
  void report() {
    char text[72];
    snprintf(text, sizeof(text), "%s,%s", CODE_NAMES[(int)code_], detail_);
    keep(Kind::Fault, text);
  }

  // --- states ---

  void go(State to) {
    if (!ALLOWED[(int)state_][(int)to]) {
      char text[DETAIL];
      snprintf(text, sizeof(text), "State %d may not go to %d", (int)state_, (int)to);
      fail(Code::Program, text);
      return;
    }
    state_ = to;
    since_ = now_;
    if (to != State::InspectionRequested) forget(Kind::ClassificationRequest);
    if (to != State::Completed) status();
  }
  void fail(Code code, const char *detail, State to = State::Fault) {
    belt_ = false;
    if (state_ == State::EmergencyStop || (state_ == State::Fault && to == State::Fault)) return;  // the first cause stays on show
    code_ = code;
    snprintf(detail_, DETAIL, "%s", detail);
    go(to);
    report();
  }
  void runBelt(const Inputs &i) {
    belt_ = true;
    mark_ = movedPulses_ = speedPulses_ = i.pulses;
    movedAt_ = speedAt_ = beltAt_ = now_;
  }
  uint32_t mm(uint32_t pulses) const { return (uint32_t)((uint64_t)pulses * NM_PER_PULSE / 1000000); }

  // --- host ---

  void listen(const Inputs &i) {
    for (size_t n = 0; n < i.receivedLength; n++)
      if (reader_.push(i.received[n])) hear();
  }
  void hear() {
    Frame &f = frame_;
    const Reason bad = decodeFrame(reader_.line, reader_.length, f);
    if (bad != Reason::None) return answer(Kind::Nack, f.seq, bad);
    const bool reply = f.kind == Kind::Ack || f.kind == Kind::Nack;
    if (f.seq <= lastSeq_) {
      if (!reply) answer(Kind::Nack, f.seq, Reason::Old);
      return;
    }
    const bool alive = f.kind == Kind::Status && f.count == 1 && (f.is(0, "0") || f.is(0, "1"));
    if (!reply && !alive && f.kind != Kind::ClassificationResult && f.kind != Kind::ResetRequest) return answer(Kind::Nack, f.seq, Reason::Unknown);
    lastSeq_ = f.seq;
    acceptedAt_ = now_;
    if (alive && f.is(0, "1")) {
      heardAt_ = now_;
      linked_ = true;
    } else if (f.kind == Kind::Ack) {
      uint32_t seq = 0;
      if (!parseNumber(f.field[0], seq) || !seq) return;
      for (Kept &k : kept_)
        for (uint32_t sent : k.seqs)
          if (k.used && sent == seq) k.used = false;
    } else if (f.kind == Kind::ResetRequest) {
      answer(Kind::Nack, f.seq, Reason::PressButton);
    } else if (f.kind == Kind::ClassificationResult) {
      result(f);
    }
  }
  // The host's word is only a wish. What it cannot name, or is not sure of, goes to the unknown bin.
  void result(const Frame &f) {
    static const char *const CATEGORIES[] = {"red", "green", "blue", "unknown", "none", "failed"};
    uint32_t boot = 0, request = 0, percent = 0;
    int category = 0;
    while (category < 6 && !f.is(2, CATEGORIES[category])) category++;
    if (!parseNumber(f.field[0], boot) || !parseNumber(f.field[1], request) || !parseNumber(f.field[3], percent) || percent > 100 || category == 6)
      return answer(Kind::Nack, f.seq, Reason::Unknown);
    if (boot != boot_ || request != request_ || !request) return answer(Kind::Nack, f.seq, Reason::Stale);
    if (state_ != State::InspectionRequested || category_ >= 0) return answer(Kind::Nack, f.seq, Reason::State);
    category_ = category < UNKNOWN_BIN && percent < SURE_PERCENT ? UNKNOWN_BIN : category;
    answer(Kind::Ack, f.seq);
  }
  void ask() {
    request_++;
    tries_++;
    askedAt_ = now_;
    char text[48];
    snprintf(text, sizeof(text), "%lu,%lu,%lu", (unsigned long)boot_, (unsigned long)request_, (unsigned long)object_);
    keep(Kind::ClassificationRequest, text);
  }

  // --- watching ---

  // True once for each press. It must have been released before, so a stuck button does nothing.
  bool buttonPressed(bool raw, uint32_t passed) {
    if (raw == button_) {
      buttonMs_ = 0;
      return false;
    }
    buttonMs_ += passed;
    if (buttonMs_ < BUTTON_MS) return false;
    button_ = raw;
    buttonMs_ = 0;
    return raw;
  }
  static bool sane(int counts) { return counts >= VALID_LOW && counts <= VALID_HIGH; }
  static bool blocks(int counts) { return sane(counts) && counts < BLOCKED_BELOW; }  // an unplugged sensor sees no object
  static void count(uint32_t &ms, bool wrong, uint32_t passed) { ms = !wrong ? 0 : ms > 60000 ? ms : ms + passed; }

  // The first thing that is wrong now. It must be wrong for 50 ms, so one bad sample stops nothing.
  Code health(const Inputs &i, uint32_t passed, char *why) {
    count(weldMs_, !i.stopClosed && i.railOn, passed);
    count(railMs_, i.stopClosed && !i.railOn, passed);
    count(supplyMs_, i.supplyMv < SUPPLY_LOW_MV || i.supplyMv > SUPPLY_HIGH_MV, passed);
    count(sensorMs_[0], !sane(i.entry), passed);
    for (int n = 0; n < BINS; n++) count(sensorMs_[n + 1], !sane(i.bin[n]), passed);
    for (int n = 0; n <= BINS; n++)
      if (sensorMs_[n] >= BAD_MS) {
        if (n) snprintf(why, DETAIL, "bin %s sensor reads %d", BIN_NAMES[n - 1], i.bin[n - 1]);
        else snprintf(why, DETAIL, "entry sensor reads %d", i.entry);
        return Code::Sensor;
      }
    if (supplyMs_ >= BAD_MS) {
      snprintf(why, DETAIL, "%d mV", i.supplyMv);
      return Code::Power;
    }
    if (railMs_ >= STOP_SETTLE_MS) {
      snprintf(why, DETAIL, "No 12 V behind the emergency stop");
      return Code::Power;
    }
    return Code::None;
  }

  // Why a press of the button may do nothing now, or nullptr. It sees the readings of this moment and never waits for a filter.
  const char *blocker(const Inputs &i, Code &code) const {
    code = Code::Stop;
    if (!i.stopClosed) return "the emergency stop is pressed";
    code = code_;
    if (locked_) return "repair it and switch power off and on";
    code = Code::Sensor;
    if (!sane(i.entry)) return "the entry sensor";
    for (int n = 0; n < BINS; n++)
      if (!sane(i.bin[n])) return "a bin sensor";
    code = Code::Power;
    if (i.supplyMv < SUPPLY_LOW_MV || i.supplyMv > SUPPLY_HIGH_MV) return "the supply voltage";
    if (!i.railOn) return "no 12 V behind the stop";
    code = Code::Link;
    if (!linked_) return "the host is not connected";
    code = Code::EntryStuck;
    if (i.entry < BLOCKED_BELOW) return "clear the entry beam";
    code = Code::Sort;
    for (int n = 0; n < BINS; n++)
      if (i.bin[n] < BLOCKED_BELOW) return "clear the beams of the bins";
    code = Code::Link;
    if (state_ == State::Idle && keptOf(Kind::Status)) return "the last record is not confirmed";
    return nullptr;
  }
  bool permitted(const Inputs &i) {
    Code code;
    const char *why = blocker(i, code);
    if (!why) return true;
    char text[72];
    snprintf(text, sizeof(text), "%s,Refused: %s", CODE_NAMES[(int)code], why);
    send(Kind::Fault, text);
    return false;
  }
  // Nothing here ends by itself, also when every reading is good again.
  void waitForPerson(const Inputs &i, bool pressed) {
    if (!pressed || !permitted(i)) return;
    code_ = Code::None;
    detail_[0] = 0;
    wanted_ = landed_ = -1;
    go(State::Idle);
  }

  // --- sorting ---

  void work(const Inputs &i, bool pressed, uint32_t passed) {
    const bool blocked = blocks(i.entry);
    int dropped = -1;
    for (int n = BINS - 1; n >= 0; n--)
      if (blocks(i.bin[n])) dropped = n;
    const uint32_t travelled = mm(i.pulses - mark_);
    char text[DETAIL];
    if (belt_) {
      if (mm(i.pulses - movedPulses_) >= 1) {
        movedPulses_ = i.pulses;
        movedAt_ = now_;
      } else if (now_ - movedAt_ > STALL_MS) {
        return fail(Code::Stall, "No encoder pulses for 400 ms");
      }
    }
    const bool another = dropped >= 0 && binsClearMs_ >= BAD_MS;  // the beam was clear since the last one fell
    count(binsClearMs_, dropped < 0, passed);
    if (dropped >= 0 && state_ != State::Idle && state_ != State::Transporting && state_ != State::Verifying && (another || state_ != State::Completed)) {
      snprintf(text, sizeof(text), "Bin %s saw an object that is not in work", BIN_NAMES[dropped]);
      return fail(Code::Sort, text);
    }
    switch (state_) {
      case State::Idle:
        if (pressed && permitted(i)) {
          seenMs_ = 0;
          angle_ = ANGLE_UNKNOWN;
          go(State::Ready);
        }
        break;
      case State::Ready:
        count(seenMs_, blocked, passed);
        if (seenMs_ >= BAD_MS) {
          seenMs_ = 0;
          clear_ = extra_ = false;
          object_++;
          wanted_ = landed_ = -1;
          runBelt(i);
          go(State::ObjectDetected);
        }
        break;
      case State::ObjectDetected:
        if (!blocked && travelled > OBJECT_MM / 2) clear_ = true;
        if (travelled > STUCK_MM && !clear_ && !extra_) {
          snprintf(text, sizeof(text), "Still blocked after %lu mm", (unsigned long)travelled);
          return fail(Code::EntryStuck, text);
        }
        if (belt_ && travelled >= CAMERA_MM) {  // it rolls the rest while it slows down
          belt_ = false;
          restAt_ = now_;
        }
        if (!belt_ && now_ - restAt_ >= SETTLE_MS) {
          tries_ = 0;
          category_ = -1;
          go(State::InspectionRequested);
          ask();
        }
        break;
      case State::InspectionRequested:
        if (category_ >= 0) {
          if (category_ == 5) return fail(Code::Camera, "The host reports no picture");
          if (category_ == 4) return fail(Code::Lost, "No object under the camera");
          wanted_ = category_;
          go(State::ClassificationReceived);
        } else if (now_ - askedAt_ > ANSWER_MS) {
          if (tries_ >= REQUESTS) {
            snprintf(text, sizeof(text), "%d requests without an answer", tries_);
            return fail(Code::VisionTimeout, text);
          }
          ask();
        }
        break;
      case State::ClassificationReceived:
        angle_ = BIN_ANGLES[wanted_];
        go(State::Sorting);
        break;
      case State::Sorting:
        if (now_ - since_ >= CHUTE_MS) {
          runBelt(i);
          go(State::Transporting);
        }
        break;
      case State::Transporting:
        if (dropped >= 0) {
          belt_ = false;
          landed_ = dropped;
          go(State::Verifying);
        } else if (travelled > JAM_MM) {
          snprintf(text, sizeof(text), "No bin saw it after %lu mm", (unsigned long)travelled);
          return fail(Code::Jam, text);
        }
        break;
      case State::Verifying: {
        char record[72];
        statusText(record, sizeof(record), State::Completed);
        keep(Kind::Status, record);  // the record of this object, also when it fell into the wrong bin
        if (landed_ != wanted_) {
          snprintf(text, sizeof(text), "Object %lu fell into bin %s instead of %s", (unsigned long)object_, BIN_NAMES[landed_], BIN_NAMES[wanted_]);
          return fail(Code::Sort, text);
        }
        go(State::Completed);
        break;
      }
      case State::Completed: {
        const Kept *record = keptOf(Kind::Status);
        if (record && record->times > RECORD_TRIES) return fail(Code::Link, "The host does not confirm the record");
        if (!record && now_ - since_ >= (uint32_t)(extra_ ? SETTLE_MS : DONE_MS)) {  // with a still belt nothing falls while the chute turns
          wanted_ = landed_ = -1;
          if (extra_) angle_ = ANGLE_UNKNOWN;
          go(extra_ ? State::Emptying : State::Ready);
        }
        break;
      }
      case State::Emptying:  // an object that falls now is E_SORT above
        if (!belt_) {
          if (now_ - since_ >= CHUTE_MS) {
            runBelt(i);
            emptyFrom_ = i.pulses;
          }
        } else if (mm(i.pulses - emptyFrom_) > 2 * EMPTY_MM) {
          return fail(Code::EntryStuck, "Blocked again while the belt ran empty");
        } else if (blocked) {
          mark_ = i.pulses;  // one more object, or the same: a full length from here
        } else if (travelled >= EMPTY_MM) {
          belt_ = false;
          seenMs_ = 0;
          go(State::Ready);
        }
        break;
      default: break;
    }
    if (blocked && clear_ && state_ >= State::ObjectDetected && state_ <= State::Emptying) {
      clear_ = false;
      extra_ = true;
      ignored_++;
    }
  }

  // The motor would run faster than the design wants, so its share of the time is set from the measured speed.
  void pins(const Inputs &i) {
    if (belt_ && now_ - speedAt_ >= SPEED_EVERY_MS) {
      const int speed = (int)((uint64_t)(i.pulses - speedPulses_) * NM_PER_PULSE / 1000 / (now_ - speedAt_));  // um/ms is mm/s
      if (now_ - beltAt_ > SPEED_EVERY_MS * 3) duty_ += 2 * (SPEED_MM_S - speed);  // it needs a moment to get going
      if (duty_ < DUTY_MIN) duty_ = DUTY_MIN;
      if (duty_ > 1000) duty_ = 1000;
      speedAt_ = now_;
      speedPulses_ = i.pulses;
    }
    const bool safe = i.stopClosed && state_ >= State::Ready && state_ <= State::Emptying;
    out.duty = safe && belt_ ? duty_ : 0;
    out.servo = safe;
    out.angle = angle_;
    out.lamp = safe && state_ == State::Ready && linked_ && i.entry >= BLOCKED_BELOW;
  }

  State state_ = State::Idle;
  Code code_ = Code::None;
  char detail_[DETAIL] = "";
  bool fresh_ = true, linked_ = false, locked_ = false, belt_ = false, clear_ = false, extra_ = false, button_ = true;
  uint32_t now_ = 0, since_ = 0, boot_ = 0, seq_ = 0, lastSeq_ = 0, heardAt_ = 0, acceptedAt_ = 0, beatAt_ = 0;
  uint32_t object_ = 0, request_ = 0, askedAt_ = 0, ignored_ = 0;
  uint32_t mark_ = 0, emptyFrom_ = 0, movedPulses_ = 0, movedAt_ = 0, restAt_ = 0, beltAt_ = 0, speedAt_ = 0, speedPulses_ = 0;
  uint32_t seenMs_ = 0, binsClearMs_ = 0, buttonMs_ = 0, weldMs_ = 0, railMs_ = 0, supplyMs_ = 0, sensorMs_[BINS + 1] = {};
  int tries_ = 0, category_ = -1, wanted_ = -1, landed_ = -1, angle_ = ANGLE_UNKNOWN, duty_ = MOTOR_DUTY;
  Kept kept_[6];
  LineReader reader_;
  Frame frame_;
};
