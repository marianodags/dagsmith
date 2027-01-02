from dagsmith.db import Project


def test_work_includes_project_category(client, dbs):
    dbs.add(Project(id="hybrid-test", slug="hybrid-test", name="Hybrid", description="",
                    status="IDEA", disciplines=["Electronics"], lifecycle_type="hybrid", project_type="web_app"))
    dbs.commit()
    response = client.get("/api/work")
    assert response.status_code == 200
    project = next(p for p in response.json() if p["id"] == "hybrid-test")
    assert project["lifecycle_type"] == "hybrid"
    assert project["project_type"] == "web_app"
    assert project["disciplines"] == ["Electronics"]
