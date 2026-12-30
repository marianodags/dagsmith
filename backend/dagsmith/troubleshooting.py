"""Procurement Agent and Debugging Engineer. Rules on what is really there: the circuit, a serial log, your own words."""
import re
from collections import Counter

from pydantic import BaseModel, Field

from .base import HONESTY, AgentError, Context, Result, Short, Text
from .providers import ProviderError

# --- procurement ---

UNKNOWN = "unknown: no supplier connected"
SPARES = {"fuse": (2, "A fuse blows once"), "resistor": (2, "Cheap and easy to lose"), "diode": (1, "Easy to fit the wrong way round"), "power_diode": (1, "Easy to fit the wrong way round"),
          "mosfet": (1, "Small and sensitive to static"), "capacitor": (1, "Damaged when fitted the wrong way round")}


def list_parts(ctx: Context) -> Result:
    components = ctx.artifacts["CircuitDesign"].get("components")
    if not components:
        raise AgentError("The circuit has no parts, so there is nothing to list", "invalid_input")
    known = {p["id"]: p for p in ctx.artifacts.get("ResearchReport", {}).get("parts", [])}
    items: dict[tuple, dict] = {}
    for c in components:
        part = known.get(c["part"], {})
        item = items.setdefault(c["name"], {
            "kind": c["kind"],
            "name": c["name"], "refs": [], "needed": 0, "pages": sorted({f["source"] for f in part.get("facts", {}).values() if f["source"].startswith("https://")}),
            "note": part.get("note", "") if part else "Any maker, if it fits this description", "price": UNKNOWN, "stock": UNKNOWN})
        item["refs"].append(c["ref"])
        item["needed"] += 1
    for item in items.values():
        item["spares"], item["spares_why"] = SPARES.get(item.pop("kind"), (0, ""))
        item["buy"] = item["needed"] + item["spares"]
    content = {}
    if ctx.artifacts["CircuitDesign"].get("family") == "microfactory":
        from . import components as library  # it needs the whole design
        content["shortlist"] = [{"job": s["job"], "name": s["name"], "needs_review": s["needs_review"], "in_design": s["in_design"],
                                 "options": [{"part": f"{(c := library.library()[o['component_id']]).manufacturer} {c.mpn}", "page": c.product_url or c.datasheet_url, "component_id": o["component_id"],
                                              **{k: o[k] for k in ("verdict", "reason", "missing", "status")}} for o in s["options"]]} for s in library.shortlist_microfactory()]
    return Result(content | {"items": list(items.values()), "warnings": ["Dagsmith never buys anything. You order the parts yourself.",
                                                               "Prices and stock are unknown, because no supplier is connected.",
                                                               "Spares are a suggestion by rule. Leave them out if you like."]}, "proposed")


# --- debugging ---

LOG_BYTES = 500_000
HOW = ("There is nothing to diagnose yet. Open a serial monitor at 115200 baud, let the board run for two minutes, and save the text as logs/serial.log "
       "in the project folder. Or write what goes wrong in the project description, such as: the pump does not start")
READING = re.compile(r"(?:^|[^\d,])\d{1,10},(\d{1,5}),(\d{0,3}),(WATERING|RESTING|CHECK SENSOR|LOCKED|STOPPED|IDLE|NOT CALIBRATED)\s*$")
BOOT = re.compile(r"\brst:0x[0-9a-f]+ \([A-Z0-9_]+\)", re.I)
CRASH = re.compile(r"Guru Meditation Error|Task watchdog got triggered|abort\(\) was called")
BROWNOUT = re.compile(r"Brownout detector was triggered|BROWN_?OUT\w*", re.I)

# cause -> what it means, the next measurement, and what that measurement separates. In ranking order.
CAUSES = {
    "brownout": ("The board loses its supply voltage for a moment", "Unplug the pump and watch the serial output for two minutes. Then measure the 5V pin while the pump starts",
                 "No restarts without the pump: the supply or its wires are too weak. Still restarting: look at the board's own supply or cable"),
    "crash": ("The firmware crashes or hangs, and the board restarts", "Unplug everything except USB and watch the serial output for two minutes",
              "Still crashing: a firmware fault. Not crashing: a connected part causes it, so connect them one at a time"),
    "reset_loop": ("The board restarts again and again", "Read the word after rst: in the log, then unplug the pump and watch for two minutes",
                   "Stops without the pump: supply or motor noise. Goes on: a firmware fault or a bad USB cable"),
    "not_calibrated": ("The sensor was never calibrated, so the pump stays off on purpose", "Send DRY with the sensor in dry soil and WET in wet soil, and note both raw values",
                       "They differ by 400 or more: it was only the calibration. Nearly the same: the sensor or its wire"),
    "sensor_high": ("The sensor signal sits at the top of the range: shorted to 3.3 V, or a missing sensor resistor (R5)", "Power off. Measure resistance from the signal wire to 3V3, then from the sensor's AOUT to the controller pin",
                    "Near 0 ohm to 3V3: a short. No connection from AOUT to the pin: a loose wire. Both fine: the sensor itself"),
    "sensor_low": ("The sensor signal sits at zero: no power at the sensor, a short to ground, or a loose wire", "Measure the voltage between VCC and GND at the sensor itself",
                   "No 3.3 V: its power wire. 3.3 V: power off, then check the signal wire for a short to ground"),
    "sensor_range": ("Readings are far outside the calibrated range: a loose wire, a sensor out of the soil, or an old calibration", "Put the sensor in wet soil, hold its wire still, and read raw. Then move the wire gently",
                     "Jumps when the wire moves: a loose wire. Steady but not near the WET value: calibrate again"),
    "stuck": ("The reading never changes at all, which a working sensor rarely does", "Lift the sensor out of the soil and watch raw for ten seconds",
              "It changes: the soil around the sensor is simply steady. It does not: the sensor or the analog pin"),
    "rapid_cycling": ("The pump starts again before its rest time could have passed", "Watch the serial output from one pump start to the next, and look for rst: lines between them",
                      "rst: lines: older firmware forgot its rest at a restart, so load the newest. None: the board runs other firmware than this project's, or the log has gaps"),
    "locked": ("The pump locked: three runs did not make the soil wet, or the pumping time for 24 hours is used up", "Look for a leak and for '24 hours is used up' in the serial output. Then put the pump outlet in a cup, send RUN, wait for the rest time, and measure the voltage across the pump while the state is WATERING",
               "About 5 V and no water: empty tank, blocked tube or a broken pump. No voltage: hand switch, fuse or transistor. Water flows: the sensor is too far from the water, or the run is too short"),
    "stopped": ("Someone sent STOP, DRY or WET, or it was never started. The pump stays off until RUN, also after a restart", "Send RUN, wait for the rest time and watch the state",
                "It waters again: nothing was broken. It does not: look at the new state"),
    "pump_dead": ("The pump gets no power, or it is blocked", "Put the pump outlet in a cup and measure the voltage across the pump while the state is WATERING",
                  "About 5 V: the pump or its tube. No voltage: hand switch, fuse, transistor, or the controller never asked for water"),
    "display": ("The display gets no power, or its two data wires are swapped or loose", "Look for 'Display not found' in the serial output just after a restart, then measure 3.3 V at the display",
                "Not found with 3.3 V present: data wires, or jumpers not set to I2C. No 3.3 V: the power wire. Found: the display itself"),
}
# What people write, found by rule. Weak evidence: it only says where to look first.
NOT = r"(?:does not|doesn'?t|do not|don'?t|won'?t|will not|cannot|can'?t|stopped|isn'?t|(?<!must )(?<!should )(?<!shall )(?:never|not))"
SYMPTOMS = {
    "reset_loop": rf"\b(?:keeps? (?:on )?(?:restarting|resetting|rebooting)|(?:restarts|resets|reboots) (?:again|all the time|constantly|every|by itself|on its own|randomly|when)|(?:boot|reset) loop)\b",
    "not_calibrated": r"\bnot calibrated\b", "sensor_range": r"\bcheck sensor\b",
    "stuck": rf"\b(?:reading|moisture|sensor|value|percent(?:age)?)\b[^.\n]{{0,30}}\b(?:is |stays |gets )?(?:stuck|frozen|{NOT} change|always (?:shows|reads|the same))",
    "rapid_cycling": r"\bpump\b[^.\n]{0,40}\b(?:on and off (?:all the time|quickly|every)|keeps (?:switching|turning|starting|cycling)|rapid(?:ly)?)\b",
    "locked": r"\b(?:says|shows|state is|state|is) locked\b",
    "pump_dead": rf"\bpump\b[^.\n]{{0,20}}\b(?:{NOT} (?:start|run|work|turn|pump|spin|move)\w*|is dead|hums)\b",
    "display": rf"\b(?:display|screen|oled)\b[^.\n]{{0,20}}\b(?:{NOT} (?:work|turn|show|light)\w*|(?:is|stays) (?:blank|black|dark|empty))\b",
}
TROUBLE = re.compile(r"\b(?:(?:does not|doesn'?t|not|stopped) work(?:ing)?|won'?t (?:start|run|turn on|connect|boot)|is broken|is faulty|keeps failing|overheats|gets (?:too|very) hot|error message)\b", re.I)


def read_log(folder) -> list[str]:
    """The end of the log. It is outside text: only known patterns are ever taken from it."""
    file = folder / "logs/serial.log"
    if not file.is_file() or not file.resolve().is_relative_to(folder.resolve()):
        return []
    with file.open("rb") as f:
        wide = f.read(2) == b"\xff\xfe"  # PowerShell saves redirected output as UTF-16
        size = f.seek(0, 2)
        start = max(0, size - LOG_BYTES) // 2 * 2
        f.seek(start)
        text = f.read(LOG_BYTES + 1).decode("utf-16-le" if wide else "utf-8", "replace")
    return text.splitlines()[1 if start else 0:]


def _longest(flags: list[bool]) -> tuple[int, int]:
    """Length and first index of the longest unbroken stretch of True."""
    best, run = (0, 0), 0
    for i, flag in enumerate(flags):
        run = run + 1 if flag else 0
        best = max(best, (run, i - run + 1), key=lambda x: x[0])
    return best


def read_evidence(lines: list[str]) -> tuple[dict[str, list[str]], dict]:
    """Cause -> what in the log points to it, and a summary of the log."""
    found: dict[str, list[str]] = {}
    readings = [(n, int(m[1]), int(m[2] or -1), m[3], m[0].strip()) for n, line in enumerate(lines, 1) if (m := READING.search(line))]
    hits = lambda pattern: [(n, m[0]) for n, line in enumerate(lines, 1) if (m := pattern.search(line))]
    boots, crashes, brownouts = hits(BOOT), hits(CRASH), hits(BROWNOUT)
    quote = lambda rows: [f"Line {n}: {text}" for n, text in rows[:3]]
    if brownouts:
        found["brownout"] = [f"{len(brownouts)} brownout messages", *quote(brownouts)]
    if crashes:
        found["crash"] = [f"{len(crashes)} crash messages", *quote(crashes)]
    if len(boots) >= 3:  # one is a normal start, two can be a pressed button
        found["reset_loop"] = [f"The board started {len(boots)} times", *quote(boots)]

    def stretch(cause, least, test, what):
        length, first = _longest([test(r) for r in readings])
        if length >= least:
            found[cause] = [f"{length} readings in a row {what}", f"Line {readings[first][0]}: {readings[first][4]}"]

    stretch("not_calibrated", 3, lambda r: r[3] == "NOT CALIBRATED", "say NOT CALIBRATED")
    stretch("sensor_high", 5, lambda r: r[1] >= 4080, "at 4080 or more, of 4095 possible")
    stretch("sensor_low", 5, lambda r: r[1] <= 50, "at 50 or less")
    stretch("sensor_range", 5, lambda r: r[3] == "CHECK SENSOR" and 50 < r[1] < 4080, "with a sensor fault, but not at either end of the range")
    raws = [r[1] for r in readings]
    same = _longest([i > 0 and raws[i] == raws[i - 1] and 50 < raws[i] < 4080 for i in range(len(raws))])
    if same[0] >= 59:
        found["stuck"] = [f"raw stayed at exactly {raws[same[1]]} for {same[0] + 1} readings in a row"]
    stretch("locked", 1, lambda r: r[3] == "LOCKED", "say LOCKED")
    if readings and readings[-1][3] == "STOPPED":
        found["stopped"] = [f"Line {readings[-1][0]}, the last reading: {readings[-1][4]}"]
    # One reading per second, and the shortest rest is a minute.
    starts = [i for i, r in enumerate(readings) if r[3] == "WATERING" and i and readings[i - 1][3] != "WATERING"]
    quick = [(readings[b][0], readings[b][4]) for a, b in zip(starts, starts[1:]) if sum(r[3] != "WATERING" for r in readings[a:b]) < 50]
    if len(quick) >= 2:
        found["rapid_cycling"] = [f"{len(quick)} times the pump started again after less than 50 readings of rest, at one reading per second", *quote(quick)]
    return found, {"lines": len(lines), "readings": len(readings), "starts": len(boots), "raw": [min(raws), max(raws)] if raws else None, "states": dict(Counter(r[3] for r in readings))}


class Hypothesis(BaseModel):
    cause: Text
    why: Text
    next_check: Text = Field(description="One safe measurement or look by a person that would show whether it is true")


class Opinion(BaseModel):
    hypotheses: list[Hypothesis] = Field(max_length=3, description="Causes the rules did not name. Empty if you have none")


def diagnose(ctx: Context) -> Result:
    found, log = read_evidence(read_log(ctx.folder))
    log_used = bool(log["readings"] or log["starts"] or found)
    said = {}
    for cause, pattern in SYMPTOMS.items():
        if m := re.search(pattern, ctx.description, re.I):
            said[cause] = f"You wrote: \"{' '.join(m[0].split())}\""
    if not log_used and not said and not TROUBLE.search(ctx.description):
        raise AgentError(HOW, "missing_data")
    order = [*(c for c in CAUSES if c in found), *(c for c in CAUSES if c in said and c not in found)]
    causes = [{"rank": i, "id": c, "cause": CAUSES[c][0], "strength": "seen in the log" if c in found else "only from your description",
               "evidence": [*found.get(c, []), *([said[c]] if c in said else [])], "next": CAUSES[c][1], "tells": CAUSES[c][2]} for i, c in enumerate(order, 1)]
    opinions, note = [], ""
    try:  # the model sees numbers and rule results, never the log's own text
        opinions = ctx.ask(Opinion, f"{HONESTY} You help find a fault. Rules already named the causes below. Add at most three other possible causes, or none. "
                           "Never suggest a step that bypasses a fuse, switch or other protection.",
                           f"{ctx.brief()}\n\nSerial log summary: {log if log_used else 'no log'}\n\nCauses the rules found: {[c['cause'] for c in causes] or 'none'}").hypotheses
    except (ProviderError, AgentError) as e:  # the rules stand on their own
        note = f"The AI model gave no opinion: {e}"[:300]
    if not (log_used or causes or opinions):
        raise AgentError(f"Your description fits no fault Dagsmith knows. {note}. {HOW}", "missing_data")
    return Result({"log": log if log_used else None, "causes": causes, "opinions": [h.model_dump() for h in opinions], "opinion_note": note,
                   "warnings": ["These are likely causes, not proven ones. The measurement decides.", "Switch the power off before you touch or move a wire.",
                                *(["No serial log was found, so this rests on your description only."] if not log_used else []),
                                *(["The log shows no fault that Dagsmith knows."] if log_used and not found else [])]}, "diagnosed")
