r"""Protocol v1 between the PC and the Microfactory's controller. The reference: protocol.h must agree with this file.

One frame is one ASCII line of at most 96 bytes, the line end included:  ~1|TYPE|SEQ|LEN|PAYLOAD*CCCC\n
SEQ is 1 to 4294967295 and rises with every line a sender sends, also when it sends the same news again. LEN is the payload's
length in decimal. The payload is fields joined with commas. CCCC is the CRC-16/CCITT-FALSE of everything between ~ and *.

Rules that both sides follow:
- The controller sends READY, CLASSIFICATION_REQUEST, FAULT and the record of an object again every 500 ms until an ACK names the SEQ
  of one of those lines. The repeat has a new SEQ, so tell repeats apart by boot, request or object number, not by SEQ.
- The record is STATUS with state COMPLETED. Acknowledge every STATUS that says COMPLETED. When wanted and landed differ, FAULT E_SORT follows.
- The host's STATUS has one field, 1 when it works and 0 when it does not. 0 does not count as a sign of life. STATUS is never acknowledged.
- A CLASSIFICATION_RESULT is answered with ACK when it was used, else with NACK: STALE for another boot or request, STATE when that request
  was answered already, UNKNOWN for a category or number that does not exist.
- RESET_REQUEST is always answered with NACK PRESS_BUTTON. Only a person at the machine can reset it.
- Nobody answers an ACK or NACK. NACK names SEQ 0 when the line was too damaged to know its number.
- After 1 s without a STATUS that says 1 the host counts as gone, and the controller sends READY again. After 1 s without any good line it also
  forgets the host's last SEQ, so a host that was restarted may begin at 1.
- FAULT with a detail that begins with "Refused:" says that a press of the button did nothing, and why. It is sent once and needs no ACK.
"""
from dataclasses import dataclass

VERSION = 1
MAX_BYTES = 96
MAX_SEQ = 2**32 - 1
# how many payload fields each type may have. STATUS has one from the host and four from the controller
KINDS = {"READY": (2,), "CLASSIFICATION_REQUEST": (3,), "CLASSIFICATION_RESULT": (4,), "FAULT": (2,), "STATUS": (1, 4), "RESET_REQUEST": (0,), "ACK": (1,), "NACK": (2,)}
CATEGORIES = ("red", "green", "blue", "unknown", "none", "failed")
REASONS = ("DAMAGED", "VERSION", "UNKNOWN", "LENGTH", "OLD", "STALE", "STATE", "PRESS_BUTTON")


@dataclass(frozen=True)
class Frame:
    kind: str
    seq: int
    fields: tuple[str, ...] = ()


class FrameError(ValueError):
    """A line that is no good frame. `reason` is the word for a NACK."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def crc(text: str) -> int:
    value = 0xFFFF
    for byte in text.encode("ascii"):
        value ^= byte << 8
        for _ in range(8):
            value = (value << 1 ^ 0x1021 if value & 0x8000 else value << 1) & 0xFFFF
    return value


def _printable(text: str) -> bool:
    return all(" " <= c <= "}" for c in text)  # ~ comes after }, and it only starts a frame


def _number(text: str) -> int | None:
    """Plain decimal digits without a leading zero."""
    return int(text) if text.isascii() and text.isdigit() and len(text) <= 10 and (text == "0" or text[0] != "0") else None


def encode(kind: str, seq: int, *fields) -> str:
    words = [str(f) for f in fields]
    if kind not in KINDS or len(words) not in KINDS[kind]:
        raise ValueError(f"No such frame: {kind} with {len(words)} fields")
    if not 1 <= seq <= MAX_SEQ:
        raise ValueError("The number of a frame is 1 to 4294967295")
    if any(not _printable(w) or set(w) & set("|*,") for w in words):
        raise ValueError("A field may only hold plain ASCII text without | * ~ and commas")
    payload = ",".join(words)
    body = f"{VERSION}|{kind}|{seq}|{len(payload)}|{payload}"
    line = f"~{body}*{crc(body):04X}\n"
    if len(line) > MAX_BYTES:
        raise ValueError(f"The frame has {len(line)} bytes, {MAX_BYTES} are allowed")
    return line


def decode(line: str) -> Frame:
    """One line, with or without its line end. Checked in this order: length, checksum, version, type, length of the payload, fields."""
    text = line.removesuffix("\n")
    if len(text) >= MAX_BYTES:
        raise FrameError("LENGTH")
    if len(text) < 6 or text[0] != "~" or text[-5] != "*" or not _printable(text[1:]):
        raise FrameError("DAMAGED")
    body = text[1:-5]
    if "*" in body or text[-4:] != f"{crc(body):04X}":
        raise FrameError("DAMAGED")
    version, *rest = body.split("|")
    if version != str(VERSION):
        raise FrameError("VERSION")
    if len(rest) != 4 or not (seq := _number(rest[1])) or seq > MAX_SEQ:
        raise FrameError("DAMAGED")
    kind, _, size, payload = rest
    if kind not in KINDS:
        raise FrameError("UNKNOWN")
    fields = tuple(payload.split(",")) if payload else ()
    if _number(size) != len(payload) or len(fields) not in KINDS[kind]:
        raise FrameError("LENGTH")
    return Frame(kind, seq, fields)
