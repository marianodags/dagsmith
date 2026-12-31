"""The electronics tool registry. No program is started: what is on this PC is faked, and the proofs are rows in the test database."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dagsmith import config, db, eda_registry
from dagsmith.capabilities import Capability
from dagsmith.spice_examples import EXAMPLES

API = "/api/electronics"
KEYS = {"id", "name", "vendor", "group", "priority", "license", "commercial_use", "os", "formats_in", "formats_out", "dialects", "analyses", "models", "netlist", "automation", "cli", "gui_automation",
        "result_formats", "limitations", "scope", "sources", "checked_on", "install", "state", "state_proof", "version", "path", "last_check"}  # type Tool in frontend/src/components/electronics/types.ts


@pytest.fixture
def client(client):
    """The registry's routes alone, on the database that the usual client made."""
    app = FastAPI()
    app.include_router(eda_registry.router, prefix="/api")
    return TestClient(app)


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """What is installed: {id: (path, version)}. Nothing at the start."""
    here = {}

    def find(id):
        path, version = here.get(id, ("", ""))
        return Capability(id=id, name=id, area="a", purpose="p", status="available" if version else "error" if path else "missing", path=path, version=version, help="" if version else "It does not start")

    def adapter(id):
        if id not in here:
            raise eda_registry.spice.Refused("not here")
        return here[id]
    monkeypatch.setattr(eda_registry.eda, "find", find)
    monkeypatch.setattr(eda_registry.spice, "find", adapter)
    monkeypatch.setattr(eda_registry, "_roots", lambda: [tmp_path])
    return here


def tool(client, id):
    return next(t for t in client.get(f"{API}/tools").json()["tools"] if t["id"] == id)


def advice(client, task, **more):
    answer = client.post(f"{API}/recommend", json={"task": task, **more})
    assert answer.status_code == 200, answer.text
    return answer.json()


def check(s, id, ok=True, version="47"):
    s.add(db.ToolCheck(tool=id, ok=ok, version=version, what="w", detail="d"))
    s.commit()


def example(s, name="divider", value="pass", **changed):
    goals = [{"name": m["name"], "value": 1.0, "unit": "V", "expected": m["expected"], "tolerance_percent": m["tolerance_percent"], "result": value} | changed
             for m in next(e for e in EXAMPLES if e["id"] == name)["measures"]]
    s.add(db.ElectronicsRun(name=name, example=name, simulator="ngspice", version="47", status="ran", detail="", analysis={"kind": "op"}, netlist="", netlist_sha256="", warnings=[], assumptions=[], log="", seconds=0,
                            measurements=goals))
    s.commit()


def project(s, circuit="ran", kicad="not_checked", versions=("47", "10.0.9")):
    p = db.Project(slug=db.new_id(), name="p")
    s.add(p)
    s.flush()
    task = db.EngineeringTask(project_id=p.id, round=1, position=1, key="simulation", agent="a", title="t")
    s.add(task)
    s.flush()
    s.add(db.Artifact(project_id=p.id, task_id=task.id, type="SimulationReport", version=1, author="a", model="none", content={"circuit": {"status": circuit, "tool": f"ngspice {versions[0]} (comes with KiCad)"}, "kicad": {"status": kicad, "tool": f"KiCad {versions[1]}"}}))
    s.commit()


def test_every_record_is_complete_and_sourced(client, pc):
    answer = client.get(f"{API}/tools").json()
    assert len(answer["states"]) == 8 and answer["states"][0] == "Not installed"
    assert len(answer["tools"]) == 18 == len({t["id"] for t in answer["tools"]})
    for t in answer["tools"]:
        assert set(t) == KEYS, t["id"]
        assert t["group"] in ("spice", "power", "interactive", "eda") and t["priority"] in (1, 2, 3, 4)
        assert all(t[k] for k in KEYS - {"version", "path", "last_check"}), t["id"]
        assert all(s["url"].startswith("http") and s["what"] for s in t["sources"])
        for fact in ("License", "Automation"):
            assert any(fact in s["what"] for s in t["sources"]), (t["id"], fact)
        assert (eda_registry.TOY in t["limitations"]) == (t["group"] == "interactive")
        assert t["state"] == 1 and t["state_proof"]
    for id in eda_registry.BROWSER:
        assert "runs in the browser" in tool(client, id)["state_proof"]
    assert "not a SPICE simulator" in tool(client, "simplis")["scope"]


def test_the_state_moves_one_step_with_each_proof(client, dbs, pc):
    ngspice = lambda: tool(client, "ngspice")["state"]
    assert ngspice() == 1
    pc["ngspice"] = ("C:/x/ngspice.dll", "")
    assert ngspice() == 2 and "does not start" in tool(client, "ngspice")["state_proof"]
    pc["ngspice"] = ("C:/x/ngspice.dll", "47")
    assert ngspice() == 4  # Dagsmith has an adapter for it
    check(dbs, "ngspice", ok=False)
    assert ngspice() == 4 and tool(client, "ngspice")["last_check"]["ok"] is False
    check(dbs, "ngspice", version="46")
    assert ngspice() == 4 and "Test it again" in tool(client, "ngspice")["state_proof"]
    check(dbs, "ngspice")
    assert ngspice() == 5
    example(dbs, expected=None, value="info")  # a run without a known answer proves nothing, and neither does one with a goal of your own
    example(dbs, tolerance_percent=1000)
    assert ngspice() == 5
    example(dbs)
    assert ngspice() == 6
    project(dbs, circuit="error")
    project(dbs, versions=("46", "9.0"))  # another version proves nothing about this one
    assert ngspice() == 6
    project(dbs)
    assert ngspice() == 7 and "ready for production" in tool(client, "ngspice")["state_proof"]
    example(dbs, "rlc", "fail")
    assert ngspice() == 5  # a later step does not cover for a failed one
    example(dbs, "rlc")
    assert ngspice() == 7


def test_a_project_alone_does_not_lift_a_tool(client, dbs, pc):
    project(dbs)
    example(dbs)
    check(dbs, "ngspice")
    assert tool(client, "ngspice")["state"] == 1


def test_kicad_needs_a_checked_schematic(client, dbs, pc):
    pc["kicad"] = ("C:/x/kicad-cli.exe", "10.0.9")
    check(dbs, "kicad", version="10.0.9")
    project(dbs, kicad="problems")
    assert tool(client, "kicad")["state"] == 5
    project(dbs, kicad="checked")
    assert tool(client, "kicad")["state"] == 7


def test_a_tool_without_an_adapter_stops_at_three(client, pc, tmp_path, monkeypatch):
    file = tmp_path / "Labcenter Electronics/Proteus 9 Professional/BIN/PDS.EXE"
    file.parent.mkdir(parents=True)
    file.write_bytes(b"not a program")
    assert tool(client, "proteus")["state"] == 2  # no version inside
    monkeypatch.setattr(eda_registry, "file_version", lambda path: "9.2.0.0")
    found = tool(client, "proteus")
    assert (found["state"], found["version"], found["path"]) == (3, "9.2.0.0", str(file)) and "no adapter" in found["state_proof"]


def test_no_proof_at_all_gives_state_eight():
    class Check:
        ok, version = True, "1"
    for id in eda_registry.BY_ID:
        proof = {"checks": {id: Check}, "examples": {id: {"rc": True}}, "projects": {id: 9}}
        assert eda_registry.judge(id, "C:/x.exe", "1", "", proof)[0] <= 7


def test_the_registry_works_without_the_runs_table(client, dbs, pc, monkeypatch):
    dbs.execute(db.ElectronicsRun.__table__.delete())
    dbs.commit()
    db.ElectronicsRun.__table__.drop(db.engine)
    assert client.get(f"{API}/tools").status_code == 200
    monkeypatch.delattr(db, "ElectronicsRun")
    assert client.get(f"{API}/tools").status_code == 200


@pytest.mark.parametrize("task, first", [("analog", "ngspice"), ("mixed", "qspice"), ("switching", "simplis"), ("pcb", "kicad"), ("cosim", "proteus"), ("mcu_basic", "simulide"), ("interactive", "falstad"),
                                         ("rf", "qucs-s"), ("ti_models", "tina-ti"), ("microcap", "microcap"), ("browser", "circuitlab")])
def test_each_task_has_a_first_choice(client, pc, task, first):
    answer = advice(client, task)
    assert set(answer) == {"choices", "alternative"} and answer["choices"][0]["tool"] == first
    for c in answer["choices"]:
        assert set(c) == {"tool", "name", "state", "usable_now", "reasons", "cautions"} and c["reasons"] and c["cautions"] and not c["usable_now"]
        assert (eda_registry.TOY in c["cautions"]) == (eda_registry.BY_ID[c["tool"]]["group"] == "interactive")


def test_usable_now_needs_a_passed_sample_and_a_way_to_start_it(client, dbs, pc):
    pc["ngspice"] = ("C:/x/ngspice.dll", "47")
    check(dbs, "ngspice")
    assert not any(c["usable_now"] for c in advice(client, "analog")["choices"])
    example(dbs)
    assert [c["tool"] for c in advice(client, "analog", analyses=["tran", "noise"])["choices"] if c["usable_now"]] == ["ngspice"]
    switching = advice(client, "switching")
    assert switching["choices"][0]["tool"] == "simplis" and "ngspice" in switching["alternative"]
    for task in ("mixed", "rf", "ti_models", "cosim"):  # Dagsmith cannot start it for these
        assert not any(c["usable_now"] for c in advice(client, task)["choices"]), task


def test_what_a_tool_cannot_do_moves_it_down(client, pc):
    answer = advice(client, "switching", analyses=["noise"])["choices"]
    assert answer[0]["tool"] == "ltspice" and any("Noise" in c for x in answer if x["tool"] == "simplis" for c in x["cautions"])
    assert advice(client, "analog", formats=[".asc"])["choices"][0]["tool"] == "ltspice"


@pytest.mark.parametrize("name", ["ESP32", "esp32-wroom-32", "ESP32-DevKitC"])
def test_esp32_with_its_circuit_gets_a_caution_and_another_way(client, pc, name):
    answer = advice(client, "cosim", mcu=name)
    assert all(any("ESP32" in c for c in x["cautions"]) for x in answer["choices"])
    assert "logic tests" in answer["alternative"] and "bench" in answer["alternative"] and "No tool here is confirmed" in answer["alternative"]


def test_processors_are_told_apart(client, pc):
    level = lambda tool, name: eda_registry.runs_on(tool, eda_registry.processor(name))[0]
    assert level("proteus", "ATmega328P") == level("proteus", "Arduino Uno R3") == level("proteus", "STM32F103C8T6") == "supported"
    assert level("proteus", "ESP32-S3-WROOM-1") == "partly" and level("proteus", "ESP32-C3") == level("proteus", "ESP32") == "unconfirmed"
    assert level("simulide", "ATmega328P") == "partly" and level("simulide", "ESP32") == "no" and level("ngspice", "ATmega328P") == "unconfirmed"
    assert eda_registry.processor("Arduino Uno R4") == "Arduino Uno R4"  # another chip than the R3
    answer = advice(client, "cosim", mcu="ATmega328P")
    assert any("ATMEGA328" in r for r in answer["choices"][0]["reasons"]) and "No tool here" not in answer["alternative"]
    assert advice(client, "cosim", mcu="nRF52840")["choices"][0]["cautions"][0].startswith("nRF52840")


def test_your_own_choice_stays_first(client, pc):
    answer = advice(client, "cosim", mcu="ESP32", simulator="ltspice")
    mine = answer["choices"][0]
    assert mine["tool"] == "ltspice" and "You chose it" in mine["reasons"] and any("not on Dagsmith's list" in c for c in mine["cautions"]) and any("ESP32" in c for c in mine["cautions"])
    assert answer["choices"][1]["tool"] == "proteus"
    again = [c["tool"] for c in advice(client, "analog", simulator="simetrix")["choices"]]
    assert again[0] == "simetrix" and again.count("simetrix") == 1


def test_bad_requests_are_refused(client, pc):
    for body in ({"task": "coffee"}, {}, {"task": "analog", "analyses": ["magic"]}, {"task": "analog", "simulator": "nope"}, {"task": "cosim", "mcu": "x" * 41}):
        assert client.post(f"{API}/recommend", json=body).status_code == 422


def test_the_documents_name_every_tool_and_the_same_first_choices():
    text = (config.REPO / "docs/electronics/EDA_TOOL_REGISTRY.md").read_text("utf-8")
    assert all(f"| {t['name']} |" in text for t in eda_registry.TOOLS)
    first = [eda_registry.BY_ID[next(iter(tools))]["name"].split(" /")[0] for tools in eda_registry.TASKS.values()]
    table = text[text.index("| Task | First choice |"):].splitlines()[2:2 + len(first)]
    assert [row.split("|")[2].strip() for row in table] == first
