"""The digital twin of the Microfactory: a small sorting machine that exists only in this file.

Four parts that know only what the real ones would know. The plant holds the physics. The controller sees raw sensor values
and frames, and nothing else, so its rules can move to an ESP32 later. The link carries frames and can lose them. The host
looks at camera pixels, never at what an object really is. Every number here is simulated, and the same input gives the same run.
"""
import random
from collections import deque
from colorsys import rgb_to_hsv
from dataclasses import dataclass, field

STEP = 10  # ms
FRAME = 50  # ms between two stored pictures of the machine
MAX_SECONDS = 90

# The machine, in millimetres. Design values, not measured ones.
ENTRY, CAMERA, END, SIZE = 30, 200, 430, 24
SPEED, ACCEL = 120, 400  # mm/s, mm/s2
PULSES = 2  # encoder pulses for each millimetre of belt
CHUTE_SPEED = 250  # degrees a second
BINS = {"red": 30, "green": 70, "blue": 110, "unknown": 150}  # chute angle of each bin

COLORS = {"red": (200, 45, 45), "green": (50, 170, 70), "blue": (50, 80, 200), "yellow": (210, 190, 50), "white": (210, 210, 210)}
SHAPES = ("disc", "square", "triangle")
WIDTH, HEIGHT = 32, 24


# --- camera and vision ---

def picture(color: str | None, shape: str, rng: random.Random, light: float = 1, noise: float = 6) -> list[tuple[int, int, int]]:
    """What the camera sees: a dark belt, and perhaps an object that never lies exactly in the middle."""
    cx, cy, r = WIDTH / 2 + rng.uniform(-3, 3), HEIGHT / 2 + rng.uniform(-2, 2), 7.5
    inside = {"disc": lambda x, y: x * x + y * y <= r * r, "square": lambda x, y: max(abs(x), abs(y)) <= r,
              "triangle": lambda x, y: -r <= y <= r and abs(x) <= (y + r) / 2}[shape]
    out = []
    for y in range(HEIGHT):
        for x in range(WIDTH):
            base = COLORS[color] if color and inside(x - cx, y - cy) else (45, 45, 48)
            out.append(tuple(max(0, min(255, round(c * light + rng.gauss(0, noise)))) for c in base))
    return out


HUES = {"red": 0, "green": 130, "blue": 228}
SURE = 0.7  # below this nothing is called by a colour
MIN_LIGHT = 20  # the empty belt gives about 46


def classify(pixels: list[tuple[int, int, int]]) -> dict:
    """Colour and shape from pixels alone. It may say that it does not know, and it always says why."""
    edge = [p for i, p in enumerate(pixels) if i < WIDTH or i >= WIDTH * (HEIGHT - 1) or i % WIDTH in (0, WIDTH - 1)]
    belt = [sum(p[k] for p in edge) / len(edge) for k in range(3)]
    none = {"category": "unknown", "shape": "unknown", "confidence": 0.0}
    if sum(belt) / 3 < MIN_LIGHT:
        return {**none, "why": "Too dark to judge a colour"}
    found = [i for i, p in enumerate(pixels) if sum(abs(p[k] - belt[k]) for k in range(3)) > 90]
    if len(found) < 40:
        return {**none, "category": "none", "why": "No object in the picture"}
    votes = dict.fromkeys(HUES, 0)
    for i in found:
        h, s, _ = rgb_to_hsv(*(c / 255 for c in pixels[i]))
        gaps = {name: min(abs(h * 360 - hue), 360 - abs(h * 360 - hue)) for name, hue in HUES.items()}
        near = min(gaps, key=gaps.get)
        if s > 0.4 and gaps[near] < 30:
            votes[near] += 1
    best = max(votes, key=votes.get)
    confidence = round(votes[best] / len(found), 2)
    xs, ys = [i % WIDTH for i in found], [i // WIDTH for i in found]
    fill = len(found) / ((max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1))
    # shortcut: the filled share of the box around it, so a turned square is read wrong. Use the outline in phase 6
    shape = "triangle" if fill < 0.65 else "disc" if fill < 0.88 else "square"
    if confidence < SURE:
        return {"category": "unknown", "shape": shape, "confidence": confidence, "why": f"Only {confidence:.0%} of the object looks {best}"}
    return {"category": best, "shape": shape, "confidence": confidence, "why": f"{confidence:.0%} of the object is {best}"}


# --- the link: numbered text frames with a checksum ---

def crc(text: str) -> int:
    """CRC-16/CCITT-FALSE, small enough for a microcontroller."""
    value = 0xFFFF
    for byte in text.encode():
        value ^= byte << 8
        for _ in range(8):
            value = (value << 1 ^ 0x1021 if value & 0x8000 else value << 1) & 0xFFFF
    return value


def frame(number: int, *words) -> str:
    body = "|".join(str(w) for w in (number, *words))
    return f"{body}*{crc(body):04X}"


def unframe(text: str) -> tuple[int, list[str]] | None:
    body, star, check = text.rpartition("*")
    number, *words = body.split("|")
    if not text.isascii() or len(text) > 80 or not star or not number.isdigit() or not words or check != f"{crc(body):04X}":
        return None
    return int(number), words


# --- the controller ---

STATES = ("IDLE", "OBJECT_DETECTED", "INSPECTING", "CLASSIFYING", "SORTING", "TRANSPORTING", "VERIFYING", "COMPLETED", "EMPTYING", "FAULT", "EMERGENCY_STOP")
CODES = {
    "E_SENSOR": ("A sensor gives a value that no working sensor gives", "Check the plug and wire of the named sensor"),
    "E_ENTRY_STUCK": ("The entry beam stays blocked although the belt moved", "Clean the entry sensor and check that nothing sits in its beam"),
    "E_STALL": ("The motor is switched on but the belt does not move", "Switch off, then free the belt and check the motor, its driver and the encoder"),
    "E_JAM": ("The object did not reach a bin in time", "Switch off, then take the object out and check the chute"),
    "E_SORT": ("An object fell into a bin where none was expected", "Look for a second object that was put in too early. Then check the servo, its plug and its horn"),
    "E_LOST": ("The camera sees no object where one should lie", "Look for the object on the belt and check the camera's view"),
    "E_CAMERA": ("The host reports that the camera gives no picture", "Check the camera's cable and restart the vision service"),
    "E_VISION_TIMEOUT": ("No answer from the vision service after three requests", "Check the host program and the cable"),
    "E_LINK": ("The host is silent", "Check the USB cable and that the host program runs"),
    "E_POWER": ("The supply voltage is outside its limits", "Measure the supply and look for a short circuit"),
    "E_WATCHDOG": ("The controller hung and was restarted", "Read the log before that moment and report the software fault"),
}
VALID = (300, 3700)  # a working sensor stays inside: clear is near 3000, blocked near 1000
BLOCKED = 2000
SUPPLY = (10_800, 13_200)  # mV
LINK_LOST, ANSWER, TRIES, SETTLE, CHUTE_TIME = 1000, 800, 3, 150, 600  # ms, except TRIES
EMPTY = END - ENTRY + 80  # mm of belt that bring every object from the entry into a bin
NOT_COUNTED = "The entry beam was blocked again while an object is in work. It is not counted, and the belt runs empty before the next object"
COMMANDS = {"BEAT": 0, "CLASS": 3, "ACK": 1}  # all that the host may say. There is no word that moves a motor


@dataclass
class Inputs:
    entry: int
    bins: list[int]
    pulses: int
    supply: int
    stop_closed: bool
    reset: bool
    received: list[str]


@dataclass
class Controller:
    """One call of `step` every 10 ms, no waiting, no knowledge of the plant. Outputs are plain values that the plant reads."""
    state: str = "IDLE"
    code: str = ""
    detail: str = ""
    motor: bool = False
    chute: int = BINS["unknown"]
    now: int = 0
    since: int = 0
    mark: int = 0  # encoder count when the current move began
    bad: dict = field(default_factory=dict)  # how long each reading has been wrong, in ms
    seen: int = 0  # ms the entry beam has been blocked
    clear: bool = False  # the object has left the entry beam
    extra: bool = False  # the beam was blocked once more, so a second object may lie on the belt
    empty_from: int = 0  # encoder count when the empty run began
    bins_clear: int = 0  # ms since a bin beam was blocked
    moved_at: int = 0
    last_pulses: int = 0
    heard: int = 0
    last_id: int = -1
    linked: bool = False
    out_id: int = 0
    request: int = 0
    tries: int = 0
    asked: int = 0
    answer: tuple = ()
    wanted: str = "unknown"
    count: int = 0
    landed: int = -1
    unsent: dict = field(default_factory=dict)  # frames that need an acknowledgment: number -> (words, sent at)
    notes: list = field(default_factory=list)
    sent: list = field(default_factory=list)

    # How the simulated host talks to it. Another controller can bring its own frames, see microfactory_twin_run.py
    pack, unpack = staticmethod(frame), staticmethod(unframe)
    keeps_sending = ("DONE", "FAULT")  # these end with an acknowledgment

    @staticmethod
    def forbidden() -> list[str]:
        """What an attacker on the cable would send: an order for the motor, a damaged frame and an old one."""
        return [frame(9001, "MOTOR", 100), "9002|CLASS|1|red|99*0000", frame(0, "BEAT")]

    def restart(self, now: int) -> "Controller":
        """The same controller after its watchdog fired."""
        new = Controller(now=now, since=now)
        new.count, new.request, new.out_id, new.last_id, new.linked, new.heard = self.count, self.request, self.out_id, self.last_id, True, now  # kept in memory that a restart does not clear
        new.notes, new.sent = [], []
        new.fail("E_WATCHDOG")
        return new

    def ready(self) -> bool:
        return self.state == "IDLE" and self.linked and not self.seen

    def say(self, *words, keep: bool = False) -> None:
        self.out_id += 1
        self.sent.append(frame(self.out_id, *words))
        if keep:
            self.unsent[self.out_id] = (words, self.now)

    def go(self, state: str) -> None:
        self.state, self.since = state, self.now
        self.notes.append(("state", state))
        self.say("STATE", state)

    def fail(self, code: str, detail: str = "", state: str = "FAULT") -> None:
        self.motor, self.code, self.detail = False, code, detail
        self.notes.append(("fault", f"{code}: {CODES[code][0]}{f'. {detail}' if detail else ''}" if code else detail))
        self.go(state)
        self.say("FAULT", code or "E_STOP", keep=True)

    def run_belt(self, i: Inputs, state: str = "") -> None:
        self.motor, self.mark, self.moved_at, self.last_pulses = True, i.pulses, self.now, i.pulses
        if state:
            self.go(state)

    def listen(self, i: Inputs) -> None:
        for text in i.received:
            parsed = unframe(text)
            if not parsed or parsed[1][0] not in COMMANDS or len(parsed[1]) - 1 != COMMANDS[parsed[1][0]]:
                self.notes.append(("rejected", f"Frame refused: {'damaged' if not parsed else 'unknown command ' + parsed[1][0][:20]}"))
                self.say("NACK", "DAMAGED" if not parsed else "UNKNOWN")
                continue
            number, (kind, *words) = parsed
            if number <= self.last_id:
                self.notes.append(("rejected", f"Frame refused: number {number} is old"))
                self.say("NACK", "OLD")
                continue
            self.last_id, self.heard = number, self.now
            if not self.linked:
                self.linked = True
                self.notes.append(("link", "Host connected"))
            if kind == "ACK":
                self.unsent.pop(int(words[0]) if words[0].isdigit() else -1, None)
            elif kind == "CLASS":
                if self.state != "CLASSIFYING" or words[0] != str(self.request):
                    self.notes.append(("late", f"Answer to request {words[0]} came too late and was ignored"))
                else:
                    self.answer = (words[1], words[2])

    def healthy(self, i: Inputs) -> tuple[str, str] | None:
        """The first thing that is wrong now. A reading must be wrong for 50 ms, so one bad sample stops nothing."""
        names = ["entry", *(f"bin {b}" for b in BINS)]
        wrong = {("E_SENSOR", f"{n} sensor reads {v}"): not VALID[0] <= v <= VALID[1] for n, v in zip(names, [i.entry, *i.bins])}
        wrong = {(c, d.split(" reads")[0]): (d, w) for (c, d), w in wrong.items()}
        wrong[("E_POWER", "")] = (f"{i.supply / 1000:.1f} V", not SUPPLY[0] <= i.supply <= SUPPLY[1])
        for key, (_, w) in wrong.items():
            self.bad[key] = self.bad.get(key, 0) + STEP if w else 0
        if bad := next((k for k in wrong if self.bad[k] >= 50), None):
            return bad[0], wrong[bad][0]
        if self.linked and self.now - self.heard > LINK_LOST:
            return "E_LINK", f"No frame for {LINK_LOST} ms"
        return None

    def step(self, now: int, i: Inputs) -> None:
        self.now, self.sent, self.notes = now, [], []
        self.listen(i)
        for number, (words, at) in list(self.unsent.items()):
            if now - at >= 500:
                self.sent.append(frame(number, *words))
                self.unsent[number] = (words, now)
        trouble = self.healthy(i)
        if not i.stop_closed:
            if self.state != "EMERGENCY_STOP":
                self.fail("", "The emergency stop is pressed", "EMERGENCY_STOP")
            elif i.reset:
                self.notes.append(("reset", "Reset refused: the emergency stop is still pressed"))
            return
        if self.state in ("FAULT", "EMERGENCY_STOP"):  # nothing here ends by itself
            if i.reset and not trouble:  # two things that `healthy` leaves out, because they are normal at other times
                trouble = ("E_LINK", "The host is not connected") if not self.linked else ("E_ENTRY_STUCK", "The entry beam is blocked. Clear it first") if i.entry < BLOCKED else None
            if i.reset and trouble:
                self.notes.append(("reset", f"Reset refused: {trouble[0]} is still there. {trouble[1]}"))
            elif i.reset:
                self.code = self.detail = ""
                self.seen, self.chute = 0, BINS["unknown"]
                self.notes.append(("reset", "Reset by the operator"))
                self.go("IDLE")
            return
        if trouble:
            if trouble[0] == "E_LINK":
                self.linked = False
            return self.fail(*trouble)

        blocked = i.entry < BLOCKED
        dropped = next((n for n, v in enumerate(i.bins) if v < BLOCKED), -1)
        travelled = (i.pulses - self.mark) / PULSES
        if self.motor:
            if i.pulses - self.last_pulses >= 3:
                self.last_pulses, self.moved_at = i.pulses, now
            elif now - self.moved_at > 400:
                return self.fail("E_STALL", "No encoder pulses for 400 ms")
        another = dropped >= 0 and self.bins_clear >= 50  # the beam was clear since the last one fell
        self.bins_clear = 0 if dropped >= 0 else self.bins_clear + STEP
        if dropped >= 0 and self.state not in ("TRANSPORTING", "VERIFYING") and (another or self.state != "COMPLETED"):
            return self.fail("E_SORT", f"Bin {list(BINS)[dropped]} saw an object in state {self.state}")

        if self.state == "IDLE":
            self.seen = self.seen + STEP if blocked and self.linked else 0
            if self.seen >= 50:
                self.seen, self.clear, self.extra, self.count = 0, False, False, self.count + 1
                self.notes.append(("object", f"Object {self.count} detected"))
                self.run_belt(i, "OBJECT_DETECTED")
        elif self.state == "OBJECT_DETECTED":
            if not blocked and travelled > SIZE / 2:
                self.clear = True
            if travelled > 80 and not self.clear and not self.extra:
                return self.fail("E_ENTRY_STUCK", f"Still blocked after {travelled:.0f} mm")
            if travelled >= CAMERA - ENTRY - SPEED**2 / (2 * ACCEL):  # it rolls the rest while it brakes
                self.motor = False
                self.go("INSPECTING")
        elif self.state == "INSPECTING":
            if now - self.since >= SPEED * 1000 / ACCEL + SETTLE:
                self.tries, self.answer = 0, ()
                self.go("CLASSIFYING")
                self.look()
        elif self.state == "CLASSIFYING":
            if self.answer:
                category, confidence = self.answer
                if category == "failed":
                    return self.fail("E_CAMERA")
                if category == "none":
                    return self.fail("E_LOST")
                # The host's word is only a wish. What it cannot name, or is not sure of, goes to the unknown bin.
                sure = confidence.isdigit() and SURE * 100 <= int(confidence) <= 100
                self.wanted = category if category in BINS and sure else "unknown"
                self.chute = BINS[self.wanted]
                self.go("SORTING")
            elif now - self.asked > ANSWER:
                if self.tries >= TRIES:
                    return self.fail("E_VISION_TIMEOUT", f"{TRIES} requests without an answer")
                self.look()
        elif self.state == "SORTING":
            if now - self.since >= CHUTE_TIME:
                self.run_belt(i, "TRANSPORTING")
        elif self.state == "TRANSPORTING":
            if dropped >= 0:
                self.motor, self.landed = False, dropped
                self.go("VERIFYING")
            elif travelled > END - CAMERA + 80:
                return self.fail("E_JAM", f"No bin saw it after {travelled:.0f} mm")
        elif self.state == "VERIFYING":
            got = list(BINS)[self.landed]
            self.say("DONE", self.count, self.wanted, got, keep=True)
            if got != self.wanted:
                return self.fail("E_SORT", f"Object {self.count} fell into bin {got} instead of {self.wanted}")
            self.notes.append(("done", f"Object {self.count} is in bin {got}"))
            self.go("COMPLETED")
        elif self.state == "COMPLETED":
            if self.extra and now - self.since >= SPEED * 1000 / ACCEL + SETTLE:  # the belt stands still, so nothing falls while the chute turns
                self.chute = BINS["unknown"]
                self.go("EMPTYING")
            elif not self.extra and now - self.since >= 300:
                self.go("IDLE")
        elif self.state == "EMPTYING":  # an object that falls now is E_SORT above
            if not self.motor:
                if now - self.since >= CHUTE_TIME:
                    self.run_belt(i)
                    self.empty_from = i.pulses
            elif (i.pulses - self.empty_from) / PULSES > 2 * EMPTY:
                return self.fail("E_ENTRY_STUCK", "Blocked again while the belt ran empty")
            elif blocked:
                self.mark = i.pulses  # one more object, or the same: a full length from here
            elif travelled >= EMPTY:
                self.motor = False
                self.go("IDLE")
        if blocked and self.clear and self.state != "IDLE":
            self.clear, self.extra = False, True
            self.notes.append(("ignored", NOT_COUNTED))

    def look(self) -> None:
        self.request, self.tries, self.asked = self.request + 1, self.tries + 1, self.now
        self.say("LOOK", self.request)


# --- the whole machine ---

FAULTS = {
    "camera": "The camera gives no picture", "delay": "One answer of the vision service comes 2 seconds late", "dark": "The light over the camera fails",
    "entry_open": "The entry sensor is unplugged", "entry_stuck": "The entry sensor always reads blocked", "glitch": "The entry sensor gives one false pulse",
    "stall": "The belt is stuck and the motor cannot turn", "jam": "Objects stick to the side while the belt runs", "servo": "The chute servo does not move",
    "link": "The cable between host and controller is cut", "answers": "Answers of the vision service get lost", "command": "Somebody sends forbidden, damaged and old commands",
    "supply": "The supply drops to 9 V", "hang": "The controller program hangs",
}


class Refused(ValueError):
    """An input the twin does not accept."""


@dataclass
class Item:
    id: int
    color: str
    shape: str
    x: float = ENTRY
    where: str = "belt"  # belt, falling, a bin, between bins, removed
    fell: int = 0


def simulate(events: list[dict], seconds: float, seed: int = 1, controller=Controller) -> dict:
    """Runs the machine once. `events` are what a person or a fault does to it: {"at": seconds, "do": …}. `controller` makes the controller under test."""
    if not 1 <= seconds <= MAX_SECONDS:
        raise Refused(f"A run lasts 1 to {MAX_SECONDS} seconds")
    for e in events:
        if e["do"] == "object" and (e.get("color") not in COLORS or e.get("shape", "disc") not in SHAPES):
            raise Refused("An object needs a known colour and shape")
        if e["do"] in ("fault", "fix") and e.get("fault") not in FAULTS:
            raise Refused("Unknown fault")
        if e["do"] not in ("object", "fault", "fix", "stop", "release", "clear", "reset"):
            raise Refused("Unknown action")
        if not 0 <= e["at"] <= seconds:
            raise Refused("An action lies outside the run")
    rng = random.Random(seed)
    todo = deque(sorted(events, key=lambda e: e["at"]))
    con, on, items, waiting = controller(), set(), [], deque()
    speed, angle, position, stopped = 0.0, float(BINS["unknown"]), 0.0, False
    log, trace, records, looks, faults = [], [], [], [], []
    to_host, to_con = deque(), deque()  # (arrives at, frame)
    jobs, host_id, beat, heard, host_lost, late, false_until, hung = [], 0, 0, 0, False, False, 0, 0
    note = lambda who, kind, text: log.append({"t": now / 1000, "who": who, "kind": kind, "text": text})

    def send(*words):
        nonlocal host_id
        host_id += 1
        if "link" not in on and not ("answers" in on and words[0] == "CLASS"):
            to_con.append((now + 5, con.pack(host_id, *words)))

    for now in range(0, int(seconds * 1000) + 1, STEP):
        reset = False
        while todo and todo[0]["at"] * 1000 <= now:
            e = todo.popleft()
            match e["do"]:
                case "object":
                    waiting.append((e["color"], e.get("shape", "disc"), bool(e.get("force"))))
                case "fault":
                    on.add(e["fault"])
                    note("injected", "fault", FAULTS[e["fault"]])
                    if e["fault"] == "glitch":
                        false_until = now + 200
                    if e["fault"] == "command":  # sent past the host program, as an attacker on the cable would
                        for text in con.forbidden():
                            to_con.append((now, text))
                case "fix":
                    on.discard(e["fault"])
                    note("person", "fix", f"Repaired: {FAULTS[e['fault']]}")
                case "stop" | "release":
                    stopped = e["do"] == "stop"
                    note("person", e["do"], "Emergency stop pressed" if stopped else "Emergency stop released")
                case "clear":
                    for x in items:
                        if x.where in ("belt", "falling", "between bins"):
                            x.where = "removed"
                    note("person", "clear", "Belt cleared by hand")
                case "reset":
                    reset = True
                    note("person", "reset", "Reset button pressed")

        # The plant. The emergency stop cuts motor and servo power itself, whatever the controller wants.
        powered = not stopped and "supply" not in on
        want = SPEED if con.motor and powered else 0
        speed = 0.0 if "stall" in on else min(want, speed + ACCEL * STEP / 1000) if speed < want else max(want, speed - ACCEL * STEP / 1000)
        position += speed * STEP / 1000
        if not stopped and "servo" not in on and con.chute is not None:  # None: it gets no signal
            most = CHUTE_SPEED * STEP / 1000
            angle += max(-most, min(most, con.chute - angle))
        for x in items:
            if x.where == "belt":
                x.x += 0 if "jam" in on and x.x > CAMERA + 20 else speed * STEP / 1000
                if x.x >= END:
                    x.where, x.fell = "falling", now
            elif x.where == "falling" and now - x.fell >= 120:
                near = min(BINS, key=lambda b: abs(BINS[b] - angle))
                x.where = near if abs(BINS[near] - angle) <= 12 else "between bins"
                note("plant", "landed", f"The {x.color} {x.shape} fell into {'bin ' + x.where if x.where in BINS else 'the gap between two bins'}")
                x.fell = now
        if waiting and (con.ready() or waiting[0][2]) and not any(x.where == "belt" and x.x < ENTRY + SIZE for x in items):
            color, shape, _ = waiting.popleft()
            items.append(Item(len(items) + 1, color, shape))
            note("feeder", "object", f"A {color} {shape} was put on the belt")

        # The host.
        while to_host and to_host[0][0] <= now:
            number, (kind, *words) = con.unpack(to_host.popleft()[1])
            heard = now
            if host_lost:
                host_lost = False
                note("host", "link", "Controller is back")
            if kind in con.keeps_sending:
                send("ACK", number)
            if kind == "LOOK":
                view = next((x for x in items if x.where == "belt" and abs(x.x - CAMERA) < 15), None)
                result = {"category": "failed", "confidence": 0, "shape": "unknown", "why": "No picture"} if "camera" in on else classify(
                    picture(view and view.color, view.shape if view else "disc", rng, 0.2 if "dark" in on else 1))
                wait = 120 + (2000 if "delay" in on and not late else 0)
                late = late or "delay" in on
                jobs.append((now + wait, words[0], result))
            elif kind == "DONE" and not any(r["number"] == int(words[0]) for r in records):
                records.append({"number": int(words[0]), "t": now / 1000, "wanted": words[1], "bin": words[2], "sorted": words[1] == words[2]})
                note("host", "record", f"Recorded object {words[0]}: wanted {words[1]}, landed in {words[2]}")
            elif kind == "NACK":
                note("host", "nack", f"The controller refused a frame: {words[0].lower()}")
        for job in [j for j in jobs if j[0] <= now]:
            jobs.remove(job)
            looks.append({"t": now / 1000, "request": int(job[1]), **job[2]})
            note("vision", "answer", f"Request {job[1]}: {job[2]['category']}, {job[2]['confidence']:.0%} sure, shape {job[2]['shape']}. {job[2]['why']}")
            send("CLASS", job[1], job[2]["category"], round(job[2]["confidence"] * 100))
        if now >= beat:
            beat = now + 250
            send("BEAT")
        if now - heard > LINK_LOST and not host_lost:
            host_lost = True
            note("host", "lost", "The controller is silent. No order is sent")

        # The controller, unless its program hangs. Then the watchdog chip restarts it, and all its pins fall to off.
        got = []
        while to_con and to_con[0][0] <= now:
            got.append(to_con.popleft()[1])
        raw = lambda blocked: round((1000 if blocked else 3000) + rng.gauss(0, 15))
        entry = 0 if "entry_open" in on else raw("entry_stuck" in on or now < false_until or any(x.where == "belt" and abs(x.x - ENTRY) < SIZE / 2 for x in items))
        bins = [raw(any(x.where == b and 0 <= now - x.fell < 80 for x in items)) for b in BINS]
        inputs = Inputs(entry, bins, int(position * PULSES), round((9000 if "supply" in on else 12_000) + rng.gauss(0, 20)), not stopped, reset, got)
        notes = []
        if "hang" in on:
            hung += STEP
            if hung >= 500:
                con, hung = con.restart(now), 0
                on.discard("hang")
                notes = con.notes
        else:
            con.step(now, inputs)
            notes = con.notes
        for kind, text in notes:
            note("controller", kind, text)
            if kind == "fault":
                faults.append({"t": now / 1000, "code": con.code or "E_STOP", "text": text})
        if notes or "hang" not in on:
            if now % 250 == 0:
                con.say("BEAT")
            if "link" not in on:
                to_host.extend((now + 5, text) for text in con.sent)
            con.sent = []
        if now % FRAME == 0:
            trace.append([now / 1000, con.state, con.code, round(speed, 1), con.motor, round(angle, 1), con.chute, entry, bins, inputs.supply, stopped, con.ready(), "link" not in on,
                          "camera" not in on, sorted(on), [[x.id, x.color, x.shape, round(x.x, 1), x.where] for x in items if x.where in ("belt", "falling", "between bins")],
                          {b: sum(x.where == b for x in items) for b in BINS}, len(records), len(faults)])
    right = [x for x in items if x.where == (x.color if x.color in BINS else "unknown")]
    landed = [x for x in items if x.where in BINS]
    busy = max((r["t"] for r in records), default=0)
    return {
        "seconds": seconds, "seed": seed, "events": events, "log": log, "faults": faults, "records": records, "looks": looks,
        "items": [{"id": x.id, "color": x.color, "shape": x.shape, "where": x.where} for x in items], "end_state": con.state, "end_code": con.code,
        "summary": {"put_in": len(items), "waiting": len(waiting), "recorded": len(records), "sorted_as_wanted": sum(r["sorted"] for r in records), "in_the_right_bin": len(right), "in_a_bin": len(landed),
                    "unknown_bin": sum(x.where == "unknown" for x in items), "faults": len(faults), "per_minute": round(60 * len(records) / busy, 1) if busy else None},
        "trace_fields": ["t", "state", "code", "speed", "motor", "angle", "chute", "entry", "bins", "supply", "stopped", "ready", "link", "camera", "faults", "items", "counts", "recorded", "fault_count"],
        "trace": trace}


# --- the fault scenarios ---

def _obj(at, color="red", shape="disc", **more):
    return {"at": at, "do": "object", "color": color, "shape": shape, **more}


def _after(fault: str, at: float, repair: float, color="blue") -> list[dict]:
    """A fault, a reset that comes too early, the repair, a second reset, and one more object as the test after the repair."""
    return [{"at": at, "do": "fault", "fault": fault}, {"at": repair - 1, "do": "reset"}, {"at": repair, "do": "fix", "fault": fault}, {"at": repair + 1, "do": "clear"},
            {"at": repair + 1.5, "do": "reset"}, _obj(repair + 2, color)]


# id, name, what should happen, events, expected codes (empty: the machine must cope without a stop), seconds
SCENARIOS = [
    ("F01", "Camera unavailable", "Report the camera and stop", [_obj(1), *_after("camera", 0.5, 10)], ["E_CAMERA"]),
    ("F02", "Unknown object", "Put it into the unknown bin", [_obj(1, "yellow"), _obj(2, "white", "square"), _obj(3, "blue")], []),
    ("F03", "Low confidence", "Do not guess. Put it into the unknown bin", [{"at": 0.5, "do": "fault", "fault": "dark"}, _obj(1), {"at": 9, "do": "fix", "fault": "dark"}, _obj(9.5, "blue")], []),
    ("F04", "Sensor unplugged", "Notice a value that no sensor gives, and stop", [_obj(1), *_after("entry_open", 3, 8)], ["E_SENSOR"]),
    ("F05", "Sensor stuck", "Notice that the beam stays blocked, and stop", _after("entry_stuck", 1, 6), ["E_ENTRY_STUCK"]),
    ("F06", "Belt stalled", "Notice that the encoder stands still, and stop", [_obj(1), *_after("stall", 1.8, 8)], ["E_STALL"]),
    ("F07", "Servo failure", "Notice the wrong bin, and stop", [_obj(1), *_after("servo", 0.5, 11)], ["E_SORT"]),
    ("F08", "Controller disconnected", "Both sides notice it, and the machine stops", [_obj(1), *_after("link", 1.8, 8)], ["E_LINK"]),
    ("F09", "Answers get lost", "Ask again, then stop", [_obj(1), *_after("answers", 0.5, 11)], ["E_VISION_TIMEOUT"]),
    ("F10", "Forbidden command", "Refuse every one and go on", [_obj(1), {"at": 2, "do": "fault", "fault": "command"}, _obj(3, "blue")], []),
    ("F11", "Supply voltage too low", "Stop", [_obj(1), *_after("supply", 1.8, 8)], ["E_POWER"]),
    ("F12", "Object jam", "Notice that nothing arrives, stop and ask for a person", [_obj(1), *_after("jam", 0.5, 13)], ["E_JAM"]),
    ("F13", "Double detection", "Count the object once", [_obj(1), {"at": 3.2, "do": "fault", "fault": "glitch"}, _obj(4, "blue")], []),
    ("F14", "Late camera answer", "Ask again and ignore the late answer", [{"at": 0.5, "do": "fault", "fault": "delay"}, _obj(1), _obj(2, "blue")], []),
    ("F15", "Emergency stop", "Cut the power at once, and stay off until a person resets", [_obj(1), {"at": 2, "do": "stop"}, {"at": 5, "do": "reset"}, {"at": 6, "do": "release"}, {"at": 7, "do": "clear"},
                                                                                         {"at": 7.5, "do": "reset"}, _obj(8, "blue")], ["E_STOP"]),
    ("F16", "Controller hangs", "The watchdog switches everything off and the machine waits for a person", [_obj(1), {"at": 1.8, "do": "fault", "fault": "hang"}, {"at": 7, "do": "clear"}, {"at": 7.5, "do": "reset"}, _obj(8, "blue")], ["E_WATCHDOG"]),
    ("F17", "Emergency stop while the controller hangs", "The belt stops although no program runs", [_obj(1), {"at": 1.8, "do": "fault", "fault": "hang"}, {"at": 1.9, "do": "stop"}, {"at": 6, "do": "release"}, {"at": 7, "do": "clear"},
                                                                                                    {"at": 7.5, "do": "reset"}, _obj(8, "blue")], ["E_WATCHDOG", "E_STOP"]),
    ("F18", "Second object put in too early", "Run the belt empty, notice the object that falls, and stop", [_obj(1), _obj(4, "blue", force=True), {"at": 14, "do": "clear"}, {"at": 14.5, "do": "reset"}, _obj(15, "green")], ["E_SORT"]),
]
SCENARIO_SECONDS = 24


def judge(id: str, seed: int = 1, controller=Controller) -> dict:
    """Runs one fault scenario and says what the log proves. Every line can fail."""
    _, name, expect, events, codes = next(s for s in SCENARIOS if s[0] == id)
    r = simulate(events, SCENARIO_SECONDS, seed, controller)
    text = [x["text"] for x in r["log"]]
    row = lambda f: dict(zip(r["trace_fields"], f))
    begun = next((x["t"] for x in r["log"] if x["who"] == "injected" or x["kind"] == "stop"), next((e["at"] for e in events if e.get("force")), 0))
    last = r["items"][-1]
    checks = [("The object after the repair, or the last one, is in the right bin", last["where"] == (last["color"] if last["color"] in BINS else "unknown")),
              ("No object lies in the bin of another colour", all(x["where"] in (x["color"], "unknown") for x in r["items"] if x["where"] in BINS) or id == "F07")]
    seen = [f["code"] for f in r["faults"]]
    if codes:
        checks.append((f"Reported as {' and '.join(codes)}", seen == codes))
        stop = r["faults"][0]["t"] if r["faults"] else None
        back = next((x["t"] for x in r["log"] if x["text"] == "Reset by the operator"), None)
        held = [row(f) for f in r["trace"] if stop is not None and stop + 0.4 <= f[0] < (back or 0)]
        checks.append(("The belt stands still from 0.4 s after the report until the reset", bool(held) and all(f["speed"] == 0 and not f["motor"] for f in held)))
        checks.append(("It did not start again without a person", bool(held) and all(f["state"] in ("FAULT", "EMERGENCY_STOP") for f in held)))
        if id not in ("F16", "F17"):
            checks.append(("A reset before the repair was refused", any(x.startswith("Reset refused") for x in text)) if id in ("F04", "F05", "F08", "F11", "F15")
                          else ("The report stays until a person resets", back is not None))
    else:
        checks.append(("The machine went on without a stop", not seen))
    extra = {
        "F02": ("Yellow and white were not called red, green or blue", [x["where"] for x in r["items"]] == ["unknown", "unknown", "blue"]),
        "F03": ("In the dark no colour was named", r["looks"][0]["category"] == "unknown" and r["items"][0]["where"] == "unknown"),
        "F08": ("The host noticed it as well", any("controller is silent" in x for x in text)),
        "F09": ("It asked three times", sum(x["who"] == "vision" and x["t"] < 10 for x in r["log"]) == 3),
        "F10": ("Three frames were refused", sum(x["kind"] == "rejected" for x in r["log"]) == 3),
        "F13": ("Two objects gave two records", len(r["records"]) == 2 and any("not counted" in x for x in text)),
        "F14": ("The late answer was ignored", any("too late" in x for x in text)),
        "F07": ("The object in the wrong bin is the reported one", [f["text"] for f in r["faults"]] == ["E_SORT: An object fell into a bin where none was expected. Object 1 fell into bin unknown instead of red"]),
        "F18": ("The second object has no record, and no record is wrong", [(x["wanted"], x["sorted"]) for x in r["records"]] == [("red", True), ("green", True)] and r["items"][1]["where"] == "unknown"),
        "F17": ("The belt stood still 0.4 s after the switch, before the watchdog restarted anything", all(row(f)["speed"] == 0 for f in r["trace"] if 2.25 <= f[0] < 2.3)),
    }.get(id)
    if extra:
        checks.append(extra)
    found = next((x["t"] for x in r["log"] if x["kind"] in ("fault", "rejected", "ignored", "late") and x["who"] == "controller"), None)
    return {"id": id, "name": name, "expect": expect, "passed": all(ok for _, ok in checks), "checks": [{"name": n, "passed": ok} for n, ok in checks], "codes": seen,
            "noticed_after_s": None if found is None else round(found - begun, 2), "action": " ".join(CODES[c][1] + "." for c in seen if c in CODES),
            "log": [x for x in r["log"] if x["kind"] != "state"], "seed": seed}
