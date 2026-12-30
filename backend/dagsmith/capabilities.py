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

NGSPICE_RUN = Path(__file__).with_name("ngspice_run.py")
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
    version_pattern: str = r"(\d+\.\d+(?:\.\d+)?)"
    version_exit: int = 0  # the exit code that goes with a good version answer
    test: str = ""  # what its self-test in toolcheck.py does, in plain words


class Capability(BaseModel):
    id: str
    name: str
    area: str
    purpose: str
    status: str  # available | missing | error
    version: str = ""
    path: str = ""
    help: str = ""
    note: str = ""  # where it comes from, when it is part of another program
    test: str = ""  # what its self-test does. Empty: Dagsmith has no test for it


TOOLS = [
    Tool(id="git", name="Git", area="Software", purpose="Project revisions", exe="git", install="winget install Git.Git",
         test="Made a small repository in a temporary folder, saved one file in it and read it back"),
    Tool(id="node", name="Node.js", area="Software", purpose="Web software builds", exe="node", install="winget install OpenJS.NodeJS.LTS",
         test="Ran a one-line program that adds the numbers 1 to 100"),
    Tool(id="docker", name="Docker", area="Software", purpose="Isolated builds", exe="docker", search=["Docker/Docker/resources/bin/docker.exe", "DockerDesktop/resources/bin/docker.exe"], install="winget install Docker.DockerDesktop",
         test="Asked the Docker server for its version. No container was started and nothing was downloaded"),
    Tool(id="platformio", name="PlatformIO", area="Embedded", purpose="Firmware builds", module="platformio", install="See README: tool environment",
         test="Read its version and looked in its folder for the ESP32 platform that Dagsmith builds with. Nothing was compiled"),
    Tool(id="zig", name="Zig C++", area="Embedded", purpose="Firmware logic tests on this PC", module="ziglang", version_args=["version"], install="See README: tool environment",
         test="Compiled a tiny C++ program, ran it on this PC and read its answer"),
    Tool(id="arduino-cli", name="Arduino CLI", area="Embedded", purpose="Board detection and builds", exe="arduino-cli", version_args=["version"], install="winget install ArduinoSA.CLI",
         test="Asked which board cores are installed, with its internet access blocked. No board was looked for"),
    Tool(id="esp-idf", name="ESP-IDF", area="Embedded", purpose="Native ESP32 builds", exe="idf.py", install="Follow docs.espressif.com, ESP-IDF Get Started"),
    Tool(id="kicad", name="KiCad CLI", area="Electronics", purpose="Schematics, rule checks, PCB export", exe="kicad-cli", version_args=["version"], search=["KiCad/*/bin/kicad-cli.exe"], install="winget install KiCad.KiCad",
         test="Ran the electrical rule check on a correct schematic and on one with two power supplies on the same wire"),
    Tool(id="ngspice", name="ngspice", area="Electronics", purpose="Circuit simulation", exe="ngspice_con", search=["../Spice64/bin/ngspice_con.exe", "Spice64/bin/ngspice_con.exe", "KiCad/*/bin/ngspice.dll"],
         version_pattern=r"ngspice-(\d+(?:\.\d+)*)", install="It comes with KiCad: winget install KiCad.KiCad",
         test="Charged a capacitor through a resistor and compared the voltage with the formula"),
    Tool(id="wokwi", name="Wokwi CLI", area="Electronics", purpose="Board simulation (needs a Wokwi token)", exe="wokwi-cli", install="Follow docs.wokwi.com, Wokwi CLI"),
    Tool(id="freecad", name="FreeCAD", area="Mechanical", purpose="Mechanical CAD", exe="freecadcmd", search=["FreeCAD*/bin/freecadcmd.exe"], install="winget install FreeCAD.FreeCAD",
         test="Made a 10 x 20 x 30 mm box without a window, saved it as a STEP file, opened that and read its volume"),
    Tool(id="calculix", name="CalculiX", area="Mechanical", purpose="Strength and bending of parts", exe="ccx", version_args=["-v"], version_exit=201, search=["FreeCAD*/bin/ccx.exe"],
         install="It comes with FreeCAD: winget install FreeCAD.FreeCAD",
         test="Bent a steel cantilever, with a coarse and a fine mesh, and compared the tip with F L^3 / (3 E I)"),
    Tool(id="ros2", name="ROS 2", area="Robotics", purpose="Robot software", exe="ros2", version_args=["--help"], install="Follow docs.ros.org"),
    Tool(id="gazebo", name="Gazebo", area="Robotics", purpose="Robot simulation", exe="gz", version_args=["--versions"], install="Follow gazebosim.org/docs"),
    Tool(id="opencv", name="OpenCV", area="AI and vision", purpose="Camera and hand tracking", package="opencv-python", install="Not needed: Dagsmith sorts colours with its own code"),
    Tool(id="ollama", name="Ollama", area="AI and vision", purpose="Local AI models", exe="ollama", install="winget install Ollama.Ollama",
         test="Asked the running Ollama server for its version and its models. No model was started or downloaded"),
]


def _find(tool: Tool) -> str | None:
    if found := shutil.which(tool.exe):
        return found
    for root in (r"C:\Program Files", str(Path.home() / "AppData/Local/Programs")):
        for pattern in tool.search:
            if hits := list(Path(root).glob(pattern)):
                return str(max(hits, key=lambda p: [int(n) for n in re.findall(r"\d+", str(p))]))  # 10.0 is newer than 9.0
    return None


def check(tool: Tool) -> Capability:
    cap = Capability(**tool.model_dump(include={"id", "name", "area", "purpose", "test"}), status="missing", help=tool.install)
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
    if shared := next((n for n in ("KiCad", "FreeCAD") if tool.id != n.lower() and re.search(rf"[\\/]{n}[^\\/]*[\\/]", exe)), ""):
        cap = cap.model_copy(update={"note": f"comes with {shared}"})
    library = exe.lower().endswith(".dll")
    try:
        result = run_tool(sys.executable if library else exe, ["-I", str(NGSPICE_RUN), exe] if library else args, safety_class=SafetyClass.READ_ONLY, timeout=20)
    except OSError as e:
        return cap.model_copy(update={"status": "error", "path": exe, "help": str(e)})
    match = re.search(tool.version_pattern, result.output)
    if result.timed_out or result.exit_code != tool.version_exit:
        why = "version check timed out" if result.timed_out else result.output.strip()[-200:]
        missing = "No module named" in result.output
        return cap if missing else cap.model_copy(update={"status": "error", "path": exe, "help": why})
    if not match:
        return cap.model_copy(update={"status": "error", "path": exe, "help": "It started, but Dagsmith could not read a version from its answer, so it does not count as working"})
    return cap.model_copy(update={"status": "available", "path": exe, "version": match[1], "help": ""})


def tool_version(exe: str | Path, args: list[str]) -> str:
    """The Python tool behind a command, with its version. Any other program by its name only, because asking it would start it again."""
    if "-m" in args and Path(exe) in (TOOLS_PY, Path(sys.executable)):
        module, place = args[args.index("-m") + 1], TOOLS_PY.parents[1] / ("Lib/site-packages" if sys.platform == "win32" else f"lib/python{sys.version_info[0]}.{sys.version_info[1]}/site-packages")
        found = next(iter(importlib.metadata.distributions(name=module, path=[str(place)])), None) if Path(exe) == TOOLS_PY else None
        if found:
            return f"{module} {found.version}"
    return f"Python {platform.python_version()}" if Path(exe) == Path(sys.executable) else Path(exe).name


def discover() -> list[Capability]:
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(check, TOOLS))


def system() -> dict:
    disk = shutil.disk_usage(config.HOME)
    build = sys.getwindowsversion().build if sys.platform == "win32" else 0  # Python calls Windows 11 "10"
    return {"os": f"Windows {11 if build >= 22000 else 10} (build {build})" if build else platform.platform(), "python": platform.python_version(), "disk_free_gb": round(disk.free / 1e9, 1)}
