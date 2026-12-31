"""Check test data locations without opening or modifying a database."""
import os
import tempfile
from pathlib import Path

from dagsmith import config, db


def test_test_home_contains_all_writable_project_paths():
    home = Path(os.environ["DAGSMITH_HOME"]).resolve()
    assert home.is_relative_to(Path(tempfile.gettempdir()).resolve())
    assert home != config.REPO.resolve()
    assert config.HOME.resolve() == home
    assert config.DATA.resolve().is_relative_to(home)
    assert config.PROJECTS.resolve().is_relative_to(home)


def test_test_database_is_the_home_database():
    home = Path(os.environ["DAGSMITH_HOME"]).resolve()
    assert "DAGSMITH_DATABASE_URL" not in os.environ
    assert db.engine.url.get_backend_name() == "sqlite"
    assert db.engine.url.database is not None
    assert Path(db.engine.url.database).resolve() == home / "data" / "dagsmith.db"
