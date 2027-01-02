"""Circuit boards: a checked board spec becomes a KiCad board, KiCad checks it, and only a clean board gets files for a factory.

KiCad draws, fills, checks and exports. It has no autorouter, so the placing and the routing are our own simple ones.
No model writes any of this, and nobody has checked or built the board.
"""
import csv
import hashlib
import heapq
import io
import json
import math
import re
import shutil
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import circuit as rules
from . import config, eda, reference
from . import enclosure
from .base import AgentError, Context
from .db import Artifact, Decision, Project, new_id, now, session
from .safety import SafetyClass, ToolResult, audit, redact

SCRIPT = Path(__file__).with_name("pcb_base") / "board.py"
NOT_COVERED = ["No person has reviewed this board. Do not order it before someone who knows circuit boards has checked it.",
               "Radio noise (EMC), heat and impedance were not checked.", "It was never built, so nothing proves that it works.",
               "KiCad's check uses KiCad's usual limits, not those of your board maker. It does not know if the circuit is right or if a footprint fits the part you buy."]
SIGNAL_MM, FINE_MM = 0.3, 0.2  # usual track, and the one for boards with a smaller gap than usual
USUAL_GAP_MM = 0.2  # KiCad's own limit when nobody sets another one
EDGE_MM, CLEARANCE_MM, ZONE_GAP_MM = 0.6, 0.25, 0.3  # wider than the limits, because the router measures on its grid only
STEP = 0.254  # router grid: a tenth of the usual 2.54 mm between pins
ROUTE_SECONDS, ROUTE_TRIES = 60, 25
HOLE = "MountingHole:MountingHole_3.2mm_M3"
COPPER_MM, PLATING_MM = 0.035, 0.02  # 1 oz copper. The plating in a hole is an assumption: ask your board maker


def width_for(amps: float) -> float:
    """Track width in mm for an outer layer of 1 oz copper that gets 10 C warmer, by the formula of IPC-2221: I = 0.048 dT^0.44 A^0.725, A in square mils."""
    if not 0 < amps <= 20:
        raise AgentError("The track formula is used from 0 to 20 A only")
    area = (amps / (0.048 * 10**0.44)) ** (1 / 0.725)
    return math.ceil(area * 0.0254**2 / COPPER_MM * 100) / 100


# --- the spec ---

Ref = Annotated[str, StringConstraints(pattern=r"^[A-Z]{1,3}[0-9]{1,3}$")]
Net = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_+.-]{1,30}$")]
Pad = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9+-]{1,8}$")]
Words = Annotated[str, StringConstraints(max_length=300, pattern=r"^[^\x00-\x1f\x7f]*$")]


def number(low: float, high: float):
    return Annotated[float, Field(strict=True, allow_inf_nan=False, ge=low, le=high)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Part(Strict):
    ref: Ref
    value: Words
    footprint: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.+-]{0,79}:[A-Za-z0-9][A-Za-z0-9_.,+-]{0,149}$")]
    pads: dict[Pad, Net]
    at: tuple[number(0, 200), number(0, 200), number(0, 270)] | None = None


class Track(Strict):
    width_mm: number(0.2, 5)
    why: Words = ""
    thin: Annotated[list[Annotated[str, StringConstraints(pattern=r"^[A-Z]{1,3}[0-9]{1,3} [A-Za-z0-9+-]{1,8}$")]], Field(max_length=100)] = []  # "U1 4": a pad that carries little current, so a signal track is enough


class Spec(Strict):
    name: Annotated[Words, StringConstraints(min_length=1, max_length=120)]
    width_mm: number(10, 200)
    height_mm: number(10, 200)
    parts: Annotated[list[Part], Field(min_length=1, max_length=60)]
    nets: dict[Net, Track] = {}
    clearance_mm: number(0.127, 0.5) = USUAL_GAP_MM  # smallest gap between copper. Your board maker must be able to make it
    notes: Annotated[list[Words], Field(max_length=50)] = []


def check_spec(spec: dict) -> Spec:
    try:
        s = Spec.model_validate(spec)
    except ValidationError as e:
        raise AgentError("The board spec is not usable. " + "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:5])) from e
    refs = [p.ref for p in s.parts]
    if len(set(refs)) != len(refs):
        raise AgentError("The board spec names one part twice")
    if reserved := [r for r in refs if re.fullmatch(r"H\d+", r)]:
        raise AgentError(f"{', '.join(reserved)}: names with H are kept for the mounting holes")
    if not (used := {n for p in s.parts for n in p.pads.values()}):
        raise AgentError("The board spec has no nets")
    if lost := sorted(set(s.nets) - used):
        raise AgentError(f"These nets have a width but no pad: {', '.join(lost)}")
    pads = {f"{p.ref} {pad}": net for p in s.parts for pad, net in p.pads.items()}
    if odd := [pad for net, t in s.nets.items() for pad in t.thin if pads.get(pad) != net]:
        raise AgentError(f"These pads are listed as thin, but are not on that net: {', '.join(odd)}")
    for p in s.parts:
        if p.at and (p.at[2] % 90 or p.at[0] > s.width_mm or p.at[1] > s.height_mm):
            raise AgentError(f"{p.ref} must be on the board, turned by 0, 90, 180 or 270 degrees")
    return s


# --- placing ---

def _turn(x: float, y: float, angle: float) -> tuple[float, float]:
    """KiCad turns to the left, and its y axis points down."""
    return {0: (x, y), 90: (y, -x), 180: (-x, -y), 270: (-y, x)}[int(angle)]


def _box(shape: dict, at) -> tuple[float, float, float, float]:
    (x1, y1), (x2, y2) = _turn(*shape["box"][:2], at[2]), _turn(*shape["box"][2:], at[2])
    return at[0] + min(x1, x2), at[1] + min(y1, y2), at[0] + max(x1, x2), at[1] + max(y1, y2)


def _apart(a, b, gap: float) -> bool:
    return a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1]


def place(s: Spec, shapes: dict[str, dict]) -> tuple[dict[str, list], list[list]]:
    """Positions of all parts, and the mounting holes that found room. Your own positions stay as they are, also bad ones: KiCad's check reports those."""
    at = {p.ref: list(p.at) for p in s.parts if p.at}
    fixed = [_box(shapes[p.footprint], at[p.ref]) for p in s.parts if p.at]
    corners = [[x, y, 0] for x in (4, s.width_mm - 4) for y in (4, s.height_mm - 4)] if min(s.width_mm, s.height_mm) >= 30 else []
    holes = [c for c in corners if all(_apart(_box(shapes[HOLE], c), b, 0.3) for b in fixed)]
    try:
        return _fill(s, shapes, at, fixed + [_box(shapes[HOLE], c) for c in holes]), holes
    except AgentError:
        if not holes:
            raise
        return _fill(s, shapes, at, fixed), []


def _fill(s: Spec, shapes: dict, at: dict, taken: list) -> dict[str, list]:
    """Largest part first, each where the straight lines to the parts it is joined with are shortest."""
    at, taken, pins = dict(at), list(taken), {}

    def ends(p: Part, spot) -> list[tuple[str, float, float]]:
        out = []
        for pad in shapes[p.footprint]["pads"]:
            if net := p.pads.get(pad["number"]):
                x, y = _turn(pad["x"], pad["y"], spot[2])
                out.append((net, spot[0] + x, spot[1] + y))
        return out

    def add(p: Part, spot):
        for net, x, y in ends(p, spot):
            pins.setdefault(net, []).append((x, y))

    for p in s.parts:
        if p.at:
            add(p, p.at)
    area = lambda p: (lambda b: (b[2] - b[0]) * (b[3] - b[1]))(shapes[p.footprint]["box"])
    for p in sorted((p for p in s.parts if not p.at), key=area, reverse=True):
        best = None
        for angle in (0, 90, 180, 270):
            local = _box(shapes[p.footprint], (0, 0, angle))
            for i in range(int(s.width_mm / 2.54) + 1):
                for j in range(int(s.height_mm / 2.54) + 1):
                    spot = [round(i * 2.54, 3), round(j * 2.54, 3), angle]
                    b = (local[0] + spot[0], local[1] + spot[1], local[2] + spot[0], local[3] + spot[1])
                    if b[0] < 1 or b[1] < 1 or b[2] > s.width_mm - 1 or b[3] > s.height_mm - 1 or not all(_apart(b, t, 1) for t in taken):
                        continue
                    cost = sum(min(abs(x - u) + abs(y - v) for u, v in pins[net]) for net, x, y in ends(p, spot) if net in pins)
                    if not pins:
                        cost = abs(b[0] + b[2] - s.width_mm) + abs(b[1] + b[3] - s.height_mm)
                    if best is None or cost < best[0]:
                        best = cost, spot, b
        if not best:
            raise AgentError(f"There is no room for {p.ref} on a board of {s.width_mm:g} x {s.height_mm:g} mm")
        at[p.ref] = best[1]
        taken.append(best[2])
        add(p, best[1])
    return at


# --- routing ---

def via_for(width: float) -> tuple[float, float]:
    """Size and hole of a via whose plated wall has at least the copper of the track."""
    drill = max(0.4, math.ceil(width * COPPER_MM / (math.pi * PLATING_MM) * 10) / 10)
    return round(drill + 0.4, 2), drill


class Router:
    """Finds a way through a grid with two layers, one net after the other. The front is layer 0.

    A net may cross tracks of other nets at a price. Those nets are then taken out and routed again, and the place gets dearer, until nothing crosses.
    With `zone`, the ground area on the back joins the pads of that net, and only what the area does not reach gets a track.
    shortcut: grid of a tenth of 2.54 mm and ROUTE_SECONDS, dense boards need a real router, such as Freerouting.
    """

    def __init__(self, width: float, height: float, pads: list[dict], widths: dict[str, float], clearance: float = CLEARANCE_MM, thin_mm: float = SIGNAL_MM, zone: str = ""):
        self.width, self.height, self.pads, self.widths, self.gap, self.thin_mm, self.zone = width, height, pads, widths, clearance, thin_mm, zone
        self.cols, self.rows = int(width / STEP) + 1, int(height / STEP) + 1
        self.size = self.cols * self.rows
        self.ends: dict[str, list[dict]] = {}
        for p in pads:
            if p["net"]:
                self.ends.setdefault(p["net"], []).append(p)
        self.made: dict[str, tuple[list[dict], list[dict]]] = {}  # tracks and vias of each routed net
        self.dear: dict[int, float] = {}  # extra price of the places that nets fought about
        self.hard: dict[tuple[str, float], tuple[bytearray, bytearray, bytearray]] = {}

    def _stamp(self, grids: list[bytearray], x1, y1, x2, y2, hx, hy, reach, value=2):
        """Mark every grid point that is nearer than `reach` to a line (x1, y1, x2, y2) or, with hx and hy, to a box around one point. 1 is a track that can move, 2 is closed."""
        far_x, far_y = hx + reach, hy + reach
        dx, dy = x2 - x1, y2 - y1
        long = dx * dx + dy * dy
        for j in range(max(0, math.ceil((min(y1, y2) - far_y) / STEP)), min(self.rows - 1, int((max(y1, y2) + far_y) / STEP)) + 1):
            y = j * STEP
            for i in range(max(0, math.ceil((min(x1, x2) - far_x) / STEP)), min(self.cols - 1, int((max(x1, x2) + far_x) / STEP)) + 1):
                x = i * STEP
                t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / long)) if long else 0.0
                a, b = max(abs(x - x1 - t * dx) - hx, 0.0), max(abs(y - y1 - t * dy) - hy, 0.0)
                if a * a + b * b < reach * reach:
                    for g in grids:
                        if g[j * self.cols + i] < value:
                            g[j * self.cols + i] = value

    def _walls(self, net: str, width: float) -> tuple[bytearray, bytearray, bytearray]:
        """Front, back and the places for a via, closed by the edge and by pads. They never change, so they are made once."""
        if (net, width) not in self.hard:
            half, (size, drill) = width / 2, via_for(width)
            grids = bytearray(self.size), bytearray(self.size), bytearray(self.size)
            for g, reach in zip(grids, (half + EDGE_MM, half + EDGE_MM, size / 2 + EDGE_MM)):
                for j in range(self.rows):
                    for i in range(self.cols):
                        if not (reach <= i * STEP <= self.width - reach and reach <= j * STEP <= self.height - reach):
                            g[j * self.cols + i] = 2
            for p in self.pads:
                r = min(p["hx"], p["hy"]) if p["round"] else 0
                place = p["x"], p["y"], p["x"], p["y"], p["hx"] - r, p["hy"] - r
                if p["net"] != net:
                    self._stamp([grids[k] for k, side in enumerate(("front", "back")) if p[side]], *place, r + half + self.gap)
                self._stamp([grids[2]], *place, r + size / 2 + self.gap)  # its own pads too: solder would run into the hole
                if p["hole"]:
                    hole = p["hole_x"], p["hole_y"], p["hole_x"], p["hole_y"], 0, 0
                    self._stamp([grids[2]], *hole, (p["hole"] + drill) / 2 + 0.3)
                    if p["net"] != net:
                        self._stamp(list(grids[:2]), *hole, p["hole"] / 2 + half + 0.3)
            self.hard[net, width] = grids
        return self.hard[net, width]

    def _closed(self, net: str, width: float, own_vias: list[dict]) -> list[bytearray]:
        """The walls, and on top of them the tracks and vias that other nets have now."""
        grids = [bytearray(g) for g in self._walls(net, width)]
        half, (size, drill) = width / 2, via_for(width)
        for other, (tracks, vias) in self.made.items():
            if other == net:
                continue
            for t in tracks:
                self._stamp([grids[t["layer"]]], *t["a"], *t["b"], 0, 0, t["width"] / 2 + half + self.gap, 1)
                self._stamp([grids[2]], *t["a"], *t["b"], 0, 0, (t["width"] + size) / 2 + self.gap, 1)
            for v in vias:
                self._stamp(grids[:2], *v["at"], *v["at"], 0, 0, v["size"] / 2 + half + self.gap, 1)
                self._stamp([grids[2]], *v["at"], *v["at"], 0, 0, (v["size"] + size) / 2 + self.gap, 1)
        for v in own_vias:
            self._stamp([grids[2]], *v["at"], *v["at"], 0, 0, (v["drill"] + drill) / 2 + 0.3)
        return grids

    def _cells(self, pad: dict) -> set[int]:
        """Grid points well inside a pad, on each layer it has. KiCad joins a track with a pad when the track ends in it."""
        near = 0.6
        ci, cj = round(pad["x"] / STEP), round(pad["y"] / STEP)
        ri, rj = int(pad["hx"] / STEP), int(pad["hy"] / STEP)
        flat = {j * self.cols + i for j in range(cj - rj, cj + rj + 1) for i in range(ci - ri, ci + ri + 1) if 0 <= i < self.cols and 0 <= j < self.rows
                and ((i * STEP - pad["x"]) / pad["hx"]) ** 2 + ((j * STEP - pad["y"]) / pad["hy"]) ** 2 <= near * near}
        return {c + layer * self.size for c in flat for layer, side in enumerate(("front", "back")) if pad[side]}

    def _way(self, start: set[int], goal: set[int], grids: list[bytearray], price: float | None) -> list[int] | None:
        """A* from everything that is joined already to one pad. `price` is what a step over a movable track costs. None: not allowed."""
        cols, n, no_via, dear = self.cols, self.size, grids[2], self.dear
        limit = 0 if price is None else 1
        layer_cost = (1.0, 1.5)  # the ground area on the back should stay in one piece
        xs, ys = [c % n % cols for c in goal], [c % n // cols for c in goal]
        if not xs:
            return None
        x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)

        def left(c: int) -> float:
            i, j = c % n % cols, c % n // cols
            dx = x1 - i if i < x1 else i - x2 if i > x2 else 0
            dy = y1 - j if j < y1 else j - y2 if j > y2 else 0
            return dx + 0.414 * dy if dx > dy else dy + 0.414 * dx

        # A slanted step needs both corners free, or it would cut one that no grid point sees.
        moves = [(dj * cols + di, math.hypot(di, dj), dj * cols if di and dj else 0, di if di and dj else 0) for dj in (-1, 0, 1) for di in (-1, 0, 1) if di or dj]
        cost, came, done, heap = {}, {}, set(), []
        for c in start:
            if grids[c // n][c % n] <= limit:
                cost[c] = 0.0
                heap.append((left(c), c))
        heapq.heapify(heap)
        while heap:
            _, c = heapq.heappop(heap)
            if c in done:
                continue
            done.add(c)
            if c in goal:
                path = [c]
                while path[-1] in came:
                    path.append(came[path[-1]])
                return path[::-1]
            if not len(done) % 5000 and time.monotonic() > self.until + 20:
                return None
            layer, flat = divmod(c, n)
            busy, here, before = grids[layer], cost[c], c - came[c] if c in came else 0
            for d, w, da, db in moves:
                mark = busy[flat + d]
                if mark > limit or (da and (busy[flat + da] > mark or busy[flat + db] > mark)):
                    continue
                nxt = c + d
                if nxt in done:
                    continue
                w = here + w * layer_cost[layer] + (0.4 if before and before != d else 0) + (price + dear.get(nxt, 0) if mark else 0)
                if w < cost.get(nxt, math.inf):
                    cost[nxt], came[nxt] = w, c
                    heapq.heappush(heap, (w + left(nxt), nxt))
            mark = max(no_via[flat], grids[1 - layer][flat])
            nxt = flat + (1 - layer) * n
            if mark <= limit and nxt not in done:
                w = here + 12 + (4 * price + dear.get(nxt, 0) if mark else 0)
                if w < cost.get(nxt, math.inf):
                    cost[nxt], came[nxt] = w, c
                    heapq.heappush(heap, (w + left(nxt), nxt))
        return None

    def _spot(self, c: int) -> tuple[float, float]:
        return round(c % self.size % self.cols * STEP, 4), round(c % self.size // self.cols * STEP, 4)

    def _flood(self, seeds: set[int], open_: bytearray) -> set[int]:
        """The part of the ground area that hangs together with these points of the back."""
        found = {c for c in seeds if c >= self.size and not open_[c - self.size]}
        todo = list(found)
        while todo:
            c = todo.pop()
            for d in (1, -1, self.cols, -self.cols):
                if c + d not in found and not open_[c + d - self.size]:
                    found.add(c + d)
                    todo.append(c + d)
        return found

    def _net(self, net: str, price: float | None) -> tuple[bool, set[str]]:
        """Routes one net. Says if it is whole, and which nets it crosses."""
        tracks, vias, crossed, n = [], [], set(), self.size
        self.made.pop(net, None)
        # Pads that carry little current come last and with a thin track, so no heavy current ever runs through one.
        heavy = [p for p in self.ends[net] if not p.get("thin")]
        light = [p for p in self.ends[net] if p.get("thin")]
        whole, joined, tree, area = True, [], set(), None
        if net == self.zone:
            area = self._closed(net, self.widths[net] + 2 * (ZONE_GAP_MM - self.gap), [])[1]
            parts = []
            for p in heavy + light:
                if not any(self._cells(p) & part for part in parts):
                    parts.append(self._flood(self._cells(p), area))
            tree = max(parts, key=lambda part: sum(bool(self._cells(p) & part) for p in heavy))
        for group, width in ((heavy, self.widths[net]), (light, self.thin_mm)):
            todo = list(group)
            if not joined and todo:
                first = next((p for p in todo if self._cells(p) & tree), todo[0])
                todo.remove(first)
                joined.append(first)
                tree |= self._cells(first)
            grids = self._closed(net, width, vias) if todo else []
            size, drill = via_for(width)
            while todo:
                pad = min(todo, key=lambda p: min(math.hypot(p["x"] - q["x"], p["y"] - q["y"]) for q in joined))
                todo.remove(pad)
                joined.append(pad)
                cells = self._cells(pad)
                if area is not None and cells & tree:
                    continue
                near = {c for c in tree if abs(c % n % self.cols * STEP - pad["x"]) < 12 and abs(c % n // self.cols * STEP - pad["y"]) < 12} if area is not None else tree
                if not (path := self._way(near, cells, grids, price) or (self._way(tree, cells, grids, price) if near is not tree else None)):
                    whole = False
                    continue
                begin = 0
                for k in range(1, len(path)):
                    if path[k] // n != path[k - 1] // n:
                        vias.append({"net": net, "at": self._spot(path[k]), "size": size, "drill": drill})
                        if grids[2][path[k] % n] == 1:
                            crossed |= self._touching(net, self._spot(path[k]), size / 2, None, path[k])
                        self._stamp([grids[2]], *self._spot(path[k]), *self._spot(path[k]), 0, 0, drill + 0.3)
                        begin = k
                    elif k + 1 == len(path) or path[k + 1] - path[k] != path[k] - path[k - 1]:
                        tracks.append({"net": net, "a": self._spot(path[begin]), "b": self._spot(path[k]), "width": width, "layer": path[k] // n})
                        begin = k
                for c in path:
                    if grids[c // n][c % n] == 1:
                        crossed |= self._touching(net, self._spot(c), width / 2, c // n, c)
                tree |= cells | set(path)
                if area is not None:
                    tree |= self._flood(set(path), area)
        self.made[net] = tracks, vias
        return whole, crossed

    def _touching(self, net: str, at: tuple[float, float], half: float, layer: int | None, cell: int) -> set[str]:
        """Nets with a track or via too near to this point. The place gets dearer for everyone."""
        self.dear[cell] = self.dear.get(cell, 0) + 3
        found = set()
        for other, (tracks, vias) in self.made.items():
            if other != net and (any((layer is None or t["layer"] == layer) and _distance(at, t["a"], t["b"]) < t["width"] / 2 + half + self.gap for t in tracks)
                                 or any(math.dist(at, v["at"]) < v["size"] / 2 + half + self.gap for v in vias)):
                found.add(other)
        return found

    def run(self) -> tuple[list[dict], list[dict], list[str]]:
        """Tracks, vias and the nets that found no way."""
        self.until = time.monotonic() + ROUTE_SECONDS
        far = lambda net: (lambda p: max(x["x"] for x in p) - min(x["x"] for x in p) + max(x["y"] for x in p) - min(x["y"] for x in p))(self.ends[net])
        queue = sorted((n for n, p in self.ends.items() if len(p) > 1), key=lambda n: (n == self.zone, -self.widths[n], far(n), n))
        tries, lost = dict.fromkeys(queue, 0), set()
        while queue:
            net = queue.pop(0)
            tries[net] += 1
            late = time.monotonic() > self.until or tries[net] > ROUTE_TRIES
            whole, crossed = self._net(net, None if late else 5.0 + 2 * tries[net])
            lost = lost - {net} if whole else lost | {net}
            if self.zone in self.made and net != self.zone:
                crossed.add(self.zone)  # the area on the back has changed
            for other in sorted(crossed):
                self.made.pop(other, None)
                queue.append(other)
            queue.sort(key=lambda n: n == self.zone)  # the ground area is what the others leave
        return [t for made in self.made.values() for t in made[0]], [v for made in self.made.values() for v in made[1]], sorted(lost)


def _distance(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy))) if dx or dy else 0.0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


# --- KiCad ---

def parse_drc(text: str) -> dict:
    """Findings from kicad-cli's JSON report. Anything that is not such a report is an error, never a clean result."""
    try:
        report = json.loads(text)
        lists = report["violations"], report["unconnected_items"]
        if not all(isinstance(x, list) for x in lists) or not str(report["kicad_version"]):
            raise ValueError
        found, open_ends = ([{"severity": str(v["severity"]), "type": str(v["type"])[:80], "text": str(v["description"])[:300], "where": [str(i["description"])[:200] for i in v["items"][:5]]} for v in x] for x in lists)
        if any(v["severity"] not in ("error", "warning") for v in found):
            raise ValueError
        nets = {m[1] for v in open_ends for w in v["where"] if (m := re.search(r"\[([^\]]+)\]", w))}
        if open_ends and not nets:
            raise ValueError
    except (ValueError, KeyError, TypeError) as e:
        raise AgentError("KiCad's report could not be read") from e
    by = lambda severity: [v for v in found if v["severity"] == severity]
    return {"errors": by("error"), "warnings": by("warning"), "unconnected": len(open_ends), "open_nets": sorted(nets)}


def status_of(drc: dict) -> str:
    return "has_errors" if drc["errors"] else "not_routed" if drc["unconnected"] else "rule_checked"


def _bom(s: Spec) -> str:
    out, groups = io.StringIO(), {}
    for p in s.parts:
        groups.setdefault((p.value, p.footprint), []).append(p.ref)
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["Refs", "Quantity", "Value", "Footprint"])
    safe = lambda text: "'" + text if text[:1] in ("=", "+", "-", "@") else text  # a spreadsheet would run it as a formula
    writer.writerows([" ".join(refs), len(refs), safe(value), footprint] for (value, footprint), refs in groups.items())
    return out.getvalue()


def make(spec: dict, tool: Callable[..., ToolResult]) -> dict:
    """The board, KiCad's findings, and the files. `tool` is Context.tool or works like it."""
    s = check_spec(spec)
    kicad = eda.find("kicad")
    if kicad.status != "available":
        raise AgentError(f"KiCad is not ready, so no board was made. {kicad.help}")
    home = Path(kicad.path).resolve().parent
    library, python = home.parent / "share/kicad/footprints", home / ("python.exe" if Path(kicad.path).suffix.lower() == ".exe" else "python3")
    if not library.is_dir() or not python.is_file():
        raise AgentError("This KiCad has no footprint library or no Python of its own")
    exists = lambda name: (library / f"{name.split(':')[0]}.pretty" / f"{name.split(':')[1]}.kicad_mod").is_file()
    if missing := sorted({p.footprint for p in s.parts if not exists(p.footprint)}):
        raise AgentError(f"KiCad's library has no footprint {', '.join(missing)}")
    with tempfile.TemporaryDirectory(prefix="dagsmith-board-") as temp:
        folder = Path(temp)

        def run(what: str, exe: Path | str, args: list[str], seconds: float, made: str = "") -> ToolResult:
            ran = tool(what, exe, args, SafetyClass.SOFTWARE_EXECUTION, seconds, cwd=folder)
            if not ran.ok or (made and not (folder / made).is_file()):
                raise AgentError(f"{what} did not work: " + (f"it took over {seconds:g} seconds" if ran.timed_out else ran.output.strip()[-300:] or "it wrote no file"))
            return ran

        def ask(what: str, job: dict) -> dict:
            (folder / f"{what}.json").write_text(json.dumps(job), "utf-8")
            run(f"KiCad board {what}", python, ["-I", str(SCRIPT), what, f"{what}.json", f"{what}-answer.json"], 120, f"{what}-answer.json")
            return json.loads((folder / f"{what}-answer.json").read_text("utf-8"))

        shapes = ask("footprints", {"library": str(library), "names": sorted({p.footprint for p in s.parts} | {HOLE})})
        for p in s.parts:
            if odd := sorted(set(p.pads) - {x["number"] for x in shapes[p.footprint]["pads"]}):
                raise AgentError(f"{p.ref}: the footprint {p.footprint} has no pad {', '.join(odd)}")
        at, holes = place(s, shapes)
        parts = [{"ref": p.ref, "value": p.value, "footprint": p.footprint, "pads": p.pads, "at": at[p.ref]} for p in s.parts]
        placed = parts + [{"ref": f"H{i}", "value": "M3 hole", "footprint": HOLE, "pads": {}, "at": h} for i, h in enumerate(holes, 1)]
        thin, signal = {pad for t in s.nets.values() for pad in t.thin}, SIGNAL_MM if s.clearance_mm >= USUAL_GAP_MM else FINE_MM
        pads = []
        for p in placed:
            for pad in shapes[p["footprint"]]["pads"]:
                (x, y), (hole_x, hole_y) = _turn(pad["x"], pad["y"], p["at"][2]), _turn(pad["hole_x"], pad["hole_y"], p["at"][2])
                hx, hy = (pad["hy"], pad["hx"]) if p["at"][2] % 180 else (pad["hx"], pad["hy"])
                pads.append(pad | {"net": p["pads"].get(pad["number"], ""), "thin": f"{p['ref']} {pad['number']}" in thin, "x": p["at"][0] + x, "y": p["at"][1] + y, "hx": hx, "hy": hy, "hole_x": p["at"][0] + hole_x, "hole_y": p["at"][1] + hole_y})
        joins: dict[str, list[str]] = {}
        for p in parts:
            for pad, net in p["pads"].items():
                joins.setdefault(net, []).append(f"{p['ref']} {pad}")
        widths = {net: s.nets[net].width_mm if net in s.nets else signal for net in joins}
        ground = "GND" if "GND" in joins else ""
        tracks, vias, _ = Router(s.width_mm, s.height_mm, pads, widths, s.clearance_mm + CLEARANCE_MM - USUAL_GAP_MM, signal, ground).run()
        saved = ask("write", {"library": str(library), "file": "board.kicad_pcb", "name": s.name, "width_mm": s.width_mm, "height_mm": s.height_mm, "nets": list(joins), "parts": placed,
                              "tracks": tracks, "vias": vias, "zone": ground, "zone_gap": ZONE_GAP_MM})
        wanted = sorted([p["ref"], pad["number"], p["pads"].get(pad["number"], "")] for p in placed for pad in shapes[p["footprint"]]["pads"])
        if sorted(saved["pads"]) != wanted:
            raise AgentError("The board file does not have the connections that were asked for")
        table = "".join(f'  (lib (name "{lib}")(type "KiCad")(uri "{(library / f"{lib}.pretty").as_posix()}")(options "")(descr ""))\n' for lib in sorted({p["footprint"].split(":")[0] for p in placed}))
        (folder / "fp-lib-table").write_text(f"(fp_lib_table\n  (version 7)\n{table})\n", "utf-8")  # so KiCad can compare every footprint with its library
        if s.clearance_mm != USUAL_GAP_MM:  # KiCad reads its limits from the project file. Everything that is not named here keeps KiCad's own value
            (folder / "board.kicad_pro").write_text(json.dumps({"meta": {"filename": "board.kicad_pro", "version": 3}, "board": {"design_settings": {"rules": {"min_clearance": s.clearance_mm}}},
                "net_settings": {"meta": {"version": 5}, "classes": [{"name": "Default", "clearance": s.clearance_mm, "track_width": signal, "via_diameter": 0.8, "via_drill": 0.4}]}}, indent=1), "utf-8")
        run("KiCad board check", kicad.path, ["pcb", "drc", "--format", "json", "--severity-error", "--severity-warning", "--refill-zones", "--save-board", "--output", "drc.json", "board.kicad_pcb"], 180, "drc.json")
        report = (folder / "drc.json").read_text("utf-8", "replace")
        drc = parse_drc(report)
        status, open_nets = status_of(drc), drc.pop("open_nets")
        files: dict[str, bytes | str] = {"board.kicad_pcb": (folder / "board.kicad_pcb").read_bytes(), "drc.json": report}
        notes = list(s.notes)
        if (folder / "board.kicad_pro").is_file():
            files["board.kicad_pro"] = (folder / "board.kicad_pro").read_bytes()
        if s.clearance_mm < USUAL_GAP_MM:
            notes.append(f"The board maker must be able to make gaps of {s.clearance_mm:g} mm and tracks of {signal:g} mm. KiCad's check used this gap instead of its usual {USUAL_GAP_MM:g} mm.")
        notes += [f"{net} ends at one pad only, {ends[0]}." for net, ends in joins.items() if len(ends) < 2]
        try:
            run("KiCad board picture", kicad.path, ["pcb", "render", "--width", "1400", "--height", "1000", "--background", "opaque", "--output", "preview.png", "board.kicad_pcb"], 120, "preview.png")
            files["preview.png"] = (folder / "preview.png").read_bytes()
        except AgentError as e:  # a picture proves nothing, so a board without one is still a board
            notes.append(f"There is no picture. {e}")
        if status == "rule_checked":
            (folder / "factory").mkdir()
            run("KiCad Gerber export", kicad.path, ["pcb", "export", "gerbers", "--layers", "F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.SilkS,B.SilkS,Edge.Cuts", "--output", "factory/", "board.kicad_pcb"], 120, "factory/board-F_Cu.gtl")
            run("KiCad drill export", kicad.path, ["pcb", "export", "drill", "--excellon-separate-th", "--output", "factory/", "board.kicad_pcb"], 120, "factory/board-PTH.drl")
            run("KiCad position export", kicad.path, ["pcb", "export", "pos", "--format", "csv", "--units", "mm", "--output", "positions.csv", "board.kicad_pcb"], 120, "positions.csv")
            run("KiCad drawing export", kicad.path, ["pcb", "export", "pdf", "--mode-multipage", "--layers", "F.Cu,B.Cu,F.SilkS,F.Fab,F.Mask,B.Mask", "--common-layers", "Edge.Cuts", "--output", "layers.pdf", "board.kicad_pcb"], 120, "layers.pdf")
            packed = io.BytesIO()
            with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
                for f in sorted((folder / "factory").iterdir()):
                    z.write(f, f.name)
            files |= {"gerbers.zip": packed.getvalue(), "positions.csv": (folder / "positions.csv").read_bytes(), "layers.pdf": (folder / "layers.pdf").read_bytes(), "bom.csv": _bom(s)}
    real = {net: ends for net, ends in joins.items() if len(ends) > 1}
    return {"files": files, "drc": drc, "status": status, "routed": sum(net not in open_nets for net in real), "nets": len(real), "version": f"KiCad {kicad.version}", "not_covered": NOT_COVERED,
            "board": {"name": s.name, "width_mm": s.width_mm, "height_mm": s.height_mm, "parts": parts, "holes": len(holes), "tracks": len(tracks), "vias": len(vias), "notes": notes,
                      "nets": [{"name": net, "width_mm": widths[net], "why": s.nets[net].why if net in s.nets else "Signal, our usual width", "thin": s.nets[net].thin if net in s.nets else [], "joins": ends, "routed": net not in open_nets} for net, ends in real.items()]}}


# --- the carrier board of the project's own circuit ---

# Read on 30 December 2026. J2 is the left row and J3 the right row when the antenna points up.
PINOUT = "https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html"
DRAWING = "https://dl.espressif.com/dl/schematics/esp32_devkitc_v4_dimensions.pdf"
J2 = "3V3 EN GPIO36 GPIO39 GPIO34 GPIO35 GPIO32 GPIO33 GPIO25 GPIO26 GPIO27 GPIO14 GPIO12 GND GPIO13 GPIO9 GPIO10 GPIO11 5V".split()
J3 = "GND GPIO23 GPIO22 GPIO1 GPIO3 GPIO21 GND GPIO19 GPIO18 GPIO5 GPIO17 GPIO16 GPIO4 GPIO0 GPIO2 GPIO15 GPIO8 GPIO7 GPIO6".split()
ROWS_MM = 25.4
SCREWS = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal"
RESISTOR = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"
# Kind in the circuit: reference on the board (empty: the same), footprint, and the circuit's pin behind each pad.
FOOTPRINTS = {
    "supply": ("J1", SCREWS, "+ -"), "motor": ("J6", SCREWS, "+ -"), "switch": ("J7", SCREWS, "1 2"),
    "sensor": ("J4", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", "GND VCC AOUT"),
    "display": ("J5", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", "GND VIN DATA CLK"),
    "fuse": ("", "Fuse:Fuseholder_Cylinder-5x20mm_Stelvio-Kontek_PTF78_Horizontal_Open", "1 2"), "mosfet": ("", "Package_TO_SOT_SMD:SOT-23", "G S D"),
    "diode": ("", "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal", "K A"), "power_diode": ("", "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal", "K A"), "capacitor": ("", "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm", "+ -"), "resistor": ("", RESISTOR, "1 2")}
SPOTS = {"J1": [7, 12, 270], "J7": [7, 24.5, 270], "J6": [7, 37, 270], "F1": [38.5, 9.5, 180], "C1": [19, 21, 0], "D1": [16.5, 35, 0], "D2": [46, 50.2, 90], "Q1": [19, 43, 0], "R1": [26, 43, 0], "R2": [26, 48, 0],
         "J2": [52, 4.5, 0], "J3": [52 + ROWS_MM, 4.5, 0], "J4": [46, 8, 0], "R5": [46, 28.5, 90], "R3": [84, 28, 90], "R4": [88.5, 28, 90], "J5": [92, 11, 0]}


def irrigation_spec(circuit: dict) -> dict:
    """A carrier board for the fixed circuit of circuit.py. The ESP32 board plugs into two rows of sockets."""
    parts, used = [], set()

    def add(ref, value, footprint, pads):
        if ref not in SPOTS or ref in used:
            raise AgentError(f"The carrier board has no place for {ref}. It fits Dagsmith's own irrigation circuit only")
        used.add(ref)
        parts.append({"ref": ref, "value": value, "footprint": footprint, "pads": pads, "at": SPOTS[ref]})

    try:
        for c in eda.parts_of(circuit):
            pins = c["pins"]
            if c["kind"] == "controller":
                if lost := set(pins) - {*J2, *J3}:
                    raise AgentError(f"The ESP32 board has no pin {', '.join(sorted(lost))}")
                for ref, row in (("J2", J2), ("J3", J3)):
                    add(ref, f"Socket 1x19 for the {'left' if ref == 'J2' else 'right'} row of the ESP32-DevKitC V4 (antenna up)", "Connector_PinSocket_2.54mm:PinSocket_1x19_P2.54mm_Vertical",
                        {str(i): pins[name] for i, name in enumerate(row, 1) if name in pins})
                continue
            if c["kind"] not in FOOTPRINTS:
                raise AgentError(f"There is no footprint for {c['ref']}, a {c['kind']}")
            ref, footprint, order = FOOTPRINTS[c["kind"]]
            order = order.split()
            if set(order) != set(pins):
                raise AgentError(f"{c['ref']} has other pins than the board knows")
            value = f"{c['ref']} connector, {', '.join(f'{i} = {pins[p]}' for i, p in enumerate(order, 1))}" if ref else c["name"]
            add(ref or c["ref"], value, footprint, {str(i): pins[p] for i, p in enumerate(order, 1)})
    except (KeyError, TypeError, AttributeError) as e:
        raise AgentError("This circuit does not have the form of Dagsmith's own circuit") from e
    supply, blow = rules.SUPPLY_MA / 1000, rules.FUSE_OPENS * rules.FUSE_MA / 1000
    heavy = {"+5V": (width_for(supply), f"{supply:g} A, all that the supply can give"), "GND": (width_for(supply), f"{supply:g} A, all that the supply can give"),
             "BOARD_5V": (width_for(supply), f"{supply:g} A, all that the supply can give"), **{n: (width_for(blow), f"{blow:g} A, where the fuse opens") for n in ("PUMP_FUSED", "PUMP_5V", "PUMP_LOW")}, "+3V3": (0.5, "Small current, wider than needed")}
    by_formula = "IPC-2221 formula, outer layer, 1 oz copper, 10 C warmer"
    has = {n for p in parts for n in p["pads"].values()}
    kinds = {c["kind"] for c in circuit["components"]}
    notes = [f"ESP32-DevKitC V4: pin order from Espressif's user guide, {PINOUT}",
             f"The two pin rows are {ROWS_MM} mm apart in Espressif's drawing, {DRAWING}. Some copies of this board have another distance, so measure yours first.",
             "The antenna end of the ESP32 board is at the top edge of this board and stands over it. Keep metal away from it. The USB plug comes in from the bottom edge.",
             "Screw terminals: Phoenix MKDS 1,5/2-5.08 is our choice. Check the current it may carry in its datasheet.",
             "J1 is the 5 V supply. Its square pad is plus. Nothing on this board protects against a reversed supply.",
             "Never connect USB and the 5 V supply at the same time. This board does not stop you."]
    if "sensor" in kinds:
        notes.append("J4 for the soil sensor: the order GND, 3.3 V, signal is our choice. Do not trust the order of a ready-made cable, compare every wire.")
    if "display" in kinds:
        notes.append("J5 for the display: the order GND, 3.3 V, SDA, SCL is our choice. Compare every wire with the display.")
    if "motor" in kinds:
        notes += ["Q1 is an AO3400A in SOT-23: pad 1 gate, 2 source, 3 drain. The drawing in the maker's datasheet (https://www.aosmd.com/res/datasheets/AO3400A.pdf) shows the gate beside the pin 1 mark. Another part can have another order.",
                  "F1: the open holder for 5 x 20 mm fuses, Stelvio-Kontek PTF78, is our choice. Its metal can be touched, and only 5 V may be on it.",
                  "D1 and D2 are drawn for a DO-41 case, pad 1 is the cathode with the stripe. D2 feeds the ESP32 board and keeps its USB power away from the pump. J6 is the pump, J7 its hand switch."]
    notes.append("The cases of C1 (8 mm wide, 3.5 mm between the wires) and the resistors (1/4 W, 10.16 mm between the wires) are common sizes. Check the parts you buy.")
    return {"name": "Irrigation carrier board", "width_mm": 97, "height_mm": 60, "parts": parts, "notes": notes,
            "nets": {n: {"width_mm": w, "why": why if n == "+3V3" else f"{why}. {by_formula}"} for n, (w, why) in heavy.items() if n in has}}


# --- the API. A board is a folder data/boards/<id> with its files and record.json ---

router = APIRouter(prefix="/electronics/boards")
DB = Annotated[Session, Depends(session)]
_one, _files = threading.Lock(), threading.Lock()  # one board at a time, and no half board in a backup


def _records() -> Path:
    return config.DATA / "boards"


def _record(board_id: str) -> dict:
    file = _records() / board_id / "record.json"
    if not re.fullmatch(r"[0-9a-f]{32}", board_id) or not file.is_file():
        raise HTTPException(404, "Board not found")
    return json.loads(file.read_text("utf-8"))


def _keep(record: dict, files: dict[str, bytes | str]) -> dict:
    """All files or none: the folder gets its real name when it is complete."""
    raw = {name: body.encode() if isinstance(body, str) else body for name, body in files.items()}
    record |= {"files": [{"name": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()} for name, body in raw.items()]}
    folder, half = _records() / record["id"], _records() / f".{record['id']}"
    with _files:
        half.mkdir(parents=True)
        try:
            for name, body in raw.items():
                (half / name).write_bytes(body)
            (half / "record.json").write_text(json.dumps(record, indent=1), "utf-8")
            half.rename(folder)
        except OSError:
            shutil.rmtree(half, ignore_errors=True)
            raise
    return record


def _run(db: Session, base: dict, spec: Callable[[], dict], circuit: dict, source: str, ctx: Context) -> dict:
    """Makes one board, keeps it and leaves a record, also when it did not work."""
    db.commit()  # a board can take minutes, so no transaction stays open
    if not _one.acquire(blocking=False):
        raise HTTPException(409, "Another board is being made. Wait until it is done")
    started = time.monotonic()
    try:
        made = make(spec(), ctx.tool)
        files = made.pop("files")
        try:
            files |= eda.drawing(ctx.tool, circuit)
        except AgentError as e:  # the board stands without its drawing
            made["board"]["notes"].append(f"There is no schematic. {e}")
        record = _keep({"id": new_id()} | base | {"created_at": now().isoformat().replace("+00:00", "Z"), "seconds": round(time.monotonic() - started, 1)} | made, files)
    except (AgentError, OSError) as e:
        db.rollback()
        audit(db, "board.make", SafetyClass.SOFTWARE_EXECUTION, "failed", f"{source}: {e}", base["project_id"])
        db.commit()
        raise HTTPException(502, redact(str(e))) from e
    finally:
        _one.release()
    audit(db, "board.make", SafetyClass.SOFTWARE_EXECUTION, "ok", f"Board {record['id']} from {source}, approved: {record['approved']}. {record['status']}, "
          f"{len(record['drc']['errors'])} errors, {record['routed']} of {record['nets']} nets routed", base["project_id"])
    db.commit()
    return record


def make_reference(name: str, db: Session) -> dict:
    """The board of one of Dagsmith's own designs. It belongs to no project, and nobody has approved it."""
    design = reference.load(name)
    title = f"{design.NAME} (reference)"
    return _run(db, {"project_id": None, "project": title, "circuit_version": None, "approved": False}, design.board_spec, design.circuit(), title, Context(db, None, "pcb", title, ""))


def _spec(circuit: dict) -> dict:
    return reference.load(circuit["family"]).board_spec() if circuit.get("family") in reference.DESIGNS else irrigation_spec(circuit)


@router.post("/{project_id}", status_code=201)
def make_board(project_id: str, db: DB) -> dict:
    if project_id in reference.DESIGNS:
        return make_reference(project_id, db)
    if not (project := db.get(Project, project_id)):
        raise HTTPException(404, "Project not found")
    found = db.scalar(select(Artifact).where(Artifact.project_id == project_id, Artifact.type == "CircuitDesign").order_by(Artifact.version.desc()).limit(1))
    if not found:
        raise HTTPException(404, "This project has no circuit yet")
    decision, circuit = db.get(Decision, found.id), found.content
    base = {"project_id": project_id, "project": project.name, "circuit_version": found.version, "approved": bool(decision and decision.approved)}
    return _run(db, base, lambda: _spec(circuit), circuit, f"circuit version {found.version}", Context(db, None, "pcb", project.name, project.description, project_id=project_id))


@router.get("")
def boards(project_id: str | None = None) -> list[dict]:
    """Newest first, without the long parts."""
    rows = [json.loads(f.read_text("utf-8")) for f in _records().glob("[0-9a-f]*/record.json")]
    keys = ("id", "project_id", "project", "circuit_version", "approved", "created_at", "status", "routed", "nets", "version")
    return sorted(({k: r[k] for k in keys} | {"errors": len(r["drc"]["errors"])} for r in rows if project_id in (None, r["project_id"])), key=lambda r: r["created_at"], reverse=True)


@router.get("/{board_id}")
def one_board(board_id: str) -> dict:
    return _record(board_id)


@router.get("/{board_id}/files/{name}")
def board_file(board_id: str, name: str) -> FileResponse:
    if name not in [f["name"] for f in _record(board_id)["files"]]:
        raise HTTPException(404, "This board has no such file")
    return FileResponse(_records() / board_id / name, media_type="application/octet-stream", filename=name)


@router.get("/{board_id}/preview")
def preview(board_id: str) -> FileResponse:
    if "preview.png" not in [f["name"] for f in _record(board_id)["files"]]:
        raise HTTPException(404, "This board has no picture")
    return FileResponse(_records() / board_id / "preview.png", media_type="image/png")


def enclosure_plan(board_id: str, spec: enclosure.EnclosureIn) -> dict:
    board = _record(board_id)
    try:
        return enclosure.plan(board, spec)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/{board_id}/enclosure")
def preview_enclosure(board_id: str, spec: enclosure.EnclosureIn):
    return enclosure_plan(board_id, spec)


@router.post("/{board_id}/enclosure/pack")
def enclosure_pack(board_id: str, spec: enclosure.EnclosureIn):
    plan = enclosure_plan(board_id, spec)
    files = {f["name"]: f for f in plan["board_files"]}
    if "board.kicad_pcb" not in files:
        raise HTTPException(409, "The saved board has no KiCad board file.")
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        names = ["board.kicad_pcb", "board.kicad_pro", "circuit.kicad_sch", "drc.json"]
        if plan["board_status"] == "rule_checked":
            names += ["gerbers.zip", "positions.csv", "layers.pdf", "bom.csv"]
        included = []
        for name in names:
            if name not in files:
                continue
            path = _records() / board_id / name
            if not path.is_file() or hashlib.sha256(raw := path.read_bytes()).hexdigest() != files[name]["sha256"]:
                raise HTTPException(409, "A saved board file is missing or has changed.")
            archive.writestr(name, raw)
            included.append(name)
        archive.writestr("enclosure.scad", plan["source"])
        archive.writestr("enclosure.json", json.dumps({k: v for k, v in plan.items() if k != "source"} |
                                                     {"included_board_files": included}, indent=2))
        archive.writestr("README.md", "# Enclosure handoff\n\nReview the saved PCB and dimensions before fabrication. "
                         "Open enclosure.scad in OpenSCAD to inspect the open tray. "
                         "Check mounting coordinates, connector access, materials and fit independently. "
                         "The included board files retain their original check status.\n")
    return Response(data.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="enclosure-handoff.zip"'})
