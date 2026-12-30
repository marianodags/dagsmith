"""Embedded Engineer: sets up the tested firmware base for this circuit and compiles it with PlatformIO.

The model chooses watering limits only, inside hard bounds. It writes no code. Nothing here can load firmware onto a board.
"""
import hashlib
import re
import shutil
import threading
import time
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

from . import config
from .base import HONESTY, AgentError, Context, Result, Text
from .capabilities import TOOLS_PY
from .registry import SORTER
from .safety import SafetyClass

BASE = Path(__file__).parent / "firmware_base"
TEMPLATE = ["include/control.h", "src/main.cpp", "test/test_control.cpp"]
PLATFORM, LIBRARIES = "espressif32@9.0.0", ["adafruit/Adafruit SSD1306@2.5.18", "adafruit/Adafruit GFX Library@2.0.1", "adafruit/Adafruit BusIO@1.17.4"]
COMMAND = ["-I", "-m", "platformio", "run"]
_building = threading.Lock()  # one compile at a time, it uses every core


class Limits(BaseModel):
    dry_percent: int = Field(ge=10, le=60, description="Start watering at or below this moisture")
    wet_percent: int = Field(ge=15, le=90, description="Stop watering at or above this moisture, at least 5 above dry_percent")
    max_run_seconds: int = Field(ge=2, le=120, description="Longest single pump run")
    rest_minutes: int = Field(ge=1, le=240, description="Pause between runs so water can soak in")
    max_daily_seconds: int = Field(ge=8, le=600, description="Most pumping in 24 hours, at least 4 times max_run_seconds. Then the pump locks until a person looks, so a leak cannot run on")
    why: Text = Field(description="Short reason, naming what is a guess")

    @model_validator(mode="after")
    def ordered(self):
        if self.wet_percent < self.dry_percent + 5:
            raise ValueError("wet_percent must be at least 5 above dry_percent")
        if self.max_daily_seconds < 4 * self.max_run_seconds:  # three failed runs must lock first, with their own reason
            raise ValueError("max_daily_seconds must be at least 4 times max_run_seconds")
        return self


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pin_of(circuit: dict, net: str) -> int | None:
    controller = next(c for c in circuit["components"] if c["kind"] == "controller")
    return next((int(p[4:]) for p, n in controller["pins"].items() if n == net and p.startswith("GPIO")), None)


def config_h(pins: dict[str, int | None], limits: Limits) -> str:
    oled = pins["PIN_SDA"] is not None
    rows = {**{k: v for k, v in pins.items() if v is not None}, "HAS_OLED": int(oled), "DRY_PERCENT": limits.dry_percent, "WET_PERCENT": limits.wet_percent,
            "MAX_RUN_MS": f"{limits.max_run_seconds * 1000}UL", "REST_MS": f"{limits.rest_minutes * 60_000}UL", "MAX_FAILED_RUNS": 3,
            "MAX_DAY_MS": f"{limits.max_daily_seconds * 1000}UL"}
    return "// Made by Dagsmith from the approved circuit.\n#pragma once\n" + "".join(f"#define {k} {v}\n" for k, v in rows.items())


def platformio_ini(oled: bool) -> str:
    libs = "lib_deps =\n" + "".join(f"  {x}\n" for x in LIBRARIES) if oled else ""
    return f"[env:esp32dev]\nplatform = {PLATFORM}\nboard = esp32dev\nframework = arduino\nmonitor_speed = 115200\n{libs}"


def compile_firmware(ctx: Context, files: dict[str, str]) -> dict:
    """Saves these files in the project, compiles a private copy of them and says what the compiler really answered."""
    with _building:
        ctx.save("Write firmware", files)
        kept = ctx.folder / "firmware/.pio/build/esp32dev"
        for old in kept.glob("*.bin"):  # an old file must never pass for this build
            old.unlink()
        # Compile only Dagsmith's own files, in its own folder: a file someone put in the project is neither run nor built in.
        folder = config.DATA / "build"
        if folder.exists():
            shutil.rmtree(folder)
        for name, body in files.items():
            target = folder / Path(name).relative_to("firmware")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, "utf-8", newline="\n")
        binary = folder / ".pio/build/esp32dev/firmware.bin"
        started = time.monotonic()
        built = ctx.tool("PlatformIO build", TOOLS_PY, COMMAND, SafetyClass.BUILD_OPERATION, 1800, cwd=folder,
                         env={"PLATFORMIO_BUILD_CACHE_DIR": str(config.DATA / "pio-cache"), "PLATFORMIO_SETTING_ENABLE_TELEMETRY": "no"})
        seconds = round(time.monotonic() - started)
        if not built.ok or not binary.exists():
            errors = re.findall(r"(?im)^.*\berror\b.*$", built.output)
            raise AgentError("The firmware did not compile. " + ("It took over 30 minutes" if built.timed_out else " | ".join(errors[:4])[:800] or built.output[-500:]), "compile_failed")
        image = binary.read_bytes()
        kept.mkdir(parents=True, exist_ok=True)
        images = {}
        for f in sorted(binary.parent.glob("*.bin")):
            images[f.name] = sha256(f.read_bytes())
            shutil.copyfile(f, kept / f.name)
    size = {k: [int(x) for x in m.groups()] if (m := re.search(rf"{k}:.*used (\d+) bytes from (\d+)", built.output)) else None for k in ("RAM", "Flash")}
    lines = lambda word: list(dict.fromkeys(x.strip()[:300] for x in re.findall(rf"(?im)^.*\b{word}:.*$", built.output)))
    return {"tool": "PlatformIO", "command": "python " + " ".join(COMMAND), "exit_code": built.exit_code, "seconds": seconds, "ram": size["RAM"], "flash": size["Flash"],
            "warnings": lines("warning")[:20], "errors": lines("error")[:20], "from_cache": len(re.findall(r"(?m)^Retrieved .* from cache", built.output)),
            "versions": [x.strip() for x in re.findall(r"(?m)^(?:PLATFORM:.*| - (?:framework|toolchain|tool)-.*)$", built.output)],
            "binary": "firmware/.pio/build/esp32dev/firmware.bin", "binary_bytes": len(image), "binary_sha256": sha256(image), "images": images}


def write_firmware(ctx: Context) -> Result:
    circuit = ctx.artifacts["CircuitDesign"]
    if circuit.get("family") == SORTER:
        from . import microfactory_firmware  # it needs this module
        return microfactory_firmware.write_firmware(ctx)
    if circuit.get("family"):
        raise AgentError("Dagsmith has no tested firmware for this machine yet, so it writes none", "missing_ability")
    pins = {"PIN_SOIL": pin_of(circuit, "SOIL"), "PIN_PUMP": pin_of(circuit, "PUMP_CTRL"), "PIN_SDA": pin_of(circuit, "SDA"), "PIN_SCL": pin_of(circuit, "SCL")}
    if pins["PIN_SOIL"] is None or pins["PIN_PUMP"] is None:
        raise AgentError("Dagsmith only has tested firmware for watering: it needs both the soil sensor and the pump", "missing_data")
    if not TOOLS_PY.exists():
        raise AgentError("PlatformIO is not installed. The README shows how to add the tool environment", "missing_tool")
    limits = ctx.ask(Limits, f"{HONESTY} Choose safe starting limits for an automatic plant waterer. Follow any limit the requirements give. "
                     "The pump moves about 100 mL per minute. When unsure, water less. "
                     "The daily limit must allow one watering from dry to wet and still not flood one pot.", ctx.brief())
    files = {f"firmware/{f}": (BASE / f).read_text("utf-8") for f in TEMPLATE}
    files |= {"firmware/include/config.h": config_h(pins, limits), "firmware/platformio.ini": platformio_ini(pins["PIN_SDA"] is not None),
              "firmware/.gitignore": ".pio/\n"}
    build = compile_firmware(ctx, files)
    return Result({
        "board": "esp32dev", "platform": PLATFORM, "libraries": LIBRARIES if pins["PIN_SDA"] is not None else [],
        "pins": {k: v for k, v in pins.items() if v is not None}, "limits": limits.model_dump(),
        "files": {k: sha256(v.encode()) for k, v in files.items()},
        "build": build,
        "notes": ["The pump stays off until you calibrate and start it: send DRY with the sensor in dry soil, WET in wet soil, then RUN.",
                  "After RUN it also goes on by itself after a restart or a power cut, always with the rest time first. STOP and LOCKED are remembered.",
                  f"It locks after {limits.max_daily_seconds} seconds of pumping in 24 hours. Look for a leak before you send RUN: RUN starts that count again.",
                  "Pumping before a restart counts as just now, so many restarts in a day can lock it early.",
                  "Compiled only. It has never run on a board."],
    }, "compiled")
