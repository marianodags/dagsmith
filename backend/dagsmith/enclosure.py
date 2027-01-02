"""Parametric open-tray handoff from a saved board and user-supplied dimensions."""
import math

from pydantic import BaseModel, Field


class Mount(BaseModel):
    x: float = Field(ge=0, le=200, allow_inf_nan=False)
    y: float = Field(ge=0, le=200, allow_inf_nan=False)


class EnclosureIn(BaseModel):
    board_thickness: float = Field(gt=0, le=20, allow_inf_nan=False)
    component_height: float = Field(ge=0, le=100, allow_inf_nan=False)
    standoff_height: float = Field(gt=0, le=50, allow_inf_nan=False)
    side_clearance: float = Field(gt=0, le=50, allow_inf_nan=False)
    top_clearance: float = Field(gt=0, le=50, allow_inf_nan=False)
    wall: float = Field(gt=0, le=20, allow_inf_nan=False)
    floor: float = Field(gt=0, le=20, allow_inf_nan=False)
    mounts: list[Mount] = Field(default_factory=list, max_length=8)
    post_diameter: float | None = Field(default=None, gt=0, le=30, allow_inf_nan=False)
    bore_diameter: float | None = Field(default=None, gt=0, le=20, allow_inf_nan=False)


def plan(board: dict, spec: EnclosureIn) -> dict:
    """Dimensions are millimetres. Mount coordinates use the board's top-left corner."""
    w, h = board["board"]["width_mm"], board["board"]["height_mm"]
    if spec.mounts:
        if not spec.post_diameter or not spec.bore_diameter or spec.bore_diameter >= spec.post_diameter:
            raise ValueError("Mounts need a post diameter larger than the bore diameter.")
        radius = spec.post_diameter / 2
        for i, m in enumerate(spec.mounts):
            if not (radius <= m.x <= w - radius and radius <= m.y <= h - radius):
                raise ValueError(f"Mount {i + 1} extends beyond the board outline.")
            if any(math.hypot(m.x - n.x, m.y - n.y) < 2 * radius for n in spec.mounts[:i]):
                raise ValueError(f"Mount {i + 1} overlaps another post.")
    elif spec.post_diameter or spec.bore_diameter:
        raise ValueError("Enter mounting coordinates or clear the post and bore diameters.")
    inner_w = w + 2 * spec.side_clearance
    inner_h = h + 2 * spec.side_clearance
    outer_w, outer_h = inner_w + 2 * spec.wall, inner_h + 2 * spec.wall
    inner_z = spec.standoff_height + spec.board_thickness + spec.component_height + spec.top_clearance
    offset = spec.wall + spec.side_clearance
    mounts = [(offset + m.x, offset + h - m.y) for m in spec.mounts]
    f = lambda x: f"{x:.6g}"
    posts = "".join(f"    translate([{f(x)}, {f(y)}, {f(spec.floor)}])\n"
                    f"      difference() {{\n"
                    f"        cylinder(h={f(spec.standoff_height)}, d={f(spec.post_diameter)});\n"
                    f"        translate([0, 0, -0.01]) cylinder(h={f(spec.standoff_height + 0.02)}, d={f(spec.bore_diameter)});\n"
                    f"      }}\n" for x, y in mounts)
    source = (f"// Open tray, millimetres. Review dimensions before fabrication.\n$fn=48;\n"
              f"difference() {{\n  cube([{f(outer_w)}, {f(outer_h)}, {f(spec.floor + inner_z)}]);\n"
              f"  translate([{f(spec.wall)}, {f(spec.wall)}, {f(spec.floor)}]) "
              f"cube([{f(inner_w)}, {f(inner_h)}, {f(inner_z + 0.01)}]);\n}}\n")
    if posts:
        source += f"union() {{\n{posts}}}\n"
    return {
        "board_id": board["id"], "project_id": board["project_id"], "circuit_version": board["circuit_version"],
        "board_status": board["status"], "board_approved": board.get("approved"),
        "kicad_version": board.get("version"), "board_created_at": board.get("created_at"),
        "board_files": board["files"], "inputs": spec.model_dump(),
        "dimensions_mm": {"board_width": w, "board_height": h, "outer_width": outer_w,
                          "outer_height": outer_h, "outer_depth": spec.floor + inner_z, "board_offset": offset},
        "source": source,
        "limitations": ["Open tray only. No lid, connector cutouts or cable clearances.",
                        "Board dimensions come from the saved PCB. Mount coordinates and other dimensions are user supplied.",
                        "No interference, material, strength, thermal or physical fit validation has been performed.",
                        *([] if spec.mounts else ["No mounting posts are modeled. Design supports before fabrication."])],
    }
