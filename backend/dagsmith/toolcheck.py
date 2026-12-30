"""Self-tests: one small, fixed job per engineering tool with a known answer, so "installed" can become "works on this computer".

A test uses a temporary folder, touches no project and no board, and downloads nothing.
"""
import json
import re
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import calculix, capabilities, eda, simulation
from .base import AgentError
from .db import ToolCheck, session
from .firmware import PLATFORM
from .safety import NotAuthorized, SafetyClass, ToolResult, audit, redact, run_tool

OLLAMA = "http://127.0.0.1:11434"
NOWHERE = "http://127.0.0.1:9"  # as a proxy: nothing listens there, so no download can work

router = APIRouter()
_running: set[str] = set()
_lock = threading.Lock()


def _tool(what: str, exe: str | Path, args: list[str], safety_class: SafetyClass, timeout: float, **options) -> ToolResult:
    """Like Context.tool, for work that belongs to no project."""
    return run_tool(exe, args, safety_class=safety_class, timeout=timeout, **options)


def _run(what: str, exe: str | Path, args: list[str], safety_class: SafetyClass, timeout: float, **options) -> str:
    ran = _tool(what, exe, args, safety_class, timeout, **options)
    if not ran.ok:
        raise AgentError(f"{what} {f'took over {timeout:g} seconds' if ran.timed_out else f'failed with exit code {ran.exit_code}'}. {ran.output.strip()[-400:]}")
    return ran.output


def _want(good: bool, problem: str) -> None:
    if not good:
        raise AgentError(problem)


# --- the tests: each gets the tool's path and an empty folder, and returns what it found. Any problem is an AgentError ---

def _git(exe: str, folder: Path) -> str:
    none = folder / "none"  # your own Git settings, hooks and signing stay out of it
    env = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(none), "GIT_TERMINAL_PROMPT": "0"}
    git = lambda *args: _run(f"git {args[0]}", exe, ["-c", "user.name=Dagsmith", "-c", "user.email=dagsmith@localhost", *args], SafetyClass.SOFTWARE_EXECUTION, 30, cwd=folder, env=env)
    (folder / "note.txt").write_text("hello from the self-test\n", "utf-8", newline="\n")
    for args in (["init", "-q"], ["add", "note.txt"], ["commit", "-q", "-m", "Self-test"]):
        git(*args)
    _want(git("show", "HEAD:note.txt") == "hello from the self-test\n", "The saved file did not read back the same")
    return "The saved file read back the same"


def _node(exe: str, folder: Path) -> str:
    out = _run("The program", exe, ["-e", "let s=0; for (let i=1;i<=100;i++) s+=i; console.log(s)"], SafetyClass.SOFTWARE_EXECUTION, 30, cwd=folder).strip()
    _want(out == "5050", f"It answered {out[:200]!r}, not 5050")
    return "It answered 5050, as expected"


def _docker(exe: str, folder: Path) -> str:
    try:
        out = _run("Docker", exe, ["version", "--format", "server {{.Server.Version}} on {{.Server.Os}}"], SafetyClass.READ_ONLY, 30, cwd=folder)
    except AgentError as e:
        raise AgentError(f"The Docker server did not answer. Start Docker Desktop, then try again. {e}") from e
    _want(bool(found := re.search(r"server (\d+\.\S+) on (\w+)", out)), f"The answer had no server version: {out.strip()[:200]}")
    return f"The Docker server answered: version {found[1]}, for {found[2]} containers"


def _platformio(exe: str, folder: Path) -> str:
    # Its version was just read. The platform is looked up in its folder, because safety.py allows no other PlatformIO call here.
    name, _, wanted = PLATFORM.partition("@")
    made = [json.loads(f.read_text("utf-8")) for f in Path.home().glob(".platformio/platforms/*/platform.json")]
    found = [str(p["version"]) for p in made if p["name"] == name]
    _want(wanted in found, f"Dagsmith builds with {PLATFORM}. Found: {', '.join(found) or 'no ESP32 platform'}. The first firmware build downloads it")
    return f"The ESP32 platform {PLATFORM} is installed. A build was not tried"


def _zig(exe: str, folder: Path) -> str:
    (folder / "sum.cpp").write_text("#include <cstdio>\n#include <vector>\nint main() { int s = 0; for (int x : std::vector<int>{1, 2, 39}) s += x; std::printf(\"sum=%d\\n\", s); }\n", "utf-8")
    made = folder / "sum.exe"
    _run("Compiling", exe, ["-I", "-m", "ziglang", "c++", "-std=c++17", "-O1", "sum.cpp", "-o", str(made)], SafetyClass.BUILD_OPERATION, 600, cwd=folder)
    out = _run("The compiled program", made, [], SafetyClass.SOFTWARE_EXECUTION, 30, cwd=folder).strip()
    _want(out == "sum=42", f"The program answered {out[:200]!r}, not sum=42")
    return "The program compiled, ran and answered sum=42, as expected"


def _arduino(exe: str, folder: Path) -> str:
    # Its first start downloads tools without asking. With this proxy it cannot.
    out = _run("Arduino CLI", exe, ["core", "list", "--json"], SafetyClass.READ_ONLY, 60, cwd=folder, env={"ARDUINO_NETWORK_PROXY": NOWHERE})
    answer = json.loads(out[out.index("{"):])
    _want(not answer.get("warnings"), "It starts, but its first-time setup is not done. That downloads files, so Dagsmith does not do it. Run: arduino-cli core update-index")
    cores = [f"{p['id']} {p.get('installed_version', '')}".strip() for p in answer["platforms"]]
    return f"Installed board cores: {', '.join(cores)}. Nothing was compiled" if cores else "It answers. No board core is installed, so it cannot build for any board yet"


def _kicad(exe: str, folder: Path) -> str:
    supply = lambda ref: {"ref": ref, "kind": "supply", "name": "5 V supply", "pins": {"+": "+5V", "-": "GND"}}
    good = [supply("PS1"), {"ref": "R1", "kind": "resistor", "name": "1 k resistor", "pins": {"1": "+5V", "2": "GND"}}]
    errors = [[v["text"] for v in eda.rule_check(_tool, exe, eda.schematic({"components": parts})) if v["severity"] == "error"] for parts in (good, [*good, supply("PS2")])]
    _want(not errors[0], f"The correct schematic was refused: {'; '.join(errors[0])}")
    _want(bool(errors[1]), "The wrong schematic was not noticed")
    return f"The correct schematic had 0 errors. The wrong one had {len(errors[1])}: {errors[1][0]}"


def _ngspice(exe: str, folder: Path) -> str:
    text = "* RC circuit\nV1 in 0 PULSE(0 5 0 1n 1n 1 2)\nR1 in out 1k\nC1 out 0 1u IC=0\n.tran 5u 2m 0 1u UIC\n.meas tran v_tau FIND v(out) AT=1m\n.end\n"
    found, expected = simulation.parse_spice(simulation.run_spice(_tool, exe, text, "rc_check"), ["v_tau"])["v_tau"], 5 * (1 - 2.718281828459045 ** -1)
    _want(abs(found / expected - 1) < 0.005, f"After 1 ms it gave {found:.4f} V, but the formula gives {expected:.4f} V")
    return f"1 kohm and 1 uF on 5 V, after 1 ms: {found:.4f} V simulated, {expected:.4f} V by formula. Allowed difference 0.5%"


LENGTH, SIDE, YOUNG, FORCE = 100.0, 10.0, 210_000.0, 100.0  # mm, mm, N/mm2, N


def _calculix(exe: str, folder: Path) -> str:
    expected = FORCE * LENGTH ** 3 / (3 * YOUNG * SIDE ** 4 / 12)
    tips = {}
    for name, nx, n in (("coarse", 4, 1), ("fine", 80, 8)):
        tips[name] = calculix.tip(_tool, exe, folder, name, calculix.beam((nx, n, n), (LENGTH, SIDE, SIDE), YOUNG, FORCE, "C3D8"))
    off = {name: 100 * (tip / expected - 1) for name, tip in tips.items()}
    _want(abs(off["fine"]) < 2, f"The fine mesh bends {tips['fine']:.4f} mm, but the formula gives {expected:.4f} mm")
    return (f"The formula gives {expected:.4f} mm. The fine mesh (80 x 8 x 8 bricks) gave {tips['fine']:.4f} mm, {off['fine']:+.1f}%, allowed 2%. "
            f"The coarse mesh (4 x 1 x 1) gave {tips['coarse']:.4f} mm, {off['coarse']:+.0f}%: too few bricks look far too stiff")


def _freecad(exe: str, folder: Path) -> str:
    (folder / "box.py").write_text("import Part\nPart.makeBox(10, 20, 30).exportStep('box.step')\nshape = Part.read('box.step')\n"
                                   "print('VOLUME=%.6f VALID=%s' % (shape.Volume, shape.isValid()), flush=True)\n", "utf-8")
    out = _run("FreeCAD", exe, ["--user-cfg", "user.cfg", "--system-cfg", "system.cfg", "box.py"], SafetyClass.SOFTWARE_EXECUTION, 120, cwd=folder)
    _want(bool(found := re.search(r"VOLUME=(\S+) VALID=True", out)), f"FreeCAD gave no volume: {out.strip()[-300:]}")
    _want(abs(float(found[1]) - 6000) < 0.01, f"The volume was {found[1]} mm3, not 6000")
    return f"The box read back with {float(found[1]):.2f} mm3, as expected (6000)"


def _ollama(exe: str, folder: Path) -> str:
    try:
        version, models = (httpx.get(f"{OLLAMA}/api/{x}", timeout=5, trust_env=False).raise_for_status().json()[key] for x, key in (("version", "version"), ("tags", "models")))
    except httpx.HTTPError as e:
        raise AgentError(f"The program is installed, but its server did not answer at {OLLAMA}. Start Ollama, then try again") from e
    return f"The server answered: version {version}, {len(models)} models: {', '.join(str(m['name']) for m in models)[:300] or 'none yet'}"


TESTS: dict[str, Callable[[str, Path], str]] = {  # the ids of the tools whose Tool.test says what happens
    "git": _git, "node": _node, "docker": _docker, "platformio": _platformio, "zig": _zig, "arduino-cli": _arduino, "kicad": _kicad,
    "ngspice": _ngspice, "calculix": _calculix, "freecad": _freecad, "ollama": _ollama}


def check(tool: capabilities.Tool, found: capabilities.Capability) -> ToolCheck:
    """Run one test. Whatever goes wrong becomes a failed check with its reason, never a missing one."""
    ok, what = False, tool.test
    if found.status != "available":
        what, detail = "Tried to read its version. The test was not run", found.help
    else:
        try:
            with tempfile.TemporaryDirectory(prefix="dagsmith-check-", ignore_cleanup_errors=True) as temp:
                detail = TESTS[tool.id](found.path, Path(temp))
            ok = True
        except (AgentError, NotAuthorized, OSError) as e:
            detail = str(e)
        except (ValueError, KeyError, TypeError) as e:
            detail = f"Its answer could not be read: {type(e).__name__}"
    return ToolCheck(tool=tool.id, ok=ok, version=found.version, what=what, detail=redact(detail)[:1000])


class ToolCheckOut(BaseModel):
    tool: str  # an id from /capabilities
    at: str
    ok: bool
    version: str
    what: str
    detail: str


def _out(c: ToolCheck) -> ToolCheckOut:
    return ToolCheckOut(tool=c.tool, at=c.at.isoformat().removesuffix("+00:00") + "Z", ok=c.ok, version=c.version, what=c.what, detail=c.detail)


@router.get("/tool-checks")
def tool_checks(db: Annotated[Session, Depends(session)]) -> list[ToolCheckOut]:
    """The newest check of each tool."""
    return [_out(c) for c in db.scalars(select(ToolCheck).where(ToolCheck.id.in_(select(func.max(ToolCheck.id)).group_by(ToolCheck.tool))).order_by(ToolCheck.tool))]


@router.post("/tools/{tool_id}/check")
def run_check(tool_id: str, db: Annotated[Session, Depends(session)]) -> ToolCheckOut:
    if not (tool := next((t for t in capabilities.TOOLS if t.id == tool_id), None)):
        raise HTTPException(404, "Tool not found")
    with _lock:
        if tool_id in _running:
            raise HTTPException(409, f"{tool.name} is being tested right now")
        _running.add(tool_id)
    try:
        found = capabilities.check(tool)
        if found.status == "missing":
            raise HTTPException(409, f"{tool.name} is not installed. {found.help}")
        if tool_id not in TESTS:
            raise HTTPException(409, f"Dagsmith has no self-test for {tool.name} yet")
        done = check(tool, found)
        db.add(done)
        audit(db, "tool.check", SafetyClass.SOFTWARE_EXECUTION, "ok" if done.ok else "failed", f"{tool.name} {done.version}: {done.detail}")
        db.commit()
        return _out(done)
    finally:
        with _lock:
            _running.discard(tool_id)
