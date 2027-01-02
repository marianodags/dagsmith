from datetime import date, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from dagsmith import assistant, db, knowledge


def test_notes_preserve_provenance_and_project_scope(client, dbs):
    def project(name):
        return client.post('/api/projects', json={'name': name}).json()['id']

    pid, other = project('Sensor'), project('Other')
    doc = knowledge.KnowledgeDocument(project_id=pid, title='Sensor manual', kind='txt', sha256='a' * 64,
                                      size=100, status='ready')
    dbs.add(doc)
    dbs.flush()
    chunk = knowledge.KnowledgeChunk(document_id=doc.id, text='The sensor measures temperature in degrees Celsius.')
    dbs.add(chunk)
    dbs.commit()
    body = {'title': 'Sensor manual', 'retrieved_on': date.today().isoformat(), 'source_kind': 'official',
            'excerpt': 'The sensor measures temperature', 'claim': 'The sensor reports temperature.',
            'confidence': 'medium', 'chunk_id': chunk.id}
    url = f'/api/projects/{pid}/research-notes'
    response = client.post(url, json=body)
    assert response.status_code == 201, response.text
    note = response.json()
    assert note['verification'] == 'excerpt_matched' and note['document_sha256'] == 'a' * 64
    assert client.post(f'/api/projects/{other}/research-notes', json=body).status_code == 404
    assert client.post(url, json=body | {'excerpt': 'An invented passage'}).status_code == 422
    assert client.post(url, json=body | {'retrieved_on': (date.today() + timedelta(days=2)).isoformat()}).status_code == 422
    assert client.get(f'/api/projects/{other}/research-notes').json() == []
    assert len(client.get(url).json()) == 1
    project_row = dbs.get(db.Project, pid)
    context = assistant._project_data(dbs, project_row, 'sensor temperature')
    assert context['research_notes'][0]['verification'] == 'excerpt_matched'
    assert context['references']['R1'].startswith('Sensor manual')


def test_external_reference_stays_unverified(client):
    pid = client.post('/api/projects', json={'name': 'Manual'}).json()['id']
    body = {'title': 'Application note', 'url': 'https://example.org/note', 'retrieved_on': date.today().isoformat(),
            'source_kind': 'community', 'excerpt': 'A quoted passage', 'claim': 'A proposed finding', 'confidence': 'low'}
    response = client.post(f'/api/projects/{pid}/research-notes', json=body)
    assert response.status_code == 201, response.text
    assert response.json()['verification'] == 'unverified'
    assert client.post(f'/api/projects/{pid}/research-notes', json=body | {'url': None}).status_code == 422


def test_research_migration_preserves_projects(tmp_path):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'research.db').as_posix()}")
    cfg = Config()
    cfg.set_main_option('script_location', str(Path(db.__file__).parent / 'migrations').replace('%', '%%'))
    with engine.begin() as conn:
        cfg.attributes['connection'] = conn
        command.upgrade(cfg, '0014')
        conn.execute(text("INSERT INTO projects (id, slug, name, description, status, disciplines, created_at, updated_at) "
                          "VALUES ('p', 'p', 'Existing', '', 'IDEA', '[]', '2026-01-01', '2026-01-01')"))
        command.upgrade(cfg, '0015')
        assert 'research_notes' in inspect(conn).get_table_names()
        assert conn.execute(text("SELECT name FROM projects WHERE id = 'p'")).scalar() == 'Existing'
    engine.dispose()
