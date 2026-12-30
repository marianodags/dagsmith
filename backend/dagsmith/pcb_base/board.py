"""Runs under KiCad's own Python, never inside Dagsmith. It gets data only: board.py footprints|write job.json answer.json"""
import json
import re
import sys
import uuid

import pcbnew

ORIGIN = 30.0  # mm between the corner of the drawing sheet and the corner of the board
MM = pcbnew.FromMM


def point(x, y):
    return pcbnew.VECTOR2I(MM(ORIGIN + x), MM(ORIGIN + y))


def load(library, name):
    part = pcbnew.FootprintLoad(f"{library}/{name.split(':')[0]}.pretty", name.split(":")[1])
    if part is None:
        raise SystemExit(f"KiCad could not load the footprint {name}")
    part.SetFPIDAsString(name)
    return part


def size_of(part):
    """The outline that other parts must keep out of, measured from the part's own origin."""
    part.BuildCourtyardCaches()
    area = part.GetCourtyard(pcbnew.F_CrtYd)
    box = area.BBox() if area.OutlineCount() else part.GetBoundingBox(False)
    return [pcbnew.ToMM(v) for v in (box.GetLeft(), box.GetTop(), box.GetRight(), box.GetBottom())]


def pads_of(part):
    out = []
    for pad in part.Pads():
        box, hole = pad.GetBoundingBox(), pad.GetDrillSize()
        hx, hy = pcbnew.ToMM(box.GetWidth()) / 2, pcbnew.ToMM(box.GetHeight()) / 2
        middle, at = box.GetCenter(), pad.GetPosition()
        out.append({"number": pad.GetNumber(), "x": pcbnew.ToMM(middle.x), "y": pcbnew.ToMM(middle.y), "hx": hx, "hy": hy,
                    "round": pad.GetShape() in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL),
                    "hole": pcbnew.ToMM(max(hole.x, hole.y)), "hole_x": pcbnew.ToMM(at.x), "hole_y": pcbnew.ToMM(at.y),
                    "front": pad.IsOnLayer(pcbnew.F_Cu), "back": pad.IsOnLayer(pcbnew.B_Cu)})
    return out


def footprints(job):
    return {name: {"pads": pads_of(part), "box": size_of(part)} for name in job["names"] for part in [load(job["library"], name)]}


def unique_ids(text):
    """Copies of one footprint keep the ids of its inner parts, and KiCad's report then names the wrong copy."""
    seen = {}

    def one(found):
        old = found[1]
        seen[old] = seen.get(old, 0) + 1
        return found[0] if seen[old] == 1 else f'(uuid "{uuid.uuid5(uuid.UUID(old), str(seen[old]))}")'
    return re.sub(r'\(uuid "([0-9a-f-]{36})"\)', one, text)


def write(job):
    board = pcbnew.CreateEmptyBoard()
    board.SetCopperLayerCount(2)
    title = board.GetTitleBlock()
    title.SetTitle(job["name"])
    title.SetComment(0, "Made by Dagsmith. A person must check it before anyone orders it.")
    board.SetTitleBlock(title)
    corners = [(0, 0), (job["width_mm"], 0), (job["width_mm"], job["height_mm"]), (0, job["height_mm"])]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        line = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        line.SetLayer(pcbnew.Edge_Cuts)
        line.SetStart(point(*a))
        line.SetEnd(point(*b))
        line.SetWidth(MM(0.1))
        board.Add(line)
    nets, known = {}, {name: load(job["library"], name) for name in {p["footprint"] for p in job["parts"]}}
    for name in job["nets"]:
        nets[name] = pcbnew.NETINFO_ITEM(board, name)
        board.Add(nets[name])
    for p in job["parts"]:
        part = pcbnew.FOOTPRINT(known[p["footprint"]])
        part.SetReference(p["ref"])
        part.SetValue(p["value"])
        part.Reference().SetVisible(bool(p["pads"]))  # a mounting hole needs no name on the board
        board.Add(part)
        part.SetPosition(point(*p["at"][:2]))
        part.SetOrientationDegrees(p["at"][2])
        for pad in part.Pads():
            if net := p["pads"].get(pad.GetNumber()):
                pad.SetNet(nets[net])
    for t in job["tracks"]:
        track = pcbnew.PCB_TRACK(board)
        track.SetStart(point(*t["a"]))
        track.SetEnd(point(*t["b"]))
        track.SetWidth(MM(t["width"]))
        track.SetLayer(pcbnew.B_Cu if t["layer"] else pcbnew.F_Cu)
        track.SetNet(nets[t["net"]])
        board.Add(track)
    for v in job["vias"]:
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(point(*v["at"]))
        via.SetDrill(MM(v["drill"]))
        via.SetWidth(MM(v["size"]))
        via.SetNet(nets[v["net"]])
        board.Add(via)
    if job["zone"]:
        zone = pcbnew.ZONE(board)
        zone.SetLayer(pcbnew.B_Cu)
        zone.SetNet(nets[job["zone"]])
        zone.SetLocalClearance(MM(job["zone_gap"]))
        zone.SetMinThickness(MM(0.25))
        zone.SetThermalReliefGap(MM(0.4))
        zone.SetThermalReliefSpokeWidth(MM(0.8))
        outline = zone.Outline()
        outline.NewOutline()
        for x, y in corners:
            at = point(x + (0.5 if x == 0 else -0.5), y + (0.5 if y == 0 else -0.5))
            outline.Append(at.x, at.y)
        board.Add(zone)
    pcbnew.SaveBoard(job["file"], board)
    with open(job["file"], encoding="utf-8") as f:
        text = f.read()
    with open(job["file"], "w", encoding="utf-8", newline="\n") as f:
        f.write(unique_ids(text.replace('(paper "A4")', '(paper "A3")', 1)))  # KiCad's Python cannot set the size of the sheet
    # Read back from the file, so the caller can compare what was saved with what was asked for.
    saved = pcbnew.LoadBoard(job["file"])
    return {"pads": [[part.GetReference(), pad.GetNumber(), pad.GetNetname()] for part in saved.GetFootprints() for pad in part.Pads()]}


if __name__ == "__main__":
    what, source, target = sys.argv[1:]
    with open(source, encoding="utf-8") as f:
        answer = {"footprints": footprints, "write": write}[what](json.load(f))
    with open(target, "w", encoding="utf-8") as f:
        json.dump(answer, f)
