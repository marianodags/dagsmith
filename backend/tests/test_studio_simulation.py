import pytest
from test_simulation import needs_dll

from dagsmith import db, spice, studio


def test_studio_simulation_uses_saved_version_and_keeps_failure(client, dbs, monkeypatch):
    project = db.Project(slug="studio-sim", name="Studio simulation")
    dbs.add(project)
    dbs.commit()
    spec = {"board": "esp32dev", "led_pin": "18", "button_pin": "19", "resistor_ohms": 330}
    saved = client.post(f"/api/studio/projects/{project.id}/designs", json=spec).json()
    path = f"/api/studio/designs/{saved['id']}/simulation"
    plan = client.get(path).json()
    assert plan["project_id"] == project.id
    assert saved["id"] in plan["netlist"]
    assert plan["measures"][0]["expected"] == -(3.3 - 1.8) / 330
    assert client.get("/api/electronics/runs", params={"project_id": project.id}).json() == []

    def unavailable(netlist, analysis, measures, variation, simulator):
        assert netlist == plan["netlist"]
        return {"simulator": simulator, "version": "", "status": "refused", "detail": "Simulator unavailable",
                "analysis": analysis, "netlist": netlist, "netlist_sha256": "test", "measurements": [],
                "waveforms": None, "family": None, "warnings": [], "assumptions": [], "log": "", "seconds": 0}

    monkeypatch.setattr(spice, "simulate", unavailable)
    response = client.post(path)
    assert response.status_code == 201
    run = response.json()
    assert run["status"] == "refused" and run["waveforms"] is None
    assert any(saved["id"] in a for a in run["assumptions"])
    assert client.get(f"/api/electronics/runs/{run['id']}").json()["netlist"] == plan["netlist"]
    assert client.get("/api/electronics/runs", params={"project_id": project.id}).json()[0]["id"] == run["id"]


def test_missing_design_and_old_profile_revision(client, dbs):
    assert client.get("/api/studio/designs/missing/simulation").status_code == 404
    assert client.post("/api/studio/designs/missing/simulation").status_code == 404
    project = db.Project(slug="old-profile", name="Old profile")
    dbs.add(project)
    dbs.flush()
    row = studio.StudioDesign(project_id=project.id, version=1, snapshot={
        "spec": {"board": "esp32dev", "resistor_ohms": 330}, "profile_revision": -1,
    })
    dbs.add(row)
    dbs.commit()
    assert client.get(f"/api/studio/designs/{row.id}/simulation").status_code == 409


@pytest.mark.live
@needs_dll
def test_studio_dc_estimate_with_local_ngspice():
    row = studio.StudioDesign(id="test", project_id="test", version=1, snapshot=studio.evaluate(
        studio.DesignIn(board="esp32dev", led_pin="18", button_pin="19", resistor_ohms=330)))
    plan = studio.simulation_plan(row)
    made = spice.simulate(plan["netlist"], plan["analysis"], plan["measures"])
    assert made["status"] == "ran", made["detail"]
    assert made["measurements"][0]["result"] == "pass"
