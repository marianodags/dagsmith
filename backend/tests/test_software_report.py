from dagsmith import db


def test_handoff_records_versions_and_keeps_projects_separate(client, dbs):
    def project(name):
        response = client.post('/api/projects', json={'name': name, 'lifecycle_type': 'software', 'project_type': 'web_app'})
        assert response.status_code == 201
        return response.json()['id']

    pid, other = project('Planner'), project('Other')
    response = client.post(f'/api/projects/{pid}/requirements', json={
        'title': 'List tasks', 'description': 'Show saved tasks', 'kind': 'functional',
        'priority': 'must', 'verification_method': 'test', 'source': 'Brief',
    })
    assert response.status_code == 201
    req = response.json()
    assert client.post(f"/api/requirements/{req['id']}/acceptance-criteria", json={
        'text': 'A saved task appears', 'verification_method': 'test',
    }).status_code == 201
    repo = db.Repository(project_id=pid, name='Example', path='unused', created_by='local user')
    dbs.add(repo)
    dbs.flush()
    change = db.ChangeProposal(project_id=pid, repository_id=repo.id, title='Add list', author='local user',
                               requirements=[{'id': req['id'], 'key': req['key'], 'version': 1}],
                               files=[{'path': 'app.py', 'action': 'write'}], base_sha='a' * 40,
                               commit_sha='b' * 40, branch='example', diff='', status='proposed')
    dbs.add(change)
    dbs.flush()
    run = db.TestRun(project_id=pid, repository_id=repo.id, change_id=change.id, commit_sha='b' * 40,
                     tree_sha256='c' * 64, command=['pytest'], image='example', limits={}, seconds=1,
                     exit_code=0, timed_out=False, state='passed', detail='', output='', tests=[])
    dbs.add(run)
    dbs.flush()
    dbs.add(db.Release(project_id=pid, change_id=change.id, test_run_id=run.id, commit_sha='b' * 40,
                       version='1.0.0', channel='dev', notes='First build', files={}, manifest={}, created_by='local user'))
    dbs.commit()
    response = client.get(f'/api/projects/{pid}/sdlc/handoff')
    assert response.status_code == 200 and response.headers['content-type'].startswith('text/markdown')
    assert 'List tasks' in response.text and 'A saved task appears' in response.text
    assert f"{req['key']} v1" in response.text and 'app.py' in response.text and 'b' * 40 in response.text
    assert run.id in response.text and 'passed' in response.text and '1.0.0' in response.text
    other_report = client.get(f'/api/projects/{other}/sdlc/handoff').text
    assert 'Add list' not in other_report and 'No test runs recorded.' in other_report and 'No releases recorded.' in other_report


def test_handoff_rejects_engineering_and_missing_projects(client):
    pid = client.post('/api/projects', json={'name': 'Circuit'}).json()['id']
    assert client.get(f'/api/projects/{pid}/sdlc/handoff').status_code == 409
    assert client.get('/api/projects/missing/sdlc/handoff').status_code == 404
