"""The auditor's own verdicts: evidence that code collects, then one verdict for each requirement of this project's plan. No model takes part.

The plan's words come from a model and differ in every project. So a requirement is matched by topic, never by its number, and
what no rule understands is NOT TESTED. A verdict is about the stated acceptance, and it always says how good its proof is.
"""
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select

from . import disciplines, microfactory, microfactory_rules, providers, twin
from .base import Context
from .db import MicrofactoryRun, TaskStatus
from .firmware import sha256
from .microfactory_circuit import WIRING

VERSION = 1
REVIEWER = f"Dagsmith's own rules, no AI model, version {VERSION}"
PASS, FAIL, BLOCKED, NOT_TESTED, NOT_APPLICABLE = "PASS", "FAIL", "BLOCKED", "NOT TESTED", "NOT APPLICABLE"
FAMILY = "microfactory"
CODE = (".cpp", ".c", ".ino")
REPORTED = "reported by you"
DESIGN_ONLY = "This shows the design rules in the digital twin, not the firmware"


# --- layer A: named evidence ---

@dataclass
class Book:
    """All evidence by id. `result` is pass, fail, missing (nobody made it) or blocked (a task that did not succeed makes it)."""
    ctx: Context
    family: str = ""
    items: dict[str, dict] = field(default_factory=dict)
    made: dict = field(default_factory=dict)  # artifact type: its row in the database
    tasks: dict = field(default_factory=dict)  # artifact type: the task that makes it
    scenarios: dict[str, dict] = field(default_factory=dict)
    normal: dict = field(default_factory=dict)
    bench: list[dict] = field(default_factory=list)

    def add(self, id: str, name: str, result: bool | str, detail: str, method: str, level: str, source: dict | None = None) -> None:
        word = result if isinstance(result, str) else "pass" if result else "fail"
        self.items[id] = {"id": id, "name": name, "result": word, "detail": detail, "method": method, "level": level, "source": source or {}}

    def source(self, kind: str, file: str = "", digest: str = "") -> dict:
        row = self.made.get(kind)
        return {"artifact": kind, "version": row.version if row else None} | ({"file": file, "sha256": digest} if file else {})

    def absent(self, kind: str) -> tuple[str, str]:
        """Why this result is not there, as (blocked or missing, words)."""
        task = self.tasks.get(kind)
        if task and task.status != TaskStatus.SUCCEEDED:
            return "blocked", f"Waits for {task.key}, {task.title} ({task.status})" + (f": {task.note[:200]}" if task.note else "")
        return "missing", f"This round has no {kind}, and no open task makes it"

    def ok(self, id: str) -> bool:
        return self.items.get(id, {}).get("result") == "pass"


def _rows(ctx: Context) -> tuple[dict, dict]:
    """This round's results and tasks, by artifact type."""
    if not ctx.project_id:
        return {}, {}
    from . import agents, core  # they need this module
    rows = core.latest_round(ctx.db, ctx.project_id)
    return {a.type: a for a in core._made(ctx.db, rows)}, {agents.AGENTS[t.agent].output: t for t in rows if t.agent in agents.AGENTS}


def _saved(book: Book, kinds: tuple[str, ...]) -> None:
    """The copy in the project folder is what a person reads and builds from, so it must be the result on record."""
    if not book.ctx.folder or not book.made:
        return
    from .agents import AGENTS
    files = {a.output: a.file for a in AGENTS.values()}
    wrong, seen = [], 0
    for kind, row in book.made.items():
        if kind not in kinds or not files.get(kind):
            continue
        wanted, path, seen = sha256(json.dumps(row.content, indent=2, ensure_ascii=False).encode()), book.ctx.folder / files[kind], seen + 1
        there = sha256(path.read_bytes()) if path.is_file() else ""
        if there != wanted:
            wrong.append(f"{files[kind]} {'was changed' if there else 'is missing'}")
        book.add(f"file:{kind}", f"File of {kind}", there == wanted, "The same as the result on record" if there == wanted else f"It {'was changed' if there else 'is missing'}", "inspection of files", "inspected", book.source(kind, files[kind], there))
    if seen:
        book.add("files", "Result files are present and unchanged", not wrong, "; ".join(wrong) or f"{seen} files compared by SHA-256", "inspection of files", "inspected")


def _recalculate(book: Book, kind: str, content: dict) -> None:
    """Every formula again, from the inputs on record."""
    agent = next((a for a in disciplines.CATALOGUE if f"{a.removesuffix('_engineer').capitalize()}Calculation" == kind), "")
    wrong, unknown = [], []
    for d in content.get("calculations", []):
        c = disciplines.CATALOGUE.get(agent, {}).get(d.get("id"))
        try:
            out, checks, _ = disciplines.judge(c, {n: next(r["value"] for r in d["inputs"] if r["name"] == n) for n in c.inputs})
        except (AttributeError, KeyError, StopIteration, TypeError, ValueError, ZeroDivisionError):  # the formula was added, renamed or changed since
            unknown.append(d.get("name", "?"))
            continue
        near = lambda a, b: a is b is None or None not in (a, b) and abs(a - b) <= 0.01 * max(abs(a), abs(b), 1e-9)  # the record keeps four digits
        said = {r["label"]: r["value"] for r in d["results"]}
        judged = {k["value"] + k["limit"]: k for k in d["checks"]}
        if any(label not in said for label, _ in c.outputs.values()) or any(x["value"] + x["limit"] not in judged for x in checks):
            unknown.append(d["name"])  # the formula says more today than it did then
            continue
        same = all(near(out[n], said[label]) for n, (label, _) in c.outputs.items())
        # With almost no room, four digits can tip a verdict. Then only the numbers count.
        same &= all((judged[x["value"] + x["limit"]]["verdict"] == "fail") == (x["verdict"] == "fail") or abs(x["margin_percent"] or 0) < 1 for x in checks)
        if not same:
            wrong.append(d["name"])
    total = len(content.get("calculations", []))
    book.add(f"calc:{kind}", f"{kind}, calculated again", "missing" if not total or unknown and not wrong else not wrong,
             f"Another answer than on record: {', '.join(wrong)}. Do that task again" if wrong else f"Dagsmith no longer has this formula as it was: {', '.join(unknown)}" if unknown else f"{total} of {total} give the same answers",
             "calculation", "calculated", book.source(kind))


def _twin(book: Book) -> None:
    """The audit runs the twin itself, because an old record proves nothing about today's rules."""
    path = Path(twin.__file__)
    source = {"artifact": "Digital twin, run by this audit", "version": None, "file": f"dagsmith/{path.name}", "sha256": sha256(path.read_bytes())}
    for id, name, expect, events, codes in twin.SCENARIOS:
        if not book.ctx.alive():
            raise providers.Stopped("The task was stopped")
        j = twin.judge(id)
        if codes:
            r = twin.simulate(events, twin.SCENARIO_SECONDS)
            at = r["faults"][0]["t"] if r["faults"] else None
            still = next((f[0] for f in r["trace"] if at is not None and f[0] >= at and f[3] == 0 and not f[4]), None)
            j["stop_s"] = None if still is None else round(still - at, 2)
        book.scenarios[id] = j | {"stops": bool(codes)}
        bad = [c["name"] for c in j["checks"] if not c["passed"]]
        book.add(f"twin:{id}", f"Twin {id}, {name}", j["passed"], f"Not true: {'; '.join(bad)}" if bad else f"{expect}. {len(j['checks'])} checks held" + (f". Belt still {j['stop_s']:g} s after the report" if j.get("stop_s") is not None else ""),
                 "simulation", "simulated", source)
    r = twin.simulate(microfactory.NORMAL, 60)
    book.normal, s, records = r, r["summary"], r["records"]
    whole = all(x.get(k) not in (None, "") for x in records for k in ("number", "t", "wanted", "bin"))
    book.add("twin:normal", "Twin, normal work", s["in_the_right_bin"] == s["put_in"] == len(microfactory.NORMAL) and not r["faults"], f"{s['in_the_right_bin']} of {s['put_in']} objects in the right bin, {s['per_minute']} a minute, {s['faults']} faults", "simulation", "simulated", source)
    book.add("twin:records", "Twin, one record for each object", whole and len(records) == s["put_in"] == len({x["number"] for x in records}), f"{len(records)} records for {s['put_in']} objects, each with number, time, wanted bin and real bin", "simulation", "simulated", source)
    started = _power_returns()
    book.add("power", "Twin, power comes back with an object in the entry beam", not started, "The belt starts although nobody pressed the reset button" if started else "Nothing moves until a person presses reset", "simulation", "simulated", source)


def _controller(supply: int, entry: int = 3000, steps: int = 200) -> twin.Controller:
    """The twin's controller alone, just switched on, with a host that is there."""
    c = twin.Controller()
    c.ran = False
    for n in range(steps):
        c.step(n * twin.STEP, twin.Inputs(entry, [3000] * len(twin.BINS), 0, supply, True, False, [twin.frame(n + 1, "BEAT")]))
        c.ran = c.ran or c.motor
    return c


def _power_returns() -> bool:
    return _controller(12_000, entry=1000).ran


def _firmware(book: Book, artifacts: dict, checks: list[dict]) -> None:
    firmware, tests, sim = (artifacts.get(k) for k in ("FirmwarePackage", "TestReport", "SimulationReport"))
    if firmware:
        names = ("Firmware files are the ones that were compiled", "The compiled file is the recorded one", "The build ended without errors", "Firmware pins match the approved wiring")
        bad = [f"{c['name']}: {c['detail']}" for c in checks if c["name"] in names and c["result"] == "fail"]
        if not any(f.endswith(CODE) for f in firmware["files"]):
            bad.append("The package has no program text")
        if (firmware.get("family") or "") != ("" if book.family == "watering" else book.family):
            bad.append("It was made for another machine")
        book.add("firmware", "Firmware, compiled and unchanged", not bad, "Not true: " + "; ".join(bad) if bad else f"{len(firmware['files'])} files and the compiled file match their SHA-256", "compiled", "compiled",
                 book.source("FirmwarePackage", firmware["build"]["binary"], firmware["build"]["binary_sha256"]))
    else:
        book.add("firmware", "Firmware, compiled and unchanged", *book.absent("FirmwarePackage"), "compiled", "compiled")
    if tests and firmware:
        ran, same = tests.get("logic_tests", []), bool(tests.get("files")) and all(firmware["files"].get(k) == h for k, h in tests["files"].items())
        bad = [t["name"] for t in ran if not t["passed"]]
        book.add("unit", "Firmware unit tests", bool(ran) and not bad and same, "They tested other files than the firmware has" if not same else f"Failed: {', '.join(bad)}" if bad else f"{len(ran)} passed on this computer", "unit test", "unit tested", book.source("TestReport"))
        for t in ran:
            book.add(f"test:{t['name']}", f"Unit test: {t['name']}", t["passed"] and same, "Passed on this computer" if t["passed"] and same else "Failed, or it tested other files", "unit test", "unit tested", book.source("TestReport"))
    else:
        book.add("unit", "Firmware unit tests", *book.absent("TestReport" if firmware else "FirmwarePackage"), "unit test", "unit tested")
    if book.family != FAMILY:
        return
    # The compiled rules against the twin's plant. A report about other code than this firmware proves nothing.
    ours = bool(sim) and sim.get("family") == FAMILY and "compiled" in str(sim.get("controller", ""))
    row = book.made.get("SimulationReport")
    about = bool(ours and firmware) and (all(firmware["files"].get(k) == h for k, h in sim["files"].items()) if sim.get("files") else
                                        bool(row and "FirmwarePackage" in book.made and (row.made_with or {}).get("inputs", {}).get("FirmwarePackage") == book.made["FirmwarePackage"].version))
    ran = {s["id"]: s for s in sim.get("scenarios", []) if "id" in s} if ours else {}
    for id, name, *_ in twin.SCENARIOS:
        found = ran.get(id)
        if found and about:
            bad = [c["name"] for c in found.get("checks", []) if not c["passed"]]
            good = found.get("passed") is True and bool(found.get("checks")) and not bad and (book.scenarios[id]["codes"] == found.get("codes", book.scenarios[id]["codes"]))
            result, detail = good, f"{len(found['checks'])} checks held" if good else f"Not true: {'; '.join(bad) or 'the scenario did not pass'}"
        else:
            result, detail = book.absent("FirmwarePackage" if not firmware else "SimulationReport") if not ours or not firmware else (
                "missing", "The simulation report is about other code than this firmware" if not about else "The simulation report does not have this scenario")
        book.add(f"fw:{id}", f"Compiled firmware in the twin, {id} {name}", result, detail, "simulation", "simulated", book.source("SimulationReport") if ours else None)
    # The twin's own controller starts by itself after a power cut. The firmware is judged by its own tests of the start.
    start = {t["name"]: t["passed"] for t in (tests or {}).get("logic_tests", []) if t["name"] in STARTS} if firmware else {}
    if len(start) == len(STARTS):
        good = all(start.values()) and book.ok("unit")
        book.add("power", "Firmware unit tests of the start", good, "It waits for the button, also with an object in the entry beam" if good else "The tests of the start failed, or they tested other files", "unit test", "unit tested", book.source("TestReport"))
    if about and (found := next((s for s in ran.values() if re.search(r"power (loss|cut|returns|comes back|up)", s.get("name", ""), re.I)), None)):
        good = found.get("passed") is True and bool(found.get("checks")) and all(c["passed"] for c in found["checks"])
        book.add("power", f"Compiled firmware in the twin, {found['name']}", good, f"{len(found.get('checks', []))} checks" + ("" if good else ", and not all held"), "simulation", "simulated", book.source("SimulationReport"))


STARTS = ("after the start it stays in IDLE with everything off, however long", "an object does not start a machine in IDLE")
RULES = {
    "circuit:stop": ("Circuit of the emergency stop", ("Everything that moves hangs behind the stop button", "Nothing leads around the stop button", "Every ampere passes the fuse", "A cut wire to the stop button reads as pressed", "The capacitors behind the stop are emptied")),
    "circuit:motor": ("Circuit that holds the motor off", ("The motor stays off while the ESP32 starts", "The belt cannot run backwards", "The motor current has a limit")),
    "circuit:servo": ("Circuit that holds the servo still", ("The servo gets no signal while the ESP32 starts",)),
}


def _circuit(book: Book, circuit: dict | None, checks: list[dict]) -> None:
    if not circuit:
        for id, name in (*((k, v[0]) for k, v in RULES.items()), ("circuit:isolated", "One isolated 12 V supply, no mains")):
            book.add(id, name, *book.absent("CircuitDesign"), "inspection of files", "inspected")
        return
    # The result leaves out ohms, farads and footprints. They come from the design, but only for a part that is still the same one.
    known = {(c["ref"], c["name"]): c for c in WIRING}
    whole = [{"ohm": 1e-9, "farad": 0, "footprint": c["ref"], "board": ""} | known.get((c["ref"], c["name"]), {}) | c for c in circuit["components"]]
    try:
        rules = {r["name"]: r for r in microfactory_rules.wiring_rules(whole)}
    except KeyError as e:
        rules, checks = {}, [*checks, {"name": "The emergency stop", "result": "fail", "detail": f"A part or pin is missing: {e}"}]
    own = [f"{c['name']}: {c['detail']}" for c in checks if c["result"] == "fail" and ("emergency stop" in c["name"] or "fuse" in c["name"])]
    source = book.source("CircuitDesign")
    for id, (name, names) in RULES.items():
        bad = [f"{n}: {rules[n]['detail']}" for n in names if n in rules and not rules[n]["passed"]] + (own if id == "circuit:stop" or not rules else [])
        gone = [n for n in names if n not in rules]
        book.add(id, name, not bad if bad or not gone else "missing", "Not true: " + "; ".join(bad) if bad else f"There is no rule {', '.join(gone)}" if gone else "; ".join(names), "inspection of files", "inspected", source)
    bad = [r for r in rules.values() if not r["passed"]]
    book.add("circuit:rules", "All wiring rules", not bad and bool(rules), "Not true: " + "; ".join(f"{r['name']}: {r['detail']}" for r in bad) if bad else f"{len(rules)} rules read the wiring again", "inspection of files", "inspected", source)
    supplies = [c for c in circuit["components"] if c["kind"] == "supply"]
    words = [f"{c['ref']} {x}" for c in circuit["components"] for x in (c["name"], *c["pins"].values()) if re.search(r"\bmains\b|\b(110|115|120|220|230|240) ?V\b|\bV?AC\b|transformer", x, re.I)]
    good = len(supplies) == 1 and re.search(r"\bisolated\b", supplies[0]["name"], re.I) and not words
    book.add("circuit:isolated", "One isolated 12 V supply, no mains", bool(good), f"The only supply: {supplies[0]['name']}. No wire or part for mains" if good else f"Supplies: {', '.join(c['name'] for c in supplies) or 'none'}. Mains: {', '.join(words) or 'none'}", "inspection of files", "inspected", source)


def collect(ctx: Context, made: dict[str, dict], checks: list[dict], kinds: tuple[str, ...]) -> Book:
    rows, tasks = _rows(ctx)
    run = ctx.project_id and ctx.db.scalar(select(MicrofactoryRun).where(MicrofactoryRun.project_id == ctx.project_id, MicrofactoryRun.kind == "check").order_by(MicrofactoryRun.at.desc()).limit(1))
    said = next((a["family"] for k in ("CircuitDesign", "FirmwarePackage", "ResearchReport") if (a := made.get(k)) and a.get("family")), "")
    book = Book(ctx, said or (FAMILY if run else "watering" if made.get("CircuitDesign") or made.get("FirmwarePackage") else ""), made=rows, tasks=tasks, bench=[t for t in made.get("TestReport", {}).get("bench_tests", [])])
    plan = ctx.artifacts.get("EngineeringPlan", {}).get("requirements", [])
    bare = [r["id"] for r in plan if not r["text"].strip() or not r.get("acceptance", "").strip()]
    book.add("plan", "The plan has requirements with an acceptance", bool(plan) and not bare, f"Without words: {', '.join(bare)}" if bare else f"{len(plan)} requirements", "inspection of files", "inspected", book.source("EngineeringPlan"))
    _saved(book, kinds)
    if book.family == FAMILY:
        kept = run.summary if run else {}
        when = f"{run.at:%Y-%m-%d %H:%M} UTC: {kept.get('passed')} of {kept.get('of')} passed" if run else "Nobody ran all scenarios on the Microfactory page yet"
        source = {"artifact": f"Twin check {run.id}" if run else "", "version": None}
        ctx.db.commit()  # hold no old view of the database while the twin runs
        _twin(book)
        _circuit(book, made.get("CircuitDesign"), checks)
        book.add("runs", "Newest twin check on record", not kept.get("failed") if run else "missing", when, "simulation", "simulated", source)
    for c in checks:
        book.add(f"check:{c['name']}", f"Rule: {c['name']}", c["result"] == "pass", c["detail"], "inspection of files", "inspected", book.source("CircuitDesign"))
    _firmware(book, made, checks)
    for kind, content in ctx.artifacts.items():
        if kind.endswith("Calculation"):
            _recalculate(book, kind, content)
    if software := made.get("SoftwarePackage"):
        ran = software.get("tests", [])
        good = bool(ran) and all(t["passed"] for t in ran) and not any(c["result"] == "fail" for c in checks if c["name"] == "The PC program is the tested one")
        book.add("software", "PC program and its tests", good, f"{sum(t['passed'] for t in ran)} of {len(ran)} tests passed", "unit test", "unit tested", book.source("SoftwarePackage"))
    else:
        book.add("software", "PC program and its tests", *book.absent("SoftwarePackage"), "unit test", "unit tested")
    return book


def summary_checks(book: Book) -> list[dict]:
    """The evidence that stands for the whole project, in the shape of the auditor's other checks."""
    word = {"pass": "pass", "fail": "fail"}
    out = [{"name": e["name"], "result": word.get(e["result"], "warn"), "detail": e["detail"]} for id in ("plan", "files", *(i for i in book.items if i.startswith("calc:")), "circuit:rules", "circuit:isolated") if (e := book.items.get(id)) and e["result"] != "blocked"]
    if book.scenarios:
        bad = [id for id, s in book.scenarios.items() if not s["passed"]] + ["normal work"] * (not book.ok("twin:normal"))
        out.append({"name": "The digital twin passes normal work and every fault scenario", "result": "fail" if bad else "pass", "detail": f"Failed: {', '.join(bad)}" if bad else f"{len(book.scenarios)} fault scenarios, run by this audit. {book.items['runs']['name']}: {book.items['runs']['detail']}"})
    return out


# --- layer B: what a requirement's words need ---

NUMBER = {w: n for n, w in enumerate(("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"), 2)}
_N = r"(\d+(?:\.\d+)?|" + "|".join(NUMBER) + ")"


def _value(word: str) -> float:
    return NUMBER.get(word.lower()) or float(word)


@dataclass
class Asked:
    """One requirement while it is judged. A limit that reads a number takes it out of `left`, and a number that stays there was compared with nothing."""
    text: str
    book: Book
    topics: list["Topic"] = field(default_factory=list)
    left: str = ""
    said: list[str] = field(default_factory=list)
    wrong: list[str] = field(default_factory=list)
    open: list[str] = field(default_factory=list)

    def find(self, pattern: str) -> list[re.Match]:
        found = list(re.finditer(pattern, self.text, re.I))
        for m in found:
            self.left = self.left[:m.start()] + re.sub(r"\S", " ", m[0]) + self.left[m.end():]
        return found


@dataclass(frozen=True)
class Topic:
    name: str
    words: str  # any of these names the topic
    around: str  # further words that this topic explains, each on its own
    needs: tuple[str, ...]
    limit: Callable[[Asked], None] | None = None
    bench: str = ""  # names the matching bench test, when `words` do not
    goes_on: bool = False  # the machine must cope without a stop


def _stop_time(a: Asked) -> None:
    ids = [n[5:] for t in a.topics for n in t.needs if n.startswith("twin:F") and a.book.scenarios[n[5:]]["stops"]]
    # From the fault itself, or from its report? The twin measures the way to standstill from the report on.
    since = re.search(r"\b(?:after|of|from)\s+(?:the\s+|an?\s+)?(?:fault|failure|loss|break|cut|pull|press|unplug)", a.text, re.I)
    for m in a.find(rf"(?:within|in|under|below|at most|less than|no more than|max(?:imum)?(?: of)?)\s+(?:the\s+)?{_N}\s*(ms|milliseconds?|s|sec|seconds?)\b"):
        limit = _value(m[1]) / (1000 if m[2].lower().startswith("m") else 1)
        for id in dict.fromkeys(ids):
            s = a.book.scenarios[id]
            if s.get("stop_s") is None:
                a.open.append(f"{id}: the twin gives no time to standstill")
            elif s["stop_s"] > limit:
                a.wrong.append(f"{id}: the belt stands still {s['stop_s']:g} s after the report, and the requirement allows {limit:g} s")
            elif since and (s["noticed_after_s"] or 0) + s["stop_s"] > limit:
                a.open.append(f"{id}: the report itself comes {s['noticed_after_s']:g} s after the fault, so {limit:g} s from the fault was not shown")
        if not a.wrong and ids:
            a.said.append(f"The belt stands still at most {max(a.book.scenarios[i]['stop_s'] or 0 for i in ids):g} s after the report, {limit:g} s allowed")


def _rate(a: Asked) -> None:
    found = a.find(rf"{_N}\s*(?:objects?|parts?|items?|pieces?)?\s*(?:/|per|an?|each|every)\s*(min(?:ute)?|hour|h|s|second)\b")
    if not found:
        a.open.append("The requirement names no number of objects a minute")
    for m in found:
        need = _value(m[1]) * {"m": 1, "h": 1 / 60, "s": 60}[m[2][0].lower()]
        have = a.book.normal["summary"]["per_minute"] or 0
        (a.said if have >= need else a.wrong).append(f"The twin sorts {have:g} objects a minute, and {need:g} are needed")


def _supply(a: Asked) -> None:
    """The edges in the text are tried on the twin's controller, just inside and just outside."""
    pairs = {(float(m[1]), float(m[2])) for m in a.find(r"(\d+(?:\.\d+)?)\s*V?\s*(?:to|and|-|\u2013|\.\.\.?)\s*(?:over\s+|above\s+)?(\d+(?:\.\d+)?)\s*V\b")}
    if len(pairs) != 1:
        a.open.append("The requirement does not give one lower and one upper voltage")
        return
    low, high = next(iter(pairs))
    for volts, bad in ((low - 0.05, True), (low + 0.05, False), (high - 0.05, False), (high + 0.05, True)):
        if (_controller(round(1000 * volts)).code == "E_POWER") != bad:
            a.wrong.append(f"At {volts:.2f} V the twin's controller reports {'no fault' if bad else 'a fault'}")
    if not a.wrong:
        a.said.append(f"The twin's controller stops 0.05 V outside {low:g} V and {high:g} V, and works 0.05 V inside")


def _volts(a: Asked) -> None:
    have = next((float(m[1]) for c in a.book.ctx.artifacts.get("CircuitDesign", {}).get("components", []) if c["kind"] == "supply" and (m := re.search(r"(\d+(?:\.\d+)?) V\b", c["name"]))), None)
    for m in a.find(r"(\d+(?:\.\d+)?)\s*V\b"):
        if have is not None and float(m[1]) != have:
            a.wrong.append(f"The supply gives {have:g} V, and the requirement says {float(m[1]):g} V")


def _fields(a: Asked) -> None:
    for m in a.find(rf"{_N}\s+(?:\w+\s+)?fields?\b"):
        if _value(m[1]) > 4:
            a.wrong.append(f"A record has 4 fields, and the requirement wants {m[1]}")


def _bins(a: Asked) -> None:
    for m in a.find(rf"{_N}\s+bins?\b"):
        if _value(m[1]) != len(twin.BINS):
            a.wrong.append(f"The design has {len(twin.BINS)} bins, and the requirement wants {m[1]}")


def _picture(a: Asked) -> None:
    tests = [t["name"] for t in a.book.ctx.artifacts.get("SoftwarePackage", {}).get("tests", []) if t["passed"]]
    for m in a.find(r"(\d+)\s*[x\u00d7]\s*(\d+)"):
        if a.book.ok("software") and not any(re.search(rf"{m[1]}\s*[x\u00d7]\s*{m[2]}", t) for t in tests):
            a.open.append(f"No test of the PC program names pictures of {m[1]} by {m[2]}")
        a.said.append(f"The twin draws its own pictures of {twin.WIDTH} by {twin.HEIGHT} points, so it says nothing about {m[1]} by {m[2]}")


def _soil(a: Asked) -> None:
    limits = a.book.ctx.artifacts.get("FirmwarePackage", {}).get("limits", {})
    for m in a.find(r"(below|under|above|over)\s+(\d+)\s*(?:%|percent)"):
        name, what = ("dry_percent", "starts") if m[1].lower() in ("below", "under") else ("wet_percent", "stops")
        if limits and limits.get(name) != int(m[2]):
            a.wrong.append(f"The firmware {what} at {limits.get(name)}%, and the requirement says {m[2]}%")


def _run_cap(a: Asked) -> None:
    have = a.book.ctx.artifacts.get("FirmwarePackage", {}).get("limits", {}).get("max_run_seconds")
    for m in a.find(rf"{_N}\s*(s|sec|seconds?)\b"):
        if have and have > _value(m[1]):
            a.wrong.append(f"One pump run may last {have} s, and the requirement allows {m[1]} s")


_LATCH = tuple(f"twin:{x}" for x in ("F04", "F05", "F08", "F11", "F15", "F16"))
MICRO = [
    Topic("One object at a time, counted once", r"one (?:\w+ )?at a time|count(?:s|ed)? (?:\w+ ){0,2}once|double (count|detect)|false pulse|entry (beam|sensor)[^.;]*(notic|see|detect)", r"^(entry|beam|sensor|count|once|false|pulse|inject|double|detect|twice|single)", ("twin:normal", "twin:F13"), goes_on=True),
    Topic("Colour to bin", r"colou?r|classify|classifies|\bred\b[^.;]*\bgreen\b|match\w* bin", r"^(colou?r|classif|red$|green|blue|match|bins?$|reach|sort|name$|picture|image|camera|stopped-belt|land|correct|right$)", ("twin:normal",), _bins, goes_on=True),
    Topic("Pictures of the real size", r"\d+\s*[x\u00d7]\s*\d+", r"^(picture|image|camera|pixel|stopped-belt)", ("software",), _picture, goes_on=True),
    Topic("Not sure means the unknown bin", r"unclear|too[- ]dark|confiden|never guess|unsure|not sure|unknown (bin|object|colou?r)", r"^(never|guess|unclear|too|dark|too-dark|picture|image|unknown|bins?$|non-confident|confiden|low|low-confidence|colou?r|sure|unsure|end|land|camera)", ("twin:F02", "twin:F03"), _bins, goes_on=True),
    Topic("A wrong bin stops the machine", r"wrong[- ]bin|where (the|each|an|every) object (fell|landed)|bin (beams?|sensors?) (check|verif)", r"^(bins?$|beam|sensor|check|verif|where|fell|fall|land|wrong|wrong-bin|servo|simulat)", ("twin:F07",)),
    Topic("One full record for each object", r"\brecords?\b|\blog(s|ged)?\b|log record", r"^(record|log|number|time|wanted|real|bins?$|field|count|equal|store|save|complete|line)", ("twin:records",), _fields, goes_on=True),
    Topic("A broken sensor stops it", r"sensors?\b[^.;]*(broken|unplug|fault|fail|missing|cut|open|stuck|short)|(broken|unplug\w*|fault\w*|fail\w*|stuck)[^.;]*sensor", r"^(sensor|broken|unplug|fault|fail|stuck|open|short|cut|wire|inject|beam|disconnect)", ("twin:F04", "twin:F05")),
    Topic("A stalled belt stops it", r"\bstall|belt[^.;]*(not|n't) (move|turn)|motor[^.;]*block", r"^(stall|motor|encoder|block|move|turn|stand|still)", ("twin:F06",)),
    Topic("A jammed object stops it", r"\bjam|(does|do|did) not arrive|never arrives?", r"^(jam|arriv|stuck|late$)", ("twin:F12",)),
    Topic("A silent host stops it", r"\bhost\b[^.;]*(missing|lost|loss|silent|gone|disconnect|unplug)|(host|link)[- ]loss|(missing|lost|silent) host", r"^(host|link|cable|missing|lost|loss|silent|gone|disconnect|unplug|host-loss|link-loss|computer|pc$)", ("twin:F08",)),
    Topic("Missing answers stop it", r"answers?\b[^.;]*(missing|lost|never come|absent)|(missing|lost) answer", r"^(answer|missing|lost|vision|service)", ("twin:F09",)),
    Topic("A missing camera stops it", r"camera\b[^.;]*(missing|lost|loss|fail|unavailable|gone)|(missing|lost|failed|broken) camera", r"^(camera|camera-loss|picture|missing|lost|loss|fail|unavailable)", ("twin:F01",)),
    Topic("A late answer changes nothing", r"late answer|\bstale\b|\boutdated\b|old (answer|classification)|answer[^.;]*\blate\b", r"^(late|answer|cope|ask|again|stale|chang|nothing|resend|timeout|old$|outdated|classification|never|move|servo|ignor|request)", ("twin:F14",), goes_on=True),
    Topic("Bad commands are refused", r"\bcommands?\b|\bnack\b|(bad|damaged) frames?", r"^(refus|reject|unknown|damag|old$|command|bad$|frame|nack|forbidden|invalid|ignor|protocol)", ("twin:F10",), goes_on=True),
    Topic("A wrong supply voltage stops it", r"supply voltage|voltage[^.;]*(outside|leaves|under|over|below|above|window|range)", r"^(supply|voltage|leave|edge|simulat|outside|window|range|under|over|below|above|fault|limit)", ("twin:F11",), _supply),
    Topic("The emergency stop cuts the power itself", r"emergency[- ]stop|\be-?stop", r"^(emergency|e-?stop|stop$|cut|motor|servo|power|mechanic|program|software|firmware|schematic|circuit|contact|series|supply|controller|play|role|hardware|button|switch|independent|without|wiring|open)", ("circuit:stop",), bench=r"emergency stop|press the stop|the stop (released|button)"),
    Topic("The program sees the emergency stop", r"(e-?stop|emergency[- ]stop)[^.;]*\b(twin|reported|reports)\b|\btwin\b[^.;]*(e-?stop|emergency[- ]stop)", r"^(emergency|e-?stop|press|power|releas)", ("twin:F15", "twin:F17")),
    Topic("No restart without a person", r"restart|start again|\breset\b", r"^(never|restart|start|person|operator|reset|refus|cause|still|present|stay|until|simulat|fault|remain|manual|without)", _LATCH),
    Topic("Isolated low voltage only", r"\bisolated\b|\bmains\b|low[- ]voltage", r"^(isolated|supply|dc$|mains|voltage|low|low-voltage|deriv|connection|work|wir|adapter|certified|bought)", ("circuit:isolated",), _volts),
    Topic("Fast enough", r"(per|an?|each|every|/)\s*(minute|min|hour)\b|throughput", r"^(sort|object|minute|cycle|study|full|load|throughput|rate|speed|hour|process)", ("twin:normal",), _rate, goes_on=True),
]
_check = lambda name: f"check:{name}"
WATER = [
    Topic("Pump current through a switch, not a pin", r"\bmosfet\b|driver stage|relay|pin[^.;]*pump current", r"^(mosfet|relay|driver|stage|pin|esp32|current|carr|flow|through|switch|low-side|logic-level|drive|schematic|transistor)", (_check("Pump current never passes a controller pin"),)),
    Topic("Flyback diode", r"flyback|kickback", r"^(flyback|kickback|diode|across|protection|schematic|fit)", (_check("Flyback diode blocks in normal use"),)),
    Topic("USB never feeds the pump", r"\busb\b[^.;]*\bpump\b|\bpump\b[^.;]*\busb\b", r"^(usb|diode|never|supply|separate|dedicated|power|reach|schematic|wiring|review|only|keep|away)", (_check("Only a diode feeds the board, so USB stops there"),)),
    Topic("A hand switch cuts the pump", r"hand switch|emergency[- ]stop|\be-?stop", r"^(hand|switch|emergency|e-?stop|cut|power|supply|series|independent|firmware|isolat|schematic|circuit|open|run)", (_check("The pump has its own hand switch"),), bench=r"hand switch|emergency stop"),
    Topic("Waters when dry, stops when wet", r"\bdry\b|\bwet\b|hysteresis", r"^(dry|wet|water|soil|moisture|threshold|hysteresis|between|below|above|automatic|configurable|limit|logic|chatter|start|calibrat|on$|off$|when)", tuple(f"test:{n}" for n in ("starts when soil is dry", "keeps running between the two limits", "stops when soil is wet")), _soil),
    Topic("One run is limited", r"max(imum)?\b[^.;]*\b(run|on)\b|run (cap|time)|pump-on time|timeout", r"^(max|run|cap|time|limit|timeout|continuous|configurable|event|longer|never|single|safety|logic|end|forced|pump-on|per)", (_check("One pump run stays short"), "test:never runs longer than the limit"), _run_cap),
    Topic("Rest between runs", r"min(imum)? off|\brests?\b", r"^(min|off|rest|time|between|run|before|elapse|restart|next)", ("test:rests before the next run", "test:rests first after a restart")),
    Topic("A sensor fault stops the pump", r"sensor[^.;]*(fault|out of range|open|short)|out-of-range", r"^(sensor|fault|out|range|out-of-range|reading|open|short|probe|off|safe|state|force|turn|logic|inject)", ("test:a sensor fault stops the pump at once", "test:loose or shorted sensor is a fault")),
    Topic("The supply is strong enough", r"power (budget|table)|current[^.;]*(rating|supply|source)", r"^(power|budget|table|sum|current|rating|supply|source|datasheet|worst|worst-case|below|under|adapter|total|stay)", (_check("Supply current adds up"),)),
    Topic("The firmware compiles and passes its tests", r"compiles?\b|build (succeeds|passes)|builds? with no errors|logic tests pass", r"^(firmware|source|compil|build|succeed|error|logic|test|pass|no$)", ("firmware", "unit")),
]
TOPICS = {FAMILY: MICRO, "watering": WATER}
# Words that ask for nothing by themselves. Everything else must belong to a topic, or the requirement is not understood.
PLAIN = set("""a an the it its is are be been being was were to of in on at by for from with without and or but as that this these those which who when while where if then than also both only all every each any some
one no not never must shall should will can may has have had do does did done so such same other own into onto over up down out off after before during until still including
machine belt twin digital simulation simulated model design system object objects part piece item event events pump controller esp32 dagsmith
stop stops stopped stopping report reports reported reporting notice notices noticed detect detects detected show shows shown showing keep keeps running run runs continue continues work works working
go goes put puts them they it's person people user operator press presses pressed pressing fault faults error errors handle handles safely safe immediately once again new next first behaviour behavior value values ensure ensures able
bench real actual physical built measured design's happen happens required requirement target see md s v least most per time times exactly always correctly correct properly given named clear clearly way test tests tested check checks checked there here""".split())
FIRMWARE = re.compile(r"\bfirmware\b|\besp32\b|\bcompil", re.I)
NOT_FIRMWARE = re.compile(r"(?:independent of|without|no|not depend on|regardless of)\s+(?:the\s+|any\s+)?(?:firmware|esp32)", re.I)
PHYSICAL = re.compile(r"\bbench\b|multimeter|oscilloscope|\bmeasured?\b(?![^.;]*\btwin\b)|\b(?:real|built|physical) (?:machine|belt|motor|objects?|hardware|parts?|button|board|device|test|check)|\bon the (?:built|finished)\b|\bby hand\b|\bvisual check|\ba person (?:tests|checks|measures|reads)|\bcut test\b", re.I)
OUTSIDE = re.compile(r"\bout of scope\b|\bnot applicable\b|\bnot part of this (?:phase|project|version)\b", re.I)


def _unknown(a: Asked) -> list[str]:
    """Words and numbers that no topic explains and no limit has read."""
    explains = [re.compile(t.around, re.I) for t in a.topics]
    words = [w.strip("-'") for w in re.findall(r"[A-Za-z][A-Za-z0-9'-]*", a.left)]
    # Two small topics may each say a word as a whole that the other splits, so both ways count.
    plain = lambda w: w.lower() in PLAIN or any(r.search(w) for r in explains) or "-" in w and all(plain(x) for x in w.split("-") if x)
    odd = [w for w in words if w and not plain(w)]
    left = [m[0] for m in re.finditer(rf"(?<![A-Za-z\d.])(?:{_N[1:-1]})\b", a.left, re.I)]
    return list(dict.fromkeys(odd + left))


def _bench(book: Book, topics: list[Topic]) -> tuple[list[dict], list[dict], list[dict]]:
    """The bench tests about these topics: all, reported as passed, reported as failed. The user reported them, Dagsmith saw nothing."""
    about = [t for t in book.bench if any(re.search(x.bench or x.words, f"{t['do']} {t['expect']}", re.I) for x in topics)]
    return about, [t for t in about if t.get("reported") == "passed"], [t for t in about if t.get("reported") == "failed"]


def _settled(book: Book, needs: list[str]) -> tuple[str, str, dict]:
    """Verdict, explanation and completeness from the evidence alone. A failure wins over a gap, and a gap over a pass."""
    items = [book.items.get(n) or {"id": n, "name": n.partition(":")[2] or n, "result": "missing", "detail": "Dagsmith has no such evidence for this project"} for n in needs]
    found = [i for i in items if i["result"] in ("pass", "fail")]
    lacking = [f"{i['name']}: {i['detail']}" for i in items if i not in found]
    complete = {"needed": len(items), "found": len(found), "missing": lacking}
    for word, verdict in (("fail", FAIL), ("blocked", BLOCKED), ("missing", NOT_TESTED)):
        if bad := [i for i in items if i["result"] == word]:
            details = list(dict.fromkeys(i["detail"] for i in bad))
            return verdict, f"{', '.join(i['name'] for i in bad[:4])}{f' and {len(bad) - 4} more' if len(bad) > 4 else ''}: {'. '.join(details[:3])}", complete
    return PASS, "", complete


def _row(book: Book, needs: list[str], verdict: str, reason: str, complete: dict, level: str = "") -> dict:
    used = [book.items[n] for n in needs if n in book.items]
    methods = list(dict.fromkeys(i["method"] for i in used))
    if level == REPORTED:
        methods.append("physical test, reported by you")
    proof = verdict == FAIL and [i for i in used if i["result"] == "fail"] or [i for i in used if i["result"] == "pass"]
    levels = list(dict.fromkeys(i["level"] for i in proof))
    return {"verdict": verdict, "reason": reason, "evidence": [i["id"] for i in used], "method": methods, "level": level or (" and ".join(levels) if verdict in (PASS, FAIL) and levels else "no proof yet"),
            "failure": reason if verdict == FAIL else "", "completeness": complete, "reviewer": REVIEWER}


def _requirement(book: Book, r: dict) -> dict:
    text = f"{r['text']}\n{r.get('acceptance', '')}"
    a = Asked(text, book, left=text)
    a.topics = [t for t in TOPICS.get(book.family, []) if re.search(t.words, text, re.I)]
    head = {"id": r["id"], "text": r["text"], "acceptance": r.get("acceptance", ""), "topics": [t.name for t in a.topics]}
    nothing = {"needed": 0, "found": 0, "missing": []}
    if OUTSIDE.search(text):
        return head | _row(book, [], NOT_APPLICABLE, "The plan itself says that this is not part of the work", nothing)
    if not a.topics:
        return head | _row(book, [], NOT_TESTED, "No rule of Dagsmith covers these words, so nothing here proves it", nothing)
    needs = list(dict.fromkeys(n for t in a.topics for n in t.needs))
    acts = [n for n in needs if n.startswith("twin:")]
    ran = [f"fw:{n[5:]}" for n in acts if n.startswith("twin:F")]
    wants_firmware = book.family == FAMILY and bool(FIRMWARE.search(NOT_FIRMWARE.sub("", text)))
    if wants_firmware:
        needs += ["firmware", "unit", *ran]
    elif acts and "FirmwarePackage" in book.ctx.artifacts:  # a firmware exists, so it may not be a changed one, and it may not fail where the design passed
        needs += ["firmware", *(n for n in ran if book.items[n]["result"] in ("pass", "fail"))]
    if any(n.startswith("twin:F") and book.scenarios[n[5:]]["stops"] for n in acts):
        _stop_time(a)
    for limit in dict.fromkeys(t.limit for t in a.topics if t.limit):
        limit(a)
    unknown = _unknown(a)
    stops = [t for t in a.topics if not t.goes_on]
    if book.family == FAMILY and stops and re.search(r"\b(?:not|never|without|n't)\s+(?:be\s+)?(?:stop|report|notic)", text, re.I) or not stops and re.search(r"\b(?<!emergency )(?<!e-)stops?\b", text, re.I):
        a.open.append("It asks for a stop where the design goes on, or the other way round")
    if stops and not any(t.goes_on for t in a.topics) and re.search(r"\b(?:keeps?|continues?)\b(?: \w+)? ?(?:running|moving|working|sorting)?\b", text, re.I) and book.family == FAMILY:
        a.open.append("It asks the machine to go on where the design stops")
    verdict, why, complete = _settled(book, needs)
    about, passed, failed = _bench(book, a.topics)
    done = lambda v, reason, level="": head | _row(book, needs, v, reason, complete, level)
    if failed:
        return done(FAIL, f"You reported a bench test that failed: {'; '.join(t['do'] for t in failed)}")
    if a.wrong:
        return done(FAIL, ". ".join(a.wrong))
    if verdict == FAIL:
        return done(FAIL, why)
    if verdict != PASS:
        good = [book.items[n]["name"] for n in needs if book.ok(n)]
        return done(verdict, why + (f". Already shown: {', '.join(good[:3])}" if good else "") + (f". {'. '.join(a.said)}" if a.said else ""))
    if a.open:
        return done(NOT_TESTED, ". ".join(a.open))
    if unknown:
        return done(NOT_TESTED, f"No rule compares this part of the requirement: {', '.join(unknown)}")
    if PHYSICAL.search(text):
        if about and len(passed) == len(about):
            return done(PASS, f"You reported {len(passed)} of {len(about)} matching bench tests as passed. Dagsmith did not see them", REPORTED)
        return done(NOT_TESTED, f"It asks for a test on the real thing. {len(passed)} of {len(about)} matching bench tests are reported as passed. Next: " + (next(t["do"] for t in about if t not in passed) if about else "a person must plan this test, no bench list has it"))
    row = done(PASS, ". ".join([f"Shown by {', '.join(book.items[n]['name'] for n in needs)}", *dict.fromkeys(a.said)]))
    if acts and not (ran and all(book.ok(n) for n in ran)):
        row["reason"] += f". {DESIGN_ONLY}"
        row["completeness"] = complete | {"missing": [f"It would be stronger with the compiled firmware in the twin: {book.items[n]['detail']}" for n in ran[:1]]}
    if _LATCH[0] in needs and _LATCH[-1] in needs and not book.ok("power"):
        row |= {"confidence": "lowered", "reason": row["reason"] + ". The acceptance leaves out a power cut, and there the design does start by itself: see the safety list"}
    return row


def requirements(book: Book) -> list[dict]:
    return [_requirement(book, r) for r in book.ctx.artifacts.get("EngineeringPlan", {}).get("requirements", [])]


# --- safety: each protection for itself, and the physical stop never through a simulation ---

def _with(*ids: str) -> tuple[str, ...]:
    return tuple(f"{who}:{x}" for x in ids for who in ("twin", "fw"))


_ALL = tuple(s[0] for s in twin.SCENARIOS if s[4])
SAFETY = {
    FAMILY: [
        ("stop_circuit", "Emergency stop: the circuit", ("circuit:stop",), "The contact sits in the power wire of motor and servo. This was read from the wiring, nobody pressed a button"),
        ("stop_physical", "Emergency stop: the real button", (), ""),
        ("stop_software", "Emergency stop: what the program does", _with("F15", "F17"), "It stays off after the stop until a person resets"),
        ("motor", "Motor switched off", ("circuit:motor", *_with("F06", "F11")), "Off while the controller starts, and off at a stall or a wrong voltage"),
        ("servo", "Chute servo", ("circuit:servo", *_with("F07")), "No signal while the controller starts, and a chute that does not move is noticed by the bins"),
        ("latch", "A fault stays until a person acts", _with(*_ALL), "Every fault that stops the machine keeps it stopped"),
        ("reset", "Reset only when the cause is gone", _with("F04", "F05", "F08", "F11", "F15"), "A reset that came too early was refused"),
        ("restart", "No unexpected restart", ("circuit:motor", *_with("F16", "F17")), "After a hang and the watchdog it waits for a person"),
        ("disconnected", "Controller disconnected from the host", _with("F08"), "Both sides notice it, and the machine stops"),
        ("power", "Power comes back after a cut", ("power", "firmware"), "Nothing moves until a person presses reset"),
    ],
    "watering": [
        ("stop_circuit", "Emergency stop: the circuit", (_check("The pump has its own hand switch"),), "The switch sits in the pump's power wire. This was read from the wiring, nobody turned a switch"),
        ("stop_physical", "Emergency stop: the real switch", (), ""),
        ("stop_software", "Emergency stop: what the program does", ("test:stop stays stopped",), "STOP stays stopped"),
        ("latch", "A lock stays until a person acts", ("test:locks when watering does not help", "test:a lock is remembered over a restart"), "The pump locks and stays locked"),
        ("restart", "No unexpected restart", ("test:a stopped pump stays off after a restart", "test:rests first after a restart"), "A stopped pump stays off, and a running one rests first"),
    ],
}
_STOP = [t for topics in TOPICS.values() for t in topics if "hand switch" in t.bench or "press the stop" in t.bench]


def safety(book: Book) -> list[dict]:
    out = []
    for id, name, needs, good in SAFETY.get(book.family, []):
        if id == "stop_physical":
            about, passed, failed = _bench(book, _STOP)
            complete = {"needed": max(len(about), 1), "found": len(passed) + len(failed), "missing": [t["do"] for t in about if t not in passed + failed] or ([] if about else ["A bench test in which a person presses the real button and measures the power"])}
            verdict, reason, level = (FAIL, f"You reported that this failed: {'; '.join(t['do'] for t in failed)}", "") if failed else (
                PASS, f"You reported all {len(passed)} bench tests of the stop as passed. Dagsmith did not see them", REPORTED) if about and len(passed) == len(about) else (
                NOT_TESTED, "Nobody reported a test of the real button. The circuit on paper and the digital twin do not prove it", "")
            row = _row(book, [], verdict, reason, complete, level) | {"method": ["physical test"]}
        else:
            verdict, why, complete = _settled(book, list(needs))
            design = [n for n in needs if not n.startswith("fw:") and n != "firmware"]
            if verdict != PASS and verdict != FAIL and all(book.ok(n) for n in design) and any(n.startswith("twin:") for n in design):
                why += ". The design rules pass in the digital twin, but that is not the firmware"
            row = _row(book, list(needs), verdict, good if verdict == PASS else why, complete)
        out.append({"id": id, "name": name} | row)
    return out


def digest(rows: list[dict], lines: list[dict], book: Book) -> tuple[dict, dict[str, str]]:
    """What an AI reviewer may read: every requirement whole, the verdicts, and the evidence by name. Code and long results stay out."""
    used = {i for r in (*rows, *lines) for i in r["evidence"]} | {i for i, e in book.items.items() if e["result"] == "fail"}
    shown = {e["name"]: f"{e['result']}. {e['detail']}"[:600] for i, e in book.items.items() if i in used}
    return {"requirements": [{k: r[k] for k in ("id", "text", "acceptance", "verdict", "reason")} for r in rows], "safety": [{k: x[k] for k in ("name", "verdict", "reason")} for x in lines]}, shown
