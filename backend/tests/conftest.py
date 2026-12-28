import os
import tempfile

# Must be set before dagsmith is imported, so tests never touch the real database or projects.
os.environ["DAGSMITH_HOME"] = tempfile.mkdtemp(prefix="dagsmith-test-")
os.environ["DAGSMITH_API_TOKEN"] = "test-token"
for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "DAGSMITH_DATABASE_URL"):
    os.environ.pop(name, None)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dagsmith import config, db, providers
from dagsmith.main import app


@pytest.fixture(autouse=True)
def vault(monkeypatch):
    """Stands in for the Windows keychain."""
    keys = {}
    monkeypatch.setattr(providers.keyring, "get_password", lambda s, u: keys.get(u))
    monkeypatch.setattr(providers.keyring, "set_password", lambda s, u, k: keys.__setitem__(u, k))
    monkeypatch.setattr(providers.keyring, "delete_password", lambda s, u: keys.pop(u, None))
    return keys


@pytest.fixture
def client():
    config.DATA.mkdir(parents=True, exist_ok=True)
    db.Base.metadata.drop_all(db.engine)
    with db.engine.begin() as c:
        c.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    with TestClient(app, headers={"Authorization": "Bearer test-token"}) as c:
        yield c


@pytest.fixture
def dbs(client):
    with Session(db.engine) as s:
        yield s
