"""A bar that is fixed at one end, computed by CalculiX with many small bricks: a second way to the result of the textbook formula.

The two share the inputs, the straight shape and the perfect material. So agreement checks the arithmetic and the formula, not the real part.
"""
import tempfile
from collections.abc import Callable
from pathlib import Path

from . import capabilities
from .base import AgentError
from .safety import SafetyClass

SETTLED_PERCENT = 2  # our own limits: how much twice as many bricks may still change it, and how far the formula may be away
AGREE_PERCENT = 5


def beam(bricks: tuple[int, int, int], size: tuple[float, float, float], young: float, force: float, kind: str = "C3D8I") -> str:
    """The input file: length by width by height in mm, N/mm2, and N down on the free end."""
    (nx, ny, nz), (length, width, height) = bricks, size
    at = lambda i, j, k: 1 + i + (nx + 1) * (j + (ny + 1) * k)
    face = lambda i: [at(i, j, k) for k in range(nz + 1) for j in range(ny + 1)]
    nodes = [f"{at(i, j, k)}, {length * i / nx:.9g}, {width * j / ny:.9g}, {height * k / nz:.9g}" for k in range(nz + 1) for j in range(ny + 1) for i in range(nx + 1)]
    cells = [[at(i + a, j + b, k + c) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))] for k in range(nz) for j in range(ny) for i in range(nx)]
    return "\n".join(["*NODE, NSET=ALL", *nodes, f"*ELEMENT, TYPE={kind}, ELSET=BEAM", *(", ".join(map(str, [e, *b])) for e, b in enumerate(cells, 1)),
                      "*NSET, NSET=WALL", *(f"{x}," for x in face(0)), "*NSET, NSET=TIP", *(f"{x}," for x in face(nx)),
                      "*MATERIAL, NAME=BAR", "*ELASTIC", f"{young:.9g}, 0.3", "*SOLID SECTION, ELSET=BEAM, MATERIAL=BAR", "*BOUNDARY", "WALL, 1, 3",
                      "*STEP", "*STATIC", "*CLOAD", f"TIP, 3, {-force / ((ny + 1) * (nz + 1)):.12g}", "*NODE PRINT, NSET=TIP", "U", "*END STEP", ""])


def tip(tool: Callable, exe: str, folder: Path, name: str, text: str) -> float:
    """Runs one input file and gives the average way down of the free end, in mm. `tool` runs a program and leaves a record."""
    (folder / f"{name}.inp").write_text(text, "utf-8", newline="\n")
    ran, result = tool("CalculiX", exe, ["-i", name], SafetyClass.SIMULATION, 180, cwd=folder), folder / f"{name}.dat"
    if not ran.ok or "Job finished" not in ran.output or not result.is_file():
        raise AgentError(f"CalculiX did not finish: {'it took too long' if ran.timed_out else ran.output.strip()[-300:]}")
    down = [-float(row[3]) for row in map(str.split, result.read_text("utf-8", "replace").splitlines()) if len(row) == 4 and row[0].isdigit()]
    if len(down) != text.split("NSET=TIP\n")[1].split("*")[0].count(","):
        raise AgentError("CalculiX wrote no usable result")
    return sum(down) / len(down)


def check_beam(tool: Callable, values: dict[str, float], formula_mm: float) -> dict:
    """The same bar in CalculiX, twice, the second time with twice as many bricks each way. Never raises for a missing or failed program: the formula stands without it."""
    out = {"tool": "CalculiX", "version": "", "status": "not_run", "deflection_mm": None, "difference_percent": None, "mesh_change_percent": None, "settled": False, "meshes": [], "text": ""}
    found = capabilities.check(next(t for t in capabilities.TOOLS if t.id == "calculix"))
    if found.status != "available":
        return out | {"text": "CalculiX does not work on this computer, so only the formula was used"}
    out["version"] = found.version
    size = tuple(values[k] for k in ("length_mm", "width_mm", "height_mm"))
    if size[0] < size[2] or size[1] > 5 * size[0] or size[0] > 1000 * size[2]:
        return out | {"text": "This is not the shape of a bar, so it was not computed with bricks, and the formula does not fit well either"}
    along = min(100, max(20, round(size[0] / size[2])))
    try:
        with tempfile.TemporaryDirectory(prefix="dagsmith-beam-", ignore_cleanup_errors=True) as temp:
            for name, n in (("coarse", 1), ("fine", 2)):
                bricks = (along * n, 2 * n, 2 * n)
                out["meshes"].append({"bricks": " x ".join(map(str, bricks)), "deflection_mm": float(f"{tip(tool, found.path, Path(temp), name, beam(bricks, size, 1000 * values['modulus_gpa'], values['load_n'])):.5g}")})
    except AgentError as e:
        return out | {"status": "failed", "meshes": [], "text": str(e)}
    coarse, fine = (m["deflection_mm"] for m in out["meshes"])
    if fine <= 0:
        return out | {"status": "failed", "meshes": [], "text": "CalculiX gave a bend that is not possible"}
    change, off = 100 * (fine / coarse - 1), 100 * (fine / formula_mm - 1)
    text = f"The formula gives {formula_mm:.4g} mm. CalculiX gives {fine:.4g} mm, {off:+.1f}%. Twice as many bricks each way changed it by {change:+.1f}%"
    if abs(change) > SETTLED_PERCENT:
        text += ", so the mesh is still too coarse to trust this"
    elif abs(off) > AGREE_PERCENT:
        text += ". The mesh is fine enough, so the formula is not good for this shape. It leaves out that a short bar also shears and a wide one stiffens"
    else:
        text += ". The two agree"
    if fine > size[0] / 10:
        text += ". The bend is more than a tenth of the length, and both ways are only for small bends"
    return out | {"status": "ran", "settled": abs(change) <= SETTLED_PERCENT, "deflection_mm": fine, "difference_percent": round(off, 2), "mesh_change_percent": round(change, 2),
                  "text": text + ". Both use the same inputs and a perfect material. The stress at the wall is not compared, because it has no fixed value in such a model"}
