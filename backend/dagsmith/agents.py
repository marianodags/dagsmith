"""The agent registry and the two Dagsmith Core agents that turn an idea into a plan.

An agent is a definition, not a running process. A new specialist is a new entry here with a run function.
"""
import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints, model_validator
from pydantic import Field as F

from . import registry
from .architects import compare, trace
from .base import HONESTY, Agent, Context, Short, Text
from .circuit import design
from .disciplines import calculate
from .documentation import write_documents
from .firmware import write_firmware
from .quality import CALCULATORS, review, run_tests
from .research import research
from .simulation import run as simulate
from .software import write_software
from .troubleshooting import diagnose, list_parts

SPECIALISTS = [
    Agent("invention_architect", "Invention Architect", "Systems", "Proposes 2 to 4 concepts and compares them with fixed weights", 3,
          "ConceptReport", "architecture/concepts.json", compare),
    Agent("scientific_research", "Research Scientist", "Research", "Chooses parts and checks their numbers in the makers' datasheets. Knows an ESP32 board, soil moisture sensor, small screen and 5 V water pump so far", 3,
          "ResearchReport", "research/parts.json", research),
    Agent("systems_engineer", "Systems Engineer", "Systems", "Traces requirements to the design, lists connections, adds up power and names the gaps", 3,
          "SystemsReport", "architecture/systems.json", trace, uses=("ResearchReport", "CircuitDesign", "FirmwarePackage", "TestReport", "SoftwarePackage")),
    Agent("electronics_engineer", "Electronics Engineer", "Electronics", "Draws up the wiring and parts list, and checks design rules", 3,
          "CircuitDesign", "electronics/circuit.json", design, inputs=("ResearchReport",), gate=True),
    Agent("embedded_engineer", "Embedded Engineer", "Embedded", "Sets up controller firmware for a plant waterer or the sorting machine and compiles it", 3,
          "FirmwarePackage", "firmware/build.json", write_firmware, inputs=("CircuitDesign",)),
    Agent("software_engineer", "Software Engineer", "Software", "Delivers and tests the PC program of the machine: a log for the plant waterer, picture answers and records for the sorting machine", 3,
          "SoftwarePackage", "software/build.json", write_software, inputs=("FirmwarePackage",)),
    Agent("simulation_engineer", "Simulation Engineer", "Simulation", "Runs the compiled firmware logic against invented soil or the digital twin of the sorting machine. For a plant waterer it also simulates the pump switch and writes KiCad files", 3,
          "SimulationReport", "simulation/report.json", simulate, inputs=("ResearchReport", "CircuitDesign", "FirmwarePackage")),
    Agent("test_engineer", "Test and Validation Engineer", "Testing", "Runs the firmware logic tests and writes the bench test list", 3,
          "TestReport", "tests/test_report.json", run_tests, inputs=("FirmwarePackage",)),
    Agent("independent_auditor", "Independent Auditor", "Quality", "Gives every requirement a verdict from evidence that code found. An AI model may add a second look", 3,
          "AuditReport", "documentation/audit_report.json", review,
          uses=("ResearchReport", "CircuitDesign", "FirmwarePackage", "TestReport", "SimulationReport", "SoftwarePackage", *(f"{d}Calculation" for d in CALCULATORS))),
    Agent("documentation_engineer", "Documentation Engineer", "Documentation", "Writes the manual, assembly guide, safety sheet and project report from the results", 3,
          "DocumentSet", "documentation/documents.json", write_documents,
          uses=("ResearchReport", "CircuitDesign", "FirmwarePackage", "TestReport", "SimulationReport", "SoftwarePackage", "SystemsReport", "ConceptReport", "AuditReport")),
    Agent("electrical_engineer", "Electrical Engineer", "Electrical", "Calculates fuses, wires, voltage drop, switches, connectors, motor starting current, power budgets, chip heat, LEDs and relays, with the numbers of your circuit once you approved it", 7,
          "ElectricalCalculation", "documentation/calculations/electrical_engineer.json", calculate, uses=("CircuitDesign",)),
    Agent("mechanical_engineer", "Mechanical Engineer", "Mechanical", "Calculates conveyors, belt grip, shafts, bearings, chutes, beams, bolts, gears, motor size and turning arms, with the numbers of a complete design if research chose one", 7,
          "MechanicalCalculation", "documentation/calculations/mechanical_engineer.json", calculate, uses=("ResearchReport",)),
    Agent("robotics_engineer", "Robotics Engineer", "Robotics", "Calculates two-link arm positions, joint torque and servo margin", 7,
          "RoboticsCalculation", "documentation/calculations/robotics_engineer.json", calculate),
    Agent("vision_engineer", "AI and Vision Engineer", "AI and vision", "Calculates lens view, pixels on target, delay and camera data rate", 7,
          "VisionCalculation", "documentation/calculations/vision_engineer.json", calculate),
    Agent("civil_engineer", "Civil and Structural Engineer", "Civil", "Calculates simple beam loads and ground pressure", 7,
          "CivilCalculation", "documentation/calculations/civil_engineer.json", calculate),
    Agent("chemical_engineer", "Chemical and Materials Engineer", "Chemical", "Calculates dilution and molarity", 7,
          "ChemicalCalculation", "documentation/calculations/chemical_engineer.json", calculate),
    Agent("vehicle_engineer", "Aerospace and Automotive Engineer", "Vehicles", "Calculates rolling and air drag, traction power and stopping distance", 7,
          "VehicleCalculation", "documentation/calculations/vehicle_engineer.json", calculate),
    Agent("energy_engineer", "Energy and Power Engineer", "Energy", "Calculates battery runtime, solar size, charge time and heat sinks", 7,
          "EnergyCalculation", "documentation/calculations/energy_engineer.json", calculate),
    Agent("procurement", "Procurement Agent", "Procurement", "Lists the circuit's parts with quantities and spares. No prices or stock", 7,
          "ProcurementList", "documentation/procurement.json", list_parts, inputs=("CircuitDesign",), uses=("ResearchReport",)),
    Agent("debugging_engineer", "Debugging Engineer", "Debugging", "Finds likely causes from a serial log or a described fault. Only for something that already exists", 7,
          "DiagnosisReport", "logs/diagnosis.json", diagnose),
]

# Safety topics are found by rule, so a model cannot forget or talk its way out of one.
SAFETY_RULES = {
    "Mains voltage: needs a qualified electrician and isolation": r"\bmains\b|\b(1[012]0|2[2-4]0)\s*v(ac)?\b|household (power|outlet)|high.voltage",
    "Batteries: fire risk while charging and when shorted": r"batter|li-?ion|lipo|18650",
    "Moving parts: needs guards, limits and an emergency stop": r"motor|servo|robot|actuator|\barm\b|drone|\bpump",
    "Heat or fire: needs over-temperature cut-off": r"heater|heating|furnace|flame|soldering|\boven\b",
    "Vehicle or flight: needs specialist review and a controlled site": r"\b(car|vehicle|aircraft|drone|rocket|propulsion|braking)\b",
    "Structure or load over people: needs a licensed engineer": r"bridge|\bbeam\b|scaffold|building structure|load.bearing",
    "Chemicals: no lab work without qualified supervision": r"chemical|\bacid\b|solvent|reactor",
    "Medical use: needs regulatory review": r"medical|patient|implant|insulin|pacemaker",
}


def safety_topics(text: str) -> list[str]:
    return [topic for topic, pattern in SAFETY_RULES.items() if re.search(pattern, text, re.I)]


class InventionBrief(BaseModel):
    goal: Text = F(description="What the user wants, in one or two sentences")
    kind: Literal["research", "invention", "design", "implementation", "debugging", "simulation", "testing"]
    disciplines: list[Short] = F(min_length=1, max_length=10)
    constraints: list[Text] = F(max_length=20, description="Only limits the user stated")
    assumptions: list[Text] = F(max_length=20, description="What you assumed because the user did not say")
    open_questions: list[Text] = F(max_length=8, description="Only questions whose answer would change the design")


class Requirement(BaseModel):
    id: Annotated[str, StringConstraints(pattern=r"^R\d{1,3}$")]
    text: Text
    acceptance: Text = F(description="A measurable pass or fail check")


READY = [a for a in SPECIALISTS if a.run]


class PlannedTask(BaseModel):
    agent: Literal[tuple(a.id for a in READY)]
    title: Short
    description: Text
    acceptance: Text


class Risk(BaseModel):
    risk: Text
    mitigation: Text


class EngineeringPlan(BaseModel):
    summary: Text
    complexity: Literal["low", "medium", "high"]
    requirements: list[Requirement] = F(min_length=1, max_length=40)
    subsystems: list[Short] = F(min_length=1, max_length=20)
    tasks: list[PlannedTask] = F(min_length=1, max_length=len(READY), description="One task per specialist. Dagsmith puts them in order")
    not_covered: list[Text] = F(max_length=20, description="Work this project needs that none of the listed specialists does")
    risks: list[Risk] = F(max_length=20)

    @model_validator(mode="after")
    def consistent(self):
        for name, ids in (("requirement ids", [r.id for r in self.requirements]), ("each specialist's task", [t.agent for t in self.tasks])):
            if len(ids) != len(set(ids)):
                raise ValueError(f"{name} must be unique")
        return self


def understand(ctx: Context) -> InventionBrief:
    return ctx.ask(InventionBrief, f"{HONESTY} Read the user's idea and state what is being asked. Do not design anything yet. If the user gives no voltage, assume 5 V parts, which Dagsmith knows best.",
                   f"Project: {ctx.name}\n\nIdea:\n{ctx.description or ctx.name}")


def make_plan(ctx: Context) -> EngineeringPlan:
    team = "\n".join(f"- {a.id}: {a.role}. {registry.brief(a.id)}" for a in READY)
    return ctx.ask(EngineeringPlan,
                   f"{HONESTY} Turn the brief into an engineering plan. Use only the listed specialists, only those this project needs, and give each "
                   f"at most one task that covers all its work. List work nobody covers under not_covered. A design should end with an "
                   f"independent_auditor task and a documentation_engineer task. Do not add voltages, parts or features the user did not ask for, unless safety needs them. Anything physical is prepared for a person to do, never done by Dagsmith. "
                   f"In Dagsmith's watering circuit the emergency stop is the pump's hand switch or unplugging the 5 V supply, never the USB cable. The pump runs from that 5 V supply. "
                   f"USB and the 5 V supply are never connected together, so a PC cannot log while the pump runs. A diode keeps USB power away from the pump. The firmware measures five times a second and sends one CSV line a second: seconds since start, raw reading, moisture percent, pump state. Its display shows moisture and pump state only. No specialist designs an enclosure or labels plugs: list such work under not_covered, not as a requirement.\n\nSpecialists:\n{team}",
                   f"Project: {ctx.name}\n\nIdea:\n{ctx.description}\n\nBrief:\n{json.dumps(ctx.artifacts['InventionBrief'], ensure_ascii=False)}")


CORE = [
    Agent("intent_engine", "Intent Engine", "Dagsmith Core", "Understands what you want to build", 2, "InventionBrief", "requirements/invention_brief.json", understand),
    Agent("planner", "Engineering Planner", "Dagsmith Core", "Turns the brief into requirements, tasks and risks", 2, "EngineeringPlan", "architecture/engineering_plan.json", make_plan),
]
AGENTS = {a.id: a for a in [*CORE, *SPECIALISTS]}
