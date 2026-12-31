"""How far each discipline and agent really is. Every level names its proof, and tests/test_maturity.py keeps the table complete."""
from pydantic import BaseModel

LEVELS = ["Planned", "Research and guidance", "Analytical calculations", "Design files", "Simulation", "Automated validation", "Physically validated"]


class Discipline(BaseModel):
    id: str
    name: str
    level: int  # index in LEVELS
    proof: str
    limit: str  # what it does not do
    agents: list[str] = []


def _d(id: str, name: str, level: int, proof: str, limit: str, *agents: str) -> Discipline:
    return Discipline(id=id, name=name, level=level, proof=proof, limit=limit, agents=list(agents))


FORMULAS = "Fixed textbook formulas, tested against known answers"
DISCIPLINES = [
    _d("electrical", "Electrical", 2, FORMULAS, "No alternating current networks, three-phase or protection coordination", "electrical_engineer"),
    _d("electronics", "Electronics", 4, "Design rules tested with circuits damaged on purpose. KiCad checks the schematic, and ngspice simulates the pump switch",
       "The agents draw two circuits only: the plant waterer (ESP32, soil sensor, small screen, 5 V pump) and the Microfactory sorting machine. Your own netlists can be simulated in the electronics lab, with generic parts", "electronics_engineer", "procurement"),
    _d("pcb", "Circuit boards", 3, "Makes two-layer boards for the watering circuit, the power supply and the sorting machine. KiCad's board rule check finds no error, and it catches a board broken on purpose",
       "Dagsmith's own circuits only. KiCad's usual limits, not those of a factory. No person reviewed a board and none was built"),
    _d("embedded", "Embedded systems", 4, "Firmware compiles, and its logic runs on this PC against a simulated pump or sorting machine", "The plant waterer and the sorting machine only. Never ran on a board",
       "embedded_engineer", "simulation_engineer", "test_engineer", "debugging_engineer"),
    _d("software", "Software", 3, "Delivers one PC program that passes its own tests", "The agent has one fixed program. Small new programs come from the code lab, and you start them", "software_engineer"),
    _d("mechanical", "Mechanical", 2, FORMULAS + ". A bar fixed at one end is also computed by CalculiX, with two meshes", "No CAD models and no fatigue. Every other shape is only a formula", "mechanical_engineer"),
    _d("robotics", "Robotics and mechatronics", 2, FORMULAS, "No dynamics, control loops or ROS", "robotics_engineer"),
    _d("vision", "AI and computer vision", 2, FORMULAS, "Never looks at an image and trains no model", "vision_engineer"),
    _d("civil", "Civil and structural", 2, FORMULAS, "No building codes, buckling or load combinations", "civil_engineer"),
    _d("chemical", "Chemical", 2, FORMULAS, "No reactions and no compatibility checks", "chemical_engineer"),
    _d("materials", "Materials", 0, "", "No material data or selection"),
    _d("automotive", "Automotive", 2, FORMULAS, "Straight-line driving only", "vehicle_engineer"),
    _d("aerospace", "Aerospace", 0, "", "No lift, stability or flight calculations"),
    _d("energy", "Energy", 2, FORMULAS, "No simulation over time", "energy_engineer"),
]
TOOLS = {  # agent id: the tools its code can start. Ids are those of capabilities.TOOLS
    "embedded_engineer": ["platformio"],
    "mechanical_engineer": ["calculix"],
    "simulation_engineer": ["zig", "kicad", "ngspice"],
    "test_engineer": ["zig"],
}
FIXED_RULES = {"electronics_engineer", "software_engineer", "simulation_engineer", "test_engineer", "documentation_engineer", "procurement"}  # these never ask an AI model


def level(agent_id: str) -> int | None:
    """None for agents that plan, write or check, which have no engineering level of their own."""
    return next((d.level for d in DISCIPLINES if agent_id in d.agents), None)
