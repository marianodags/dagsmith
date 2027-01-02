from sqlalchemy import select

from dagsmith import assistant, db, knowledge, providers


def project(session, name):
    p = db.Project(slug=name.lower(), name=name, description="Plant monitoring", disciplines=["Electronics"])
    session.add(p)
    session.flush()
    return p


def artifact(session, p, kind, version, content):
    task = db.EngineeringTask(project_id=p.id, round=1, position=version, key=f"{kind}{version}",
                              agent="electronics_engineer", title="Design", status="succeeded")
    session.add(task)
    session.flush()
    a = db.Artifact(project_id=p.id, task_id=task.id, type=kind, version=version, author="electronics_engineer",
                    model="rules", state="static_checked", content=content)
    session.add(a)
    session.commit()
    return a


def test_copilot_selects_current_focused_results_and_local_passages(dbs):
    p = project(dbs, "Garden")
    other = project(dbs, "Weather")
    artifact(dbs, p, "CircuitDesign", 1, {"note": "old"})
    latest = artifact(dbs, p, "CircuitDesign", 2, {"note": "current"})
    artifact(dbs, p, "FirmwarePackage", 1, {"note": "firmware"})
    knowledge.add(dbs, "Garden notes.txt", b"Sensor calibration requires a reference reading.", p.id)
    knowledge.add(dbs, "Weather notes.txt", b"Sensor calibration uses a weather station.", other.id)
    knowledge.add(dbs, "Shared notes.txt", b"Sensor calibration records units.")

    data = assistant._project_data(dbs, p, "sensor calibration", "electronics")
    assert data["results"][0]["id"] == latest.id
    assert len([r for r in data["results"] if r["type"] == "CircuitDesign"]) == 1
    assert {r["text"] for r in data["library"]} == {
        "Sensor calibration requires a reference reading.", "Sensor calibration records units."
    }
    shared = assistant._project_data(dbs, None, "sensor calibration")
    assert len(shared["library"]) == 1
    assert shared["library"][0]["text"] == "Sensor calibration records units."


def test_copilot_displays_only_supplied_source_labels(dbs, monkeypatch):
    chat = assistant.Conversation(title="Question")
    dbs.add(chat)
    dbs.commit()
    monkeypatch.setattr(providers, "complete", lambda *a, **kw: providers.Completion(
        text="The design is a proposal [A1]. Another claim [K9].", provider="Fake", model="m",
        tokens_in=1, tokens_out=1, cost_usd=None))
    answer, model = assistant._answer(dbs, chat, "Explain", {"references": {"A1": "circuit design version 2"}})
    assert model == "Fake: m"
    assert "[A1] circuit design version 2" in answer
    assert "[K9]" not in answer and "[unavailable reference]" in answer


def test_copilot_reports_unavailable_answer_model(dbs, monkeypatch):
    p = project(dbs, "Garden")
    dbs.commit()
    monkeypatch.setattr(assistant.Context, "ask", lambda *a, **kw: assistant.Choice(intent="question", focus="testing"))
    def unavailable(*args):
        raise providers.ProviderError("Model timed out")
    monkeypatch.setattr(assistant, "_answer", unavailable)
    reply = assistant._respond(dbs, assistant.Conversation(title="Question"), "What should we test?", p, False)
    assert "could not answer" in reply.text and "Model timed out" in reply.text
    assert reply.link == f"#/projects/{p.id}"


def test_copilot_includes_current_software_requirements(dbs):
    p = project(dbs, "Hybrid")
    p.lifecycle_type, p.project_type = "hybrid", "web_app"
    req = db.Requirement(project_id=p.id, key="REQ-001", current_version=2)
    dbs.add(req)
    dbs.flush()
    dbs.add(db.RequirementVersion(requirement_id=req.id, version=1, title="Old wording"))
    current = db.RequirementVersion(requirement_id=req.id, version=2, title="Show sensor readings")
    dbs.add(current)
    dbs.flush()
    dbs.add(db.AcceptanceCriterion(requirement_version_id=current.id, text="Display units"))
    dbs.commit()
    data = assistant._project_data(dbs, p, "sensor requirements", "requirements")
    record = data["lifecycle_records"]["records"][0]
    assert record["title"] == "Show sensor readings" and record["version"] == 2
    assert record["criteria"][0]["text"] == "Display units"
    assert data["references"][record["reference"]] == "REQ-001 version 2"


def test_idea_exploration_returns_a_proposal_without_creating_a_project(dbs, monkeypatch):
    monkeypatch.setattr(assistant.Context, "ask", lambda *a, **kw: assistant.Choice(intent="explore_idea"))
    calls = []
    def complete(db, role, messages, system, *args):
        calls.append(system)
        return providers.Completion(text="A sensor logger could record readings. What interval is needed?",
                                    provider="Fake", model="m", tokens_in=1, tokens_out=1, cost_usd=None)
    monkeypatch.setattr(providers, "complete", complete)
    reply = assistant._respond(dbs, assistant.Conversation(title="Idea"), "Explore a sensor logger", None, False)
    assert reply.action is None and "interval" in reply.text
    assert "suggest a project category" in calls[0]
    assert not list(dbs.scalars(select(db.Project)))
