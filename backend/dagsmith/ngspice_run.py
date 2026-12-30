"""Runs a netlist in the ngspice library that comes with KiCad. Its own process, because a crash in the library ends the whole program.

Use: python -I ngspice_run.py ngspice.dll [netlist]. Without a netlist it only prints the version. Exit code 0 means every step worked.
With a .json file instead of a netlist: {"max_points": n, "runs": [{"file": "0.cir", "want": ["out", "time"]}]}. The wanted values of each run go to 0.bin
as plain doubles, one vector after the other, and result.json says what is in there. A run that fails has its reason there and no values.
"""
import ctypes
import json
import os
import re
import sys
from pathlib import Path

lines: list[str] = []


def _text(line, _id, _user):
    word, _, rest = line.decode("utf-8", "replace").partition(" ")  # the library puts "stdout " or "stderr " in front
    lines.append(rest if word in ("stdout", "stderr") else f"{word} {rest}")
    return 0


def _exit(status, *_):
    print(*lines, "ngspice gave up", sep="\n", flush=True)
    os._exit(status or 1)  # after this call the library must not be used again


INT, PTR = ctypes.c_int, ctypes.c_void_p
CALLBACKS = (ctypes.CFUNCTYPE(INT, ctypes.c_char_p, INT, PTR)(_text), ctypes.CFUNCTYPE(INT, ctypes.c_char_p, INT, PTR)(lambda *_: 0),
             ctypes.CFUNCTYPE(INT, INT, ctypes.c_bool, ctypes.c_bool, INT, PTR)(_exit))  # kept here, or Python frees them while the library still calls them


class Vector(ctypes.Structure):
    """vector_info of sharedspice.h"""
    _fields_ = [("name", ctypes.c_char_p), ("type", INT), ("flags", ctypes.c_short), ("real", ctypes.POINTER(ctypes.c_double)),
                ("complex", ctypes.POINTER(ctypes.c_double)), ("length", INT)]


def _names(array) -> list[str]:
    out = []
    while array and array[len(out)]:
        out.append(array[len(out)].decode("utf-8", "replace"))
    return out


def collect(spice, command, job: dict) -> None:
    spice.ngGet_Vec_Info.restype, spice.ngSpice_AllPlots.restype = ctypes.POINTER(Vector), ctypes.POINTER(ctypes.c_char_p)
    spice.ngSpice_AllVecs.restype = ctypes.POINTER(ctypes.c_char_p)
    results = []
    for run in job["runs"]:
        made, start = {"error": "", "vectors": []}, len(lines)
        results.append(made)
        try:
            command(f"source {run['file']}")
            command("run")
            where = {}
            for plot in _names(spice.ngSpice_AllPlots()):
                for name in _names(spice.ngSpice_AllVecs(plot.encode())) if plot != "const" else ():
                    where.setdefault(name.lower(), f"{plot}.{name}")
            with open(Path(run["file"]).with_suffix(".bin"), "wb") as f:
                for name in run["want"]:
                    if name not in where:
                        continue
                    info = spice.ngGet_Vec_Info(where[name].encode())
                    if not info:
                        raise RuntimeError(f"ngspice gave no values for {name}")
                    v = info.contents
                    if v.length > job["max_points"]:
                        raise RuntimeError(f"the result has {v.length} points, more than {job['max_points']}")
                    f.write(ctypes.string_at(v.complex or v.real, v.length * (16 if v.complex else 8)))
                    made["vectors"].append({"name": name, "length": v.length, "complex": bool(v.complex)})
        except RuntimeError as e:
            made |= {"error": f"{e}. {' '.join(x.strip() for x in lines[start:] if re.search('error|warning|aborted|small|singular', x, re.I))[-600:]}", "vectors": []}
        for clean in (b"destroy all", b"remcirc"):  # so many runs do not fill the memory
            spice.ngSpice_Command(clean)
    Path("result.json").write_text(json.dumps(results), "utf-8")


def main(dll: str, netlist: str = "") -> int:
    # Like "ngspice -n": no .spiceinit of the user changes a result. The library's own switch for this crashes in ngspice 47.
    os.environ["HOME"] = os.environ["USERPROFILE"] = os.getcwd()
    with os.add_dll_directory(str(Path(dll).parent)):
        spice = ctypes.CDLL(dll)
    if spice.ngSpice_Init(*CALLBACKS, None, None, None, None):
        raise RuntimeError("the library did not start")

    def command(text: str) -> None:
        start = len(lines)
        if spice.ngSpice_Command(text.encode()) or any(re.match(r"\s*(fatal )?error\b|run simulation", x, re.I) for x in lines[start:]):
            raise RuntimeError(f"ngspice refused: {text}")
    if netlist.endswith(".json"):
        collect(spice, command, json.loads(Path(netlist).read_text("utf-8")))
    elif netlist:
        command(f"source {netlist}")
        command("run")
    return 0


if __name__ == "__main__":
    try:
        code = main(*sys.argv[1:])
    except (OSError, AttributeError, RuntimeError, TypeError) as e:
        lines.append(f"Error: {e}")
        code = 1
    print(*lines, sep="\n", flush=True)
    os._exit(code)  # the library's own clean-up at exit is not needed and can crash
