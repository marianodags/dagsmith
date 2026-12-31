"""Tests must never reach the real database. They did once, and it was emptied."""
import os
import subprocess
import sys
from pathlib import Path


def test_pytest_refuses_when_dagsmith_was_loaded_before_it(tmp_path):
    here = Path(__file__).parent
    script = f"import sys, dagsmith.config, pytest; sys.exit(pytest.main(['-q', '-p', 'no:cacheprovider', {str(here / 'test_projects.py')!r}]))"
    # The home of this child is a throwaway too, so a broken guard cannot hurt anyone.
    ran = subprocess.run([sys.executable, "-c", script], cwd=here.parent, env=os.environ | {"DAGSMITH_HOME": str(tmp_path)}, capture_output=True, text=True, timeout=120)
    assert ran.returncode != 0 and "would empty the real database" in ran.stdout + ran.stderr
    assert not (tmp_path / "data/dagsmith.db").exists()
