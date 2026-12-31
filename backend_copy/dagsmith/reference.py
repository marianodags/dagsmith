"""Designs that come with Dagsmith: each is a module with NAME, SUMMARY, NOT_COVERED, `design()` and `checks()`.

This runs their checks with the real programs, one build at a time, and keeps the records.
"""
import importlib
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from . import config, eda, spice
from .base import AgentError, Context
from .db import engine, new_id, now, session
from .safety import SafetyClass, ToolResult, audit, redact

DESIGNS = {"power-supply": "power_supply", "microfactory": "microfactory_electronics"}

# --- checks that every design shares ---


def fits(rows: list[dict]) -> tuple[bool, str, dict]:
    count = {x: sum(r["result"] == x for r in rows) for x in ("pass", "warn", "fail")}
    return not count["fail"], f"{count['pass']} fit, {count['warn']} with a warning, {count['fail']} do not fit", {}


def holds(rows: list[dict]) -> tuple[bool, str, dict]:
    broken = [f"{r['name']}: {r['detail']}" for r in rows if not r["passed"]]
    return not broken, f"{len(rows) - len(broken)} of {len(rows)} rules hold" + "".join(f". Broken: {x}" for x in broken), {"rules": rows}


def kicad_check(circuit: dict) -> Callable:
    def check(tool):
        kicad = eda.find("kicad")
        if kicad.status != "available":
            return None, "KiCad is not installed or does not start", {}
        found = eda.rule_check(tool, kicad.path, eda.schematic(circuit))
        errors = sum(v["severity"] == "error" for v in found)
        own = sum(v["type"] == "lib_symbol_issues" for v in found)  # one for each part: the drawing brings its own symbols
        return not errors, f"KiCad {kicad.version}: {errors} errors, {len(found) - errors - own} warnings, and {own} notes that Dagsmith's symbols are not in KiCad's library", {"violations": found}
    return check


def simulation_check(run: dict, judge: Callable[[dict, dict], list[dict]]) -> Callable:
    def check(tool):
        result = spice.simulate(run["netlist"], run["analysis"], [m["measure"] for m in run["measures"]], wait=120)
        rows = judge(run, result)
        bad = [r["name"] for r in rows if not r["passed"]]
        return not bad, f"Outside the limit: {', '.join(bad)}" if bad else f"ngspice {result['version']}: all {len(rows)} values are inside their limits", {"measurements": rows}
    return check


def build(made: ModuleType, tool: Callable[..., ToolResult], progress: Callable[[list[dict]], None] = lambda items: None) -> dict:
    """Run every check. A check that fails or cannot run is shown as that, and the others still run."""
    checks = made.checks()
    items = [{"id": id, "name": name, "status": "not_run", "detail": "" if check else "Made and checked on its own, not in this run" if id == "board" else "Nobody has done this yet"} for id, name, _, check in checks]
    started = time.monotonic()
    for item, (_, _, word, check) in zip(items, checks, strict=True):
        if not check:
            continue
        progress(items)
        try:
            good, detail, more = check(tool)
            item |= {"status": "not_run" if good is None else word if good else "failed", "detail": detail} | more
        except spice.Busy as e:
            item["detail"] = str(e)  # it never ran, so it stays not_run
        except (AgentError, OSError, KeyError, StopIteration) as e:
            item |= {"status": "failed", "detail": redact(str(e))[:600] or type(e).__name__}
    failed = sum(i["status"] == "failed" for i in items)
    return {"items": items, "failed": failed, "seconds": round(time.monotonic() - started, 1), "not_covered": made.NOT_COVERED}


# --- records and routes ---

router = APIRouter(prefix="/electronics/reference")
DB = Annotated[Session, Depends(session)]
_one, _files = threading.Lock(), threading.Lock()
_live = ""  # the build of this process that is running now


def _folder() -> Path:
    return config.DATA / "reference" / "builds"


def _save(record: dict) -> None:
    with _files:
        _folder().mkdir(parents=True, exist_ok=True)
        half = _folder() / f"{record['id']}.half"
        half.write_text(json.dumps(record, indent=1), "utf-8")
        half.replace(_folder() / f"{record['id']}.json")


def _run(record: dict, design: ModuleType) -> None:
    global _live
    try:
        with Session(engine) as db:
            ctx = Context(db, None, "reference", design.NAME, design.SUMMARY)
            try:
                made = build(design, ctx.tool, lambda items: _save(record | {"items": items}))
                record |= made | {"state": "done"}
            except Exception as e:  # a thread has nobody above it, so the record must say what happened
                db.rollback()
                record |= {"state": "failed", "error": redact(str(e))[:600] or type(e).__name__}
            _save(record)
            audit(db, "reference.build", SafetyClass.BUILD_OPERATION, "ok" if record["state"] == "done" and not record["failed"] else "failed", f"{design.NAME}, build {record['id']}: {record.get('failed', 'all')} checks failed")
            db.commit()
    finally:
        _live = ""
        _one.release()


def load(name: str) -> ModuleType:
    """Loaded when it is asked for: a design pulls in much that nothing else needs."""
    if name not in DESIGNS:
        raise HTTPException(404, "There is no such design")
    return importlib.import_module(f"{__package__}.{DESIGNS[name]}")


@router.get("/{name}")
def one_design(name: str) -> dict:
    return load(name).design()


@router.post("/{name}/build", status_code=202)
def start_build(name: str, db: DB) -> dict:
    global _live
    design = load(name)
    if not _one.acquire(blocking=False):
        raise HTTPException(409, "A build is running already. Wait until it is done")
    try:
        record = {"id": new_id(), "design": name, "created_at": now().isoformat().replace("+00:00", "Z"), "state": "running", "items": [], "failed": 0, "seconds": 0, "error": "", "not_covered": design.NOT_COVERED}
        _live = record["id"]
        _save(record)
        audit(db, "reference.build", SafetyClass.BUILD_OPERATION, "started", f"{design.NAME}, build {record['id']}")
        db.commit()
        threading.Thread(target=_run, args=(dict(record), design), daemon=True, name="reference-build").start()
    except BaseException:
        _live = ""
        _one.release()
        raise
    return record


@router.get("/{name}/builds")
def builds(name: str) -> list[dict]:
    """Newest first. A build that says running but belongs to no live thread was cut off when the app stopped."""
    load(name)
    with _files:
        live = _live
        rows = [json.loads(f.read_text("utf-8")) for f in _folder().glob("*.json")]
    rows = [r for r in rows if r.get("design", "power-supply") == name]  # the first records name no design
    for r in rows:
        if r["state"] == "running" and r["id"] != live:
            r |= {"state": "interrupted", "error": "The app stopped before this build was done, so it proves nothing. Start it again"}
    return sorted(rows, key=lambda r: r["created_at"], reverse=True)[:20]
