"""KiCad files written straight from the checked wiring, and KiCad's own rule check when KiCad is installed.

No model writes any of this, and the board is made separately in pcb.py.
"""
import json
import re
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path

from . import capabilities
from .base import AgentError, Context
from .safety import SafetyClass, ToolResult

FOLDER = "electronics/kicad"
GRID = 2.54
SHEETS = ((20, 4, "A3"), (88, 8, "A1"))  # at most this many parts, how many in a row, paper
TYPES = {  # everything else is passive
    ("supply", "+"): "power_out", ("supply", "-"): "power_out", ("controller", "5V"): "power_in", ("controller", "GND"): "power_in",
    ("power_diode", "K"): "power_out", ("converter", "OUT"): "power_out", ("controller", "3V3"): "power_out", ("sensor", "VCC"): "power_in", ("sensor", "GND"): "power_in", ("sensor", "AOUT"): "output",
    ("display", "VIN"): "power_in", ("display", "GND"): "power_in", ("display", "DATA"): "bidirectional", ("display", "CLK"): "input", ("mosfet", "G"): "input"}


def find(tool_id: str) -> capabilities.Capability:
    return capabilities.check(next(t for t in capabilities.TOOLS if t.id == tool_id))


def parts_of(circuit: dict) -> list[dict]:
    """The components, only if every name in them is safe to write into another program's file."""
    parts = circuit["components"]
    refs = [c["ref"] for c in parts]
    bad = [r for r in refs if not re.fullmatch(r"[A-Z]{1,3}\d{1,3}", r)]
    bad += [x for c in parts for pin in c["pins"].items() for x in pin if not re.fullmatch(r"[\w+.-]{1,30}", x, re.ASCII)]
    if bad or not parts or len(set(refs)) != len(refs):
        raise AgentError(f"The circuit has names that cannot be exported: {', '.join(map(repr, bad))[:300] or 'none, or the same one twice'}")
    return parts


def _q(text: str) -> str:
    text = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", text).split())
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _id(*key: str) -> str:
    return f'(uuid "{uuid.uuid5(uuid.NAMESPACE_URL, "dagsmith:" + "/".join(key))}")'


def _type(c: dict, pin: str) -> str:
    return "bidirectional" if pin.startswith("GPIO") else TYPES.get((c["kind"], pin), "passive")


def netlist(circuit: dict) -> str:
    parts, nets = parts_of(circuit), {}
    for c in parts:
        for pin, net in c["pins"].items():
            nets.setdefault(net, []).append((c, pin))
    comps = "".join(f'    (comp (ref {_q(c["ref"])})\n      (value {_q(c["name"])})\n      (libsource (lib "dagsmith") (part {_q(c["ref"])}) (description "")))\n' for c in parts)
    joined = "".join(f'    (net (code "{i}") (name {_q(net)})' + "".join(f'\n      (node (ref {_q(c["ref"])}) (pin {_q(p)}) (pintype "{_type(c, p)}"))' for c, p in ends) + ")\n"
                     for i, (net, ends) in enumerate(nets.items(), 1))
    return f'(export (version "E")\n  (design (source "circuit.kicad_sch") (tool "Dagsmith"))\n  (components\n{comps}  )\n  (nets\n{joined}  )\n)\n'


FONT = "(effects (font (size 1.27 1.27)))"
HIDDEN = "(effects (font (size 1.27 1.27)) (hide yes))"


def _property(key: str, value: str, x: float, y: float, hidden=False) -> str:
    return f"(property {_q(key)} {_q(value)} (at {x:g} {y:g} 0) {HIDDEN if hidden else FONT})"


def schematic(circuit: dict) -> str:
    """One sheet. Every pin ends on a global label with the name of its net, so there are no wires to draw wrong."""
    symbols, placed, labels = [], [], []
    across, paper = next(((n, size) for most, n, size in SHEETS if len(circuit["components"]) <= most), SHEETS[-1][1:])
    root = _id("root")
    path = "/" + root.split('"')[1]
    for i, c in enumerate(parts_of(circuit)):
        ref, pins = c["ref"], list(c["pins"].items())
        left = (len(pins) + 1) // 2
        top = GRID * (left // 2)  # symbol coordinates point up, sheet coordinates point down
        half, end = 4 * GRID, 5 * GRID
        cx, cy = 50.8 + 101.6 * (i % across), 40.64 + 50.8 * (i // across)
        above, below = top + 2 * GRID, top - GRID * (left + 1)
        drawn = []
        for n, (pin, net) in enumerate(pins):
            side, y = (-1, top - GRID * n) if n < left else (1, top - GRID * (n - left))
            drawn.append(f"(pin {_type(c, pin)} line (at {side * end:g} {y:g} {0 if side < 0 else 180}) (length {GRID}) (name {_q(pin)} {FONT}) (number {_q(pin)} {FONT}))")
            labels.append(f"(global_label {_q(net)} (shape passive) (at {round(cx + side * end, 2):g} {round(cy - y, 2):g} {180 if side < 0 else 0}) "
                          f"(effects (font (size 1.27 1.27)) (justify {'right' if side < 0 else 'left'})) {_id(ref, pin, 'label')})")
        flags = "(exclude_from_sim no) (in_bom yes) (on_board yes)"
        symbols.append(
            f'(symbol "dagsmith:{ref}" (pin_numbers hide) (pin_names (offset 0.508)) {flags}\n      '
            + " ".join([_property("Reference", re.sub(r"\d", "", ref), 0, above), _property("Value", c["name"], 0, below), _property("Footprint", "", 0, 0, True), _property("Datasheet", "", 0, 0, True)])
            + f'\n      (symbol "{ref}_0_1" (rectangle (start {-half:g} {top + GRID:g}) (end {half:g} {below + GRID:g}) (stroke (width 0.254) (type default)) (fill (type background))))'
            + f'\n      (symbol "{ref}_1_1"\n        ' + "\n        ".join(drawn) + "))")
        placed.append(
            f'(symbol (lib_id "dagsmith:{ref}") (at {round(cx, 2):g} {round(cy, 2):g} 0) (unit 1) {flags} (dnp no) {_id(ref)}\n    '
            + "\n    ".join([_property("Reference", ref, cx, cy - above), _property("Value", c["name"], cx, cy - below), _property("Footprint", "", cx, cy, True), _property("Datasheet", "", cx, cy, True),
                              *(f"(pin {_q(pin)} {_id(ref, pin)})" for pin, _ in pins)])
            + f'\n    (instances (project "circuit" (path "{path}" (reference "{ref}") (unit 1)))))')
    body = "\n  ".join([f'(paper "{paper}")', '(title_block (title "Wiring from Dagsmith") (comment 1 "Schematic only. Pin numbers are pin names, and no footprints are chosen."))',
                        "(lib_symbols\n    " + "\n    ".join(symbols) + "\n  )", *labels, *placed, '(sheet_instances (path "/" (page "1")))'])
    return f'(kicad_sch (version 20231120) (generator "dagsmith") (generator_version "8.0")\n  {root}\n  {body}\n)\n'


def parse_erc(text: str) -> list[dict]:
    """Violations from kicad-cli's JSON report. Anything that is not such a report is an error, never a clean result."""
    try:
        return [{"severity": str(v["severity"])[:20], "type": str(v["type"])[:80], "text": str(v["description"])[:300],
                 "where": [str(i["description"])[:200] for i in v["items"][:5]]} for sheet in json.loads(text)["sheets"] for v in sheet["violations"]][:200]
    except (ValueError, KeyError, TypeError) as e:
        raise AgentError("KiCad's report could not be read") from e


def rule_check(tool: Callable[..., ToolResult], exe: str, text: str) -> list[dict]:
    """KiCad's electrical rule check on a copy in a temporary folder. `tool` is Context.tool or works like it."""
    with tempfile.TemporaryDirectory(prefix="dagsmith-kicad-") as temp:
        (Path(temp) / "circuit.kicad_sch").write_text(text, "utf-8", newline="\n")
        ran = tool("KiCad rule check", exe, ["sch", "erc", "--format", "json", "--severity-all", "--output", "erc.json", "circuit.kicad_sch"],
                   SafetyClass.SOFTWARE_EXECUTION, 120, cwd=Path(temp))
        made = Path(temp) / "erc.json"
        if not ran.ok or not made.is_file():
            raise AgentError("It took over 2 minutes" if ran.timed_out else ran.output.strip()[-300:] or "It wrote no report")
        return parse_erc(made.read_text("utf-8", "replace"))


def drawing(tool: Callable[..., ToolResult], circuit: dict) -> dict[str, bytes | str]:
    """The schematic for KiCad, and as a PDF for a person."""
    text = schematic(circuit)
    with tempfile.TemporaryDirectory(prefix="dagsmith-kicad-") as temp:
        (Path(temp) / "circuit.kicad_sch").write_text(text, "utf-8", newline="\n")
        ran = tool("KiCad schematic PDF", find("kicad").path, ["sch", "export", "pdf", "--output", "schematic.pdf", "circuit.kicad_sch"], SafetyClass.SOFTWARE_EXECUTION, 120, cwd=Path(temp))
        made = Path(temp) / "schematic.pdf"
        if not ran.ok or not made.is_file():
            raise AgentError(ran.output.strip()[-300:] or "KiCad wrote no schematic PDF")
        return {"circuit.kicad_sch": text, "schematic.pdf": made.read_bytes()}


def export(ctx: Context) -> tuple[dict, dict[str, str]]:
    """The report, and the files to save."""
    circuit = ctx.artifacts["CircuitDesign"]
    files = {f"{FOLDER}/circuit.kicad_sch": schematic(circuit), f"{FOLDER}/circuit.net": netlist(circuit)}
    report = {"files": list(files), "status": "not_checked", "tool": "", "violations": [], "help": "",
              "limits": ["This is only the schematic. The Electronics page can make a board from the same wiring.", "No footprints are chosen, and pin numbers are pin names. Set both before you draw a board.",
                         "This is a drawing of the checked wiring, not a design to send to a factory."]}
    kicad = find("kicad")
    if kicad.status != "available":
        why = "KiCad is not installed" if kicad.status == "missing" else "KiCad was found but does not start"
        return report | {"summary": f"The files were written, but no KiCad program has opened or checked them. {why}.", "help": kicad.help}, files
    try:
        found = rule_check(ctx.tool, kicad.path, files[f"{FOLDER}/circuit.kicad_sch"])
    except AgentError as e:
        return report | {"status": "error", "summary": f"The files were written, but KiCad's check did not work: {e}"}, files
    errors = sum(v["severity"] == "error" for v in found)
    return report | {"status": "problems" if errors else "checked", "tool": f"KiCad {kicad.version}".strip(), "violations": found,
                     "summary": f"KiCad's electrical rule check ran on the schematic: {errors} errors, {len(found) - errors} other notes."}, files
