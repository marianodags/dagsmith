"""Finds the engineering tools that are really on this computer, and says what is missing."""
import importlib.metadata
import platform
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pydantic import BaseModel

from . import config
from .safety import SafetyClass, run_tool

TOOLS_PY = config.REPO / ".venv-tools" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


class Tool(BaseModel):
    id: str
    name: str
    area: str
    purpose: str
    install: str
    exe: str = ""
    version_args: list[str] = ["--version"]
    search: list[str] = []  # globs under Program Files, for apps that do not join PATH
    module: str = ""  # run as "python -m <module>" from .venv-tools
    package: str = ""  # a Python package in Dagsmith's own environment


class Capability(BaseModel):
    id: str
    name: str
    area: str
    purpose: str
    status: str  # available | missing | error
    version: str = ""
    path: str = ""
    help: str = ""


TOOLS = [
    Tool(id="git", name="Git", area="Software", purpose="Project revisions", exe="git", install="winget install Git.Git"),
    Tool(id="node", name="Node.js", area="Software", purpose="Web software builds", exe="node", install="winget install OpenJS.NodeJS.LTS"),
    Tool(id="docker", name="Docker", area="Software", purpose="Isolated builds", exe="docker", install="winget install Docker.DockerDesktop"),
    Tool(id="platformio", name="PlatformIO", area="Embedded", purpose="Firmware builds", module="platformio", install="See README: tool environment"),
    Tool(id="zig", name="Zig C++", area="Embedded", purpose="Firmware logic tests on this PC", module="ziglang", version_args=["version"], install="See README: tool environment"),
    Tool(id="arduino-cli", name="Arduino CLI", area="Embedded", purpose="Board detection and builds", exe="arduino-cli", version_args=["version"], install="winget install ArduinoSA.CLI"),
    Tool(id="esp-idf", name="ESP-IDF", area="Embedded", purpose="Native ESP32 builds", exe="idf.py", install="Follow docs.espressif.com, ESP-IDF Get Started"),
    Tool(id="kicad", name="KiCad CLI", area="Electronics", purpose="Schematics, rule checks, PCB export", exe="kicad-cli", version_args=["version"], search=["KiCad/*/bin/kicad-cli.exe"], install="winget install KiCad.KiCad"),
    Tool(id="ngspice", name="ngspice", area="Electronics", purpose="Circuit simulation", exe="ngspice_con", search=["../Spice64/bin/ngspice_con.exe", "Spice64/bin/ngspice_con.exe"], install="Download from ngspice.sourceforge.io"),
    Tool(id="wokwi", name="Wokwi CLI", area="Electronics", purpose="Board simulation (needs a Wokwi token)", exe="wokwi-cli", install="Follow docs.wokwi.com, Wokwi CLI"),
    Tool(id="freecad", name="FreeCAD", area="Mechanical", purpose="Mechanical CAD", exe="freecadcmd", search=["FreeCAD*/bin/freecadcmd.exe"], install="winget install FreeCAD.FreeCAD"),
    Tool(id="ros2", name="ROS 2", area="Robotics", purpose="Robot software", exe="ros2", version_args=["--help"], install="Follow docs.ros.org"),
    Tool(id="gazebo", name="Gazebo", area="Robotics", purpose="Robot simulation", exe="gz", version_args=["--versions"], install="Follow gazebosim.org/docs"),
    Tool(id="opencv", name="OpenCV", area="AI and vision", purpose="Camera and hand tracking", package="opencv-python", install="Added with the vision agent in a later phase"),
    Tool(id="ollama", name="Ollama", area="AI and vision", purpose="Local AI models", exe="ollama", install="winget install Ollama.Ollama"),
]


def _find(tool: Tool) -> str | None:
    if found := shutil.which(tool.exe):
        return found
    for root in (r"C:\Program Files", str(Path.home() / "AppData/Local/Programs")):
        for pattern in tool.search:
            if hits := sorted(Path(root).glob(pattern)):
                return str(hits[-1])
    return None


def check(tool: Tool) -> Capability:
    cap = Capability(**tool.model_dump(include={"id", "name", "area", "purpose"}), status="missing", help=tool.install)
    if tool.package:
        try:
            return cap.model_copy(update={"status": "available", "version": importlib.metadata.version(tool.package), "help": ""})
        except importlib.metadata.PackageNotFoundError:
            return cap
    if tool.module:
        exe, args = (str(TOOLS_PY) if TOOLS_PY.exists() else None), ["-m", tool.module, *tool.version_args]
    else:
        exe, args = _find(tool), tool.version_args
    if not exe:
        return cap
    try:
        result = run_tool(exe, args, safety_class=SafetyClass.READ_ONLY, timeout=20)
    except OSError as e:
        return cap.model_copy(update={"status": "error", "path": exe, "help": str(e)})
    if not result.ok:
        why = "version check timed out" if result.timed_out else result.output.strip()[-200:]
        missing = "No module named" in result.output
        return cap if missing else cap.model_copy(update={"status": "error", "path": exe, "help": why})
    match = re.search(r"\d+\.\d+(?:\.\d+)?", result.output)
    return cap.model_copy(update={"status": "available", "path": exe, "version": match[0] if match else "", "help": ""})


def discover() -> list[Capability]:
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(check, TOOLS))


def system() -> dict:
    disk = shutil.disk_usage(config.HOME)
    build = sys.getwindowsversion().build if sys.platform == "win32" else 0  # Python calls Windows 11 "10"
    return {"os": f"Windows {11 if build >= 22000 else 10} (build {build})" if build else platform.platform(), "python": platform.python_version(), "disk_free_gb": round(disk.free / 1e9, 1)}
