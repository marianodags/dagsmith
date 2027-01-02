import io
import json
import zipfile
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from dagsmith import db, studio


def spec(**changes):
    return {"board": "esp32dev", "led_pin": "18", "button_pin": "19", "resistor_ohms": 330} | changes


def test_profiles_and_digital_checks():
    esp = studio.evaluate(studio.DesignIn(**spec()))
    nano = studio.evaluate(studio.DesignIn(**spec(board="nanoatmega328", led_pin="5", button_pin="4")))
    assert esp["passed"] and nano["passed"]
    assert "board = nanoatmega328" in nano["files"]["platformio.ini"]
    assert "LED_PIN = 5" in nano["files"]["src/main.cpp"]
    assert not studio.evaluate(studio.DesignIn(**spec(led_pin="34")))["passed"]
    assert not studio.evaluate(studio.DesignIn(**spec(button_pin="34")))["passed"]
    assert not studio.evaluate(studio.DesignIn(**spec(button_pin="18")))["passed"]
    assert not studio.evaluate(studio.DesignIn(**spec(board="nanoatmega328", led_pin="5", button_pin="4", resistor_ohms=100)))["passed"]


def test_studio_versions_and_pack(client, dbs):
    p = db.Project(slug="studio-test", name="Studio test")
    dbs.add(p)
    dbs.commit()
    url = f"/api/studio/projects/{p.id}/designs"
    assert client.get(url).json() == []
    assert client.post(url, json=spec(led_pin="34")).status_code == 422
    first = client.post(url, json=spec())
    second = client.post(url, json=spec(button_pin="21"))
    assert first.status_code == second.status_code == 201
    assert [d["version"] for d in client.get(url).json()] == [2, 1]
    response = client.get(f"/api/studio/designs/{first.json()['id']}/pack")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert {"platformio.ini", "src/main.cpp", "wiring.csv", "bom.csv", "README.md", "design.json"} == set(archive.namelist())
        manifest = json.loads(archive.read("design.json"))
        assert manifest["spec"] == spec()
        assert manifest["profile_revision"] == 1


def test_studio_migration_preserves_existing_projects(tmp_path):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'studio.db').as_posix()}")
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(db.__file__).parent / "migrations").replace("%", "%%"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0013")
        conn.execute(text("INSERT INTO projects (id, slug, name, description, status, disciplines, created_at, updated_at) "
                          "VALUES ('p', 'p', 'Existing', '', 'IDEA', '[]', '2026-01-01', '2026-01-01')"))
        command.upgrade(cfg, "0014")
        assert "studio_designs" in inspect(conn).get_table_names()
        assert conn.execute(text("SELECT name FROM projects WHERE id = 'p'")).scalar() == "Existing"
    engine.dispose()
