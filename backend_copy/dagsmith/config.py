"""Paths and local settings. Everything can be moved with DAGSMITH_HOME."""
import os
import secrets
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get("DAGSMITH_HOME", REPO))
DATA = HOME / "data"
PROJECTS = HOME / "projects"
FRONTEND = REPO / "frontend" / "dist"
DATABASE_URL = os.environ.get("DAGSMITH_DATABASE_URL", f"sqlite:///{(DATA / 'dagsmith.db').as_posix()}")


def api_token() -> str:
    """Per-install token. It stops other web pages and users from driving the local API."""
    if token := os.environ.get("DAGSMITH_API_TOKEN"):
        return token
    path = DATA / "api_token"
    if not path.exists() or not path.read_text(encoding="utf-8").strip():  # an empty one would lock you out
        DATA.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()
