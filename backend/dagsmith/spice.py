"""Reads a SPICE netlist by a strict list of what is allowed, runs it in a simulator and measures the result.

A simulator never sees your text. It gets a netlist that is written again from the lines that were understood, so what is not on the list cannot reach it.
A run that failed has no curve and no value.
"""
import csv
import hashlib
import io
import json
import math
import os
import random
import re
import sys
import tempfile
import threading
import time
from array import array
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path

from . import eda
from .base import AgentError
from .capabilities import NGSPICE_RUN
from .safety import SafetyClass, redact, run_tool

MAX_BYTES, MAX_LINES, MAX_LINE, MAX_DEPTH, MAX_PARTS = 64_000, 2000, 4000, 5, 5000
MAX_POINTS = 200_000  # what one analysis may ask for
MAX_STORED = 1_000_000  # what one run may give back: a simulator adds steps of its own
MAX_VALUES = 20_000_000  # all runs, curves and points of a variation together, about 160 MB for a moment
MAX_RUNS, MAX_CORNER_PARTS, MAX_MEASURES = 200, 6, 30
CURVES, PICTURE = 12, 2000  # what is kept for the chart
SECONDS = 120


class Refused(AgentError):
    """Dagsmith will not run this. The text says why."""


class Busy(AgentError):
    pass


# --- numbers and names ---

SCALE = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "mil": 25.4e-6, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}
WRITE = "Write 4.7k, not 4k7, and 1, not 1A"
_NUMBER = re.compile(r"([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)([a-z]*)", re.I)
_NET = r"[A-Za-z0-9_.+-]{1,40}"
OWN_NAMES = {"time", "frequency", "temper", "hertz"}  # a dot means a net inside a subcircuit
_NAME = r"[A-Za-z0-9_.-]{1,40}"


def number(text: str) -> float | None:
    """A number as SPICE reads it: 10k, 4.7u, 1meg, 5V. None when it is not one, and also for 4k7, which ngspice reads as 4k and LTspice as 4.7k, and for 1A, which ngspice reads as 1 atto."""
    if not (m := _NUMBER.fullmatch(text)) or m[2][:1] in ("a", "A"):
        return None
    tail = m[2].lower()
    value = float(f"{float(m[1]) * next((v for k, v in SCALE.items() if len(k) > 1 and tail.startswith(k)), SCALE.get(tail[:1], 1)):.15g}")
    return value if math.isfinite(value) else None


def _real(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) <= 1e300


def _plain(text: str, where: str) -> float:
    if (value := number(text)) is None:
        raise Refused(f"{where}: {text!r} is not a number that every simulator reads the same way. {WRITE}")
    return value


# --- reading a netlist ---

LETTERS = {  # what a part may be, and the names of its pins
    "R": ("resistor", ("1", "2")), "C": ("capacitor", ("1", "2")), "L": ("inductor", ("1", "2")), "K": ("coupling", ()),
    "V": ("voltage source", ("+", "-")), "I": ("current source", ("+", "-")), "E": ("controlled voltage", ("+", "-", "C+", "C-")), "G": ("controlled current", ("+", "-", "C+", "C-")),
    "F": ("controlled current", ("+", "-")), "H": ("controlled voltage", ("+", "-")), "B": ("formula source", ("+", "-")), "D": ("diode", ("A", "K")), "Q": ("transistor", ("C", "B", "E", "S")),
    "J": ("jfet", ("D", "G", "S")), "M": ("mosfet", ("D", "G", "S", "B")), "S": ("switch", ("1", "2", "C+", "C-")), "W": ("switch", ("1", "2")), "T": ("line", ("1+", "1-", "2+", "2-")), "X": ("subcircuit", ())}
MODELS = {"D": {"D"}, "Q": {"NPN", "PNP"}, "M": {"NMOS", "PMOS", "VDMOS"}, "J": {"NJF", "PJF"}, "S": {"SW"}, "W": {"CSW"}, "R": {"R"}, "C": {"C"}, "L": {"L"}}
SOURCE_WORDS = {"dc", "ac", "pulse", "sin", "exp", "sffm", "am", "pwl", "trnoise", "trrandom"}
OPTIONS = {"reltol", "abstol", "vntol", "chgtol", "gmin", "trtol", "pivtol", "pivrel", "method", "maxord", "itl1", "itl2", "itl4", "temp", "tnom", "cshunt", "rshunt", "noopiter", "gminsteps", "srcsteps"}
NOT_USED = {".op", ".dc", ".tran", ".ac", ".noise", ".meas", ".measure", ".print", ".plot", ".save", ".probe"}
WHY_NOT = {".include": "it reads another file", ".inc": "it reads another file", ".incl": "it reads another file", ".lib": "it reads another file. Copy the .model lines you need into the netlist", ".control": "it holds commands for the simulator's own shell",
           ".endc": "it holds commands for the simulator's own shell", ".exec": "it starts a program", ".step": "use the variation of the run for this", ".tf": "this analysis is not supported", ".four": "this analysis is not supported"}
_FILE = re.compile(r"""["`\\]|//|file|\.(?:txt|csv|dat|wav|lib|cir|net|mod|sub|raw)\b""", re.I)
_TEXT = re.compile(r"[\w\s.+\-*/()<>=!&|?:,^%{}']*", re.ASCII)
_EXPRESSION = r"\{[^{}]*\}|'[^']*'"


@dataclass
class Netlist:
    circuit: dict
    lines: list[tuple[str, str]] = field(default_factory=list)  # (part or "", the line that a simulator gets)
    values: dict[str, tuple[float, str, str]] = field(default_factory=dict)  # part: its number, and the line before and after it
    sources: set[str] = field(default_factory=set)
    currents: set[str] = field(default_factory=set)  # parts whose current a simulator stores by itself
    has_ac: bool = False

    @property
    def nets(self) -> set[str]:
        return {n["name"] for n in self.circuit["nets"]}

    def write(self, cards: Sequence[str] = (), values: dict[str, float] | None = None) -> str:
        """The text for the simulator. The first line is ours, because some first lines are commands."""
        out = ["* Written by Dagsmith from a checked netlist"]
        for ref, line in self.lines:
            if values and ref in values:
                _, before, after = self.values[ref]
                line = f"{before}{values[ref]:.12g}{after}"
            out.append(line)
        return "\n".join([*out, *cards, ".end"]) + "\n"


def _net(name: str, where: str) -> str:
    if not re.fullmatch(_NET, name):
        raise Refused(f"{where}: {name[:60]!r} cannot be the name of a net. Use letters, digits and _ + -")
    if name.lower() in OWN_NAMES or re.search(r"\.|-sweep$|_spectrum$", name, re.I):
        raise Refused(f"{where}: rename the net {name}. A simulator uses this name for something else")
    return "0" if name.lower() == "gnd" else name.lower()


def _logical(text: str) -> tuple[str, list[tuple[int, str]]]:
    """The title, and every line that is not a comment, with its continuations joined."""
    if len(text) > MAX_BYTES:
        raise Refused(f"The netlist is longer than {MAX_BYTES // 1000} kB")
    if odd := re.search(r"[^\t\n\x20-\x7e]", text):
        raise Refused(f"Line {text.count(chr(10), 0, odd.start()) + 1} has the character {odd[0]!r}. Only plain ASCII text is read the same way everywhere. Write u for micro")
    raw = text.split("\n")
    if len(raw) > MAX_LINES:
        raise Refused(f"The netlist has more than {MAX_LINES} lines")
    out, ended = [], False
    for n, line in enumerate(raw, 1):
        if re.match(r"\s*\*\s*(#|ng_script)", line, re.I):
            raise Refused(f"Line {n} is a hidden command for ngspice, not a comment")
        line = re.split(r";|(?:^|\s)\$(?:\s|$)", line)[0].strip()
        if n == 1 or not line or line[0] == "*":
            continue
        if ended:
            raise Refused(f"Line {n} stands after .end, so a simulator would not read it")
        if line[0] == "+":
            if not out:
                raise Refused(f"Line {n} continues a line that is not there")
            out[-1] = (out[-1][0], f"{out[-1][1]} {line[1:].strip()}")
        elif line.lower() == ".end":
            ended = True
        else:
            out.append((n, line))
    title = raw[0].strip()
    if title.startswith(".") or (re.match(r"[A-Za-z]\w*\d\w*\s+\S+\s+\S+\s+\S", title) and title[0].upper() in LETTERS):
        raise Refused(f"The first line of a netlist is always its title, so {title[:60]!r} would not be read. Put a title above it")
    return title.lstrip("* ").strip()[:200], out


def _checked(text: str, where: str) -> str:
    if odd := _FILE.search(text):
        raise Refused(f"{where} has {odd[0]!r}. Quotes, paths and files are not allowed in a netlist")
    if not _TEXT.fullmatch(text):
        raise Refused(f"{where} has a character that is not allowed: {next(c for c in text if not _TEXT.fullmatch(c))!r}")
    if len(text) > MAX_LINE:
        raise Refused(f"{where} is too long")
    for a, b in ("()", "{}"):
        if text.count(a) != text.count(b):
            raise Refused(f"{where} has a {a} or {b} without its other half")
    # Numbers in formulas and after =. Net names are taken out first: v(5a) is a net.
    for part in re.findall(rf"{_EXPRESSION}|=[^={{']*", re.sub(r"\b[vi]\([^()]*\)", " ", text, flags=re.I)):
        for m in re.finditer(r"(?<![\w.])(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?([a-z_]\w*)", part, re.I):
            if m[1][0] in "aA" or re.search(r"[\d_]", m[1]):
                raise Refused(f"{where}: {m[0]!r} is not a number that every simulator reads the same way. {WRITE}")
    return text


def _pairs(text: str, where: str) -> dict[str, str]:
    """name=value name=value"""
    found = dict(re.findall(rf"(\w+)\s*=\s*({_EXPRESSION}|[^\s=]+)", text))
    if re.sub(rf"\w+\s*=\s*(?:{_EXPRESSION}|[^\s=]+)", "", text).strip() or not found:
        raise Refused(f"{where}: {text[:80]!r} is not a list of name=value")
    return found


def _source(ref: str, rest: str, where: str) -> bool:
    """Refuses a source with a word that is not known. True when it has a part for the frequency analysis."""
    words = re.findall(rf"{_EXPRESSION}|[^\s(),]+", rest.lower())
    for w in words:
        if not (w in SOURCE_WORDS or w[0] in "{'" or number(w) is not None or re.fullmatch(rf"(?:r|td)=(?:{_EXPRESSION}|[-+.\w]+)", w)):
            raise Refused(f"{where}: {ref} has {w[:40]!r}, which Dagsmith does not know in a source" + (f". {WRITE}" if w[0].isdigit() else ""))
    return "ac" in words


def _part(n: int, line: str, models: dict[str, str], subs: dict[str, dict]) -> tuple[dict, str, tuple | None]:
    """One part: what it is, its line for the simulator, and where its number stands."""
    where, words = f"Line {n}", line.split()
    ref, letter = words[0].upper(), words[0][0].upper()
    if letter == "A":
        raise Refused(f"{where}: A parts are different in each simulator, and some read files. They are not supported")
    if letter not in LETTERS or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,29}", ref):
        raise Refused(f"{where}: {words[0][:40]!r} is not a part that Dagsmith knows. A part starts with one of {' '.join(LETTERS)}")
    where += f", {ref}"
    kind, names = LETTERS[letter]
    known = lambda i: len(words) > i and models.get(words[i].lower()) in MODELS[letter]
    if letter == "X":
        plain = next((i for i, w in enumerate(words) if "=" in w or w.lower().startswith("params:")), len(words))
        if plain < 3 or words[plain - 1].lower() not in subs:
            raise Refused(f"{where}: the subcircuit {words[plain - 1][:40]!r} is not in this netlist")
        model, count = words[plain - 1], plain - 2
        names = subs[model.lower()]["pins"]
        if count != len(names):
            raise Refused(f"{where} has {count} pins, but {model} has {len(names)}")
    elif letter in "EG":
        count = 2 if len(words) > 3 and re.match(r"(?:value|vol|cur|table|poly|laplace)\b", words[3], re.I) else 4
    elif letter in "QM":
        count = 3 if known(4) else 4
    else:
        count = len(names)
    if len(words) < count + 2:
        raise Refused(f"{where} is not complete: it needs {count} pins and a value or a model")
    pins = {name: _net(w, where) for name, w in zip(names, words[1:count + 1])}
    rest = _checked(line.split(None, count + 1)[count + 1], where)
    first, model, value, spot = rest.split()[0], "", rest, None
    head = " ".join([ref, *pins.values()])
    if letter in MODELS and letter not in "RCL":
        at = {"S": 0, "W": 1}.get(letter, 0)
        model = rest.split()[at] if len(rest.split()) > at else ""
        if models.get(model.lower()) not in MODELS[letter]:
            raise Refused(f"{where}: there is no .model line for {model[:40]!r} of the type {' or '.join(sorted(MODELS[letter]))}")
        value = " ".join(w for i, w in enumerate(rest.split()) if i != at)
    elif letter in "RCL":
        if first[0].isdigit() or first[0] in "+-.":
            spot = (_plain(first, where), f"{head} ", rest[len(first):])
            value = first
            if odd := next((w for w in re.sub(r"\s*=\s*", "=", rest[len(first):]).split() if w.lower() not in models and not re.match(r"(?:ic|tc1|tc2|rser|lser|rpar|cpar)=", w, re.I)), None):
                raise Refused(f"{where}: {odd[:40]!r} after the value would change it in the simulator, but not in the drawing. After a value only a model, ic, tc1 and tc2 are allowed")
            model = next((w for w in rest.split()[1:] if w.lower() in models), "")
        elif first.lower() in models:
            model = first
        elif first[0] not in "{'" and "=" not in rest:
            raise Refused(f"{where}: {first[:40]!r} is no value and no model in this netlist")
    elif letter in "VI":
        _source(ref, rest, where)
        # With a waveform the number in front counts only for the operating point, so it is neither the supply's voltage nor something to vary.
        if not re.search(r"\b(?:pulse|sin|exp|sffm|am|pwl|trnoise|trrandom)\b", rest, re.I) and (m := re.match(r"(?:dc\s+)?([-+.\d]\S*)(?=\s|$)", rest, re.I)) and number(m[1]) is not None:
            spot = (number(m[1]), f"{head} {rest[:m.start(1)]}", rest[m.end(1):])
    elif letter in "EGFH":
        if re.search(r"laplace|table|poly", rest, re.I):
            raise Refused(f"{where}: LAPLACE, TABLE and POLY need a part that KiCad's ngspice does not have. Use a B source with a formula")
        if letter in "EG" and count == 2 and not re.match(r"(?:value|vol|cur)\s*=|value\s*\{", rest, re.I):
            raise Refused(f"{where} needs 4 pins and a gain, or VALUE={{formula}}")
        if letter in "EG" and count == 4 and first[0] not in "{'":
            _plain(first, where)
        if letter in "FH" and (len(rest.split()) != 2 or not re.fullmatch(r"V\w*", first, re.I)):
            raise Refused(f"{where} needs the name of a voltage source and a gain")
        if letter in "FH" and rest.split()[1][0] not in "{'":
            _plain(rest.split()[1], where)
    elif letter == "B" and not re.match(r"[vi]\s*=", rest, re.I):
        raise Refused(f"{where} needs V=formula or I=formula")
    elif letter == "K" and not re.fullmatch(r"(?:L\w+\s+){2,}\S+", rest, re.I):
        raise Refused(f"{where} needs the names of its coils and a number")
    elif letter == "K" and rest.split()[-1][0] not in "{'":
        _plain(rest.split()[-1], where)
    elif letter == "T":
        _pairs(rest, where)
    elif letter == "X":
        model, value = first, line.split(None, count + 2)[count + 2] if len(words) > count + 2 else ""
        if value:
            _pairs(re.sub(r"^params:\s*", "", value, flags=re.I), where)
        rest = f"{model} {re.sub(r'^params:', '', value, flags=re.I)}".strip()
    return {"ref": ref, "kind": kind, "value": value, "model": model, "pins": pins, "line": n}, f"{head} {rest}", spot


def _size(name: str, subs: dict[str, dict], path: tuple = ()) -> int:
    """How many parts a subcircuit makes in the end."""
    if name in path:
        raise Refused(f"The subcircuit {name} contains itself")
    if len(path) >= MAX_DEPTH:
        raise Refused(f"Subcircuits are nested more than {MAX_DEPTH} deep")
    if "size" not in subs[name]:
        subs[name]["size"] = subs[name]["parts"] + sum(_size(x, subs, (*path, name)) for x in subs[name]["uses"])
    return subs[name]["size"]


def read(text: str) -> Netlist:
    text = text.replace("\r\n", "\n")
    title, lines = _logical(text)
    if not lines:
        raise Refused("The netlist has no parts")
    warnings, models, model_list, subs, parameters, analyses = [], {}, [], {}, {}, []
    for n, line in lines:  # models and subcircuits first, because they may stand below the parts that use them
        words = line.split()
        if words[0].lower() == ".model":
            _checked(line, f"Line {n}")
            m = re.fullmatch(rf"\.model\s+({_NAME})\s+([A-Za-z]\w*)\s*(\(.*\)|[^()]*)", line, re.I)
            if not m or m[2].upper() not in set().union(*MODELS.values()):
                raise Refused(f"Line {n}: a model of the type {m[2] if m else '?'} is not supported. Known types: {', '.join(sorted(set().union(*MODELS.values())))}")
            if m[1].lower() in models:
                raise Refused(f"Line {n}: there are two models called {m[1]}")
            models[m[1].lower()] = m[2].upper()
            model_list.append({"name": m[1], "kind": m[2].upper(), "text": line})
        elif words[0].lower() == ".subckt":
            plain = [w for w in re.split(r"\s+params:|\s+\w+\s*=", line, flags=re.I)[0].split()]
            if len(plain) < 3 or not re.fullmatch(_NAME, plain[1]) or plain[1].lower() in subs:
                raise Refused(f"Line {n}: a subcircuit needs a name of its own and at least one pin")
            subs[plain[1].lower()] = {"name": plain[1], "pins": [_net(p, f"Line {n}") for p in plain[2:]], "parts": 0, "uses": []}
    made = Netlist({})
    parts, refs, inside = [], set(), None
    for n, line in lines:
        word = line.split()[0].lower()
        if word[0] != ".":
            part, out, spot = _part(n, line, models, subs)
            if (inside, part["ref"]) in refs:
                raise Refused(f"Line {n}: there are two parts called {part['ref']}")
            refs.add((inside, part["ref"]))
            value = number(part["value"]) if part["ref"][0] in "RCL" else None
            if part["ref"][0] == "C" and re.fullmatch(r"[\d.]+F", part["value"]):
                warnings.append(f"{part['ref']} is {part['value']}: SPICE reads F as femto, not farad, so this is {value:g} F")
            if part["ref"][0] == "R" and re.fullmatch(r"[\d.]+M(ohm)?", part["value"]):
                warnings.append(f"{part['ref']} is {part['value']}: SPICE reads M as milli, so this is {value:g} ohm. Write meg for a million")
            if inside:
                subs[inside]["parts"] += 1
                if part["kind"] == "subcircuit":
                    subs[inside]["uses"].append(part["model"].lower())
            else:
                parts.append(part)
                if spot:
                    made.values[part["ref"]] = spot
                if part["ref"][0] in "VI":
                    made.sources.add(part["ref"])
                    made.has_ac |= _source(part["ref"], part["value"], "")
                if part["ref"][0] in "VLEH":
                    made.currents.add(part["ref"])
            made.lines.append(("" if inside else part["ref"], out))
            continue
        where = f"Line {n}"
        if word in WHY_NOT:
            raise Refused(f"{where}: {word} is not allowed: {WHY_NOT[word]}")
        if word == ".backanno":  # LTspice writes it into every netlist it makes
            warnings.append(f"{where} is not used: .backanno is only for the drawing program")
            continue
        if word in NOT_USED:
            analyses.append(line[:200])
            warnings.append(f"{where} is not used: {line[:80]}. The analysis and the measures are chosen outside the netlist")
            continue
        _checked(line, where)
        rest = line[len(word):].strip()
        if word == ".model":
            pass
        elif word == ".subckt":
            if inside:
                raise Refused(f"{where}: a subcircuit inside a subcircuit is not supported")
            inside, settings = line.split()[1].lower(), re.search(r"\s(?:params:|\w+\s*=).*", line, re.I)
            if "0" in subs[inside]["pins"]:
                raise Refused(f"{where}: ground cannot be a pin of a subcircuit")
            if settings:
                _pairs(re.sub(r"^\s*params:", "", settings[0], flags=re.I), where)
            line = " ".join([".subckt", subs[inside]["name"], *subs[inside]["pins"], settings[0].strip() if settings else ""]).strip()
        elif word == ".ends":
            if not inside:
                raise Refused(f"{where}: .ends without .subckt")
            inside, line = None, ".ends"
        elif word in (".param", ".params"):
            line = ".param " + " ".join(f"{k}={v}" for k, v in _pairs(rest, where).items())
            parameters |= _pairs(rest, where) if not inside else {}
        elif word in (".ic", ".nodeset"):
            if not re.fullmatch(rf"(?:v\(\s*{_NET}\s*\)\s*=\s*(?:{_EXPRESSION}|[-+.\w]+)\s*)+", rest, re.I):
                raise Refused(f"{where}: write {word} v(net)=value")
        elif word in (".option", ".options", ".opt"):
            odd = [w for w in re.sub(r"\s*=\s*", "=", rest).split() if w.split("=")[0].lower() not in OPTIONS]
            if odd or not rest:
                raise Refused(f"{where}: the option {odd[0][:40] if odd else ''!r} is not supported. Known options: {', '.join(sorted(OPTIONS))}")
            line = f".options {rest}"
        elif word == ".temp":
            if not -273 < _plain(rest, where) < 1000:
                raise Refused(f"{where}: this temperature is not possible")
        elif word == ".global":
            line = " ".join([word, *(_net(x, where) for x in rest.split())])
        else:
            raise Refused(f"{where}: the command {word[:40]} is not on Dagsmith's list, so the netlist is not run")
        made.lines.append(("", line))
    if inside:
        raise Refused(f"The subcircuit {inside} has no .ends")
    if len(parts) + sum(_size(p["model"].lower(), subs) for p in parts if p["kind"] == "subcircuit") > MAX_PARTS:
        raise Refused(f"The circuit has more than {MAX_PARTS} parts")
    for name in subs:
        _size(name, subs)
    joins: dict[str, list[str]] = {}
    for p in parts:
        for pin, net in p["pins"].items():
            joins.setdefault(net, []).append(f"{p['ref']}.{pin}")
    if "0" not in joins:
        raise Refused("The circuit has no ground. Every voltage is measured against the net 0, so join one net of the circuit to 0")
    warnings += [f"The net {net} has only one connection: {pins[0]}" for net, pins in joins.items() if len(pins) == 1 and net != "0"]
    rails = [{"net": p["pins"]["+" if p["pins"]["-"] == "0" else "-"], "volts": made.values[p["ref"]][0] * (1 if p["pins"]["-"] == "0" else -1), "source": p["ref"]}
             for p in parts if p["ref"][0] == "V" and "0" in p["pins"].values() and p["ref"] in made.values]
    made.circuit = {"title": title, "components": parts, "nets": [{"name": n, "joins": j} for n, j in joins.items()], "ground": "0", "rails": rails, "models": model_list, "parameters": parameters,
                    "subcircuits": [{"name": s["name"], "pins": s["pins"], "parts": s["size"]} for s in subs.values()], "analyses": analyses, "warnings": warnings, "sha256": hashlib.sha256(text.encode()).hexdigest()}
    return made


def parse(text: str) -> dict:
    """The circuit in one fixed form. Refused with a reason when any line is not understood."""
    return read(text).circuit


# --- what each simulator reads differently. Only differences that were seen in a run or in the maker's own pages ---

_ADI = "https://analogdevicesinc.github.io/ltspice-reference/ai_ref/"
DIALECT = [  # (what, pattern, simulators that do not read it, where that is known from)
    ("idt() or sdt()", r"\b[is]dt\s*\(", {"ngspice"}, f"ngspice 47 here says: no such function. LTspice has it: {_ADI}CIRCUIT-ELEMENTS-REFERENCE.html"),
    ("if(a,b,c)", r"\bif\s*\(", {"ngspice"}, f"ngspice 47 here says: no such function. LTspice has it: {_ADI}CIRCUIT-ELEMENTS-REFERENCE.html"),
    ("a ? b : c", r"\?", {"ltspice"}, f"ngspice manual, chapter 5.1. It is not in LTspice's list of operators: {_ADI}CIRCUIT-ELEMENTS-REFERENCE.html"),
    ("Rser, Lser, Rpar or Cpar on a part", r"\b(?:rser|lser|rpar|cpar)\s*=", {"ngspice"}, f"ngspice 47 here refused it. LTspice has it: {_ADI}CIRCUIT-ELEMENTS-REFERENCE.html"),
    ("TRNOISE or TRRANDOM", r"\btr(?:noise|random)\b", {"ltspice"}, f"ngspice manual, chapter 4.1. It is not in LTspice's list of sources: {_ADI}CIRCUIT-ELEMENTS-REFERENCE.html"),
    ("the option rshunt", r"^\.options\b.*\brshunt\b", {"ltspice"}, f"ngspice manual, chapter 11.1. LTspice calls its own gshunt: {_ADI}SIMULATION-COMMANDS-REFERENCE.html"),
]


def dialect(net: Netlist, simulator: str) -> list[str]:
    out = [f"{ADAPTERS[simulator].name} does not read {what}" for what, pattern, blind, _ in DIALECT if simulator in blind and any(re.search(pattern, line, re.I) for _, line in net.lines)]
    return out + (["What QSPICE reads differently is not known here: no page of its maker about that could be read"] if simulator == "qspice" else [])


# --- analyses ---

def _num(a: dict, key: str, low: float, high: float, default: float | None = None) -> float:
    value = a.get(key, default)
    if value is None:
        raise Refused(f"The {a['kind']} analysis needs {key}")
    if not _real(value) or not low <= value <= high:
        raise Refused(f"{key} must be a number from {low:g} to {high:g}")
    return float(value)


KEYS = {"op": set(), "dc": {"source", "start", "stop", "step"}, "tran": {"step", "stop", "start", "max_step", "uic"}, "ac": {"sweep", "points", "start", "stop"},
        "noise": {"output", "source", "sweep", "points", "start", "stop"}}
AXIS = {"op": ("operating point", ""), "tran": ("time", "s"), "ac": ("frequency", "Hz"), "noise": ("frequency", "Hz")}


def plan(a: dict, net: Netlist) -> tuple[str, dict, float]:
    """The one analysis line, the cleaned analysis, and about how many points it makes."""
    if not isinstance(a, dict) or not isinstance(a.get("kind"), str) or a["kind"] not in KEYS:
        raise Refused(f"Choose an analysis: {', '.join(KEYS)}")
    kind, a = a["kind"], {k: v for k, v in a.items() if v is not None}
    if odd := set(a) - KEYS[kind] - {"kind"}:
        raise Refused(f"The {kind} analysis has no setting called {sorted(odd)[0][:40]!r}. It has: {', '.join(sorted(KEYS[kind])) or 'none'}")
    if "source" in KEYS[kind]:
        a["source"] = str(a.get("source", "")).upper()
        if a["source"] not in net.sources:
            raise Refused(f"source must be a voltage or current source of the circuit: {', '.join(sorted(net.sources)) or 'it has none'}")
    if kind == "op":
        return ".op", a, 1
    if kind == "dc":
        start, stop, step = (_num(a, k, -1e6, 1e6) for k in ("start", "stop", "step"))
        points = (stop - start) / step + 1 if step else 0
        if points < 2:
            raise Refused("step must lead from start to stop")
        card = f".dc {a['source']} {start:.12g} {stop:.12g} {step:.12g}"
    elif kind == "tran":
        stop, step = _num(a, "stop", 1e-12, 1e5), _num(a, "step", 1e-15, 1e5)
        start, most = _num(a, "start", 0, stop, 0), _num(a, "max_step", 1e-15, 1e5, step)
        if step > stop or start >= stop or not isinstance(a.get("uic", False), bool):
            raise Refused("stop must be later than start, step must be shorter than stop, and uic is true or false")
        points = stop / min(step, most)
        card = f".tran {step:.12g} {stop:.12g} {start:.12g} {most:.12g}{' uic' if a.get('uic') else ''}"
        a |= {"start": start, "max_step": most}
    else:
        start = _num(a, "start", 1e-6, 1e12)
        stop, per, sweep = _num(a, "stop", start, 1e12), int(_num(a, "points", 1, MAX_POINTS)), a.setdefault("sweep", "dec")
        if stop <= start or sweep not in ("dec", "oct", "lin"):
            raise Refused("stop must be above start, and sweep is dec, oct or lin")
        points = per if sweep == "lin" else per * math.log(stop / start, 10 if sweep == "dec" else 2) + 1
        card = f"{sweep} {per} {start:.12g} {stop:.12g}"
        if kind == "ac":
            if not net.has_ac:
                raise Refused("No source has a part for this analysis. Write AC 1 at the end of the line of the source that drives the circuit")
            card = f".ac {card}"
        else:
            nets = _signal(str(a.get("output", "")), net, "ac")
            if nets[0] != "v":
                raise Refused("output must be a voltage, for example v(out)")
            card = f".noise v({','.join(nets[1])}) {a['source']} {card}"
    if points > MAX_POINTS:
        raise Refused(f"This asks for about {points:.3g} points, more than {MAX_POINTS}")
    return card, a, points


# --- signals and measures ---

def _signal(text: str, net: Netlist, kind: str) -> tuple[str, tuple[str, ...]]:
    """("v", nets), ("i", part) or ("n", onoise)"""
    if not isinstance(text, str):
        raise Refused("A signal is a text, for example v(out)")
    if kind == "noise":
        if text not in ("onoise", "inoise"):
            raise Refused(f"The signals of a noise analysis are onoise and inoise, not {text[:40]!r}")
        return "n", (text,)
    m = re.fullmatch(rf"(v)\(\s*({_NET})\s*(?:,\s*({_NET})\s*)?\)|(i)\(\s*(\w+)\s*\)", text.strip(), re.I)
    if not m:
        raise Refused(f"{text[:40]!r} is no signal. Write v(net), v(net,net) or i(part)")
    if m[1]:
        nets = tuple("0" if n.lower() == "gnd" else n.lower() for n in m.group(2, 3) if n)
        if odd := next((n for n in nets if n not in net.nets), None):
            raise Refused(f"The circuit has no net called {odd}. It has: {', '.join(sorted(net.nets))[:300]}")
        return "v", nets
    if m[5].upper() not in net.currents:
        raise Refused(f"The current i({m[5]}) is not stored. It works for voltage sources and coils: {', '.join(sorted(net.currents)) or 'there are none'}. Put a 0 V source in the wire you want to measure")
    return "i", (m[5].upper(),)


def _label(signal: tuple[str, tuple[str, ...]]) -> str:
    return signal[1][0] if signal[0] == "n" else f"{signal[0]}({','.join(signal[1]).lower()})"


def _vectors(signal: tuple[str, tuple[str, ...]]) -> list[str]:
    kind, names = signal
    return [f"{n.lower()}#branch" for n in names] if kind == "i" else [f"{names[0]}_spectrum"] if kind == "n" else [n for n in names if n != "0"]


_TIME = {"at", "max", "min", "pp", "avg", "rms", "max_at", "min_at"}
MEASURES = {"op": {"at"}, "dc": _TIME, "tran": _TIME | {"rise_time", "fall_time"}, "ac": {"at", "max", "min", "max_at", "min_at", "phase", "freq_3db"}, "noise": {"at", "max", "min", "total"}}


def _measures(wanted: list[dict], net: Netlist, kind: str) -> list[dict]:
    if not isinstance(wanted, list) or len(wanted) > MAX_MEASURES or not all(isinstance(m, dict) for m in wanted):
        raise Refused(f"measures is a list of at most {MAX_MEASURES}")
    out = []
    for m in wanted:
        m = {k: v for k, v in m.items() if v is not None}
        if odd := set(m) - {"kind", "signal", "name", "at", "from", "to", "expected", "tolerance_percent"}:
            raise Refused(f"A measure has no setting called {sorted(odd)[0][:40]!r}")
        if not isinstance(m.get("kind"), str) or m["kind"] not in MEASURES[kind]:
            raise Refused(f"The {kind} analysis has no measure called {str(m.get('kind'))[:40]!r}. It has: {', '.join(sorted(MEASURES[kind]))}")
        for key in {"at", "from", "to", "expected", "tolerance_percent"} & set(m):
            if not _real(m[key]):
                raise Refused(f"{key} of a measure must be a number")
        if m["kind"] in ("at", "phase") and kind != "op" and "at" not in m:
            raise Refused(f"The measure {m['kind']} needs at: the place on the {AXIS.get(kind, ('sweep',))[0]} axis")
        if m.get("expected") == 0:
            raise Refused("An expected value of 0 cannot have a tolerance in percent. Measure a voltage that is not 0, or leave expected out")
        if not 0 < m.get("tolerance_percent", 1) <= 100:
            raise Refused("tolerance_percent must be above 0 and at most 100")
        signal = _signal(m.get("signal", ""), net, kind)
        name = str(m.get("name") or f"{m['kind']} {_label(signal)}").strip()
        if len(name) > 80 or not name.isprintable() or name in {x["name"] for x in out}:
            raise Refused(f"Every measure needs a short name of its own: {name[:40]!r}")
        out.append(m | {"signal": signal, "name": name})
    return out


def _between(x: Sequence[float], y: Sequence[float], at: float) -> float:
    i = min(max(bisect_left(x, at), 1), len(x) - 1)
    a, b = x[i - 1], x[i]
    return y[i] if a == b else y[i - 1] + (y[i] - y[i - 1]) * (at - a) / (b - a)


def _crossing(x: Sequence[float], y: Sequence[float], level: float, start: int, step: int = 1) -> float | None:
    """The first place from index `start` on, forwards or backwards, where the line passes the level going up in x."""
    i = start
    while 0 < i < len(x):
        if y[i - 1] < level <= y[i]:
            return x[i - 1] + (x[i] - x[i - 1]) * (level - y[i - 1]) / (y[i] - y[i - 1])
        i += step
    return None


def measure(m: dict, x: Sequence[float], y: Sequence, kind: str) -> float | None:
    """One value from every stored point. None when the curve does not have it."""
    what = m["kind"]
    if kind == "op":
        return y[0]
    if len(x) < 2:
        return None
    if x[-1] < x[0]:
        x, y = x[::-1], y[::-1]
    low, high = m.get("from", x[0]), m.get("to", x[-1])
    slack = 1e-9 * max(abs(x[0]), abs(x[-1]))
    if low < x[0] - slack or high > x[-1] + slack or low >= high or ("at" in m and not x[0] - slack <= m["at"] <= x[-1] + slack):
        return None
    if what == "phase":
        i = min(max(bisect_left(x, m["at"]), 1), len(x) - 1)
        a, b = (math.degrees(math.atan2(v.imag, v.real)) for v in (y[i - 1], y[i]))
        b += 360 * round((a - b) / 360)
        part = (math.log(m["at"] / x[i - 1]) / math.log(x[i] / x[i - 1])) if x[i] != x[i - 1] else 1
        return (a + (b - a) * part + 180) % 360 - 180
    y = [abs(v) for v in y] if kind == "ac" else y
    if what == "at":
        return _between([math.log(v) for v in x], y, math.log(m["at"])) if kind in ("ac", "noise") else _between(x, y, m["at"])
    inside = [i for i, v in enumerate(x) if low < v < high]
    xs, ys = [low, *(x[i] for i in inside), high], [_between(x, y, low), *(y[i] for i in inside), _between(x, y, high)]
    if what in ("max", "min", "max_at", "min_at"):
        best = (max if what.startswith("max") else min)(range(len(ys)), key=ys.__getitem__)
        return xs[best] if what.endswith("_at") else ys[best]
    if what == "pp":
        return max(ys) - min(ys)
    area = lambda v: math.fsum((xs[i] - xs[i - 1]) * (v[i] + v[i - 1]) / 2 for i in range(1, len(xs)))
    if what == "avg":
        return area(ys) / (high - low)
    if what == "rms":
        return math.sqrt(area([v * v for v in ys]) / (high - low))
    if what == "total":
        return math.sqrt(area([v * v for v in ys]))
    if what == "freq_3db":  # the first place above the highest point where the size is 1/sqrt(2) of it
        top = max(range(len(ys)), key=ys.__getitem__)
        if ys[top] <= 0:
            return None
        found = _crossing([math.log(v) for v in xs], [-math.log(max(v, 1e-300)) for v in ys], -math.log(ys[top] / math.sqrt(2)), top + 1)
        return None if found is None else math.exp(found)
    ys = ys if what == "rise_time" else [-v for v in ys]
    base, size = min(ys), max(ys) - min(ys)
    if size <= 0:
        return None
    top = next((i for i in range(1, len(ys)) if ys[i - 1] < base + 0.9 * size <= ys[i]), 0)
    late, early = _crossing(xs, ys, base + 0.9 * size, top), _crossing(xs, ys, base + 0.1 * size, top, -1)
    return None if late is None or early is None else late - early


def _unit(m: dict, base: str, axis: str) -> str:
    return {"max_at": axis, "min_at": axis, "rise_time": "s", "fall_time": "s", "freq_3db": "Hz", "phase": "°", "total": base.split("/")[0]}.get(m["kind"], base)


# --- the simulators ---

@dataclass(frozen=True)
class Adapter:
    name: str
    verified: bool  # only true when the real program ran here and gave known answers
    paths: tuple[str, ...]
    args: tuple[str, ...]  # the netlist is n.cir
    raw: str
    cards: tuple[str, ...]
    source: str


ADAPTERS = {
    "ngspice": Adapter("ngspice", True, (), ("-n", "-b", "-r", "{n}.raw", "{n}.cir"), ".raw", (), "KiCad's ngspice.dll through ngspice_run.py, checked with every example. A separate ngspice program would be started with -b -r. That way was never tried with the real program"),
    "ltspice": Adapter("LTspice", False, ("%PROGRAMFILES%/ADI/LTspice/LTspice.exe", "%LOCALAPPDATA%/Programs/ADI/LTspice/LTspice.exe"), ("-b", "{n}.cir"), ".raw", (".options numdgt=15 plotwinsize=0",), f"{_ADI}LTSPICE-QUICKSTART.html"),
    "qspice": Adapter("QSPICE", False, ("%PROGRAMFILES%/QSPICE/QSPICE64.exe", "%USERPROFILE%/QSPICE/QSPICE64.exe"), ("{n}.cir",), ".qraw", (), "https://github.com/Qorvo/PyQSPICE/blob/main/src/PyQSPICE/qspice.py"),
}


def find(simulator: str) -> tuple[str, str]:
    """Path and version. Refused when it is not here."""
    if simulator not in ADAPTERS:
        raise Refused(f"Dagsmith cannot use {simulator[:40]!r}. It knows: {', '.join(ADAPTERS)}")
    if simulator == "ngspice":
        tool = eda.find("ngspice")
        console = Path(tool.path).with_name("ngspice_con.exe") if tool.path else None
        if console and console.is_file():
            return str(console), tool.version
        if tool.status != "available":
            raise Refused(f"ngspice {'is not installed' if tool.status == 'missing' else 'was found but does not start'}. {tool.help}")
        return tool.path, f"{tool.version}{f' ({tool.note})' if tool.note else ''}"
    for path in map(Path, map(os.path.expandvars, ADAPTERS[simulator].paths)):
        if path.is_file():
            return str(path), ""
    raise Refused(f"{ADAPTERS[simulator].name} is not installed in its usual folder")


def adapters() -> list[dict]:
    """What Dagsmith can really drive. An unverified one was only tested with stand-in files."""
    out = []
    for id, a in ADAPTERS.items():
        try:
            path, version = find(id)
        except Refused:
            path = version = ""
        out.append({"id": id, "name": a.name, "verified": a.verified, "installed": bool(path), "path": path, "version": version, "source": a.source})
    return out


def _decode(data: bytes) -> str:
    """LTspice writes some files as UTF-16 and some as UTF-8."""
    return data.decode("utf-16-le" if data[1:2] == b"\0" else "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")


def read_raw(data: bytes) -> tuple[dict[str, array | list], dict[str, str]]:
    """The curves in a Berkeley raw file with binary numbers, by ngspice's names, and the last header. Exact or refused: a size that does not fit is an error."""
    vectors, header, at = {}, {}, 0
    wide = data[1:2] == b"\0"
    mark, coding = ("Binary:\n".encode("utf-16-le"), "utf-16-le") if wide else (b"Binary:\n", "latin-1")
    try:
        while at < len(data.rstrip()) and (end := data.find(mark, at)) >= 0:
            lines = data[at:end].decode(coding).replace("\r", "").split("\n")
            header = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in lines if ":" in x and x[:1].isalpha())}
            flags, points, count = header["flags"].lower().split(), int(header["no. points"]), int(header["no. variables"])
            start = next(i for i, x in enumerate(lines) if x.lower().startswith("variables:"))
            names = [x.split()[1].lower() for x in lines[start:] if len(x.split()) >= 3 and x.split()[0].isdigit()] or [""]
            if {"stepped", "fastaccess", "compressed"} & set(flags) or len(names) != count or not 0 < points <= MAX_STORED:
                raise AgentError("The result file has a form that Dagsmith does not read")
            at = end + len(mark)
            left = len(data) - at
            is_complex, full = "complex" in flags, points * count * (16 if "complex" in flags else 8)
            small = points * (8 + 4 * (count - 1))  # LTspice: the axis as double, everything else as float
            if is_complex or "double" in flags or left == full or (left > full and data[at + full:].lstrip()[:6].lower().startswith(b"title:")):
                size, code = full, "d"
            elif left == small:
                size, code = small, "f"
            else:
                raise AgentError("The size of the result file does not fit its header")
            if left < size:
                raise AgentError("The result file is cut off")
            block = data[at:at + size]
            at += size
            if code == "d":
                flat = array("d")
                flat.frombytes(block)
                columns = [flat[i::count] for i in range(count)] if not is_complex else [
                    [complex(a, b) for a, b in zip(flat[2 * i::2 * count], flat[2 * i + 1::2 * count])] for i in range(count)]
            else:
                row = 8 + 4 * (count - 1)
                axis, rest = array("d"), array("f")
                axis.frombytes(b"".join(block[i:i + 8] for i in range(0, size, row)))
                rest.frombytes(b"".join(block[i + 8:i + row] for i in range(0, size, row)))
                columns = [axis, *(array("d", rest[i::count - 1]) for i in range(count - 1))]
            for i, (name, values) in enumerate(zip(names, columns)):
                m = re.fullmatch(r"(v|i)\((.+)\)", name)
                name = {"onoise": "onoise_spectrum", "inoise": "inoise_spectrum"}.get(m[2] if m else name, f"{m[2]}#branch" if m and m[1] == "i" else m[2] if m else name)
                vectors.setdefault(name, values)
                if i == 0:
                    vectors.setdefault("", values)
    except (KeyError, ValueError, IndexError, StopIteration, UnicodeDecodeError) as e:
        raise AgentError("The result file could not be read") from e
    if not vectors:
        raise AgentError("The result file has no values")
    return vectors, header


def _why(output: str) -> str:
    """The lines of a log that say what went wrong."""
    seen = dict.fromkeys(x.strip() for x in output.splitlines() if re.search(r"error|can't|cannot|undefined|singular|no such|unknown|too small|refused|gave up", x, re.I)
                         and not re.search(r"spinit|cannot recover|interrupted due|check your input|No\. of", x))
    return " ".join(list(seen)[:6])[:500]


class Batch:
    """All runs of one job in one folder. `load` gives the curves of one of them, so 200 runs are never in memory together."""

    def __init__(self, simulator: str, exe: str, texts: list[str], want: list[str], folder: Path):
        self.folder, self.want, self.log, self.timed_out, self.header = folder, want, "", False, {}
        self.adapter, self.library = ADAPTERS[simulator], simulator == "ngspice" and exe.lower().endswith(".dll")
        self.errors = [""] * len(texts)
        for i, text in enumerate(texts):
            (folder / f"{i}.cir").write_text(text, "utf-8", newline="\n")
        if self.library:
            (folder / "job.json").write_text(json.dumps({"max_points": MAX_STORED, "runs": [{"file": f"{i}.cir", "want": want} for i in range(len(texts))]}), "utf-8")
            self._start(sys.executable, ["-I", str(NGSPICE_RUN), exe, "job.json"], SECONDS)
            made = folder / "result.json"
            self.made = json.loads(made.read_text("utf-8")) if made.is_file() else [{"error": _why(self.log) or "ngspice stopped without a result", "vectors": []}] * len(texts)
            self.errors = [m["error"] and (_why(m["error"]) or m["error"][:500]) for m in self.made]
            return
        end = time.monotonic() + SECONDS
        for i in range(len(texts)):
            code = self._start(exe, [a.format(n=i) for a in self.adapter.args], min(SECONDS, max(1, end - time.monotonic())))
            log = folder / f"{i}.log"
            said = _decode(log.read_bytes()[:200_000]) if log.is_file() else ""
            self.log += said
            if code or re.search(r"(?im)^\s*(?:fatal )?error\b|analysis aborted|time step too small", said):
                self.errors[i] = _why(said) or f"{self.adapter.name} ended with code {code}"
            elif not (folder / f"{i}{self.adapter.raw}").is_file():
                self.errors[i] = f"{self.adapter.name} wrote no result file"
            if self.timed_out:
                return

    def _start(self, exe: str, args: list[str], seconds: float) -> int | None:
        ran = run_tool(exe, args, safety_class=SafetyClass.SIMULATION, cwd=self.folder, timeout=seconds)
        self.log += ran.output
        self.timed_out = ran.timed_out
        return ran.exit_code

    def load(self, i: int) -> dict[str, Sequence]:
        if self.errors[i]:
            raise AgentError(self.errors[i])
        if not self.library:
            file = self.folder / f"{i}{self.adapter.raw}"
            if file.stat().st_size > 8 * MAX_VALUES:
                raise AgentError("The result file is too large")
            found, self.header = read_raw(file.read_bytes())
        else:
            found, data = {}, array("d")
            data.frombytes((self.folder / f"{i}.bin").read_bytes())
            at = 0
            for v in self.made[i]["vectors"]:
                size = v["length"] * (2 if v["complex"] else 1)
                part = data[at:at + size]
                at += size
                found[v["name"]] = [complex(a, b) for a, b in zip(part[::2], part[1::2])] if v["complex"] else part
            if at != len(data):
                raise AgentError("ngspice gave a result that does not fit its list")
        axis = next((found[n] for n in ("time", "frequency", "v-sweep", "i-sweep", "") if n in found), None)
        if missing := [w for w in self.want if w not in found and w not in ("time", "frequency", "v-sweep", "i-sweep")]:
            raise AgentError(f"{self.adapter.name} gave no values for {', '.join(missing)[:200]}")
        found[""] = array("d", (abs(v.real) if self.adapter.name == "LTspice" and "time" in found else v.real for v in axis)) if axis is not None else array("d", [0])  # LTspice marks some times with a minus
        x = found[""]
        ordered = all(a <= b for a, b in zip(x, x[1:])) or all(a >= b for a, b in zip(x, x[1:]))
        if not ordered or len({len(found[w]) for w in self.want if w in found}) > 1 or not all(math.isfinite(abs(v)) for w in self.want if w in found for v in found[w]):
            raise AgentError(f"{self.adapter.name} gave values that are not usable")
        return found


# --- variations ---

def vary(v: dict | None, net: Netlist) -> tuple[str, list[tuple[str, dict[str, float]]], list[str]]:
    """The kind, the runs (label, values) and what a reader must know about them."""
    if v is None:
        return "", [], []
    kind = v.get("kind") if isinstance(v, dict) else None
    wanted = {"sweep": {"part", "values"}, "tolerance": {"percents"}, "monte_carlo": {"percents", "count", "seed"}}.get(kind if isinstance(kind, str) else "")
    if wanted is None or set(v) - {"kind"} != wanted:
        raise Refused("A variation is sweep with part and values, tolerance with percents, or monte_carlo with percents, count and seed")

    def value(ref: str) -> float:
        if ref not in net.values:
            raise Refused(f"{ref[:40]!r} has no plain number to change. These have: {', '.join(net.values)[:300]}")
        return net.values[ref][0]
    if kind == "sweep":
        ref, values = str(v["part"]).upper(), v["values"]
        value(ref)
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_RUNS or not all(map(_real, values)) or (ref[0] in "RCL" and min(values) <= 0):
            raise Refused(f"values is a list of 1 to {MAX_RUNS} numbers, above 0 for a resistor, a capacitor or a coil")
        return kind, [(f"{ref} = {x:g}", {ref: float(x)}) for x in values], []
    if not isinstance(v["percents"], dict) or not v["percents"] or not all(_real(p) and 0 < p <= 50 for p in v["percents"].values()):
        raise Refused("percents names at least one part, with a tolerance above 0 and up to 50 percent")
    percents = {str(ref).upper(): float(p) for ref, p in v["percents"].items()}
    middle = {ref: value(ref) for ref in percents}
    if kind == "tolerance":
        if len(percents) > MAX_CORNER_PARTS:
            raise Refused(f"The corners of {len(percents)} parts are {2 ** len(percents)} runs. At most {MAX_CORNER_PARTS} parts are allowed. Use monte_carlo for more")
        corners = [dict(zip(percents, signs)) for signs in product((-1, 1), repeat=len(percents))]
        return kind, [(", ".join(f"{r} {s * percents[r]:+g}%" for r, s in c.items()), {r: middle[r] * (1 + s * percents[r] / 100) for r, s in c.items()}) for c in corners], [
            "Only the corners were run: every part at its lowest or highest value. A worse case between the corners is possible when a value does not simply rise or fall with a part"]
    count, seed = v["count"], v["seed"]
    if any(isinstance(n, bool) or not isinstance(n, int) for n in (count, seed)) or not 1 <= count <= MAX_RUNS or abs(seed) > 2**53:
        raise Refused(f"count is a whole number from 1 to {MAX_RUNS}, and seed is a whole number")
    dice = random.Random(seed)
    return kind, [(f"run {i}", {r: middle[r] * (1 + dice.uniform(-p, p) / 100) for r, p in percents.items()}) for i in range(1, count + 1)], [
        f"Each value was drawn evenly between its two limits, each part on its own, with the seed {seed}. Real parts from one batch are often alike, so this is not a yield forecast"]


# --- pictures ---

def _thin(curves: list[Sequence[float]], length: int) -> list[int]:
    """Which points to keep: the first, the last, and the lowest and highest of every curve in each slice, so no peak gets lost."""
    if length <= PICTURE:
        return list(range(length))
    keep, slices = {0, length - 1}, max(1, PICTURE // (2 * len(curves)))
    for s in range(slices):
        part = range(length * s // slices, length * (s + 1) // slices)
        for c in curves:
            keep |= {min(part, key=c.__getitem__), max(part, key=c.__getitem__)}
    return sorted(keep)


def _curve(values: Sequence, kind: str) -> tuple[list[float], list[float] | None]:
    """What the chart shows: in a frequency analysis decibels and degrees."""
    if kind != "ac":
        return list(values), None
    return [20 * math.log10(max(abs(v), 1e-300)) for v in values], [math.degrees(math.atan2(v.imag, v.real)) for v in values]


_short = lambda values, digits=7: [float(f"{v:.{digits}g}") for v in values]


# --- one job ---

_one = threading.Lock()  # so two simulations cannot fill this computer


def _tame(a: object) -> dict:
    """What of a refused analysis is safe to keep and show."""
    if not isinstance(a, dict):
        return {}
    return {k: v for k, v in a.items() if k in set().union(*KEYS.values(), {"kind"}) and (_real(v) or isinstance(v, bool) or (isinstance(v, str) and len(v) <= 60 and re.fullmatch(r"[\x20-\x7e]*", v)))}


def simulate(netlist: str, analysis: dict, measures: list[dict], variation: dict | None = None, simulator: str = "ngspice", wait: float = 5) -> dict:
    """Runs it and says what happened. Whatever goes wrong becomes a status with its reason, and then there is no curve and no value."""
    out = {"simulator": simulator[:40], "version": "", "status": "refused", "detail": "", "analysis": _tame(analysis), "netlist": netlist, "netlist_sha256": hashlib.sha256(netlist.replace("\r\n", "\n").encode()).hexdigest(),
           "measurements": [], "waveforms": None, "family": None, "warnings": [], "assumptions": [], "log": "", "seconds": 0.0}
    try:
        net = read(netlist)
        out["warnings"] = list(net.circuit["warnings"])
        card, out["analysis"], points = plan(analysis, net)
        wanted = _measures(measures, net, out["analysis"]["kind"])
        family, runs, notes = vary(variation, net)
        exe, out["version"] = find(simulator)
        out["warnings"] += dialect(net, simulator)
        if not ADAPTERS[simulator].verified:
            out["warnings"].append(f"Dagsmith was never tested with the real {ADAPTERS[simulator].name}, only with files made to look like its results. Do not trust this run before you compared it")
    except Refused as e:
        return out | {"detail": str(e)}
    if not _one.acquire(timeout=wait):
        raise Busy("Another simulation is running. Try again when it is done")
    start = time.monotonic()
    try:
        out |= _job(out, net, card, points, wanted, (family, runs, notes), simulator, exe)
    except Refused as e:
        out["detail"] = str(e)
    except (AgentError, OSError) as e:
        out |= {"status": out["status"] if out["status"] == "timed_out" else "failed", "detail": redact(str(e))[:1000]}
    finally:
        _one.release()
    return out | {"seconds": round(time.monotonic() - start, 3)}


def _job(out: dict, net: Netlist, card: str, points: float, wanted: list[dict], variation: tuple, simulator: str, exe: str) -> dict:
    kind, (family, runs, notes) = out["analysis"]["kind"], variation
    axis = AXIS.get(kind) or (out["analysis"]["source"], "V" if out["analysis"]["source"][0] == "V" else "A")
    source_unit = "A" if kind == "noise" and out["analysis"]["source"][0] == "I" else "V"
    unit = lambda s: ("V" if s[1] == ("onoise",) else source_unit) + "/√Hz" if s[0] == "n" else "A" if s[0] == "i" else "V"
    every = [("n", ("onoise",)), ("n", ("inoise",))] if kind == "noise" else [*(("v", (n["name"],)) for n in net.circuit["nets"] if n["name"] != "0"), *(("i", (r,)) for r in sorted(net.currents))]
    shown = list(dict.fromkeys([*(m["signal"] for m in wanted), *every]))
    left_out = max(0, len(shown) - CURVES) if kind != "op" else 0
    shown = shown[:1] if family else shown[:CURVES] if kind != "op" else shown[:200]
    names = list(dict.fromkeys(v for s in [*shown, *(m["signal"] for m in wanted)] for v in _vectors(s)))
    want = [{"tran": "time", "ac": "frequency", "noise": "frequency", "op": ""}.get(kind, "v-sweep" if axis[1] == "V" else "i-sweep"), *names]
    if points * len(want) * (len(runs) + 1) > MAX_VALUES:
        raise Refused(f"{len(runs) + 1} runs with about {points:.3g} points are too much for one job. Use fewer runs or points")

    def curve(found: dict, s: tuple) -> Sequence:
        if s[0] != "v":
            return found[_vectors(s)[0]]
        a, b = (s[1] + ("0",))[:2]
        zero = [0.0] * len(found[""])
        first, second = found.get(a, zero) if a != "0" else zero, found.get(b, zero) if b != "0" else zero
        return first if b == "0" else [p - q for p, q in zip(first, second)]

    def measured(found: dict, note: bool) -> list[dict]:
        rows = []
        for m in wanted:
            value, expected, percent = measure(m, found[""], curve(found, m["signal"]), kind), m.get("expected"), m.get("tolerance_percent", 1)
            if value is None and note:
                out["warnings"].append(f"The measure {m['name']} has no value: the curve does not have it in this range")
            good = "info" if expected is None else "pass" if value is not None and abs(value - expected) <= abs(expected) * percent / 100 else "fail"
            rows.append({"name": m["name"], "value": value, "unit": _unit(m, unit(m["signal"]), axis[1]), "expected": expected, "tolerance_percent": None if expected is None else percent, "result": good})
        return rows

    with tempfile.TemporaryDirectory(prefix="dagsmith-spice-", ignore_cleanup_errors=True) as temp:
        cards = [*ADAPTERS[simulator].cards, card]
        batch = Batch(simulator, exe, [net.write(cards), *(net.write(cards, values) for _, values in runs)], [w for w in want if w], Path(temp))
        text = redact(batch.log.replace(temp, "(folder)")).strip()
        out["log"] = text if len(text) <= 8000 else f"{text[:3000]}\n... shortened ...\n{text[-5000:]}"
        if batch.timed_out:
            out["status"] = "timed_out"
            raise AgentError(f"The simulation took longer than {SECONDS} seconds and was stopped. Nothing of it is kept")
        found = batch.load(0)
        x = found[""] if kind != "op" else [0.0]
        out["version"] = out["version"] or (re.search(r"\d+(?:\.\d+)+", batch.header.get("command", "")) or [""])[0]
        stop = out["analysis"].get("stop")
        if kind != "op" and (len(x) < 2 or abs(x[-1] - stop) > (1e-6 * stop if kind == "tran" else 1.001 * abs(x[-1] - x[-2]))):  # a sweep may end up to one step early
            raise AgentError(f"The simulator stopped at {x[-1]:g}, before the end at {stop:g}")
        rows = measured(found, True)
        drawn = {s: _curve(curve(found, s), kind) for s in shown}
        keep = _thin([v for v, _ in drawn.values()], len(x)) if drawn else [0]
        some = lambda values: _short(values[i] for i in keep)
        chart = lambda s: "dB" if kind == "ac" else unit(s)
        y = [{"name": _label(s), "unit": chart(s), "values": some(v), "phase": some(p) if p else None} for s, (v, p) in drawn.items()]
        said = [f"{len(keep)} of {len(x)} points are kept: the lowest and the highest of every curve in each slice"] if len(keep) < len(x) else []
        if left_out and not family:
            said.append(f"{left_out} more signals are not drawn. The measured ones come first")
        made = None
        if family:
            made = {"kind": family, "runs": []}
            # The simulator chooses other steps in each run, so the curves are read at the points of the first one.
            some_runs = min(CURVES - 1, len(runs))
            chosen = {round(i * (len(runs) - 1) / max(1, some_runs - 1)) for i in range(some_runs)}
            y[0]["name"] += " as drawn"
            up = [x[i] for i in keep]
            for i, (label, values) in enumerate(runs):
                line = {"label": label, "values": {k: float(f"{v:.9g}") for k, v in values.items()}, "measurements": []}
                made["runs"].append(line)
                try:
                    other = batch.load(i + 1)
                except AgentError as e:
                    line["detail"] = redact(str(e))[:300]
                    continue
                line["measurements"] = measured(other, False)
                if i in chosen:
                    v, p = _curve(curve(other, shown[0]), kind)
                    fit = (lambda c, ox=other[""]: _short(_between(ox, c, at) for at in up)) if x[-1] > x[0] else (lambda c, ox=other[""]: _short(_between(ox[::-1], c[::-1], at) for at in up))
                    y.append({"name": f"{_label(shown[0])} [{label}]", "unit": chart(shown[0]), "values": fit(v) if kind != "op" else _short(v), "phase": fit(p) if p else None})
            if bad := sum(not r["measurements"] and "detail" in r for r in made["runs"]):
                out["warnings"].append(f"{bad} of {len(runs)} runs of the variation failed. They have no values and are not in the summary")
            made["summary"] = []
            for m in rows:
                got = [r["value"] for line in made["runs"] for r in line["measurements"] if r["name"] == m["name"] and r["value"] is not None]
                made["summary"].append({"name": m["name"], "unit": m["unit"], "min": min(got, default=None), "max": max(got, default=None), "mean": math.fsum(got) / len(got) if got else None})
            said.append(f"Only {y[0]['name'].removesuffix(' as drawn')} is drawn, for {len(chosen)} of {len(runs)} runs, at the points in x of the first curve. A narrow peak of another run can be missing in the picture. The measures use every point")
    said_log = re.sub(r"(?im)^(\s*warning.*:)\s*\n\s*", r"\1 ", out["log"])  # ngspice names the reason on the next line
    out["warnings"] += [x for x in dict.fromkeys(line.strip()[:300] for line in said_log.splitlines() if re.match(r"\s*warning", line, re.I) and "spinit" not in line)][:10]
    return {"status": "ran", "measurements": rows, "family": made,
            "waveforms": {"x": {"name": axis[0], "unit": axis[1], "values": _short((x[i] for i in keep), 10)}, "y": y, "reduced": ". ".join(said) or None},
            "assumptions": ["Dagsmith computed the measures from every point that the simulator stored, not from the points of the picture", *notes,
                            *(["The sizes in the picture are decibels of 1 V or 1 A. The measures at, max and min are in V or A"] if kind == "ac" else [])]}


def known_answers() -> list[dict]:
    """Runs every example and compares it with its formula. For a self-test."""
    from .spice_examples import EXAMPLES  # it reads nothing from here, but only this function needs it
    out = []
    for e in EXAMPLES:
        try:
            made = simulate(e["netlist"], e["analysis"], e["measures"], wait=2 * SECONDS)
        except Busy as problem:
            made = {"status": "busy", "detail": str(problem), "measurements": []}
        checked = [m for m in made["measurements"] if m["expected"] is not None]
        out.append({"example": e["id"], "ok": made["status"] == "ran" and bool(checked) and all(m["result"] == "pass" for m in checked),
                    "detail": "; ".join(f"{m['name']}: {m['value']:.6g} {m['unit']}, formula {m['expected']:.6g}, allowed {m['tolerance_percent']:g}%" if m["value"] is not None else f"{m['name']}: no value" for m in checked)
                    or f"{made['status']}: {made['detail']}"})
    return out


# --- files for other programs ---

def export(text: str, form: str) -> dict:
    """The checked circuit as a file. The record says what is not in it and what was checked."""
    net = read(text)
    circuit, stem = net.circuit, re.sub(r"[^a-z0-9]+", "-", net.circuit["title"].lower()).strip("-")[:40] or "circuit"
    record = {"source_format": "SPICE netlist", "tool": "Dagsmith", "version": "format 1", "warnings": list(circuit["warnings"]), "unsupported": []}
    if form == "bom_csv":
        rows: dict[tuple, list[str]] = {}
        for p in circuit["components"]:
            if p["kind"] in ("coupling", "formula source", "line") or p["ref"][0] in "VIEGFH":
                record["unsupported"].append(f"{p['ref']} ({p['kind']}) is not a part to buy")
            else:
                rows.setdefault((p["kind"], p["value"], p["model"]), []).append(p["ref"])
        safe = lambda v: f"'{v}" if v[:1] in tuple("=+-@") else v  # a spreadsheet would read it as a formula
        file = io.StringIO()
        table = csv.writer(file, lineterminator="\n")
        table.writerow(["References", "Quantity", "Kind", "Value", "Model"])
        table.writerows([" ".join(refs), len(refs), kind, safe(value), safe(model)] for (kind, value, model), refs in rows.items())
        record["warnings"].append("A netlist has no part numbers, ratings or packages. Choose those yourself before you order")
        listed = sum(len(refs) for refs in rows.values())
        return {"name": f"{stem}-parts.csv", "text": file.getvalue(), "record": record | {"destination_format": "Parts list (CSV)", "validation": f"{listed + len(record['unsupported'])} parts in the netlist: {listed} listed, {len(record['unsupported'])} left out"}}
    if form not in ("spice", "ltspice"):
        raise Refused("format is spice, ltspice or bom_csv")
    made = net.write()
    again = parse(made)
    same = [{k: v for k, v in p.items() if k != "line"} for p in again["components"]] == [{k: v for k, v in p.items() if k != "line"} for p in circuit["components"]] and again["nets"] == circuit["nets"]
    if not same:
        raise Refused("The written netlist did not read back the same, so no file was made")
    record["unsupported"].append("Comments and the title")
    record["unsupported"] += [f"{a[:80]}: add your analysis in the other program" for a in circuit["analyses"]]
    checked = "Read back by Dagsmith: the same parts, values and nets."
    if form == "ltspice":
        record["warnings"] += dialect(net, "ltspice")
        checked += " LTspice did not open it."
    return {"name": f"{stem}{'-ltspice' if form == 'ltspice' else ''}.cir", "text": made, "record": record | {"destination_format": "LTspice netlist" if form == "ltspice" else "SPICE netlist", "validation": checked}}
