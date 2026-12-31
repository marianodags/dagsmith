"""KiCad files read back with a small parser of our own. Most reports are faked. One test runs the real KiCad when it is installed."""
import json

import pytest
from test_specialists import built, ctx, part, report  # noqa: F401 (fixtures)

from dagsmith import capabilities, circuit, eda, research
from dagsmith.base import AgentError
from dagsmith.capabilities import Capability
from dagsmith.safety import ToolResult


def cap(status="missing", path="", tool="kicad"):
    return Capability(id=tool, name=tool, area="a", purpose="p", status=status, path=path, version="9.0.1" if status == "available" else "", help="winget install it")


class Quoted(str):
    pass


def parse(text):
    """One S-expression as nested lists. Fails on anything unbalanced."""
    stack, i = [[]], 0
    while i < len(text):
        c = text[i]
        if c == "(":
            stack.append([])
        elif c == ")":
            done = stack.pop()
            stack[-1].append(done)
        elif c == '"':
            out, i = "", i + 1
            while text[i] != '"':
                i += text[i] == "\\"
                out, i = out + text[i], i + 1
            stack[-1].append(Quoted(out))
        elif not c.isspace():
            start = i
            while i + 1 < len(text) and not text[i + 1].isspace() and text[i + 1] not in '()"':
                i += 1
            stack[-1].append(text[start:i + 1])
        i += 1
    assert len(stack) == 1 and len(stack[0]) == 1
    return stack[0][0]


def every(node, name):
    return [x for x in node if isinstance(x, list) and x[0] == name]


def one(node, name):
    found = every(node, name)
    assert len(found) == 1, (name, len(found))
    return found[0]


def nets_of(c):
    return {(x["ref"], p, n) for x in c["components"] for p, n in x["pins"].items()}


def nets_drawn(text):
    """What KiCad would see: a pin joins a net when a label sits exactly on its end."""
    sheet = parse(text)
    point = lambda at: (round(float(at[1]), 2), round(float(at[2]), 2))
    labels = {}
    for g in every(sheet, "global_label"):
        assert point(one(g, "at")) not in labels
        labels[point(one(g, "at"))] = g[1]
    library, out, names = {s[1]: s for s in every(one(sheet, "lib_symbols"), "symbol")}, set(), {}
    for s in every(sheet, "symbol"):
        x, y = point(one(s, "at"))
        props = {p[1]: p[2] for p in every(s, "property")}
        names[props["Reference"]] = props["Value"]
        assert one(one(one(one(s, "instances"), "project"), "path"), "reference")[1] == props["Reference"]
        pins = [p for unit in every(library[one(s, "lib_id")[1]], "symbol") for p in every(unit, "pin")]
        assert {p[1] for p in every(s, "pin")} == {one(p, "number")[1] for p in pins}
        for p in pins:
            px, py = point(one(p, "at"))
            end = (round(x + px, 2), round(y - py, 2))
            assert all(abs(v / 1.27 - round(v / 1.27)) < 1e-6 for v in end)  # off the grid, KiCad would not join them by hand
            out.add((props["Reference"], one(p, "number")[1], labels.pop(end)))
    assert not labels  # no label hangs in the air
    return out, names, sheet


@pytest.mark.parametrize("ids", [tuple(research.CATALOGUE), ("controller", "soil_sensor"), ("controller", "pump", "mosfet", "diode")])
def test_both_files_read_back_to_the_same_circuit(ids):
    c = circuit.build(report(ids))
    drawn, names, sheet = nets_drawn(eda.schematic(c))
    net = parse(eda.netlist(c))
    listed = {(one(n, "ref")[1], one(n, "pin")[1], one(x, "name")[1]) for x in every(one(net, "nets"), "net") for n in every(x, "node")}
    assert drawn == listed == nets_of(c)
    assert names == {x["ref"]: x["name"] for x in c["components"]} == {one(x, "ref")[1]: one(x, "value")[1] for x in every(one(net, "components"), "comp")}
    assert one(sheet, "version")[1] == "20231120" and len({u for u in ids_in(sheet)}) == len(ids_in(sheet))


def ids_in(node):
    return ([node[1]] if node[0] == "uuid" else []) + [u for x in node if isinstance(x, list) for u in ids_in(x)]


def test_same_circuit_same_bytes_and_a_changed_wire_shows():
    a, b = circuit.build(report()), circuit.build(report())
    assert eda.schematic(a) == eda.schematic(b) and eda.netlist(a) == eda.netlist(b)
    part(b, "D1")["pins"]["K"] = "GND"
    assert nets_drawn(eda.schematic(b))[0] == nets_of(b) != nets_of(a)


def test_names_cannot_break_out_of_the_file():
    c = circuit.build(report())
    part(c, "U2")["name"] = 'x") (evil "\\\n5'
    drawn, names, _ = nets_drawn(eda.schematic(c))
    assert drawn == nets_of(c) and names["U2"] == 'x") (evil "\\ 5'
    for damage in (lambda c: part(c, "U2").update(ref="U2)"), lambda c: part(c, "U2").update(ref="U1"), lambda c: part(c, "U2")["pins"].update(AOUT='a"b'), lambda c: part(c, "U2")["pins"].update({"a\nb": "GND"})):
        c = circuit.build(report())
        damage(c)
        for write in (eda.schematic, eda.netlist):
            with pytest.raises(AgentError, match="cannot be exported"):
                write(c)


ERC = {"sheets": [{"path": "/", "violations": [
    {"severity": "error", "type": "pin_not_connected", "description": "Pin not connected", "items": [{"description": "Symbol R1 Pin 1", "pos": {"x": 1, "y": 2}, "uuid": "u"}]},
    {"severity": "warning", "type": "lib_symbol_issues", "description": "No library dagsmith", "items": []}]}]}


@pytest.fixture
def kicad(ctx, monkeypatch):  # noqa: F811
    """A stand-in for kicad-cli that writes `ctx.report`."""
    ctx.artifacts["CircuitDesign"] = circuit.build(report())
    monkeypatch.setattr(eda, "find", lambda _: cap("available", "kicad-cli"))
    ctx.answer = ToolResult(exit_code=0, output="")

    def tool(what, exe, args, safety_class, timeout, cwd):
        assert exe == "kicad-cli" and args[:2] == ["sch", "erc"] and parse((cwd / args[-1]).read_text("utf-8"))
        if ctx.report is not None:
            (cwd / args[args.index("--output") + 1]).write_text(ctx.report)
        return ctx.answer
    ctx.tool = tool
    return ctx


def test_kicad_violations_are_counted(kicad):
    kicad.report = json.dumps(ERC)
    made, files = eda.export(kicad)
    assert made["status"] == "problems" and "1 errors, 1 other" in made["summary"] and made["violations"][0]["where"] == ["Symbol R1 Pin 1"] and len(files) == 2
    kicad.report = json.dumps({"sheets": [{"path": "/", "violations": []}]})
    assert eda.export(kicad)[0]["status"] == "checked"


@pytest.mark.parametrize("text", [None, "", "not json", "[]", "{}", '{"sheets": 5}', '{"sheets": [{}]}', '{"sheets": [{"violations": [{"severity": "error"}]}]}'])
def test_garbage_from_kicad_is_never_a_clean_result(kicad, text):
    kicad.report = text
    made, files = eda.export(kicad)
    assert made["status"] == "error" and "did not work" in made["summary"] and len(files) == 2


@pytest.mark.parametrize("answer", [ToolResult(exit_code=3, output="Failed to load schematic"), ToolResult(exit_code=0, output="", timed_out=True)])
def test_a_failed_kicad_run_is_not_a_check(kicad, answer):
    kicad.report, kicad.answer = json.dumps({"sheets": []}), answer
    assert eda.export(kicad)[0]["status"] == "error"


def test_without_kicad_it_says_nobody_checked(ctx, monkeypatch):  # noqa: F811
    ctx.artifacts["CircuitDesign"] = circuit.build(report())
    monkeypatch.setattr(eda, "find", lambda _: cap())
    ctx.tool = lambda *a, **k: pytest.fail("it ran")
    made, files = eda.export(ctx)
    assert made["status"] == "not_checked" and "no KiCad program has opened or checked" in made["summary"] and made["help"] and set(files) == set(made["files"])


@pytest.mark.live
def test_the_real_kicad_checks_the_example_circuit(ctx):  # noqa: F811
    found = eda.find("kicad")
    if found.status == "missing":
        pytest.skip("KiCad is not installed")
    ctx.artifacts["CircuitDesign"] = circuit.build(report())
    made, _ = eda.export(ctx)
    assert made["status"] == "checked" and made["tool"] == f"KiCad {found.version}" and " 0 errors" in made["summary"], made
    ctx.artifacts["CircuitDesign"]["components"].append({"ref": "PS9", "kind": "supply", "name": "Second supply", "pins": {"+": "+5V", "-": "GND"}})
    made, _ = eda.export(ctx)
    assert made["status"] == "problems" and any(v["severity"] == "error" and v["type"] == "pin_to_pin" for v in made["violations"]), made


def test_the_newest_installed_version_is_used(monkeypatch, tmp_path):
    for version in ("9.0", "10.0"):
        (tmp_path / f"AppData/Local/Programs/KiCad/{version}/bin").mkdir(parents=True)
        (tmp_path / f"AppData/Local/Programs/KiCad/{version}/bin/kicad-cli.test").write_bytes(b"")
    monkeypatch.setattr(capabilities.Path, "home", lambda: tmp_path)
    tool = capabilities.Tool(id="kicad", name="K", area="a", purpose="p", install="i", exe="no-such-program-xyz", search=["KiCad/*/bin/kicad-cli.test"])
    assert "10.0" in capabilities._find(tool)
