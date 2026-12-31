"""Invention Architect and Systems Engineer.

The first asks a model for concepts and opinions, and does the comparison in code. The second works from this
round's artifacts: the model only links requirements to parts of the design that code has listed.
"""
import json

from pydantic import BaseModel, Field, model_validator

from .base import HONESTY, AgentError, Context, Result, Short, Text
from .circuit import STARTUP_FACTOR, VOLTS

# criterion -> (weight, what 5 means). The weights are Dagsmith's own choice, never the model's.
CRITERIA = {
    "requirements": (5, "It does everything the requirements ask"),
    "safety": (5, "Failures are harmless and easy to stop"),
    "feasibility": (4, "One person can build it with common parts and tools"),
    "simplicity": (3, "Few parts and little that can go wrong"),
    "cost": (2, "Very cheap for what it does"),
}
CLOSE_POINTS = 5  # out of 100


class Mark(BaseModel):
    score: int = Field(ge=1, le=5)
    reason: Text


class Marks(BaseModel):
    requirements: Mark = Field(description=f"5 means: {CRITERIA['requirements'][1]}")
    safety: Mark = Field(description=f"5 means: {CRITERIA['safety'][1]}")
    feasibility: Mark = Field(description=f"5 means: {CRITERIA['feasibility'][1]}")
    simplicity: Mark = Field(description=f"5 means: {CRITERIA['simplicity'][1]}")
    cost: Mark = Field(description=f"5 means: {CRITERIA['cost'][1]}")


class Concept(BaseModel):
    name: Short
    how_it_works: Text
    biggest_weakness: Text
    scores: Marks


class Concepts(BaseModel):
    concepts: list[Concept] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def different(self):
        if len({c.name.casefold() for c in self.concepts}) != len(self.concepts):
            raise ValueError("every concept needs its own name")
        return self


def points(scores: dict[str, int], weights: dict[str, int]) -> float:
    """Weighted score, 20 to 100."""
    return round(100 * sum(scores[k] * w for k, w in weights.items()) / (5 * sum(weights.values())), 1)


def leaders(concepts: list[dict], weights: dict[str, int]) -> list[str]:
    totals = {c["name"]: points({k: m["score"] for k, m in c["scores"].items()}, weights) for c in concepts}
    return sorted(n for n, t in totals.items() if t == max(totals.values()))


def compare(ctx: Context) -> Result:
    asked = ctx.ask(Concepts, f"{HONESTY} Propose 2 to 4 clearly different ways to build this project, and score each one honestly from 1 to 5 on every "
                    "criterion. 5 is always the good end. Give a reason for each score. Do not add up scores and do not pick a winner.", ctx.brief())
    weights = {k: w for k, (w, _) in CRITERIA.items()}
    concepts = [c.model_dump() for c in asked.concepts]
    for c in concepts:
        c["points"] = points({k: m["score"] for k, m in c["scores"].items()}, weights)
    concepts.sort(key=lambda c: -c["points"])
    best = leaders(concepts, weights)
    gap = round(concepts[0]["points"] - concepts[1]["points"], 1)
    doubled = [{"criterion": k, "leaders": (now := leaders(concepts, {**weights, k: 2 * w})), "changes": now != best} for k, w in weights.items()]
    return Result({
        "label": "Concepts, scores and reasons are an AI model's opinion. Dagsmith chose the weights and did the sums. Nothing was built or tested.",
        "weights": [{"criterion": k, "weight": w, "five_means": m} for k, (w, m) in CRITERIA.items()],
        "concepts": concepts, "leaders": best, "gap_points": gap, "close_call": gap <= CLOSE_POINTS, "sensitivity": doubled,
        "robust": gap > CLOSE_POINTS and not any(d["changes"] for d in doubled)})


# --- systems ---

WORK = ("ResearchReport", "CircuitDesign", "FirmwarePackage", "TestReport", "SoftwarePackage")


class Link(BaseModel):
    requirement: Short = Field(description="Requirement id, such as R1")
    elements: list[Short] = Field(max_length=20, description="Ids copied exactly from the list. Empty if nothing in the list does it")


class Links(BaseModel):
    links: list[Link] = Field(max_length=40)


def elements(artifacts: dict[str, dict]) -> dict[str, dict]:
    """Everything a requirement may point to: id -> the artifact it is in and what it is."""
    out = {}

    def add(key, kind, label):
        out[key] = {"artifact": kind, "label": label}

    get = lambda kind: artifacts.get(kind, {})
    for c in get("CircuitDesign").get("components", []):
        add(f"circuit/{c['ref']}", "CircuitDesign", c["name"])
    for k, v in get("FirmwarePackage").get("limits", {}).items():
        if k != "why":
            add(f"firmware/{k}", "FirmwarePackage", f"{k.replace('_', ' ')}: {v}")
    for i, t in enumerate(get("TestReport").get("logic_tests", []), 1):
        add(f"logic-test/{i}", "TestReport", f"Firmware logic test: {t['name']}")
    for i, t in enumerate(get("TestReport").get("bench_tests", []), 1):
        add(f"bench-test/{i}", "TestReport", f"Bench test for a person, {t['result']}: {t['do']}")
    if get("SoftwarePackage"):
        add("software/program", "SoftwarePackage", get("SoftwarePackage")["purpose"])
    if not get("CircuitDesign"):
        for p in get("ResearchReport").get("parts", []):
            add(f"part/{p['id']}", "ResearchReport", p["name"])
    return out


def interfaces(circuit: dict, firmware: dict | None) -> tuple[list[dict], list[str]]:
    """Every net between two or more parts, and where the firmware's pins disagree with the wiring."""
    nets: dict[str, list[str]] = {}
    for c in circuit["components"]:
        for pin, net in c["pins"].items():
            nets.setdefault(net, []).append(f"{c['ref']} {pin}")
    chips = {c["ref"] for c in circuit["components"] if c["kind"] == "controller"}
    gpio = {int(end.split(" GPIO")[1]): net for net, ends in nets.items() for end in ends if " GPIO" in end and end.split()[0] in chips}
    pins = (firmware or {}).get("pins", {})
    rows = [{"net": n, "kind": "ground" if n == "GND" else "power" if n in VOLTS else "controller signal" if n in gpio.values() else "between parts", "volts": VOLTS.get(n), "ends": ends,
             "firmware_pin": next((k for k, p in pins.items() if gpio.get(p) == n), None)} for n, ends in nets.items()]
    gaps = [f"Net {n} ends at only one pin: {ends[0]}" for n, ends in nets.items() if len(ends) < 2]
    gaps += [f"The firmware uses {k} on GPIO {p}, which is not wired" for k, p in pins.items() if p not in gpio]
    if firmware:
        gaps += [f"GPIO {p} is wired to {n}, but the firmware does not use it" for p, n in gpio.items() if p not in pins.values()]
    return rows, gaps


def power_budget(circuit: dict, research: dict) -> tuple[dict, list[str]]:
    """Adds up the makers' currents again, without the circuit's own total."""
    if circuit.get("family"):  # it has several voltages, so currents cannot simply be added
        needs, gives = circuit["supply"]["needs_ma"], circuit["supply"]["gives_ma"]
        return {"rows": [], "total_ma": needs, "supply_ma": gives, "spare_ma": gives - needs, "assumption": "Taken from the design's own power calculation, at 12 V"}, []
    facts = {p["id"]: p["facts"] for p in research["parts"]}
    rows, gaps = [], []
    for c in circuit["components"]:
        if c["kind"] not in ("controller", "sensor", "display", "motor"):
            continue
        fact = facts.get(c["part"], {}).get("supply_ma" if c["kind"] == "controller" else "ma")
        if not fact or fact["value"] is None:
            gaps.append(f"No current is known for {c['ref']} {c['name']}, so the power total is too low")
            continue
        times = STARTUP_FACTOR if c["kind"] == "motor" else 1
        rows.append({"ref": c["ref"], "name": c["name"], "ma": fact["value"], "times": times, "worst_ma": fact["value"] * times, "confirmed": fact["confirmed"], "source": fact["source"]})
        if not fact["confirmed"]:
            gaps.append(f"The current of {c['ref']} {c['name']} was not found in its datasheet")
    total, gives, claimed = sum(r["worst_ma"] for r in rows), circuit["supply"]["gives_ma"], circuit["supply"]["needs_ma"]
    if total != claimed:
        gaps.append(f"The circuit says it needs {claimed} mA, but the parts add up to {total} mA")
    if total * 1.25 > gives:
        gaps.append(f"The supply gives {gives} mA, which leaves less than 25% spare above {total} mA")
    return {"rows": rows, "total_ma": total, "supply_ma": gives, "spare_ma": gives - total,
            "assumption": f"A motor is assumed to draw {STARTUP_FACTOR} times its running current while it starts"}, gaps


def trace(ctx: Context) -> Result:
    made = {k: ctx.artifacts[k] for k in WORK if k in ctx.artifacts}
    requirements = ctx.artifacts.get("EngineeringPlan", {}).get("requirements", [])
    if not requirements:
        raise AgentError("The plan has no requirements to trace", "missing_data")
    listed = elements(made)
    if not listed:
        raise AgentError("There is no engineering work to trace the requirements to yet", "missing_data")
    menu = "\n".join(f"- {k}: {v['label']}" for k, v in listed.items())
    answer = ctx.ask(Links, f"{HONESTY} You are the systems engineer. For every requirement, list the design elements that carry it out and the tests that show it. "
                     "Choose only ids from the list. Leave elements empty when nothing in the list does it. Do not stretch a link.", f"{ctx.brief()}\n\nElements:\n{menu}")
    known = {r["id"] for r in requirements}
    chosen: dict[str, dict] = {i: {} for i in known}
    rejected = []
    for link in answer.links:
        for e in link.elements:
            if link.requirement in known and e in listed:
                chosen[link.requirement][e] = listed[e]
            else:
                rejected.append(f"{link.requirement} to {e}")
    matrix = [{"id": r["id"], "text": r["text"], "links": [{"element": e, **v} for e, v in chosen[r["id"]].items()]} for r in requirements]

    gaps = [f"{m['id']} is linked to nothing: {m['text']}" for m in matrix if not m["links"]]
    untested = [m["id"] for m in matrix if m["links"] and not any(x["artifact"] == "TestReport" for x in m["links"])]
    if untested:
        gaps.append(f"No test is linked to {', '.join(untested)}")
    unbuilt = [m["id"] for m in matrix if m["links"] and all(x["artifact"] == "TestReport" for x in m["links"])]
    if unbuilt:
        gaps.append(f"Only tests, and no part of the design, are linked to {', '.join(unbuilt)}")
    gaps += [f"This round has no {k}" for k in WORK if k not in made]
    circuit, research = made.get("CircuitDesign"), made.get("ResearchReport")
    wires, budget = [], None
    if circuit:
        wires, found = interfaces(circuit, made.get("FirmwarePackage"))
        gaps += found
    if circuit and research:
        budget, found = power_budget(circuit, research)
        gaps += found
    gaps += [f"Possibly missing, in the AI model's opinion: {x}" for x in (research or {}).get("not_covered", [])]
    return Result({
        "label": "Which element carries out which requirement is an AI model's opinion. Dagsmith checked that every linked element exists, and worked out the rest itself on paper.",
        "matrix": matrix, "linked": sum(bool(m["links"]) for m in matrix), "rejected_links": rejected,
        "interfaces": wires, "power": budget, "gaps": gaps}, "traced_on_paper")
