import io
import json
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from dagsmith import db, providers


def make_project(client, name="USB temperature logger"):
    r = client.post("/api/projects", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


def upload_doc(client, project_id, name, text):
    r = client.post("/api/knowledge/documents", params={"project_id": project_id},
                    files={"file": (name, text.encode("utf-8"), "text/plain")})
    assert r.status_code == 201, r.text
    return r.json()


def make_paper(client, project_id=None, **more):
    body = {"title": "USB Temperature Logger", "paper_type": "capstone", "project_id": project_id,
            "author": "Ana Cruz", "institution": "State University", "department": "Engineering",
            "degree": "BS Electronics", "advisor": "Prof. Reyes", "citation_style": "IEEE",
            "research_question": "Can a low-cost USB logger measure temperature accurately?",
            "methodology": "Design, build and bench test a prototype.", **more}
    r = client.post("/api/academic/papers", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def fake_model(monkeypatch, *replies):
    seen = []

    def complete(db, role, messages, system="", max_tokens=0, task_id=None, patience=None):
        seen.append({"role": role, "messages": messages, "system": system, "max_tokens": max_tokens})
        text = replies[min(len(seen) - 1, len(replies) - 1)]
        return providers.Completion(text=text if isinstance(text, str) else json.dumps(text),
                                    provider="Fake", model="m", tokens_in=10, tokens_out=5, cost_usd=None,
                                    answered="m")
    monkeypatch.setattr(providers, "complete", complete)
    return seen


def test_paper_crud_links_project_and_library(client):
    project = make_project(client)
    doc = upload_doc(client, project["id"], "sensor notes.txt", "The TMP117 sensor reads temperature.")
    paper = make_paper(client, project["id"])
    assert paper["project_name"] == project["name"] and paper["chapters"] == [] and paper["references"] == []
    assert [d["title"] for d in paper["library_documents"]] == ["sensor notes.txt"]
    assert paper["library_documents"][0]["linked"] is False

    listed = client.get("/api/academic/papers").json()
    assert len(listed) == 1 and listed[0]["title"] == paper["title"]

    patched = client.patch(f"/api/academic/papers/{paper['id']}", json={"title": "Revised Title", "keywords": ["USB", "usb", "logger"]})
    assert patched.status_code == 200 and patched.json()["title"] == "Revised Title"
    assert patched.json()["keywords"] == ["USB", "logger"]

    assert client.post("/api/academic/papers", json={"title": "Broken", "project_id": "missing"}).status_code == 404
    assert client.delete(f"/api/academic/papers/{paper['id']}").status_code == 204
    assert client.get(f"/api/academic/papers/{paper['id']}").status_code == 404
    assert doc["id"]


def test_outline_drafts_chapters_with_only_verified_citation_ids(client, monkeypatch):
    project = make_project(client)
    doc = upload_doc(client, project["id"], "datasheet.txt", "TMP117 accuracy is 0.1 C over the range.")
    paper = make_paper(client, project["id"])
    ref = client.post(f"/api/academic/papers/{paper['id']}/references", json={
        "document_id": doc["id"], "page": None, "quote": "TMP117 accuracy is 0.1 C over the range.",
        "authors": "Texas Instruments", "year": "2024", "title": "TMP117 datasheet", "kind": "report"}).json()
    assert ref["number"] == 1 and ref["quote"].startswith("TMP117")

    seen = fake_model(monkeypatch,
                      {"abstract": "An abstract about the logger.", "keywords": ["temperature", "USB"],
                       "chapters": [{"title": "Introduction", "purpose": "State the problem.", "sections": ["Background"]},
                                    {"title": "Methodology", "purpose": "Describe the build.", "sections": ["Hardware"]}]})
    r = client.post(f"/api/academic/papers/{paper['id']}/outline", json={"instructions": "Keep it concise."})
    assert r.status_code == 200, r.text
    out = r.json()
    assert [c["title"] for c in out["chapters"]] == ["Introduction", "Methodology"]
    assert out["chapters"][0]["sections"] == ["Background"] and out["abstract"].startswith("An abstract")
    assert seen[0]["role"] == "academic_writer" and "Keep it concise." in seen[0]["messages"][0]["content"]

    first = out["chapters"][0]
    seen = fake_model(monkeypatch, {"sections": [{"heading": "Background", "paragraphs": [
        {"text": "The sensor is accurate [1] and this fake marker [9] is removed.", "source_ids": [ref["id"], "missing-id"]},
        {"text": "USB power keeps the board simple.", "source_ids": []}]}]})
    r = client.post(f"/api/academic/chapters/{first['id']}/draft", json={})
    assert r.status_code == 200, r.text
    drafted = r.json()
    assert drafted["status"] == "drafted" and drafted["cited_numbers"] == [1]
    assert "accurate and this fake marker is removed. [1]" in drafted["content"]
    assert "## Background" in drafted["content"] and "[9]" not in drafted["content"]
    # The draft was asked with the verified reference and the project library passage.
    sent = seen[0]["messages"][0]["content"]
    assert "TMP117 accuracy" in sent and ref["id"] in sent and project["name"] in sent
    assert '"project": {"name": "USB temperature logger"' in sent
    assert '"paper_type": "capstone"' in sent
    assert '"project_evidence"' in sent

    assert client.post(f"/api/academic/chapters/{first['id']}/draft", json={}).status_code == 409
    assert client.post(f"/api/academic/chapters/{first['id']}/draft", json={"replace": True}).status_code == 200
    assert client.post(f"/api/academic/papers/{paper['id']}/outline", json={}).status_code == 409
    fake_model(monkeypatch, {"abstract": "Replacement abstract.", "keywords": ["one"],
                             "chapters": [{"title": "Fresh outline", "purpose": "Start over.", "sections": []}]})
    replaced = client.post(f"/api/academic/papers/{paper['id']}/outline", json={"replace": True})
    assert replaced.status_code == 200
    assert [c["title"] for c in replaced.json()["chapters"]] == ["Fresh outline"]
    assert replaced.json()["abstract"].startswith("An abstract")  # an existing abstract is kept

    # A model that keeps returning unusable JSON stops after three tries.
    monkeypatch.setattr(providers, "complete", lambda *a, **k: providers.Completion(
        text="not json", provider="Fake", model="m", tokens_in=1, tokens_out=1, cost_usd=None))
    r = client.post(f"/api/academic/papers/{paper['id']}/outline", json={"replace": True})
    assert r.status_code == 502 and "three answers" in r.json()["detail"]


def test_chapters_manual_editing_reorder_and_delete(client):
    paper = make_paper(client)
    one = client.post(f"/api/academic/papers/{paper['id']}/chapters", json={"title": "Introduction"}).json()
    two = client.post(f"/api/academic/papers/{paper['id']}/chapters", json={"title": "Results", "sections": ["Bench"]}).json()
    assert (one["position"], two["position"]) == (1, 2)

    moved = client.post(f"/api/academic/chapters/{two['id']}/move", json={"direction": "up"}).json()
    assert [c["title"] for c in moved] == ["Results", "Introduction"]
    assert [c["position"] for c in moved] == [1, 2]

    edited = client.patch(f"/api/academic/chapters/{one['id']}", json={"content": "## Manual\n\nSome text.", "sections": ["A", "B"]})
    assert edited.status_code == 200 and edited.json()["status"] == "edited"
    assert client.patch(f"/api/academic/chapters/{one['id']}", json={"title": ""}).status_code == 422
    assert client.delete(f"/api/academic/chapters/{one['id']}").status_code == 204
    left = client.get(f"/api/academic/papers/{paper['id']}").json()["chapters"]
    assert len(left) == 1 and left[0]["position"] == 1 and left[0]["title"] == "Results"


def test_reference_from_library_requires_exact_quote_and_project_artifacts_add_evidence(client):
    project = make_project(client)
    doc = upload_doc(client, project["id"], "notes.txt", "The logger stores samples on USB storage. Power comes from USB.")
    other = make_project(client, "Other project")
    foreign = upload_doc(client, other["id"], "foreign.txt", "Other project notes.")
    paper = make_paper(client, project["id"])

    bad = client.post(f"/api/academic/papers/{paper['id']}/references", json={
        "document_id": doc["id"], "quote": "The logger stores samples in the cloud."})
    assert bad.status_code == 422 and "not found" in bad.json()["detail"]
    foreign_ref = client.post(f"/api/academic/papers/{paper['id']}/references", json={"document_id": foreign["id"]})
    assert foreign_ref.status_code == 422
    assert client.post(f"/api/academic/papers/{paper['id']}/references", json={"title": ""}).status_code == 422

    good = client.post(f"/api/academic/papers/{paper['id']}/references", json={
        "document_id": doc["id"], "quote": "The logger stores samples on USB storage.",
        "authors": "Author", "year": "2025"}).json()
    assert good["title"] == "notes.txt" and good["kind"] == "report"
    again = client.post(f"/api/academic/papers/{paper['id']}/references", json={"document_id": doc["id"]})
    assert again.status_code == 409
    assert client.get(f"/api/academic/papers/{paper['id']}").json()["library_documents"][0]["linked"] is True

    assert client.post(f"/api/academic/papers/{paper['id']}/references/from-project").status_code == 200
    # No artifacts were created in this test, so no project references were added.
    assert len(client.get(f"/api/academic/papers/{paper['id']}").json()["references"]) == 1

    manual = client.post(f"/api/academic/papers/{paper['id']}/references", json={
        "title": "IEEE 1149.1", "authors": "IEEE", "year": "2013", "source": "IEEE Standards", "kind": "standard"}).json()
    assert manual["number"] == 2 and manual["formatted"].startswith("IEEE")
    patched = client.patch(f"/api/academic/references/{manual['id']}", json={"year": "2013", "title": "JTAG standard"})
    assert patched.status_code == 200 and patched.json()["title"] == "JTAG standard"
    assert client.patch(f"/api/academic/references/{manual['id']}", json={"title": ""}).status_code == 422


def test_deleting_a_reference_renumbers_markers_in_all_chapters(client):
    paper = make_paper(client)
    refs = [client.post(f"/api/academic/papers/{paper['id']}/references", json={"title": f"Source {i}"}).json() for i in range(1, 4)]
    chapter = client.post(f"/api/academic/papers/{paper['id']}/chapters", json={"title": "Body"}).json()
    client.patch(f"/api/academic/chapters/{chapter['id']}", json={"content": "A [1]. B [2]. C [3]. D [1, 3]."})

    assert client.delete(f"/api/academic/references/{refs[0]['id']}").status_code == 204
    detail = client.get(f"/api/academic/papers/{paper['id']}").json()
    assert [r["number"] for r in detail["references"]] == [1, 2]
    assert [r["title"] for r in detail["references"]] == ["Source 2", "Source 3"]
    assert detail["chapters"][0]["content"] == "A. B [1]. C [2]. D [2]."
    assert detail["chapters"][0]["cited_numbers"] == [1, 2]

    assert client.delete(f"/api/academic/references/{refs[2]['id']}").status_code == 204
    detail = client.get(f"/api/academic/papers/{paper['id']}").json()
    assert [r["number"] for r in detail["references"]] == [1]
    assert detail["chapters"][0]["content"] == "A. B [1]. C. D."


def test_exports_markdown_html_docx_and_pdf(client, monkeypatch):
    project = make_project(client)
    paper = make_paper(client, project["id"], abstract="This capstone measures temperature over USB.")
    ref = client.post(f"/api/academic/papers/{paper['id']}/references", json={
        "title": "Datasheet", "authors": "Texas Instruments", "year": "2024", "source": "TI", "kind": "report"}).json()
    chapter = client.post(f"/api/academic/papers/{paper['id']}/chapters", json={"title": "Introduction", "purpose": "Frame it"}).json()
    client.patch(f"/api/academic/chapters/{chapter['id']}", json={
        "content": "## Background\n\nTemperature logging matters [1].\n\n- First point\n- Second point\n\n1. One step\n2. Another step"})
    assert ref["number"] == 1

    md = client.get(f"/api/academic/papers/{paper['id']}/export?format=md")
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
    assert "attachment; filename=\"usb-temperature-logger.md\"" == md.headers["content-disposition"]
    text = md.text
    assert "# USB Temperature Logger" in text and "Ana Cruz" in text and "## Abstract" in text
    assert "# 1. Introduction" in text and "## Background" in text and "Temperature logging matters [1]." in text
    assert "[1] Texas Instruments, \"Datasheet,\" TI, 2024." in text

    html = client.get(f"/api/academic/papers/{paper['id']}/export?format=html")
    assert html.status_code == 200 and "<!doctype html>" in html.text
    assert "&lt;script&gt;" not in html.text
    assert "Temperature logging matters [1]." in html.text and "<li>First point</li>" in html.text
    assert "Ana Cruz" in html.text and "1. Introduction" in html.text

    docx = client.get(f"/api/academic/papers/{paper['id']}/export?format=docx")
    assert docx.status_code == 200 and docx.headers["content-type"].startswith("application/vnd.openxmlformats")
    with zipfile.ZipFile(io.BytesIO(docx.content)) as archive:
        names = set(archive.namelist())
        assert {"[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml", "word/_rels/document.xml.rels"} <= names
        body = archive.read("word/document.xml").decode("utf-8")
        assert "USB Temperature Logger" in body and "Temperature logging matters [1]." in body
        assert "First point" in body and "[1] Texas Instruments, &quot;Datasheet,&quot; TI, 2024." in body
        assert archive.testzip() is None

    pdf = client.get(f"/api/academic/papers/{paper['id']}/export?format=pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-1.4") and b"%%EOF" in pdf.content[-32:]
    assert b"/Type /Catalog" in pdf.content and b"Page 1 of" in pdf.content
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf.content))
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "USB Temperature Logger" in extracted and "Introduction" in extracted

    assert client.get(f"/api/academic/papers/{paper['id']}/export?format=exe").status_code == 422


def test_academic_inputs_reject_secrets_and_html_trims(client):
    paper = make_paper(client)
    key = "sk-" + "A" * 40
    r = client.patch(f"/api/academic/papers/{paper['id']}", json={"author": key})
    assert r.status_code == 422 and "looks like a key" in r.text
    chapter = client.post(f"/api/academic/papers/{paper['id']}/chapters", json={"title": "One"}).json()
    blocked = client.patch(f"/api/academic/chapters/{chapter['id']}", json={"content": key})
    assert blocked.status_code == 422 and "looks like a key" in blocked.text
    html = client.patch(f"/api/academic/chapters/{chapter['id']}", json={"content": "<script>alert(1)</script>"})
    assert html.status_code == 200
    exported = client.get(f"/api/academic/papers/{paper['id']}/export?format=html").text
    assert "<script>alert(1)</script>" not in exported and "&lt;script&gt;alert(1)&lt;/script&gt;" in exported


def test_changing_reference_page_rechecks_its_exact_quote(client):
    project = make_project(client)
    doc = upload_doc(client, project["id"], "notes.txt", "The logger stores samples on USB storage.")
    paper = make_paper(client, project["id"])
    ref = client.post(f"/api/academic/papers/{paper['id']}/references", json={
        "document_id": doc["id"], "quote": "The logger stores samples on USB storage."}).json()
    bad = client.patch(f"/api/academic/references/{ref['id']}", json={"page": 42})
    assert bad.status_code == 422 and "not found" in bad.json()["detail"]
    unchanged = client.get(f"/api/academic/papers/{paper['id']}").json()["references"][0]
    assert unchanged["page"] is None and unchanged["quote"] == ref["quote"]
    assert client.patch(f"/api/academic/references/{ref['id']}", json={"page": None}).status_code == 200


def test_deleting_library_document_keeps_reference_quote(client):
    project = make_project(client)
    doc = upload_doc(client, project["id"], "notes.txt", "The logger stores samples on USB storage.")
    paper = make_paper(client, project["id"])
    ref = client.post(f"/api/academic/papers/{paper['id']}/references", json={
        "document_id": doc["id"], "quote": "The logger stores samples on USB storage."}).json()
    assert ref["document_id"] == doc["id"]
    assert client.delete(f"/api/knowledge/documents/{doc['id']}").status_code == 204
    kept = client.get(f"/api/academic/papers/{paper['id']}").json()["references"][0]
    assert kept["id"] == ref["id"] and kept["document_id"] is None
    assert kept["quote"] == "The logger stores samples on USB storage."


def test_exports_handle_control_characters_and_escape_markup(client):
    paper = make_paper(client, title="Log <USB> & \"Power\"")
    chapter = client.post(f"/api/academic/papers/{paper['id']}/chapters", json={"title": "Body"}).json()
    assert client.patch(f"/api/academic/chapters/{chapter['id']}", json={
        "content": "Before\x00\x0bAfter <script>alert(1)</script> & <b>tag</b>"}).status_code == 200

    exported = client.get(f"/api/academic/papers/{paper['id']}/export?format=html").text
    assert "<script>alert(1)</script>" not in exported and "&lt;script&gt;alert(1)&lt;/script&gt;" in exported
    assert "<USB>" not in exported and "Log &lt;USB&gt;" in exported
    assert "BeforeAfter" in exported

    docx = client.get(f"/api/academic/papers/{paper['id']}/export?format=docx")
    assert docx.status_code == 200
    with zipfile.ZipFile(io.BytesIO(docx.content)) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
        body = "".join(root.itertext())
        assert "BeforeAfter" in body and "Log <USB> & \"Power\"" in body
        assert "\x00" not in body and "\x0b" not in body

    pdf = client.get(f"/api/academic/papers/{paper['id']}/export?format=pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-1.4")
    from pypdf import PdfReader
    extracted = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "Before" in extracted and "After" in extracted and "\x00" not in extracted and "\x0b" not in extracted


def test_migration_0013_adds_tables_and_downgrades_cleanly(tmp_path):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(db.__file__).parent / "migrations").replace("%", "%%"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0012")
        conn.execute(text("INSERT INTO projects (id, slug, name, description, status, disciplines, created_at, updated_at) "
                          "VALUES ('p', 'p', 'Existing', '', 'IDEA', '[]', '2026-01-01', '2026-01-01')"))
        before = {n: s for n, s in conn.execute(text("SELECT name, sql FROM sqlite_master WHERE type = 'table'"))}
    db.migrate(engine)
    with engine.connect() as conn:
        after = {n: s for n, s in conn.execute(text("SELECT name, sql FROM sqlite_master WHERE type = 'table'"))}
        assert {n: after[n] for n in before} == before
        assert {"academic_papers", "academic_chapters", "academic_references"} <= set(inspect(conn).get_table_names())
        assert conn.execute(text("SELECT count(*) FROM projects")).scalar() == 1
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0012")
    with engine.connect() as conn:
        assert not ({"academic_papers", "academic_chapters", "academic_references"} & set(inspect(conn).get_table_names()))
        assert conn.execute(text("SELECT count(*) FROM projects")).scalar() == 1
    engine.dispose()
