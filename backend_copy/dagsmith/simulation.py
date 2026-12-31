"""Simulation Engineer: runs the project's own pump logic against invented soil, and the pump switch in ngspice when it is found.

The two are kept apart: the first says nothing about the circuit, the second says nothing about the firmware.
"""
import math
import re
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from . import eda
from .base import AgentError, Context, Result
from .capabilities import NGSPICE_RUN, TOOLS_PY
from .circuit import PIN_LIMIT_MA, STARTUP_FACTOR, VOLTS
from .firmware import BASE, sha256
from .quality import _on_disk
from .safety import SafetyClass, ToolResult

HARNESS = Path(__file__).parent / "simulation_base/soil_sim.cpp"
HEADERS = ("control.h", "config.h")
SCENARIOS = {"normal": "Normal watering for a week", "pump_blocked": "The pump is blocked and moves no water", "tank_empty": "The tank runs empty",
             "sensor_unplugged": "The sensor is unplugged while it waters", "sensor_stuck_dry": "The sensor always says dry",
             "fast_drying": "A leak, or very fast drying, for a day", "clock_wrap": "The controller's clock starts over while the pump is blocked"}


# --- firmware logic in a loop with invented soil ---

def simulate(ctx: Context, headers: dict[str, str]) -> dict:
    """Compile the fixed harness with these headers and run it."""
    if not TOOLS_PY.exists():
        raise AgentError("The C++ compiler for simulations is not installed. The README shows how to add the tool environment", "missing_tool")
    with tempfile.TemporaryDirectory(prefix="dagsmith-sim-") as temp:
        for name, text in headers.items():
            (Path(temp) / name).write_text(text, "utf-8", newline="\n")
        exe = Path(temp) / "soil_sim.exe"
        built = ctx.tool("Compile simulation", TOOLS_PY, ["-m", "ziglang", "c++", "-std=c++17", "-O2", "-I", temp, str(HARNESS), "-o", str(exe)], SafetyClass.BUILD_OPERATION, 600)
        if not built.ok:
            raise AgentError(f"The simulation did not compile: {built.output[-500:]}", "compile_failed")
        return parse(ctx.tool("Run simulation", exe, [], SafetyClass.SIMULATION, 120))


def parse(ran) -> dict:
    """Exact or nothing: a cut off or strange output is not a result."""
    assumptions, found, now = [], {}, None
    try:
        for line in ran.output.splitlines():
            word, _, rest = line.partition(" ")
            if word == "ASSUME":
                name, value, unit, meaning = rest.split("|")
                assumptions.append({"name": name, "value": float(value), "unit": unit, "meaning": meaning})
            elif word == "SCENARIO":
                now = found[rest] = {"id": rest, "title": SCENARIOS[rest], "series": [], "properties": []}
            elif word == "P":
                t, water, reading, on = rest.split()
                now["series"].append({"t_s": int(t), "moisture": float(water), "reading": int(reading) if int(reading) >= 0 else None, "pump_s": float(on)})
            elif word == "STAT":
                m = re.fullmatch(r"hours=(\S+) runs=(\d+) pump_s=(\S+) longest_s=(\S+) water_ml=(\d+) end=([A-Z ]+)", rest)
                now |= {"hours": float(m[1]), "runs": int(m[2]), "pump_s": float(m[3]), "longest_s": float(m[4]), "water_ml": int(m[5]), "end": m[6]}
            elif word in ("PASS", "FAIL"):
                now["properties"].append({"name": rest, "passed": word == "PASS"})
    except (ValueError, KeyError, TypeError) as e:
        raise AgentError(f"The simulation gave an answer that could not be read: {line[:200]}") from e
    failed = [f"{s['title']}: {p['name']}" for s in found.values() for p in s["properties"] if not p["passed"]]
    if failed:
        raise AgentError("The firmware logic broke its own rules in the simulation. " + "; ".join(failed), "test_failed")
    complete = list(found) == list(SCENARIOS) and all(len(s["properties"]) >= 8 and s["series"] and "end" in s for s in found.values()) and assumptions
    if not ran.ok or not complete or not ran.output.rstrip().endswith("RESULT OK"):
        raise AgentError("The simulation took too long" if ran.timed_out else f"The simulation did not finish: {ran.output[-300:] or 'no result'}")
    return {"assumptions": assumptions, "scenarios": list(found.values())}


def findings(logic: dict, limits: dict) -> list[str]:
    """What a person should notice although every rule held. All of it depends on the invented soil."""
    s, a = {x["id"]: x for x in logic["scenarios"]}, {x["name"]: x["value"] for x in logic["assumptions"]}
    out = []
    if s["normal"]["end"] == "LOCKED":
        gain = limits["max_run_seconds"] * a["pump_flow"] / 60 / a["range_water"] * 100
        out.append(f"The pump locked during normal watering, after {s['normal']['runs']} runs. In this soil a {limits['max_run_seconds']} s run adds about {gain:.1f}% moisture, "
                   f"and the firmware counts a run as failed when the soil is not at least 2% wetter after the rest. Measure your pump and pot, then choose limits that fit. It also locks after {limits['max_daily_seconds']} s of pumping in 24 hours.")
    out.append(f"With a sensor stuck on dry, {s['sensor_stuck_dry']['water_ml']} mL was pumped before the lock. Check that your pot can hold that.")
    if s["fast_drying"]["end"] == "LOCKED":
        out.append(f"With a leak, {s['fast_drying']['water_ml']} mL was pumped before the lock. Use a tray or a tank that is small enough for that.")
    else:
        out.append(f"A leak is not detected: {s['fast_drying']['water_ml']} mL was pumped in {s['fast_drying']['hours']:g} hours, and it did not lock.")
    return out


# --- pump switch in ngspice ---

WIRE = {"supply_ohm": 0.05, "fuse_ohm": 0.05, "switch_ohm": 0.02, "capacitor_ohm": 0.1}
MOTOR_H, GATE_SOURCE_F, GATE_DRAIN_F, THRESHOLD_V = 1e-3, 600e-12, 75e-12, 1.0
MEASURES = {"vds_peak": "MAX v(low)", "vds_on": "FIND v(low) AT=5.9m", "pin_max": "MAX i(vpin)", "pin_min": "MIN i(vpin)"}


def _number(x) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0:
        raise AgentError(f"The circuit has a value that is not a positive number: {x!r}", "invalid_input")
    return float(x)


def spice(circuit: dict, research: dict) -> tuple[str, list[dict]]:
    """Netlist of the pump switch, and its assumptions. Only our own words and checked numbers go in, never a name from the circuit."""
    parts = eda.parts_of(circuit)
    value = lambda part, key: _number(next(p for p in research["parts"] if p["id"] == part)["facts"][key]["value"])
    motor, q = (next((c for c in parts if c["kind"] == k), None) for k in ("motor", "mosfet"))
    if not motor or not q:
        raise AgentError("This circuit has no pump switch to simulate", "invalid_input")
    gate, low = q["pins"]["G"], q["pins"]["D"]
    drive = next((n for c in parts if c["kind"] == "controller" for p, n in c["pins"].items() if p.startswith("GPIO")
                  and (n == gate or any(r["kind"] == "resistor" and set(r["pins"].values()) == {n, gate} for r in parts))), None)
    if not drive:
        raise AgentError("No controller pin drives the pump switch", "invalid_input")
    node = {"GND": "0", low: "low"}
    at = lambda net: node.setdefault(net, f"n{len(node)}")
    used = {"GND", drive, *(n for c in parts if c["kind"] in ("supply", "motor", "mosfet", "diode", "fuse", "switch") for n in c["pins"].values())}
    volts, start_a = VOLTS["+5V"], STARTUP_FACTOR * value("pump", "ma") / 1000
    ohm, rds = volts / start_a, value("mosfet", "rds_ohm")
    lines = []
    for c in parts:
        p, ref, kind = c["pins"], c["ref"], c["kind"]
        if not set(p.values()) <= used:
            continue
        if kind == "supply":
            lines += [f"V{ref} s{ref} {at(p['-'])} DC {volts:g}", f"R{ref} s{ref} {at(p['+'])} {WIRE['supply_ohm']:g}"]
        elif kind in ("fuse", "switch"):
            lines.append(f"R{ref} {at(p['1'])} {at(p['2'])} {WIRE[kind + '_ohm']:g}")
        elif kind == "resistor":
            lines.append(f"R{ref} {at(p['1'])} {at(p['2'])} {_number(c['ohm']):g}")
        elif kind == "capacitor":
            size = re.search(r"\b(\d{1,5}) uF\b", c["name"])
            if not size:
                raise AgentError(f"{ref} has no readable size", "invalid_input")
            lines += [f"C{ref} {at(p['+'])} e{ref} {size[1]}u", f"R{ref} e{ref} {at(p['-'])} {WIRE['capacitor_ohm']:g}"]
        elif kind == "motor":
            lines += [f"R{ref} {at(p['+'])} w{ref} {ohm:g}", f"L{ref} w{ref} {at(p['-'])} {MOTOR_H:g}"]
        elif kind == "diode":
            lines.append(f"D{ref} {at(p['A'])} {at(p['K'])} GENERIC_SCHOTTKY")
        elif kind == "mosfet":
            d, g, s = at(p["D"]), at(p["G"]), at(p["S"])
            lines += [f"M{ref} {d} {g} {s} {s} GENERIC_NMOS", f"CGS{ref} {g} {s} {GATE_SOURCE_F:g}", f"CGD{ref} {g} {d} {GATE_DRAIN_F:g}"]
    text = ["* Pump switch, written by Dagsmith. Generic models, not the makers' models.", *lines,
            "Vdrive drv 0 PULSE(0 3.3 1m 10n 10n 5m 100m)", f"Vpin drv {at(drive)} 0",
            f".model GENERIC_NMOS NMOS(LEVEL=1 VTO={THRESHOLD_V:g} KP={1 / (rds * (2.5 - THRESHOLD_V)):g})", ".model GENERIC_SCHOTTKY D(IS=1u N=1.05 RS=0.1 CJO=100p)",
            ".tran 50u 10m 0 0.5u", ".print tran v(low)", *(f".meas tran {k} {v}" for k, v in MEASURES.items()), ".end"]
    rows = [("Pump", "as if its shaft is held: only a resistor and a coil", ""), ("Pump resistance", f"{ohm:.2f}", "ohm, from the assumed starting current"), ("Pump coil", f"{MOTOR_H * 1000:g}", "mH"),
            ("Transistor", "generic model, set to the datasheet's on-resistance", ""), ("Gate threshold", f"{THRESHOLD_V:g}", "V"),
            ("Gate capacitance", f"{GATE_SOURCE_F * 1e12:g} and {GATE_DRAIN_F * 1e12:g}", "pF, to source and to drain"), ("Diode", "generic Schottky model", ""),
            *((k.replace("_ohm", "").capitalize() + " resistance", f"{v:g}", "ohm") for k, v in WIRE.items()), ("Controller pin", "perfect 3.3 V source, so gate current is overestimated", "")]
    return "\n".join(text) + "\n", [{"name": n, "value": v, "unit": u} for n, v, u in rows]


def run_spice(tool: Callable[..., ToolResult], exe: str | Path, text: str, name: str = "pump_switch") -> str:
    """The output of one ngspice run, by its program or by KiCad's library. `tool` is Context.tool or works like it."""
    with tempfile.TemporaryDirectory(prefix="dagsmith-spice-") as temp:
        (Path(temp) / f"{name}.cir").write_text(text, "utf-8", newline="\n")
        command = (sys.executable, ["-I", str(NGSPICE_RUN), str(exe), f"{name}.cir"]) if str(exe).lower().endswith(".dll") else (exe, ["-n", "-b", f"{name}.cir"])
        ran = tool(f"ngspice {name.replace('_', ' ')}", *command, SafetyClass.SIMULATION, 120, cwd=Path(temp))
    if not ran.ok:
        raise AgentError("it took over 2 minutes" if ran.timed_out else ran.output.strip()[-300:] or f"exit code {ran.exit_code}")
    return ran.output


def parse_spice(output: str, names=tuple(MEASURES)) -> dict[str, float]:
    out = {}
    for name in names:
        found = re.findall(rf"(?im)^\s*{name}\s*=\s*([-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?)(?=\s|$)", output)
        if len(found) != 1 or not math.isfinite(float(found[0])):
            raise AgentError(f"ngspice gave no usable value for {name}")
        out[name] = float(found[0])
    return out


def pump_switch(ctx: Context) -> tuple[dict, dict[str, str]]:
    research = ctx.artifacts["ResearchReport"]
    text, assumptions = spice(ctx.artifacts["CircuitDesign"], research)
    report = {"status": "not_run", "tool": "", "values": {}, "checks": [], "assumptions": assumptions, "help": "",
              "not_modelled": ["Your exact transistor, diode and pump: their models are generic", "Wire inductance, motor brush noise and heat", "The controller's inside, the sensor and the display"]}
    files = {"simulation/pump_switch.cir": text}
    tool = eda.find("ngspice")
    console = Path(tool.path).with_name("ngspice_con.exe") if tool.path else None  # the Windows build without a window
    exe = console if console and console.is_file() else tool.path if tool.status == "available" else None
    if not exe:
        why = "ngspice is not installed" if tool.status == "missing" else "ngspice was found but does not start"
        return report | {"summary": f"The circuit was not simulated: {why}. Its input file was written, but no simulator has read it.", "help": tool.help}, files
    try:
        v = parse_spice(run_spice(ctx.tool, exe, text))
    except AgentError as e:
        return report | {"status": "error", "summary": f"The circuit simulation did not work, so it shows nothing: {e}"}, files
    limit = next(p for p in research["parts"] if p["id"] == "mosfet")["facts"]["max_v"]["value"]
    pin = 1000 * max(abs(v["pin_max"]), abs(v["pin_min"]))
    checks = [{"name": n, "result": "pass" if ok else "fail", "detail": d} for n, ok, d in (
        ("The voltage peak at switch-off stays below the transistor's limit", v["vds_peak"] < limit, f"{v['vds_peak']:.2f} V at most, limit {limit} V"),
        ("The gate takes little enough current from the controller pin", pin <= PIN_LIMIT_MA, f"{pin:.1f} mA at most, our limit is {PIN_LIMIT_MA} mA"),
        ("The transistor turns on fully", abs(v["vds_on"]) < 0.3, f"{v['vds_on']:.3f} V left across it, our limit is 0.3 V"))]
    if failed := [f"{c['name']}: {c['detail']}" for c in checks if c["result"] == "fail"]:
        raise AgentError("The circuit simulation found a problem. " + "; ".join(failed), "test_failed")
    name = f"ngspice {tool.version}".strip() + (f" ({tool.note})" if tool.note else "")
    return report | {"status": "ran", "tool": name, "values": v, "checks": checks,
                     "summary": f"{name} simulated the pump switch with generic part models. This supports the idea of the circuit. It does not prove your exact parts, which nobody measured."}, files


def run(ctx: Context) -> Result:
    firmware = ctx.artifacts["FirmwarePackage"]
    if firmware.get("family") == "microfactory":
        from . import microfactory_firmware
        return microfactory_firmware.simulate(ctx)
    if changed := _on_disk(ctx.folder, firmware["files"]):
        raise AgentError(f"These files changed after the build, so they were not simulated: {', '.join(changed)}", "files_changed")
    # Only Dagsmith's own logic runs on this PC. The bytes that are compiled are the bytes that are checked here.
    headers = {name: (ctx.folder / "firmware/include" / name).read_bytes() for name in HEADERS}
    hashes = {f"firmware/include/{name}": sha256(data) for name, data in headers.items()}
    if any(firmware["files"].get(name) != digest for name, digest in hashes.items()):
        raise AgentError("The firmware files are not the ones that were built, so they were not simulated", "files_changed")
    if hashes["firmware/include/control.h"] != sha256((BASE / "include/control.h").read_text("utf-8").encode()):
        raise AgentError("control.h is not Dagsmith's own version, so it will not run on this computer", "files_changed")
    logic = simulate(ctx, {name: data.decode("utf-8") for name, data in headers.items()})
    circuit, files = pump_switch(ctx)
    kicad, drawings = eda.export(ctx)
    return Result({
        "simulated_logic": "This ran the project's real pump decisions (control.h and config.h) on this computer, with invented soil, sensor and pump. "
                           "It is not a simulation of the circuit, and it says nothing about your real plant.",
        "files": hashes, **logic, "findings": findings(logic, firmware["limits"]),
        "not_simulated": ["main.cpp: its loop is imitated here, reading every 0.2 s", "The real sensor, pump, display, watchdog and wiring"],
        "circuit": circuit, "kicad": kicad,
    }, "simulated" if circuit["status"] == "ran" else "logic_simulated", files | drawings)
