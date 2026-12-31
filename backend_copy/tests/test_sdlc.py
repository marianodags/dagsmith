"""Software lifecycle foundation: classification, stages, requirements and trace links."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from dagsmith import db
from dagsmith.sdlc_domain import SOFTWARE_PROJECT_TYPES


def make(client, **more):
    body = {"name": "Watering app", "description": "Control a pump", "lifecycle_type": "software",
            "project_type": "web_app"} | more
    r = client.post("/api/projects", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def complete_inception(client, pid):
    brief = client.post(f"/api/projects/{pid}/product-briefs", json={
        "problem": "Plant owners forget to water plants.",
        "target_users": "Home gardeners",
        "outcomes": ["Plants are watered on a schedule"],
        "scope": "Schedule and manual watering from a browser",
        "non_goals": "Weather prediction and fertiliser dosing",
        "assumptions": ["The pump is wired locally"],
        "open_questions": [],
        "success_measures": ["A missed schedule is visible within one minute"],
    })
    assert brief.status_code == 201, brief.text
    req = client.post(f"/api/projects/{pid}/requirements", json={
        "title": "Scheduled watering", "description": "The pump runs at the scheduled time.",
        "kind": "functional", "priority": "must", "verification_method": "test", "source": "Product brief",
    })
    assert req.status_code == 201, req.text
    req = req.json()
    ac = client.post(f"/api/requirements/{req['id']}/acceptance-criteria", json={
        "text": "Given a schedule at 08:00, the pump turns on within five seconds.",
        "verification_method": "test",
    })
    assert ac.status_code == 201, ac.text
    return ac.json()


def evaluate(client, visit, approve=True, qa_reviewed=True, **more):
    """What the person does: load the page, read it, then sign what it shows."""
    stages = client.get(f"/api/projects/{visit['project_id']}/sdlc").json()["stages"]
    seen = next(s["evidence"] for s in stages if s["id"] == visit["id"])
    return client.post(f"/api/stage-visits/{visit['id']}/evaluate-gate", json={
        "approve": approve, "qa_reviewed": qa_reviewed, "evidence": seen} | more)


def test_engineering_projects_stay_engineering_and_have_no_sdlc_visits(client):
    p = client.post("/api/projects", json={"name": "Pump", "disciplines": ["Electronics"]}).json()
    assert p["lifecycle_type"] == "engineering" and p["project_type"] is None
    overview = client.get(f"/api/projects/{p['id']}/sdlc").json()
    assert overview["lifecycle_type"] == "engineering" and overview["stages"] == []
    assert client.post(f"/api/projects/{p['id']}/requirements", json={
        "title": "x", "description": "y"}).status_code == 409


def test_project_classification_is_validated(client):
    assert client.post("/api/projects", json={"name": "Bad", "lifecycle_type": "software"}).status_code == 422
    assert client.post("/api/projects", json={"name": "Bad", "lifecycle_type": "engineering",
                                              "project_type": "web_app"}).status_code == 422
    assert client.post("/api/projects", json={"name": "Bad", "lifecycle_type": "software",
                                              "project_type": "web_app", "disciplines": ["Electronics"]}).status_code == 201
    assert client.post("/api/projects", json={"name": "Bad", "lifecycle_type": "hybrid",
                                              "project_type": "web_app", "disciplines": []}).status_code == 422
    assert client.post("/api/projects", json={"name": "Bad", "lifecycle_type": "software",
                                              "project_type": "not_a_type"}).status_code == 422


@pytest.mark.parametrize("project_type", SOFTWARE_PROJECT_TYPES)
def test_all_thirteen_software_project_types_are_accepted(client, project_type):
    p = make(client, project_type=project_type)
    assert p["project_type"] == project_type


def test_software_and_hybrid_projects_get_planned_stage_records(client):
    software = make(client)
    stages = client.get(f"/api/projects/{software['id']}/sdlc").json()["stages"]
    assert len(stages) == 10 and {s["stage_code"] for s in stages} == {
        "INCEPTION", "PLANNING", "DEVELOPMENT", "QA", "BUILD_RELEASE", "CICD", "DEPLOYMENT", "OPERATIONS",
        "MAINTENANCE", "FEEDBACK"}
    assert all(s["status"] == "planned" and s["workstream"] == "software" for s in stages)
    assert all(s["entered_at"] is None for s in stages)

    hybrid = make(client, lifecycle_type="hybrid", project_type="full_stack", disciplines=["Electronics", "Firmware"])
    stages = client.get(f"/api/projects/{hybrid['id']}/sdlc").json()["stages"]
    shared = [s for s in stages if s["workstream"] == "shared"]
    assert len(stages) == 15 and {s["stage_code"] for s in shared} == {
        "INCEPTION", "PLANNING", "QA", "BUILD_RELEASE", "DEPLOYMENT"}
    assert client.post(f"/api/projects/{hybrid['id']}/sdlc/initialize").json() == {"created": 0}


def test_requirements_are_versioned_and_keep_stable_keys(client):
    p = make(client)
    req = complete_inception(client, p["id"])
    assert req["key"] == "REQ-001" and req["current_version"] == 1 and req["status"] == "proposed"
    assert len(req["acceptance_criteria"]) == 1 and req["acceptance_criteria"][0]["status"] == "proposed"

    changed = client.patch(f"/api/requirements/{req['id']}", json={
        "description": "The pump runs at the scheduled local time.",
        "priority": "must"}).json()
    assert changed["key"] == "REQ-001" and changed["current_version"] == 2 and changed["status"] == "proposed"
    listed = client.get(f"/api/projects/{p['id']}/requirements?include_history=true").json()
    assert len(listed) == 1 and len(listed[0]["versions"]) == 2
    assert listed[0]["versions"][0]["description"] == "The pump runs at the scheduled time."
    assert listed[0]["versions"][1]["description"] == "The pump runs at the scheduled local time."
    assert client.patch(f"/api/requirements/{req['id']}", json={"description": listed[0]["description"]}).status_code == 409


def test_the_baseline_gate_requires_records_and_human_signoff(client):
    p = make(client)
    init = client.get(f"/api/projects/{p['id']}/sdlc").json()["stages"][0]
    assert init["stage_code"] == "INCEPTION"
    started = client.post(f"/api/stage-visits/{init['id']}/start")
    assert started.status_code == 200 and started.json()["status"] == "active"

    too_early = evaluate(client, init, reason="try anyway")
    assert too_early.status_code == 200
    assert too_early.json()["status"] == "active" and too_early.json()["latest_gate"]["outcome"] == "failed"
    assert too_early.json()["latest_gate"]["created_by"]

    req = complete_inception(client, p["id"])
    waiting = evaluate(client, init, approve=False, reason="needs owner")
    assert waiting.json()["latest_gate"]["outcome"] == "pending" and waiting.json()["status"] == "gate_pending"
    assert client.get(f"/api/requirements/{req['id']}").json()["status"] == "proposed"

    passed = evaluate(client, init, reason="baseline accepted")
    assert passed.status_code == 200
    data = passed.json()
    assert data["status"] == "passed" and data["latest_gate"]["outcome"] == "passed"
    assert data["latest_gate"]["evaluator_version"]
    assert data["latest_gate"]["inputs"]["requirements"][0]["version"] == 1
    assert client.get(f"/api/requirements/{req['id']}").json()["status"] == "approved"
    assert client.get(f"/api/projects/{p['id']}/sdlc").json()["brief"]["status"] == "approved"
    assert client.get(f"/api/projects/{p['id']}/sdlc").json()["summary"]["stages_passed"] == 1

    # A new requirement version makes the old baseline stale, without rewriting the gate row.
    client.patch(f"/api/requirements/{req['id']}", json={"description": "Changed after approval"})
    overview = client.get(f"/api/projects/{p['id']}/sdlc").json()
    assert overview["stages"][0]["gate_stale"] is True
    assert overview["summary"]["stale_gates"] == 1
    assert overview["requirements"][0]["status"] == "proposed"


def test_high_risk_needs_owner_and_mitigation_before_gate(client):
    p = make(client)
    complete_inception(client, p["id"])
    risk = client.post(f"/api/projects/{p['id']}/risks", json={
        "title": "Pump runs dry", "impact": "high", "likelihood": "medium"}).json()
    init = client.get(f"/api/projects/{p['id']}/sdlc").json()["stages"][0]
    client.post(f"/api/stage-visits/{init['id']}/start")
    assert evaluate(client, init).json()["latest_gate"]["outcome"] == "failed"
    client.patch(f"/api/risks/{risk['id']}", json={"mitigation": "Stop pump after 30 seconds dry.",
                                                    "owner_role": "Firmware engineer"})
    assert evaluate(client, init).json()["latest_gate"]["outcome"] == "passed"


def test_an_approval_is_for_what_the_person_saw(client):
    p = make(client)
    req = complete_inception(client, p["id"])
    seen = client.get(f"/api/projects/{p['id']}/sdlc").json()["stages"][0]
    client.post(f"/api/stage-visits/{seen['id']}/start")
    url, sign = f"/api/stage-visits/{seen['id']}/evaluate-gate", {"approve": True, "qa_reviewed": True}
    assert client.post(url, json=sign).status_code == 422
    client.patch(f"/api/requirements/{req['id']}", json={"description": "Changed while the page was open"})
    late = client.post(url, json=sign | {"evidence": seen["evidence"]})
    assert late.status_code == 409 and "Records changed" in late.json()["detail"]
    assert client.get(f"/api/projects/{p['id']}/sdlc").json()["stages"][0]["latest_gate"] is None
    assert evaluate(client, seen).json()["status"] == "passed"


def test_a_high_risk_is_accepted_closed_or_lowered_only_with_a_reason(client):
    p = make(client)
    complete_inception(client, p["id"])
    init = client.get(f"/api/projects/{p['id']}/sdlc").json()["stages"][0]
    client.post(f"/api/stage-visits/{init['id']}/start")
    risk = client.post(f"/api/projects/{p['id']}/risks", json={"title": "Pump runs dry", "impact": "high"}).json()
    url = f"/api/risks/{risk['id']}"
    for change in ({"status": "accepted"}, {"status": "closed"}, {"impact": "low"}, {"status": "accepted", "reason": " "}, {"title": "x", "reason": "y"}):
        assert client.patch(url, json=change).status_code == 422, change
    assert client.get(f"/api/projects/{p['id']}/risks").json()[0]["status"] == "open"
    done = client.patch(url, json={"status": "accepted", "reason": "The tank is never empty"}).json()
    assert done["status"] == "accepted" and done["reason"] == "The tank is never empty"
    gate = evaluate(client, init).json()["latest_gate"]
    listed = next(c for c in gate["criteria"] if c["code"] == "high_risks_explained")
    assert gate["outcome"] == "passed" and "RISK-001 Pump runs dry is accepted: The tank is never empty" in listed["detail"]
    assert any("never empty" in e["detail"] for e in client.get(f"/api/events?project_id={p['id']}").json())
    client.patch(url, json={"status": "closed", "reason": "Another reason"})
    assert client.get(f"/api/projects/{p['id']}/sdlc").json()["stages"][0]["gate_stale"]
    small = client.post(f"/api/projects/{p['id']}/risks", json={"title": "Typo", "impact": "low"}).json()
    assert client.patch(f"/api/risks/{small['id']}", json={"status": "accepted"}).status_code == 200
    assert client.patch(f"/api/risks/{small['id']}", json={"impact": "high"}).status_code == 422  # accepted before it was high


def test_stage_transitions_are_append_only_and_require_a_passed_gate(client):
    p = make(client)
    complete_inception(client, p["id"])
    stages = client.get(f"/api/projects/{p['id']}/sdlc").json()["stages"]
    inception, planning, qa = stages[0], next(s for s in stages if s["stage_code"] == "PLANNING"), next(
        s for s in stages if s["stage_code"] == "QA")
    client.post(f"/api/stage-visits/{inception['id']}/start")
    assert client.post(f"/api/stage-visits/{inception['id']}/transition", json={
        "kind": "forward", "target_stage": "PLANNING", "reason": "too soon"}).status_code == 409
    assert client.post(f"/api/stage-visits/{qa['id']}/start").status_code == 409  # inception is active
    passed = evaluate(client, inception)
    assert passed.json()["status"] == "passed"
    moved = client.post(f"/api/stage-visits/{inception['id']}/transition", json={
        "kind": "forward", "target_stage": "PLANNING", "reason": "baseline approved"})
    assert moved.status_code == 200
    assert moved.json()["id"] == planning["id"] and moved.json()["status"] == "active"
    assert moved.json()["entered_via_transition_id"]
    assert client.post(f"/api/stage-visits/{moved.json()['id']}/transition", json={
        "kind": "return", "target_stage": "QA", "reason": "not earlier"}).status_code == 422
    returned = client.post(f"/api/stage-visits/{moved.json()['id']}/transition", json={
        "kind": "return", "target_stage": "INCEPTION", "reason": "requirement changed"})
    assert returned.status_code == 200 and returned.json()["visit_no"] == 2
    overview = client.get(f"/api/projects/{p['id']}/sdlc").json()
    planning_rows = [s for s in overview["stages"] if s["stage_code"] == "PLANNING"]
    assert planning_rows[-1]["status"] == "returned"
    # The earlier passed visit stays visible.
    assert any(s["stage_code"] == "INCEPTION" and s["visit_no"] == 1 and s["status"] == "passed"
               for s in overview["stages"])


def test_other_gate_templates_do_not_fake_a_pass(client):
    p = make(client, lifecycle_type="hybrid", disciplines=["Electronics"])
    complete_inception(client, p["id"])
    shared = next(s for s in client.get(f"/api/projects/{p['id']}/sdlc").json()["stages"]
                  if s["stage_code"] == "INCEPTION" and s["workstream"] == "shared")
    assert client.post(f"/api/stage-visits/{shared['id']}/start").status_code == 200
    result = evaluate(client, shared, reason="All tests passed").json()
    assert result["latest_gate"]["outcome"] == "failed" and result["status"] == "active"
    assert "not implemented" in result["latest_gate"]["reason"] and "Note: All tests passed" in result["latest_gate"]["reason"]
    assert client.patch(f"/api/projects/{p['id']}", json={"disciplines": []}).status_code == 422


def baseline(client, **more):
    """A project whose first stage has passed: its id, the stage visit and the requirement."""
    pid = make(client, **more)["id"]
    req = complete_inception(client, pid)
    visit = client.get(f"/api/projects/{pid}/sdlc").json()["stages"][0]
    client.post(f"/api/stage-visits/{visit['id']}/start")
    visit = evaluate(client, visit).json()
    assert visit["status"] == "passed" and not visit["gate_stale"]
    return pid, visit, req


def move(client, visit, kind, to):
    return client.post(f"/api/stage-visits/{visit['id']}/transition", json={"kind": kind, "target_stage": to})


@pytest.mark.parametrize("change", ["brief", "risk", "retire"])
def test_a_passed_gate_is_stale_when_anything_it_rests_on_changes(client, change):
    pid, visit, req = baseline(client)
    if change == "brief":
        old = client.get(f"/api/projects/{pid}/product-briefs").json()[0]
        assert client.post(f"/api/projects/{pid}/product-briefs", json={k: old[k] for k in (
            "problem", "outcomes", "non_goals", "success_measures")} | {"scope": "Something else"}).status_code == 201
    elif change == "risk":
        client.post(f"/api/projects/{pid}/risks", json={"title": "Fire", "impact": "high"})
    else:
        assert client.post(f"/api/requirements/{req['id']}/retire", json={"reason": " "}).status_code == 422
        assert client.post(f"/api/requirements/{req['id']}/retire", json={"reason": "not needed"}).json()["status"] == "retired"
    assert client.get(f"/api/projects/{pid}/sdlc").json()["stages"][0]["gate_stale"] is True
    assert move(client, visit, "forward", "PLANNING").status_code == 409
    again = move(client, visit, "reopen", "INCEPTION").json()
    assert again["visit_no"] == 2 and again["status"] == "active"


def test_stages_open_in_order_and_one_at_a_time(client):
    pid, first, _ = baseline(client)
    stages = {s["stage_code"]: s for s in client.get(f"/api/projects/{pid}/sdlc").json()["stages"]}
    assert client.post(f"/api/stage-visits/{stages['DEPLOYMENT']['id']}/start").status_code == 409
    assert move(client, first, "forward", "DEPLOYMENT").status_code == 422
    planning = move(client, first, "forward", "PLANNING").json()
    assert move(client, first, "reopen", "INCEPTION").status_code == 409  # planning is open
    second = move(client, planning, "return", "INCEPTION").json()
    assert move(client, first, "forward", "PLANNING").status_code == 409  # the newest visit has not passed
    evaluate(client, second)
    assert move(client, first, "forward", "PLANNING").status_code == 409
    assert move(client, second, "forward", "PLANNING").json()["visit_no"] == 2


def test_a_revision_keeps_the_acceptance_criteria(client):
    pid, _, req = baseline(client)
    new = client.patch(f"/api/requirements/{req['id']}", json={"title": "Timed watering"}).json()
    assert [(c["text"], c["status"]) for c in new["acceptance_criteria"]] == [(req["acceptance_criteria"][0]["text"], "proposed")]


def test_an_archived_project_takes_no_lifecycle_changes(client):
    pid, visit, req = baseline(client)
    client.patch(f"/api/projects/{pid}", json={"status": "ARCHIVED"})
    assert client.post(f"/api/projects/{pid}/requirements", json={"title": "x", "description": "y"}).status_code == 409
    assert client.patch(f"/api/requirements/{req['id']}", json={"title": "x"}).status_code == 409
    assert move(client, visit, "forward", "PLANNING").status_code == 409


def test_requests_at_the_same_time_get_their_own_keys(client):
    pid = make(client)["id"]
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda i: client.post(f"/api/projects/{pid}/requirements", json={
            "title": f"R{i}", "description": "d"}), range(12)))
    assert [r.status_code for r in answers] == [201] * 12
    assert sorted(r.json()["key"] for r in answers) == [f"REQ-{i:03d}" for i in range(1, 13)]


def test_an_older_decision_cannot_replace_a_newer_one(client):
    pid = make(client)["id"]
    text = {"title": "Store", "context": "c", "decision": "d", "consequences": "e", "key": "ADR-001"}
    one, two = (client.post(f"/api/projects/{pid}/adrs", json=text).json() for _ in range(2))
    assert client.post(f"/api/projects/{pid}/adrs", json=text | {"decision": " "}).status_code == 422
    assert client.post(f"/api/adrs/{two['id']}/decide", json={"accept": True}).status_code == 200
    assert client.post(f"/api/adrs/{one['id']}/decide", json={"accept": True}).status_code == 409
    link = {"from_type": "architecture_decision", "from_id": two["id"], "to_type": "architecture_decision", "link_type": "supersedes"}
    assert client.post(f"/api/projects/{pid}/trace-links", json=link | {"to_id": two["id"]}).status_code == 422
    assert client.post(f"/api/projects/{pid}/trace-links", json=link | {"to_id": one["id"]}).status_code == 201
    assert client.post(f"/api/projects/{pid}/trace-links", json=link | {"to_id": one["id"]}).status_code == 409


def test_user_stories_risks_adrs_and_milestones(client):
    p = make(client)
    req = complete_inception(client, p["id"])
    story = client.post(f"/api/projects/{p['id']}/user-stories", json={
        "title": "See the next watering", "persona": "Home gardener",
        "action": "open the schedule", "benefit": "know when the pump runs", "priority": "must"}).json()
    assert story["key"] == "US-001" and story["current_version"] == 1
    revised = client.patch(f"/api/user-stories/{story['id']}", json={"benefit": "see the next pump run"}).json()
    assert revised["current_version"] == 2 and revised["benefit"] == "see the next pump run"
    assert len(client.get(f"/api/projects/{p['id']}/user-stories?include_history=true").json()[0]["versions"]) == 2

    risk = client.post(f"/api/projects/{p['id']}/risks", json={
        "title": "Schedule drift", "likelihood": "medium", "impact": "low"}).json()
    assert risk["key"] == "RISK-001" and risk["status"] == "open"
    assert client.patch(f"/api/risks/{risk['id']}", json={"status": "mitigated"}).json()["status"] == "mitigated"

    adr = client.post(f"/api/projects/{p['id']}/adrs", json={
        "title": "Use SQLite", "context": "Local single user app", "decision": "Use SQLite",
        "consequences": "Simple backups, no concurrent writers"}).json()
    assert adr["key"] == "ADR-001" and adr["status"] == "proposed"
    accepted = client.post(f"/api/adrs/{adr['id']}/decide", json={"accept": True, "reason": "fits"}).json()
    assert accepted["status"] == "accepted" and accepted["decided_by"]
    assert client.post(f"/api/adrs/{adr['id']}/decide", json={"accept": False}).status_code == 409
    second = client.post(f"/api/projects/{p['id']}/adrs", json={
        "key": "ADR-001", "title": "Use PostgreSQL", "context": "Revisit", "decision": "PostgreSQL",
        "consequences": "More setup"}).json()
    assert second["version"] == 2
    assert client.post(f"/api/adrs/{second['id']}/decide", json={"accept": True}).status_code == 200
    adrs = client.get(f"/api/projects/{p['id']}/adrs").json()
    assert [a["status"] for a in adrs] == ["superseded", "accepted"]

    ms = client.post(f"/api/projects/{p['id']}/milestones", json={
        "name": "Requirements baseline", "stage_code": "INCEPTION"}).json()
    assert ms["status"] == "planned" and ms["stage_code"] == "INCEPTION"
    assert client.patch(f"/api/milestones/{ms['id']}", json={"status": "done"}).json()["status"] == "done"
    assert client.post(f"/api/projects/{p['id']}/milestones", json={
        "name": "Bad", "stage_code": "NOPE"}).status_code == 422


def test_trace_links_validate_targets_and_keep_retired_history(client):
    p = make(client)
    other = make(client, name="Other app")
    req = complete_inception(client, p["id"])
    story = client.post(f"/api/projects/{p['id']}/user-stories", json={
        "title": "See schedule", "persona": "Gardener", "action": "view the schedule", "benefit": "plan water use",
        "priority": "must"}).json()
    req2 = complete_inception(client, other["id"])

    link = client.post(f"/api/projects/{p['id']}/trace-links", json={
        "from_type": "user_story", "from_id": story["id"], "to_type": "requirement", "to_id": req["id"],
        "link_type": "satisfies"})
    assert link.status_code == 201, link.text
    data = link.json()
    assert data["from_version"] == 1 and data["to_version"] == 1 and data["retired_at"] is None

    assert client.post(f"/api/projects/{p['id']}/trace-links", json={
        "from_type": "user_story", "from_id": story["id"], "to_type": "requirement", "to_id": "missing",
        "link_type": "satisfies"}).status_code == 422
    assert client.post(f"/api/projects/{p['id']}/trace-links", json={
        "from_type": "user_story", "from_id": story["id"], "to_type": "requirement", "to_id": req2["id"],
        "link_type": "satisfies"}).status_code == 422
    assert client.post(f"/api/projects/{p['id']}/trace-links", json={
        "from_type": "requirement", "from_id": req["id"], "to_type": "user_story", "to_id": story["id"],
        "link_type": "satisfies"}).status_code == 422
    assert client.post(f"/api/projects/{p['id']}/trace-links", json={
        "from_type": "user_story", "from_id": story["id"], "to_type": "requirement", "to_id": req["id"],
        "link_type": "verifies"}).status_code == 422
    assert client.post(f"/api/projects/{p['id']}/trace-links", json={
        "from_type": "user_story", "from_id": story["id"], "to_type": "requirement", "to_id": req["id"],
        "link_type": "not_a_link"}).status_code == 422

    retired = client.post(f"/api/trace-links/{data['id']}/retire", json={"reason": "wrong story"}).json()
    assert retired["retired_at"] and retired["retired_reason"] == "wrong story"
    assert client.post(f"/api/trace-links/{data['id']}/retire", json={"reason": "again"}).status_code == 409
    assert client.get(f"/api/projects/{p['id']}/trace-links?active_only=true").json() == []
    assert len(client.get(f"/api/projects/{p['id']}/trace-links").json()) == 1


def test_an_update_that_would_break_a_reference_changes_nothing(tmp_path):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'orphan.db').as_posix()}")
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(db.__file__).parent / "migrations").replace("%", "%%"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0010")
        conn.execute(text("CREATE TABLE _alembic_tmp_projects (id TEXT)"))  # left by the first, broken 0011
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.exec_driver_sql("INSERT INTO task_dependencies (task_id, needs_id) VALUES ('gone', 'gone')")
        conn.commit()
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    for _ in range(2):  # the second start must not go on silently
        with pytest.raises(RuntimeError, match="nothing was changed"):
            db.migrate(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0010"
        assert "stage_visits" not in inspect(conn).get_table_names()
        conn.execute(text("DELETE FROM task_dependencies"))
        conn.commit()
    db.migrate(engine)
    engine.dispose()


@pytest.mark.parametrize("stamp", ["0010", "0009"])  # 0009: what the first, broken 0011 left behind on a real database
def test_migration_0011_upgrades_existing_data_without_loss(tmp_path, stamp):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(db.__file__).parent / "migrations").replace("%", "%%"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0010")
        conn.execute(text("INSERT INTO projects (id, slug, name, description, status, disciplines, created_at, updated_at) "
                          "VALUES ('p-old', 'p-old', 'Old pump', '', 'IDEA', '[]', '2026-01-01', '2026-01-01')"))
        conn.execute(text("INSERT INTO engineering_tasks (id, project_id, round, position, key, agent, title, description, "
                          "acceptance, status, attempts, note) VALUES ('t1', 'p-old', 1, 0, 'T1', 'planner', 'Plan', '', '', "
                          "'succeeded', 0, '')"))
        conn.execute(text("INSERT INTO engineering_tasks (id, project_id, round, position, key, agent, title, description, "
                          "acceptance, status, attempts, note) VALUES ('t2', 'p-old', 1, 1, 'T2', 'planner', 'Plan 2', '', '', "
                          "'succeeded', 0, '')"))
        conn.execute(text("INSERT INTO task_dependencies (task_id, needs_id) VALUES ('t2', 't1')"))
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": stamp})
    db.migrate(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM engineering_tasks WHERE project_id = 'p-old'")).scalar() == 2
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        row = conn.execute(text("SELECT lifecycle_type, project_type FROM projects WHERE id = 'p-old'")).one()
        assert tuple(row) == ("engineering", None)
        assert conn.execute(text("SELECT kind FROM task_dependencies WHERE task_id = 't2'")).scalar() == "technical"
        assert conn.execute(text("SELECT count(*) FROM requirements")).scalar() == 0
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0012"
    names = set(inspect(engine).get_table_names())
    assert {"stage_visits", "stage_transitions", "stage_gate_results", "product_briefs", "requirements",
            "requirement_versions", "acceptance_criteria", "user_stories", "user_story_versions", "risks",
            "architecture_decisions", "milestones", "trace_links"} <= names
    engine.dispose()


def test_a_key_is_not_kept_in_lifecycle_texts(client):
    pid = make(client)["id"]
    r = client.post(f"/api/projects/{pid}/requirements", json={"title": "Call the API", "description": "with sk-abcdefgh12345"})
    assert r.status_code == 422 and "looks like a key" in r.text
    assert client.get(f"/api/projects/{pid}/requirements").json() == []
    r = client.post(f"/api/projects/{pid}/risks", json={"title": "Leak", "owner_role": "sk-abcdefgh12345"})
    assert r.status_code == 422 and "looks like a key" in r.text
    r = client.post(f"/api/projects/{pid}/trace-links", json={"from_type": "a", "from_id": "b", "to_type": "c", "to_id": "d", "link_type": "e", "test_name": "sk-abcdefgh12345"})
    assert r.status_code == 422 and "looks like a key" in r.text


def test_concurrent_first_lifecycle_reads_create_each_stage_once(client):
    project = make(client)
    with db.Session(db.engine) as session:
        session.query(db.StageVisit).filter_by(project_id=project["id"]).delete()
        session.commit()
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda _: client.get(f"/api/projects/{project['id']}/sdlc"), range(12)))
    assert all(response.status_code == 200 for response in responses)
    with db.Session(db.engine) as session:
        visits = session.query(db.StageVisit).filter_by(project_id=project["id"]).all()
    assert len(visits) == 10
    assert len({(visit.stage_code, visit.workstream, visit.visit_no) for visit in visits}) == 10
