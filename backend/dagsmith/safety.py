"""Operation classes, audit log and the only way Dagsmith starts another program.

Rules live here, not in prompts: a model can ask for a tool, never for a command line.
"""
import os
import re
import stat
import subprocess
import threading
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy.orm import Session

from .db import AuditLog


class SafetyClass(StrEnum):
    READ_ONLY = "READ_ONLY"
    RESEARCH = "RESEARCH"
    SOFTWARE_EXECUTION = "SOFTWARE_EXECUTION"
    FILE_MODIFICATION = "FILE_MODIFICATION"
    BUILD_OPERATION = "BUILD_OPERATION"
    SIMULATION = "SIMULATION"
    HARDWARE_INSPECTION = "HARDWARE_INSPECTION"
    PHYSICAL_ACTUATION = "PHYSICAL_ACTUATION"
    POWER_CONTROL = "POWER_CONTROL"
    HIGH_RISK_OPERATION = "HIGH_RISK_OPERATION"


NEEDS_APPROVAL = {SafetyClass.PHYSICAL_ACTUATION, SafetyClass.POWER_CONTROL, SafetyClass.HIGH_RISK_OPERATION}
OUTPUT_LIMIT = 200_000
# Child programs get only what they need to start. API keys never reach them.
SAFE_ENV = {"PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "HOME", "USERPROFILE",
            "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "LANG"}
_SECRET = re.compile(r"(?i)(\b(?:AIza[\w-]{20,}|(?:gsk|hf|gh[pousr]|github_pat)_\w{8,}|(?:xai|freellmapi)-[\w-]{8,}|AKIA[A-Z0-9]{12,})"
                     r"|(?:api[ _-]?key|token|password|secret)\s+is\s+[\"']?(?=[^\s\"']*\d)[^\s\"']{6,}|sk-[\w-]{8,}|bearer\s+[\w.~+/=-]{8,}|(?:api[ _-]?key|token|password|secret)[\"']?\s*[:=]\s*[\"']?[^\s\"',}]{4,})")


class NotAuthorized(Exception):
    pass


class ToolResult(BaseModel):
    exit_code: int | None
    output: str
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


def is_link(path: str) -> bool:
    """Also true for a Windows junction. Cloud placeholders are reparse points too, but they are your real files."""
    info = os.lstat(path)
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT


def redact(text: str) -> str:
    return _SECRET.sub("[redacted]", text)


def authorize(safety_class: SafetyClass, command: list[str] | None = None, approval: object = None) -> None:
    """Physical work needs a used-up approval for exactly this command. Power control and high risk stay refused."""
    if safety_class in NEEDS_APPROVAL:
        from . import approvals  # it imports this module
        if not approvals.redeem(approval, safety_class, command or []):
            raise NotAuthorized(f"{safety_class} needs a person's approval for exactly this action")


def audit(db: Session, action: str, safety_class: SafetyClass, outcome: str, detail: str = "", project_id: str | None = None):
    db.add(AuditLog(action=action, safety_class=safety_class, outcome=outcome, detail=redact(detail)[:4000], project_id=project_id))


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    proc.kill()


def run_tool(exe: str | Path, args: list[str], *, safety_class: SafetyClass, cwd: Path | None = None, timeout: float = 30,
             env: dict[str, str] | None = None, approval: object = None) -> ToolResult:
    """Run a program chosen by adapter code. No shell, clean environment, time and output limits."""
    authorize(safety_class, [str(exe), *args], approval)
    env = {k: v for k, v in os.environ.items() if k.upper() in SAFE_ENV} | (env or {})
    proc = subprocess.Popen([str(exe), *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    timed_out = threading.Event()

    def stop():
        timed_out.set()
        _kill_tree(proc)

    timer = threading.Timer(timeout, stop)
    timer.start()
    kept = bytearray()
    try:
        # Keep draining past the limit so a chatty program cannot block on a full pipe or fill memory.
        while chunk := proc.stdout.read(65536):
            kept += chunk[: OUTPUT_LIMIT - len(kept)]
        proc.wait()
    finally:
        timer.cancel()
        proc.stdout.close()
    return ToolResult(exit_code=proc.returncode, output=redact(kept.decode("utf-8", "replace")), timed_out=timed_out.is_set())
