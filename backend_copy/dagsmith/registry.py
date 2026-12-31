"""What each agent can really do. The planner reads it, and the queue refuses work that no entry covers before a model is asked.

tests/test_registry.py keeps it true: every agent is in it, every named test and tool exists, and nothing claims more than its tests show.
"""
from pydantic import BaseModel

MATURITY = ["Planned", "Documented", "Prototype", "Implemented", "Integration tested", "Workflow verified", "Real-world validated"]
WATERING, SORTER = "watering", "microfactory"  # the machines whose circuit Dagsmith can draw. The second is also CircuitDesign's `family`
AND = " and "
MACHINES = {WATERING: "the plant waterer", SORTER: "the Microfactory sorting machine"}


class Skill(BaseModel):
    id: str
    name: str
    agent: str
    operations: list[str]
    machines: list[str] = []  # works only for these. Empty: it does not depend on the machine
    tools: list[str] = []  # ids of capabilities.TOOLS that it cannot do without
    inputs: list[str] = []
    output: str
    validated_by: str  # how its result is checked
    maturity: int  # index in MATURITY
    tests: list[str] = []  # files in backend/tests that show it
    limits: str
    otherwise: str = ""  # what you can do when it does not cover your work


class Gap(BaseModel):
    """Work that no skill covers. New code is needed, so asking again changes nothing."""
    agent: str
    missing: str
    known: list[str]
    otherwise: str


def machine(artifacts: dict[str, dict]) -> str | None:
    circuit = artifacts.get("CircuitDesign")
    return None if circuit is None else circuit.get("family") or WATERING


def of(agent: str) -> list[Skill]:
    return [s for s in SKILLS if s.agent == agent]


def gap(agent: str, artifacts: dict[str, dict]) -> Gap | None:
    """What this agent lacks for this project's machine. None: it can start, or the machine is not known yet."""
    skills, wanted = of(agent), machine(artifacts)
    if not skills or wanted is None or any(not s.machines or wanted in s.machines for s in skills):
        return None
    return Gap(agent=agent, missing=f"{skills[0].name} for {MACHINES.get(wanted, repr(wanted[:40]))}", known=[MACHINES[m] for s in skills for m in s.machines],
               otherwise=skills[0].otherwise or "Ask for this ability to be built, or do this part by hand and add it to the library")


def brief(agent: str) -> str:
    """One agent's skills for the planner."""
    return " ".join(f"{s.name}: {', '.join(s.operations)}{f' (only for {AND.join(MACHINES[m] for m in s.machines)})' if s.machines else ''}. Not: {s.limits}." for s in of(agent))


def _s(id: str, name: str, agent: str, operations: list[str], output: str, validated_by: str, maturity: int, limits: str, **more) -> Skill:
    return Skill(id=id, name=name, agent=agent, operations=operations, output=output, validated_by=validated_by, maturity=maturity, limits=limits, **more)


FORMULAS = "Known textbook answers, and units checked by a test"
CALCS = ["test_disciplines.py", "test_calculators.py"]
SKILLS = [
    _s("brief", "Reading your idea", "intent_engine", ["goal", "limits you gave", "assumptions", "open questions"], "InventionBrief", "Fixed answer format. Safety topics are found by rule", 5,
       "it does not check whether the idea can work", tests=["test_core.py"]),
    _s("plan", "Planning", "planner", ["requirements", "tasks", "risks", "work nobody covers"], "EngineeringPlan", "Fixed answer format. The order comes from code", 5,
       "it sets no budget and no dates", inputs=["InventionBrief"], tests=["test_core.py"]),
    _s("concepts", "Comparing concepts", "invention_architect", ["2 to 4 concepts", "weighted comparison"], "ConceptReport", "Fixed weights, summed by code", 4, "the scores are a model's judgement", tests=["test_design_office.py"]),
    _s("parts", "Choosing parts", "scientific_research", ["known parts", "quotes from makers' documents"], "ResearchReport", "Every quoted line is found again in the maker's document", 5,
       "it cannot look up a new part by itself", tests=["test_specialists.py", "test_microfactory_electronics.py", "test_components.py"], otherwise="Add the maker's datasheet to the library and name the part in your description"),
    _s("trace", "Tracing requirements", "systems_engineer", ["requirement table", "connections", "power sums", "gaps"], "SystemsReport", "Ids and sums by code", 4, "it proves nothing, it only points to where proof is", tests=["test_design_office.py"]),
    _s("circuit", "Circuit design", "electronics_engineer", ["wiring", "parts list", "design rules"], "CircuitDesign", "Design rules, tried on circuits damaged on purpose, then your approval", 5,
       "it invents no new circuit", machines=[WATERING, SORTER], inputs=["ResearchReport"], tests=["test_specialists.py", "test_microfactory_rules.py"]),
    _s("firmware", "Controller firmware", "embedded_engineer", ["pins and limits from the approved circuit", "real ESP32 build", "file hashes"], "FirmwarePackage", "The compiler's own exit code, and the hash of each file", 4,
       "it writes no new program for another machine and never loads one onto a board", machines=[WATERING, SORTER], tools=["platformio"], inputs=["CircuitDesign"], tests=["test_specialists.py", "test_microfactory_firmware.py"],
       otherwise="A tested program for this machine must be added to Dagsmith first"),
    _s("host", "PC program", "software_engineer", ["watering log to CSV", "sorting machine: picture answers, records and fault log"], "SoftwarePackage", "The program's own tests, run on this PC", 4,
       "you start it, Dagsmith never does", machines=[WATERING, SORTER], inputs=["FirmwarePackage"], tests=["test_specialists.py", "test_microfactory_host.py"]),
    _s("simulation", "Simulation", "simulation_engineer", ["pump logic against soil that is made up", "pump switch in ngspice", "compiled sorting logic against the digital twin"], "SimulationReport",
       "Fixed pass and fail rules on the log of each run", 4, "a simulated result says nothing sure about the real machine", machines=[WATERING, SORTER], tools=["zig"], inputs=["ResearchReport", "CircuitDesign", "FirmwarePackage"],
       tests=["test_simulation.py", "test_microfactory_firmware.py"]),
    _s("logic-tests", "Firmware logic tests", "test_engineer", ["logic tests on this PC", "bench test list for you"], "TestReport", "Compiled and run here. Only files with the recorded hash are run", 4,
       "pins, sensors and motors need the real board", machines=[WATERING, SORTER], tools=["zig"], inputs=["FirmwarePackage"], tests=["test_specialists.py", "test_microfactory_firmware.py"]),
    _s("audit", "Independent audit", "independent_auditor", ["a verdict for each requirement", "fixed checks on files, wiring, build and fault runs", "optional second look by an AI model"], "AuditReport",
       "Evidence found by code. A claim is no evidence", 4, "it never proves anything about real hardware", tests=["test_verdicts.py", "test_specialists.py"]),
    _s("documents", "Documents", "documentation_engineer", ["manual", "assembly guide", "safety sheet", "project report"], "DocumentSet", "Written by code from the stored results", 4, "it adds no facts of its own", tests=["test_design_office.py"]),
    _s("electrical", "Electrical calculations", "electrical_engineer", ["fuse", "wire", "voltage drop", "switch", "connector", "starting current", "power budget"], "ElectricalCalculation", FORMULAS, 4,
       "no mains wiring, no three-phase, no maker's fuse curves", tests=CALCS),
    _s("mechanical", "Mechanical calculations", "mechanical_engineer", ["conveyor", "roller and shaft", "chute", "beams", "bolts", "gears", "motor and servo size"], "MechanicalCalculation", FORMULAS, 4,
       "no shapes, no CAD, no fatigue", tests=CALCS),
    _s("arms", "Robot arm calculations", "robotics_engineer", ["two-link arm", "joint torque", "servo margin"], "RoboticsCalculation", FORMULAS, 3, "no movement over time and no control loops", tests=CALCS),
    _s("camera-numbers", "Camera calculations", "vision_engineer", ["lens view", "pixels on target", "delay", "data rate"], "VisionCalculation", FORMULAS, 3,
       "this agent opens no picture. The vision section of the Microfactory page does", tests=CALCS),
    _s("civil", "Structural calculations", "civil_engineer", ["simple beams", "ground pressure"], "CivilCalculation", FORMULAS, 3, "no building codes, buckling or load combinations", tests=CALCS),
    _s("chemical", "Chemical calculations", "chemical_engineer", ["dilution", "molarity"], "ChemicalCalculation", FORMULAS, 3, "no reactions and no compatibility checks", tests=CALCS),
    _s("vehicle", "Vehicle calculations", "vehicle_engineer", ["drag", "traction power", "stopping distance"], "VehicleCalculation", FORMULAS, 3, "straight driving only, no flight", tests=CALCS),
    _s("energy", "Energy calculations", "energy_engineer", ["battery runtime", "solar size", "charge time", "heat sinks"], "EnergyCalculation", FORMULAS, 3, "no simulation over time", tests=CALCS),
    _s("shopping", "Parts list", "procurement", ["quantities", "spares"], "ProcurementList", "Counted by code from the circuit", 4, "no prices, no stock, and it buys nothing", inputs=["CircuitDesign"], tests=["test_troubleshooting.py"]),
    _s("diagnosis", "Finding faults", "debugging_engineer", ["serial logs", "described faults"], "DiagnosisReport", "Fixed fault table", 4, "it needs a log or a description of a real fault", tests=["test_troubleshooting.py"]),
]
