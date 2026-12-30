"""The parts in KiCad's own symbol libraries, to look up. Nothing here comes from a part's maker, and an empty field stays empty.

The index holds the texts of every part only. Pins are read again from the file when somebody opens a part.
"""
import logging
import re
import sys
import threading
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from . import eda
from .base import AgentError

log = logging.getLogger("dagsmith.parts")
router = APIRouter(prefix="/electronics/parts")
MAX_FILE, MAX_DEPTH, MAX_PARENTS, MAX_STACK = 64_000_000, 60, 10, 500


# --- the format ---

_TOKEN = re.compile(rb'"((?:[^"\\]|\\.)*)"|([()])|[^\s()"]+|"', re.S)


def _text(raw: bytes) -> str:
    text = raw.decode("utf-8", "replace")
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "r": "", "t": " "}.get(m[1], m[1]), text, flags=re.S) if "\\" in text else text


def read(data: bytes) -> list:
    """One S-expression as lists of texts. Anything else is refused."""
    root: list = []
    stack = [root]
    for m in _TOKEN.finditer(data):
        if m[2] == b"(":
            stack[-1].append([])
            stack.append(stack[-1][-1])
            if len(stack) > MAX_DEPTH:
                raise AgentError("A KiCad library is nested too deep")
        elif m[2] == b")":
            stack.pop()
            if not stack:
                break
        elif m[0] == b'"':
            raise AgentError("A KiCad library has a text without an end")
        else:
            stack[-1].append(_text(m[1] if m[1] is not None else m[0]))
    if len(stack) != 1 or len(root) != 1 or not isinstance(root[0], list):
        raise AgentError("A KiCad library is damaged: its brackets do not fit")
    return root[0]


def _symbols(data: bytes) -> list[bytes]:
    """The text of each part. KiCad writes every part on a line with one tab. A file that looks different is walked bracket by bracket, which is much slower."""
    if not data.lstrip().startswith(b"(kicad_symbol_lib"):
        raise AgentError("This is not a KiCad symbol library")
    quick = re.split(rb'\n\t(?=\(symbol ")', data.replace(b"\r\n", b"\n") if b"\r" in data else data)[1:]
    if len(quick) == len(re.findall(rb'\(property\s+(?:private\s+)?"Value"\s', data)):  # every part has one
        return quick
    found, depth, start = [], 0, 0
    for m in _TOKEN.finditer(data):
        if m[2] == b"(":
            depth += 1
            start = m.start() if depth == 2 else start
        elif m[2] == b")":
            if depth == 2 and re.match(rb"\(symbol\s", data[start:start + 40]):
                found.append(data[start:m.end()])
            depth -= 1
    return found


_NAME = re.compile(rb'\(symbol\s+"((?:[^"\\]|\\.)*)"')
_EXTENDS = re.compile(rb'\(extends\s+"((?:[^"\\]|\\.)*)"')
_PROPERTY = re.compile(rb'\(property\s+(?:private\s+)?"(Footprint|Datasheet|Description|ki_description|ki_keywords|Sim[._](?:Device|Library|Name|Enable))"\s+"((?:[^"\\]|\\.)*)"')
_NUMBER = re.compile(rb'\(number\s+"((?:[^"\\]|\\.)*)"')


def _numbers(text: str) -> list[str]:
    """KiCad writes pins that lie on each other as [1,3,5-7]."""
    if text[:1] != "[" or not re.fullmatch(r"\[[^\[\]]+\]", text):
        return [text]
    out = []
    for item in text[1:-1].split(","):
        m = re.fullmatch(r"\s*([A-Za-z]*)(\d+)\s*-\s*\1(\d+)\s*", item)
        if m and 0 <= int(m[3]) - int(m[2]) < MAX_STACK:
            out += [f"{m[1]}{n}" for n in range(int(m[2]), int(m[3]) + 1)]
        else:
            out.append(item.strip())
    return out


def _shown(text: str) -> str:
    """In a name KiCad writes some signs as words, and ~ alone means empty."""
    return "" if text.strip() == "~" else re.sub(r"\{(slash|backslash|colon|space|lt|gt|dblquote)\}", lambda m: {"slash": "/", "backslash": "\\", "colon": ":", "space": " ", "lt": "<", "gt": ">", "dblquote": '"'}[m[1]], text).strip()


# --- the index ---

class Part(BaseModel):
    library: str
    name: str
    description: str
    keywords: str
    datasheet: str
    footprint: str
    pins: int
    has_simulation_model: bool


class Pin(BaseModel):
    number: str
    name: str
    type: str
    unit: int  # 0 belongs to every unit


class PartDetail(Part):
    pin_list: list[Pin]
    units: list[int]
    extends: str  # the part whose drawing and pins it shares


# library -> (files, {name: (description, keywords, datasheet, footprint, pins, has a model)}). Tuples and shared texts, because there are more than 20 000 parts.
Index = dict[str, tuple[tuple[Path, ...], dict[str, tuple[str, str, str, str, int, bool]]]]
_lock = threading.Lock()  # so two first searches do not read everything twice
_known: tuple[Path, Index] | None = None


def _library(files: tuple[Path, ...]) -> dict[str, tuple[str, str, str, str, int, bool]]:
    raw: dict[str, tuple[str, dict[str, str], int]] = {}
    for file in files:
        if file.stat().st_size > MAX_FILE:
            raise AgentError(f"{file.name} is too large")
        for block in _symbols(file.read_bytes()):
            if not (name := _NAME.match(block)):
                raise AgentError(f"{file.name} has a part without a name")
            parent = _EXTENDS.search(block)
            raw[_text(name[1])] = (_text(parent[1]) if parent else "", {k.decode(): _shown(_text(v)) for k, v in _PROPERTY.findall(block)}, len({n for x in set(_NUMBER.findall(block)) for n in _numbers(_text(x))}))
    out, parents = {}, {k: v[0] for k, v in raw.items()}
    for name in raw:
        fields, pins = {}, 0
        for step in _line(name, parents):
            fields, pins = raw[step][1] | fields, pins or raw[step][2]
        model = fields.get("Sim.Enable", "1") != "0" and any(fields.get(f"Sim{dot}{k}") for dot in "._" for k in ("Device", "Library", "Name"))
        texts = (fields.get("Description") or fields.get("ki_description", ""), fields.get("ki_keywords", ""), fields.get("Datasheet", ""), fields.get("Footprint", ""))
        out[_shown(name)] = (*map(sys.intern, texts), pins, model)
    return out


def _line(name: str, parents: dict[str, str]) -> list[str]:
    """The part, the one it extends, and so on."""
    line = [name]
    while up := parents[line[-1]]:
        if up not in parents or up in line or len(line) > MAX_PARENTS:
            raise AgentError(f"The part {name} extends {up}, which cannot be read")
        line.append(up)
    return line


def _folder() -> Path:
    tool = eda.find("kicad")
    if not tool.path:
        raise HTTPException(404, f"KiCad is not installed, so there is no parts library to search. {tool.help}")
    folder = Path(tool.path).parents[1] / "share" / "kicad" / "symbols"
    if not folder.is_dir():
        raise HTTPException(404, f"KiCad was found, but its symbol libraries are not in {folder}. Install KiCad with its libraries")
    return folder


def index() -> Index:
    """Read once, at the first search. A library that cannot be read is left out, so it never hides the others."""
    global _known
    with _lock:
        if _known and _known[0].is_dir():
            return _known[1]
        folder, made = _folder(), {}
        for entry in sorted(folder.iterdir()):  # one file, or a folder with one file for each part
            files = tuple(sorted(entry.glob("*.kicad_sym"))) if entry.is_dir() else (entry,) if entry.suffix == ".kicad_sym" else ()
            if files:
                try:
                    made[re.sub(r"\.kicad_sym(dir)?$", "", entry.name)] = (files, _library(files))
                except (AgentError, OSError) as e:
                    log.warning("KiCad's library %s is left out: %s", entry.name, e)
        if not made:
            raise HTTPException(404, f"No symbol library could be read in {folder}")
        _known = (folder, made)
        return made


def _part(library: str, name: str, row: tuple) -> dict:
    return dict(zip(Part.model_fields, (library, name, *row)))


@router.get("")
def search(q: Annotated[str, Query(max_length=100)] = "", library: Annotated[str, Query(max_length=100)] = "", limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[Part]:
    words, whole, wanted = q.lower().split(), q.lower().strip(), library.lower().strip()
    found = []
    for lib, (_, parts) in index().items():
        if wanted not in lib.lower():
            continue
        for name, row in parts.items():
            low = name.lower()
            text = f"{low} {row[0]} {row[1]} {lib}".lower()
            if all(w in text for w in words):
                found.append(((low != whole, not low.startswith(whole), whole not in low, low, lib), lib, name, row))
    return [Part(**_part(*x[1:])) for x in sorted(found, key=lambda x: x[0])[:limit]]


@router.get("/{library}/{name:path}")
def one(library: str, name: str) -> PartDetail:
    files, parts = index().get(library, ((), {}))
    if name not in parts:
        raise HTTPException(404, "The library has no part with this name")
    try:
        blocks = {_shown(_text(_NAME.match(b)[1])): b for file in files for b in _symbols(file.read_bytes())}
        parents = {n: _shown(_text(m[1])) if (m := _EXTENDS.search(b)) else "" for n, b in blocks.items()}
        line = _line(name, parents)
        # The part that has the drawing. Its inner symbols are called name_unit_style, and the second style is the same part drawn in another way.
        drawn = next((x for x in (read(blocks[n][:_end(blocks[n])]) for n in line) if any(isinstance(y, list) and y[:1] == ["symbol"] for y in x)), [])
        pins, units = {}, set()
        for inner in (x for x in drawn if isinstance(x, list) and x[:1] == ["symbol"]):
            unit = int(inner[1].rsplit("_", 2)[1])
            units.add(unit)
            for p in (x for x in inner if isinstance(x, list) and x[:1] == ["pin"]):
                has = {x[0]: x[1] for x in p if isinstance(x, list) and len(x) > 1 and x[0] in ("name", "number")}
                for number in _numbers(has["number"]):
                    pins.setdefault((unit, number), Pin(number=number, name=_shown(has.get("name", "")), type=p[1], unit=unit))
    except (AgentError, OSError, KeyError, IndexError, ValueError, TypeError) as e:
        raise HTTPException(502, f"KiCad's library {library} could not be read again. Start Dagsmith again if KiCad was updated") from e
    order = lambda p: [int(x) if x.isdecimal() else x for x in re.split(r"(\d+)", p.number)]
    return PartDetail(**_part(library, name, parts[name]), pin_list=sorted(pins.values(), key=order), units=sorted(units - {0}) or [1], extends=line[1] if len(line) > 1 else "")


def _end(block: bytes) -> int:
    """Where the part ends. Behind the last one stands the bracket of the library."""
    depth = 0
    for m in _TOKEN.finditer(block):
        depth += {b"(": 1, b")": -1}.get(m[2], 0)
        if not depth:
            return m.end()
    raise AgentError("A KiCad library is damaged: its brackets do not fit")
