"""Operation classes, audit log and the only way Dagsmith starts another program.

Rules live here, not in prompts: a model can ask for a tool, never for a command line.
"""
import ctypes
import os
import re
import signal
import stat
import subprocess
import threading
import time
from contextlib import contextmanager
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
MEMORY_LIMIT = 4 * 1024**3  # for one program and everything it starts, together
PROCESS_LIMIT = 256  # a firmware build starts many small programs side by side
# Child programs get only what they need to start. API keys never reach them.
SAFE_ENV = {"PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "HOME", "USERPROFILE",
            "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "LANG"}
# Keys whose own shape gives them away. "sk-" needs a non-letter before it, or risk-assessment and task-management would lose their end.
_KEY = r"(?:\b(?:AIza[\w-]{20,}|(?:gsk|hf|gh[pousr]|github_pat|npm)_\w{8,}|(?:xai|freellmapi|glpat|xox[baprs])-[\w-]{8,}|AKIA[A-Z0-9]{12,})|(?<![a-z])sk-[\w-]{8,}|\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----|https?://[^/\s:@]+:[^/\s@]+@[^\s]+)"
_SECRET = re.compile(rf"(?i)({_KEY}"
                     r"|(?:api[ _-]?key|token|password|secret)\s+is\s+[\"']?(?=[^\s\"']*\d)[^\s\"']{6,}|bearer\s+[\w.~+/=-]{8,}|(?:api[ _-]?key|token|password|secret)[\"']?\s*[:=]\s*[\"']?[^\s\"',}]{4,})")

_SECRET_NAME = re.compile("KEY|TOKEN|SECRET|PASSWORD", re.I)
_INVISIBLE = re.compile("[\\u061c\\u200b\\u200e\\u200f\\u202a-\\u202e\\u2060\\u2066-\\u2069\\U000e0000-\\U000e007f]")  # zero-width, bidi and Unicode tag controls; keep ZWJ/ZWNJ
# What touches a board: the ESP flash tools, a serial terminal, inline code that opens a port, an upload target, or a port name.
_BOARD = re.compile(r"""(?isx) (?:-\w*?m)? (?:.*[\\/])? (?:esptool|espefuse|esp_rfc2217_server|pyserial-\w+) (?:\.(?:exe|py|cmd|bat|__main__))?
                        | (?:-\w*?m)? serial (?:\.tools[.\w]*)?
                        | .*\b(?:import\b[^\n]*\bserial|from\s+serial)\b.*
                        | (?:-t|--target=|:)? (?:upload\w*|monitor|(?:write|erase)[-_]flash)
                        | (?:-\w+|--[\w-]+=)? (?:(?:\\\\[.?]\\)?COM\d+:? | /dev/(?:tty(?:USB|ACM)|cu\.).*)""")
_PIO = re.compile(r"(?i)(?:-\w*?m)?(?:.*[\\/])?(?:pio|platformio)(?:\.(?:exe|py|cmd|bat|__main__))?")
# PlatformIO can load firmware in many ways, so only these calls count as harmless.
_PIO_SAFE = {("--version",): set(SafetyClass), ("run",): {SafetyClass.BUILD_OPERATION}, ("device", "list", "--json-output"): {SafetyClass.HARDWARE_INSPECTION}}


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
    """Also hides the exact values of keys this process was started with."""
    for value in sorted({v for k, v in os.environ.items() if len(v) >= 8 and _SECRET_NAME.search(k)}, key=len, reverse=True):
        text = text.replace(value, "[redacted]")
    return _SECRET.sub("[redacted]", text)


def without_key(text: str) -> str:
    """For text kept in the database, files and Git, where a hidden character or key would stay for ever."""
    if _INVISIBLE.search(text):
        raise ValueError("This text holds an invisible formatting character. Remove it so the text can be reviewed clearly")
    if re.search(rf"(?i){_KEY}", text):
        raise ValueError("This text holds what looks like a key. Take it out: keys belong in Settings, where the Windows keychain keeps them")
    return text


def touches_board(command: list[str], safety_class: SafetyClass) -> bool:
    pio = next((i for i, word in enumerate(command) if _PIO.fullmatch(word)), None)
    if pio is not None and safety_class not in _PIO_SAFE.get(tuple(command[pio + 1:]), ()):
        return True
    return any(_BOARD.fullmatch(word) for word in command)


def authorize(safety_class: SafetyClass, command: list[str] | None = None, approval: object = None) -> None:
    """Physical work needs a used-up approval for exactly this command. Power control and high risk stay refused."""
    if not isinstance(safety_class, SafetyClass):
        raise NotAuthorized("An unknown safety class allows nothing")
    if safety_class not in NEEDS_APPROVAL and touches_board(command or [], safety_class):
        raise NotAuthorized(f"This looks like work on a board, so it cannot run as {safety_class}")
    if safety_class in NEEDS_APPROVAL:
        from . import approvals  # it imports this module
        if not approvals.redeem(approval, safety_class, command or []):
            raise NotAuthorized(f"{safety_class} needs a person's approval for exactly this action")


def audit(db: Session, action: str, safety_class: SafetyClass, outcome: str, detail: str = "", project_id: str | None = None):
    db.add(AuditLog(action=action, safety_class=safety_class, outcome=outcome, detail=redact(detail)[:4000], project_id=project_id))


class _Limits(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION"""
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", ctypes.c_uint32), ("min_set", ctypes.c_size_t), ("max_set", ctypes.c_size_t),
                ("processes", ctypes.c_uint32), ("affinity", ctypes.c_size_t), ("priority", ctypes.c_uint32), ("scheduling", ctypes.c_uint32), ("io", ctypes.c_uint64 * 6),
                ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


@contextmanager
def _contained(command: list[str], **options):
    """Start a program in a box that ends with it: when this is left, nothing it started is still alive.

    Windows: a job object with a memory and a process limit. The program is put in while it is still frozen, so nothing can get out first.
    """
    if os.name != "nt":
        proc = subprocess.Popen(command, start_new_session=True, **options)
        try:
            yield proc
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):  # macOS says "not permitted" when only dead ones are left
                pass
            proc.wait()
        return
    k32, handle = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.c_void_p
    k32.CreateJobObjectW.restype = handle
    job, proc = handle(k32.CreateJobObjectW(None, None)), None
    if not job:  # an empty handle would mean the job Dagsmith itself is in
        raise OSError(f"Windows could not limit the program, so it was not started (error {ctypes.get_last_error()})")
    try:
        # KILL_ON_JOB_CLOSE | JOB_MEMORY | ACTIVE_PROCESS, so it also ends if Dagsmith itself dies
        limits = _Limits(flags=0x2000 | 0x200 | 0x8, processes=PROCESS_LIMIT, job_memory=MEMORY_LIMIT)
        if not k32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise OSError(f"Windows could not limit the program, so it was not started (error {ctypes.get_last_error()})")
        proc = subprocess.Popen(command, creationflags=subprocess.CREATE_NO_WINDOW | 0x4, **options)  # 0x4: CREATE_SUSPENDED
        if not k32.AssignProcessToJobObject(job, handle(int(proc._handle))) or ctypes.WinDLL("ntdll").NtResumeProcess(handle(int(proc._handle))):
            raise OSError(f"Windows could not limit the program, so it did not run (error {ctypes.get_last_error()})")
        yield proc
    finally:
        if proc:
            proc.kill()  # for one that never got into the job
        k32.TerminateJobObject(job, 1)
        use, end = (ctypes.c_uint32 * 12)(), time.monotonic() + 5  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION, number 10 is how many are alive
        while k32.QueryInformationJobObject(job, 1, use, ctypes.sizeof(use), None) and use[10] and time.monotonic() < end:
            time.sleep(0.01)
        k32.CloseHandle(job)
        if proc:
            proc.wait()


def run_tool(exe: str | Path, args: list[str], *, safety_class: SafetyClass, cwd: Path | None = None, timeout: float = 30,
             env: dict[str, str] | None = None, approval: object = None) -> ToolResult:
    """Run a program chosen by adapter code. No shell, clean environment, limits on time, output, memory and processes."""
    authorize(safety_class, [str(exe), *args], approval)
    env = {k: v for k, v in os.environ.items() if k.upper() in SAFE_ENV} | (env or {})
    kept, timed_out = bytearray(), False

    def drain():
        # Keep draining past the limit so a chatty program cannot block on a full pipe or fill memory.
        with proc.stdout:
            while chunk := proc.stdout.read1(65536):
                kept.extend(chunk[: OUTPUT_LIMIT - len(kept)])

    with _contained([str(exe), *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        try:
            proc.wait(timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
    reader.join(5)  # everything that could write is dead, so this only collects what is left in the pipe
    return ToolResult(exit_code=proc.returncode, output=redact(bytes(kept).decode("utf-8", "replace")), timed_out=timed_out)
