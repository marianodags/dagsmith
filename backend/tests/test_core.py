import json
import threading
from dataclasses import replace
import time
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import update

from dagsmith import agents, core, db, projects, providers
from dagsmith.agents import AGENTS, EngineeringPlan, safety_topics
from dagsmith.base import Result

BRIEF = {"goal": "Water plants", "kind": "invention", "disciplines": ["Embedded", "Electronics"], "constraints": [], "assumptions": ["Indoor use"], "open_questions": ["How many plants?"]}


def task(agent):
    return {"agent": agent, "title": f"Do {agent}", "description": "d", "acceptance": "a"}


PLAN = {"summary": "A small waterer", "complexity": "low", "requirements": [{"id": "R1", "text": "Water when dry", "acceptance": "Pump on below 30 %"}],
        "subsystems": ["Pump"], "tasks": [task("independent_auditor"), task("embedded_engineer")], "not_covered": ["A case"],
        "risks": [{"risk": "Leak", "mitigation": "Tray"}]}


@pytest.fixture
def model(client, monkeypatch):
    """A scripted model. Each entry in `script` answers one request: text, a dict, an error, or a function."""
    class Model:
        script, seen = [], []
    Model.script, Model.seen = [BRIEF, PLAN], []

    def complete(dbs, role, messages, system="", max_tokens=0, task_id=None, patience=None):
        Model.seen.append({"role": role, "messages": [dict(m) for m in messages], "system": system, "task_id": task_id})
        item = Model.script.pop(0)
        item = item() if callable(item) else item
        if isinstance(item, Exception):
            raise item
        return providers.Completion(text=item if isinstance(item, str) else json.dumps(item), provider="Fake", model="m", tokens_in=1, tokens_out=1, cost_usd=None)
    monkeypatch.setattr(providers, "complete", complete)
    Model.worked = []  # the specialists have their own tests, here they only leave a mark

    def stub(name):
        def run(ctx):
            Model.worked.append((name, sorted(ctx.artifacts)))
            return Result({"by": name}, "tested", {f"research/{name}.txt": "x\n"})
        return run
    for a in agents.READY:
        monkeypatch.setitem(AGENTS, a.id, replace(a, run=stub(a.id)))
    pid = client.get("/api/providers").json()[0]["id"]
    client.put("/api/models/default", json={"provider_id": pid, "model": "m"})
    return Model


@pytest.fixture
def project(client, model):
    return client.post("/api/projects", json={"name": "Waterer", "description": "Pump water on battery power", "disciplines": ["embedded"]}).json()


def settle(client, p):
    for _ in range(200):
        tasks = client.get(f"/api/projects/{p['id']}/tasks").json()
        if tasks and not any(t["status"] in ("pending", "running") for t in tasks) and p["id"] not in core._working:
            return {t["key"]: t for t in tasks}
        time.sleep(0.05)
    pytest.fail(f"tasks never settled: {tasks}")


def start(client, p):
    assert client.post(f"/api/projects/{p['id']}/plan").status_code == 202
    return settle(client, p)


def artifacts(client, p):
    return client.get(f"/api/projects/{p['id']}/artifacts").json()


def test_idea_becomes_brief_plan_and_assigned_tasks(client, model, project):
    tasks = start(client, project)
    assert tasks["intent"]["status"] == tasks["plan"]["status"] == "succeeded"
    order = ["scientific_research", "electronics_engineer", "embedded_engineer", "independent_auditor"]  # the first two were forgotten by the plan
    assert [tasks[f"T{i}"]["agent"] for i in range(1, 5)] == order and set(tasks["T4"]["needs"]) == {"plan", "T1", "T2", "T3"}
    found = {a["type"]: a for a in artifacts(client, project)}
    assert found["EngineeringPlan"]["content"] == PLAN and found["EngineeringPlan"]["state"] == "proposed"
    assert found["InventionBrief"]["author"] == "intent_engine" and found["InventionBrief"]["model"] == "Fake: m"
    assert [t[:9] for t in found["InventionBrief"]["content"]["safety"]] == ["Batteries", "Moving pa"]
    now = client.get(f"/api/projects/{project['id']}").json()
    assert now["status"] == "AWAITING_APPROVAL" and now["disciplines"] == ["embedded", "Electronics"]
    assert json.loads((Path(project["folder"]) / "architecture/engineering_plan.json").read_text("utf-8")) == PLAN
    assert "Water plants" in model.seen[1]["messages"][0]["content"] and model.seen[1]["task_id"] == tasks["plan"]["id"]


def test_bad_answer_is_sent_back_with_the_reason(client, model, project):
    twice = {**PLAN, "tasks": [task("embedded_engineer")] * 2}
    model.script[:] = ["<think>{hmm}</think>Sure!\n```json\n" + json.dumps(BRIEF) + "\n```", "I cannot", twice, PLAN]
    assert start(client, project)["plan"]["status"] == "succeeded"
    assert "unique" in model.seen[-1]["messages"][-1]["content"]


def test_three_bad_answers_fail_the_task_and_block_the_next(client, model, project):
    model.script[:] = ["no", "no", "no"]
    tasks = start(client, project)
    assert tasks["intent"]["status"] == "failed" and "three answers" in tasks["intent"]["note"]
    assert tasks["plan"]["status"] == "blocked" and artifacts(client, project) == []
    assert client.get(f"/api/events?project_id={project['id']}").json()[0]["action"] == "task.fail"


def test_retry_continues_from_the_failed_step(client, model, project):
    model.script[:] = [BRIEF, providers.ProviderError("Fake is down")]
    tasks = start(client, project)
    assert tasks["plan"]["status"] == "failed" and tasks["plan"]["note"] == "Fake is down"
    model.script[:] = [PLAN]
    assert client.post(f"/api/tasks/{tasks['plan']['id']}/retry").status_code == 202
    tasks = settle(client, project)
    assert tasks["plan"]["status"] == "succeeded" and tasks["plan"]["attempts"] == 2 and tasks["intent"]["attempts"] == 1
    assert client.post(f"/api/tasks/{tasks['plan']['id']}/retry").status_code == 409


def test_retry_also_revives_the_tasks_that_were_waiting(client, model, project):
    model.script[:] = [providers.ProviderError("down")]
    tasks = start(client, project)
    model.script[:] = [BRIEF, PLAN]
    client.post(f"/api/tasks/{tasks['intent']['id']}/retry")
    assert settle(client, project)["plan"]["status"] == "succeeded"


def test_unexpected_bug_is_a_failed_task_not_a_hang(client, model, project):
    model.script[:] = [RuntimeError("secret detail")]
    note = start(client, project)["intent"]["note"]
    assert "RuntimeError" in note and "secret detail" not in note


def test_cancel_throws_away_the_late_answer(client, model, project):
    asked, release = threading.Event(), threading.Event()

    def slow():
        asked.set()
        release.wait(5)
        return BRIEF
    model.script[:] = [slow]
    client.post(f"/api/projects/{project['id']}/plan")
    assert asked.wait(5)
    assert client.post(f"/api/projects/{project['id']}/plan").status_code == 409  # one plan at a time
    assert client.post(f"/api/projects/{project['id']}/cancel").status_code == 202
    release.set()
    tasks = settle(client, project)
    assert {t["status"] for t in tasks.values()} == {"cancelled"} and artifacts(client, project) == []
    assert client.post(f"/api/projects/{project['id']}/cancel").status_code == 409


def test_restart_reports_interrupted_work_and_can_continue(client, model, project, dbs):
    start(client, project)
    dbs.execute(update(db.EngineeringTask).where(db.EngineeringTask.key == "intent").values(status="running"))
    dbs.execute(update(db.EngineeringTask).where(db.EngineeringTask.key == "plan").values(status="pending"))
    dbs.commit()
    core.recover()
    tasks = settle(client, project)
    assert tasks["intent"]["status"] == "failed" and "closed" in tasks["intent"]["note"] and tasks["plan"]["status"] == "blocked"


def test_planning_again_keeps_the_old_version(client, model, project):
    start(client, project)
    model.script[:] = [BRIEF, {**PLAN, "summary": "Second"}]
    start(client, project)
    plans = [a for a in artifacts(client, project) if a["type"] == "EngineeringPlan"]
    assert [(a["version"], a["content"]["summary"]) for a in plans] == [(2, "Second"), (1, "A small waterer")]


def test_failed_save_leaves_no_half_result(client, model, project, monkeypatch):
    monkeypatch.setattr(core, "_add_tasks", lambda *a: (_ for _ in ()).throw(ValueError("x")))
    tasks = start(client, project)
    assert tasks["plan"]["status"] == "failed" and [a["type"] for a in artifacts(client, project)] == ["InventionBrief"]


def test_planning_needs_a_model(client):
    p = client.post("/api/projects", json={"name": "x"}).json()
    assert "default model" in client.post(f"/api/projects/{p['id']}/plan").json()["detail"]


@pytest.mark.parametrize("change,why", [
    ({"tasks": [task("test_engineer")] * 2}, "unique"), ({"tasks": [task("wizard")]}, "Input should be"),
 ({"tasks": []}, "at least 1")])
def test_broken_plans_are_refused(change, why):
    with pytest.raises(ValidationError, match=why):
        EngineeringPlan.model_validate({**PLAN, **change})


def test_registry_is_consistent(client):
    listed = client.get("/api/agents").json()
    assert len(listed) == len(AGENTS) == 22 and {a["id"] for a in listed if a["ready"]} == set(AGENTS)
    assert len({a.output for a in AGENTS.values()}) == len({a.file for a in AGENTS.values()}) == 22
    assert all(a.output and a.file for a in AGENTS.values() if a.run)


@pytest.mark.parametrize("text,count", [("A lamp on 230V mains", 1), ("LiPo drone", 3), ("An alarm that remains proven warm on the farm", 0), ("robot arm", 1)])
def test_safety_topics_come_from_rules(text, count):
    assert len(safety_topics(text)) == count, safety_topics(text)


def circuit(client, p):
    return next(a for a in artifacts(client, p) if a["type"] == "CircuitDesign")


def decide(client, artifact, approve, reason=""):
    return client.post(f"/api/artifacts/{artifact['id']}/decision", json={"approve": approve, "reason": reason})


def test_nothing_is_built_before_you_approve_the_circuit(client, model, project):
    tasks = start(client, project)
    assert [w[0] for w in model.worked] == ["scientific_research", "electronics_engineer"]
    assert tasks["T3"]["status"] == "blocked" and tasks["T3"]["note"].startswith("Waiting for your approval")
    made = circuit(client, project)
    assert made["needs_decision"] and made["decision"] is None and made["state"] == "tested"
    core._start(project["id"])  # even a stray start must not pass the gate
    assert settle(client, project)["T3"]["status"] == "blocked"

    assert decide(client, made, True, "Looks right").status_code == 202
    tasks = settle(client, project)
    assert tasks["T3"]["status"] == tasks["T4"]["status"] == "succeeded"
    assert model.worked[-1] == ("independent_auditor", ["CircuitDesign", "EngineeringPlan", "FirmwarePackage", "InventionBrief", "ResearchReport"])
    made = circuit(client, project)
    assert not made["needs_decision"] and made["decision"]["approved"] and made["decision"]["reason"] == "Looks right"
    assert decide(client, made, False).status_code == 409  # a decision is final
    assert client.get(f"/api/events?project_id={project['id']}&limit=99").json()[-1]["action"] == "project.create"


def test_a_rejected_circuit_stops_the_work(client, model, project):
    start(client, project)
    assert decide(client, circuit(client, project), False, "Wrong pump").status_code == 202
    tasks = settle(client, project)
    assert tasks["T3"]["status"] == "blocked" and tasks["T3"]["note"].startswith("You rejected")
    assert client.get(f"/api/projects/{project['id']}").json()["status"] == "REVISING"
    core._start(project["id"])
    assert settle(client, project)["T3"]["status"] == "blocked" and "embedded_engineer" not in [w[0] for w in model.worked]


def test_an_old_approval_does_not_count_for_a_new_plan(client, model, project):
    start(client, project)
    old = circuit(client, project)
    decide(client, old, True)
    settle(client, project)
    model.script[:] = [BRIEF, PLAN]
    assert start(client, project)["T3"]["status"] == "blocked"
    new = circuit(client, project)
    assert new["version"] == 2 and new["needs_decision"]
    model.script[:] = [BRIEF, providers.ProviderError("down")]
    start(client, project)
    assert decide(client, new, True).status_code == 409  # its plan was replaced meanwhile
    parts = next(a for a in artifacts(client, project) if a["type"] == "ResearchReport")
    assert decide(client, parts, True).status_code == 409 and client.post("/api/artifacts/nope/decision", json={"approve": True}).status_code == 404


def test_your_own_edits_are_kept_in_history(client, model, project):
    start(client, project)
    file = Path(project["folder"]) / "research/embedded_engineer.txt"
    file.write_text("mine")
    decide(client, circuit(client, project), True)
    settle(client, project)
    log = projects._git(Path(project["folder"]), "log", "-p", "--", "research/embedded_engineer.txt").output
    assert file.read_text() == "x\n" and "+mine" in log


def test_a_stop_during_the_claim_is_never_lost(client, dbs, monkeypatch):
    pid = client.post("/api/projects", json={"name": "Race"}).json()["id"]
    monkeypatch.setattr(core, "_start", lambda _: None)
    core.begin(dbs, dbs.get(db.Project, pid))
    real, threads = core.latest_round, []

    def stop():
        with db.Session(db.engine) as s:
            core.cancel(s, s.get(db.Project, pid))

    def look(s, project_id):
        rows = real(s, project_id)
        if not threads:  # the user presses stop just after the tasks were read
            threads.append(threading.Thread(target=stop))
            threads[0].start()
            threads[0].join(0.5)
        return rows
    monkeypatch.setattr(core, "latest_round", look)
    core._claim(pid)
    threads[0].join()
    dbs.expire_all()
    assert {t.status for t in real(dbs, pid)} == {"cancelled"}


def test_an_archived_project_does_no_work(client, model, project):
    url, seen = f"/api/projects/{project['id']}", []

    def while_working():
        seen.append(client.patch(url, json={"status": "ARCHIVED"}))
        return BRIEF
    model.script[:] = [while_working, PLAN]
    start(client, project)
    assert seen[0].status_code == 409 and "Stop it before" in seen[0].json()["detail"]
    circuit = next(a for a in artifacts(client, project) if a["needs_decision"])
    assert client.patch(url, json={"status": "ARCHIVED"}).status_code == 200
    for r in (client.post(f"{url}/plan"), client.post(f"/api/artifacts/{circuit['id']}/decision", json={"approve": True})):
        assert r.status_code == 409 and "archived" in r.json()["detail"]
    assert client.get(url).json()["status"] == "ARCHIVED"


def test_a_failed_calculation_does_not_hold_up_the_audit(client, model, project, monkeypatch):
    def broken(ctx):
        raise providers.ProviderError("down")
    monkeypatch.setitem(AGENTS, "electrical_engineer", replace(AGENTS["electrical_engineer"], run=broken))
    model.script[:] = [BRIEF, {**PLAN, "tasks": [task("electrical_engineer"), task("invention_architect"), task("independent_auditor")]}]
    tasks = {t["agent"]: t for t in start(client, project).values()}
    assert tasks["electrical_engineer"]["status"] == "failed" and tasks["independent_auditor"]["status"] == "succeeded"
