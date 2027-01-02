"""The electronics lab: known examples, simulations that are kept with everything that went in, and files for other programs.

A run that was refused or failed is kept as well, with its reason and without any value.
"""
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import simulation, spice
from .base import AgentError
from .db import Artifact, ElectronicsRun, EngineeringTask, Project, session
from .safety import SafetyClass, audit, redact
from .spice_examples import EXAMPLES

router = APIRouter(prefix="/electronics")
DB = Annotated[Session, Depends(session)]


class NetlistIn(BaseModel):
    netlist: str


class RunIn(NetlistIn):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    analysis: dict[str, Any]
    measures: list[dict[str, Any]] = []
    variation: dict[str, Any] | None = None
    project_id: str | None = Field(None, max_length=32)
    example: str | None = Field(None, max_length=40)
    simulator: Annotated[str, StringConstraints(pattern=r"^[a-z]{1,20}$")] = "ngspice"


class RunLine(BaseModel):
    id: str
    project_id: str | None
    name: str
    example: str | None
    at: str
    simulator: str
    version: str
    status: Literal["ran", "failed", "refused", "timed_out"]
    detail: str
    analysis: dict
    netlist_sha256: str
    measurements: list[dict]
    seconds: float


class Run(RunLine):
    netlist: str
    waveforms: dict | None
    family: dict | None
    warnings: list[str]
    assumptions: list[str]
    log: str


def _out(row, shape: type[RunLine]) -> RunLine:
    values = {k: getattr(row, k) for k in shape.model_fields}
    return shape(**values | {"at": row.at.isoformat().removesuffix("+00:00") + "Z"})


def _run(db: Session, run_id: str) -> ElectronicsRun:
    if not (found := db.get(ElectronicsRun, run_id)):
        raise HTTPException(404, "Run not found")
    return found


def _known_project(db: Session, project_id: str | None) -> None:
    if project_id and not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")


def _pump(db: Session, project_id: str) -> dict:
    """The pump switch of the newest plan. Its circuit and its research come from the same round."""
    newest = db.scalar(select(func.max(EngineeringTask.round)).where(EngineeringTask.project_id == project_id))
    made = {kind: db.scalar(select(Artifact).join(EngineeringTask, EngineeringTask.id == Artifact.task_id).where(Artifact.project_id == project_id, Artifact.type == kind, EngineeringTask.round == newest)
                            .order_by(Artifact.version.desc()).limit(1)) for kind in ("CircuitDesign", "ResearchReport")}
    if not all(made.values()):
        raise HTTPException(404, "The newest plan of this project has no circuit yet")
    try:
        text, assumptions = simulation.spice(made["CircuitDesign"].content, made["ResearchReport"].content)
    except AgentError as e:
        raise HTTPException(404, str(e)) from e
    # The analysis and the measures of the project's own simulation, as data instead of commands.
    netlist = "\n".join(line for line in text.splitlines() if not line.startswith((".tran", ".print", ".meas"))) + "\n"
    return {"name": "Pump switch", "netlist": netlist, "analysis": {"kind": "tran", "step": 5e-5, "stop": 1e-2, "start": 0, "max_step": 5e-7},
            "measures": [{"kind": "max", "signal": "v(low)", "name": "Highest voltage across the transistor"}, {"kind": "at", "signal": "v(low)", "name": "Voltage across the transistor when on", "at": 5.9e-3},
                         {"kind": "max", "signal": "i(vpin)", "name": "Highest current out of the pin"}, {"kind": "min", "signal": "i(vpin)", "name": "Highest current into the pin"}],
            "assumptions": [f"{a['name']}: {a['value']} {a['unit']}".strip() for a in assumptions]}


@router.get("/examples")
def examples() -> list[dict]:
    return EXAMPLES


@router.post("/parse")
def parse(body: NetlistIn) -> dict:
    try:
        return spice.parse(body.netlist)
    except spice.Refused as e:
        raise HTTPException(422, str(e)) from e


@router.post("/runs", status_code=201)
def run(body: RunIn, db: DB) -> Run:
    return execute_run(body, db)


def execute_run(body: RunIn, db: Session, source_assumptions: tuple[str, ...] = ()) -> Run:
    _known_project(db, body.project_id)
    example = next((e for e in EXAMPLES if e["id"] == body.example), None)
    if body.example and not example:
        raise HTTPException(422, "There is no example with this name")
    extra = []
    if body.project_id:
        try:
            pump = _pump(db, body.project_id)
            extra = pump["assumptions"] if pump["netlist"] == body.netlist.replace("\r\n", "\n") else []
        except HTTPException:
            pass  # a run may belong to a project without a circuit
    db.rollback()  # a simulation can take minutes, so no transaction stays open
    try:
        made = spice.simulate(body.netlist, body.analysis, body.measures, body.variation, body.simulator)
    except spice.Busy as e:
        raise HTTPException(409, str(e)) from e
    if example and example["netlist"] != body.netlist.replace("\r\n", "\n"):
        example, made["warnings"] = None, [*made["warnings"], "The netlist is not the one of the example any more, so the formula of the example may not fit"]
    made["assumptions"] += [*source_assumptions, *(example["assumptions"] if example and made["status"] == "ran" else []), *(extra if made["status"] == "ran" else [])]
    if len(made["netlist"]) > spice.MAX_BYTES:
        made["netlist"] = made["netlist"][:spice.MAX_BYTES]
        made["warnings"].append("Only the start of this netlist is kept. The hash is of all of it")
    row = ElectronicsRun(name=body.name, project_id=body.project_id, example=example and example["id"], **made)
    db.add(row)
    audit(db, "electronics.run", SafetyClass.SIMULATION, {"ran": "ok", "refused": "refused"}.get(made["status"], "failed"),
          f"{body.name}: {made['analysis'].get('kind', 'no analysis')}, {made['simulator']} {made['version']}, {made['status']}. {made['detail']}", body.project_id)
    db.commit()
    return _out(row, Run)


@router.get("/runs")
def runs(db: DB, project_id: str | None = None, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[RunLine]:
    query = select(*(getattr(ElectronicsRun, k) for k in RunLine.model_fields)).order_by(ElectronicsRun.at.desc()).limit(limit)
    return [_out(row, RunLine) for row in db.execute(query.where(ElectronicsRun.project_id == project_id) if project_id else query)]


@router.get("/runs/{run_id}")
def one_run(run_id: str, db: DB) -> Run:
    return _out(_run(db, run_id), Run)


class Pair(BaseModel):
    a: str
    b: str


@router.post("/compare")
def compare(body: Pair, db: DB) -> dict:
    a, b = _run(db, body.a), _run(db, body.b)
    values = [{m["name"]: m for m in run.measurements} for run in (a, b)]
    rows = []
    for name in dict.fromkeys([*values[0], *values[1]]):
        one, two = (v.get(name) for v in values)
        x, y = one and one["value"], two and two["value"]
        if one and two and one["unit"] != two["unit"]:
            continue
        rows.append({"name": name, "unit": (one or two)["unit"], "a": x, "b": y, "difference_percent": None if x is None or y is None or x == 0 else 100 * (y - x) / abs(x)})
    same_netlist, same_simulator = a.netlist_sha256 == b.netlist_sha256, a.simulator == b.simulator
    notes = ["When two runs or two simulators agree, that is no proof of the real circuit. Both use the same simplified models of the parts"]
    if same_simulator:
        notes.append(f"Both runs used {a.simulator}, so one does not check the other")
        if a.version != b.version:
            notes.append(f"The versions differ: {a.version or 'not known'} and {b.version or 'not known'}")
    if not same_netlist:
        notes.append("The netlists differ, so a difference can come from the circuit")
    if a.analysis != b.analysis:
        notes.append("The analyses differ, so a difference can come from their settings")
    notes += [f"{run.name} has no result: {run.status.replace('_', ' ')}. {run.detail}" for run in (a, b) if run.status != "ran"]
    if len(rows) < len({*values[0], *values[1]}):
        notes.append("Measures with one name but different units are left out")
    return {"rows": rows, "same_netlist": same_netlist, "same_simulator": same_simulator, "notes": notes}


@router.get("/projects/{project_id}/pump-switch")
def pump_switch(project_id: str, db: DB) -> dict:
    _known_project(db, project_id)
    return _pump(db, project_id)


class ExportIn(NetlistIn):
    format: Literal["spice", "ltspice", "bom_csv"]


@router.post("/export")
def export(body: ExportIn) -> dict:
    try:
        return spice.export(body.netlist, body.format)
    except spice.Refused as e:
        raise HTTPException(422, redact(str(e))) from e
