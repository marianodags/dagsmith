// Protocol v1 between the PC and the controller:  ~1|TYPE|SEQ|LEN|PAYLOAD*CCCC\n
// The rules stand in dagsmith/microfactory_protocol.py. Both must agree, and a test compares them.
// No Arduino, no heap and no waiting, so the same code runs in the tests on a PC.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static const size_t MAX_FRAME = 96;  // bytes, the line end included

enum class Kind : uint8_t { Ready, ClassificationRequest, ClassificationResult, Fault, Status, ResetRequest, Ack, Nack };
static const char *const KIND_NAMES[] = {"READY", "CLASSIFICATION_REQUEST", "CLASSIFICATION_RESULT", "FAULT", "STATUS", "RESET_REQUEST", "ACK", "NACK"};
static const int KINDS = 8;

enum class Reason : uint8_t { None, Damaged, Version, Unknown, Length, Old, Stale, State, PressButton };
static const char *const REASON_NAMES[] = {"", "DAMAGED", "VERSION", "UNKNOWN", "LENGTH", "OLD", "STALE", "STATE", "PRESS_BUTTON"};

struct Frame {
  Kind kind = Kind::Ack;
  uint32_t seq = 0;  // stays 0 when the line was too damaged to know it
  int count = 0;     // payload fields
  char field[4][MAX_FRAME];
  bool is(int i, const char *text) const { return i < count && !strcmp(field[i], text); }
};

// CRC-16/CCITT-FALSE
inline uint16_t crc16(const char *bytes, size_t length) {
  uint16_t value = 0xFFFF;
  for (size_t i = 0; i < length; i++) {
    value ^= (uint16_t)((uint8_t)bytes[i] << 8);
    for (int bit = 0; bit < 8; bit++) value = value & 0x8000 ? (uint16_t)(value << 1 ^ 0x1021) : (uint16_t)(value << 1);
  }
  return value;
}

// Plain decimal digits without a leading zero, up to 4294967295.
inline bool parseNumber(const char *text, size_t length, uint32_t &out) {
  if (!length || length > 10 || (length > 1 && text[0] == '0')) return false;
  uint64_t value = 0;
  for (size_t i = 0; i < length; i++) {
    if (text[i] < '0' || text[i] > '9') return false;
    value = value * 10 + (uint64_t)(text[i] - '0');
  }
  if (value > UINT32_MAX) return false;
  out = (uint32_t)value;
  return true;
}
inline bool parseNumber(const char *text, uint32_t &out) { return parseNumber(text, strlen(text), out); }

inline int fieldsIn(const char *payload, size_t length) {
  int count = length ? 1 : 0;
  for (size_t i = 0; i < length; i++) count += payload[i] == ',';
  return count;
}

inline bool fieldsFit(Kind kind, int count) {
  static const int8_t WANTED[KINDS] = {2, 3, 4, 2, 4, 0, 1, 2};
  return count == WANTED[(int)kind] || (kind == Kind::Status && count == 1);
}

// Writes one line into `out`, which holds MAX_FRAME + 1 bytes. Returns its length, or 0 when it would not be a good frame.
inline size_t encodeFrame(char *out, Kind kind, uint32_t seq, const char *payload) {
  const size_t size = strlen(payload);
  if (!seq || !fieldsFit(kind, fieldsIn(payload, size))) return 0;
  for (size_t i = 0; i < size; i++)
    if (payload[i] < ' ' || payload[i] > '}' || payload[i] == '|' || payload[i] == '*') return 0;
  const int head = snprintf(out, MAX_FRAME + 1, "~1|%s|%lu|%u|%s", KIND_NAMES[(int)kind], (unsigned long)seq, (unsigned)size, payload);
  if (head < 0 || (size_t)head + 6 > MAX_FRAME) return 0;
  snprintf(out + head, 7, "*%04X\n", (unsigned)crc16(out + 1, (size_t)head - 1));
  return (size_t)head + 6;
}

// One line without its line end. Checked in this order: length, checksum, version, type, length of the payload, fields.
inline Reason decodeFrame(const char *line, size_t length, Frame &f) {
  f.seq = 0;
  f.count = 0;
  if (length >= MAX_FRAME) return Reason::Length;
  if (length < 6 || line[0] != '~' || line[length - 5] != '*') return Reason::Damaged;
  const char *body = line + 1;
  const size_t size = length - 6;
  size_t bar[4];
  int bars = 0;
  for (size_t i = 0; i < length - 1; i++) {
    if (body[i] < ' ' || body[i] > '}') return Reason::Damaged;  // also an embedded NUL, and a second ~
    if (i < size && body[i] == '*') return Reason::Damaged;
    if (i < size && body[i] == '|') {
      if (bars < 4) bar[bars] = i;
      bars++;
    }
  }
  char wanted[5];
  snprintf(wanted, sizeof(wanted), "%04X", (unsigned)crc16(body, size));
  if (memcmp(wanted, line + length - 4, 4)) return Reason::Damaged;
  if ((bars ? bar[0] : size) != 1 || body[0] != '1') return Reason::Version;
  uint32_t seq = 0, claimed = 0;
  if (bars != 4 || !parseNumber(body + bar[1] + 1, bar[2] - bar[1] - 1, seq) || !seq) return Reason::Damaged;
  f.seq = seq;
  const size_t nameLength = bar[1] - bar[0] - 1;
  int kind = 0;
  while (kind < KINDS && (strlen(KIND_NAMES[kind]) != nameLength || memcmp(KIND_NAMES[kind], body + bar[0] + 1, nameLength))) kind++;
  if (kind == KINDS) return Reason::Unknown;
  f.kind = (Kind)kind;
  const char *payload = body + bar[3] + 1;
  const size_t payloadLength = size - bar[3] - 1;
  const int count = fieldsIn(payload, payloadLength);
  if (!parseNumber(body + bar[2] + 1, bar[3] - bar[2] - 1, claimed) || claimed != payloadLength || !fieldsFit(f.kind, count)) return Reason::Length;
  for (size_t i = 0, at = 0; i < payloadLength; i++) {
    char *field = f.field[f.count];
    if (payload[i] != ',') field[at++] = payload[i];
    if (payload[i] == ',' || i + 1 == payloadLength) {
      field[at] = 0;
      at = 0;
      f.count++;
    }
  }
  if (payloadLength && payload[payloadLength - 1] == ',') f.field[f.count++][0] = 0;  // an empty last field
  return Reason::None;
}

// Cuts a stream of bytes into lines. A ~ always begins a new line, so noise before a frame never swallows it.
class LineReader {
 public:
  // True when a line is complete. It is then in `line`, until the next call.
  bool push(char c) {
    const bool ends = c == '\n' || c == '~';
    const bool full = ends && size_;
    if (full) {
      length = size_;
      memcpy(line, buffer_, size_ < MAX_FRAME ? size_ : MAX_FRAME);
    }
    if (ends) size_ = 0;
    if (c == '\n') return full;
    if (size_ < MAX_FRAME) buffer_[size_++] = c;  // a longer line keeps this length, so it is refused as too long
    return full;
  }
  char line[MAX_FRAME];
  size_t length = 0;

 private:
  char buffer_[MAX_FRAME];
  size_t size_ = 0;
};
