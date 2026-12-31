"""Starts the real program, in its own folder and on its own port."""
import os
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import httpx
import pytest


def free_port() -> int:
    with closing(socket.socket()) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def lab(tmp_path):
    started = []

    def run(port, home=tmp_path):
        env = {**os.environ, "DAGSMITH_HOME": str(home), "DAGSMITH_PORT": str(port), "DAGSMITH_API_TOKEN": "test-token"}
        started.append(subprocess.Popen([sys.executable, "-m", "dagsmith", "--no-browser"], cwd=Path(__file__).parents[1], env=env,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
        return started[-1]
    yield run
    for p in started:
        p.kill()
        p.communicate()


def ready(p, port):
    for _ in range(600):
        assert p.poll() is None, p.communicate()[0]
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/projects", headers={"Authorization": "Bearer test-token"}, trust_env=False).status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.1)
    pytest.fail("Dagsmith did not start")


def refused(p, why):
    said = p.communicate(timeout=60)[0]
    assert p.returncode == 1 and why in said and "token" not in said and "Traceback" not in said, said


def test_a_second_start_stops_before_it_touches_the_first_ones_work(lab, tmp_path):
    port = free_port()
    first = lab(port)
    ready(first, port)

    def status():
        with closing(sqlite3.connect(tmp_path / "data/dagsmith.db")) as db:
            return db.execute("SELECT status FROM engineering_tasks").fetchone()[0]
    with closing(sqlite3.connect(tmp_path / "data/dagsmith.db")) as db:
        db.execute("INSERT INTO projects (id, slug, name, description, status, disciplines, created_at, updated_at) VALUES ('p', 'p', 'P', '', 'PLANNING', '[]', '2026-01-01', '2026-01-01')")
        db.execute("INSERT INTO engineering_tasks (id, project_id, round, position, key, agent, title, description, acceptance, status, attempts, note) "
                   "VALUES ('t', 'p', 1, 0, 'intent', 'intent_engine', 'T', '', '', 'running', 1, '')")
        db.commit()
    refused(lab(port), "already running")
    refused(lab(free_port()), "already running")  # another port, the same data
    other = tmp_path / "other"
    refused(lab(port, other), f"Port {port} is already in use")
    assert not (other / "data/dagsmith.db").exists() and status() == "running"

    first.kill()  # like a crash: the lock is gone with it, and the port too
    first.wait()
    ready(lab(port), port)
    assert status() == "failed"
