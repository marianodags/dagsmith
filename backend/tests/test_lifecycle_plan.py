def test_plan_distinguishes_supported_and_record_only_streams(client):
    p = client.post('/api/projects', json={'name': 'Hybrid', 'lifecycle_type': 'hybrid',
                    'project_type': 'web_app', 'disciplines': ['Electronics']}).json()
    plan = client.get(f"/api/projects/{p['id']}/sdlc/plan").json()
    software = {s['stage']: s for s in plan['workstreams']['software']}
    assert {k for k, v in software.items() if v['support'] == 'gate_supported'} == {
        'INCEPTION', 'PLANNING', 'DEVELOPMENT', 'QA', 'BUILD_RELEASE'}
    assert software['DEPLOYMENT']['support'] == 'record_only'
    assert all(s['support'] == 'record_only' for s in plan['workstreams']['shared'])
    visits = client.get(f"/api/projects/{p['id']}/sdlc").json()['stages']
    assert all(v['gate_support'] == 'record_only' for v in visits if v['workstream'] == 'shared')
    assert next(v for v in visits if v['stage_code'] == 'QA' and v['workstream'] == 'software')['gate_support'] == 'gate_supported'
    assert len(plan['proposed']) == 15
    assert next(s for s in plan['proposed'] if s['stage'] == 'SIMULATION')['current_stage'] is None


def test_history_preserves_gate_attempts_and_transitions(client):
    p = client.post('/api/projects', json={'name': 'App', 'lifecycle_type': 'software', 'project_type': 'web_app'}).json()
    url = f"/api/projects/{p['id']}"
    stages = client.get(f'{url}/sdlc').json()['stages']
    visit = next(v for v in stages if v['stage_code'] == 'INCEPTION')
    visit = client.post(f"/api/stage-visits/{visit['id']}/start").json()
    gate_url = f"/api/stage-visits/{visit['id']}/evaluate-gate"
    for _ in range(2):
        result = client.post(gate_url, json={'approve': False, 'qa_reviewed': False})
        assert result.status_code == 200
    history = client.get(f"/api/stage-visits/{visit['id']}/history").json()
    assert len(history['gates']) == 2 and all(g['outcome'] == 'failed' for g in history['gates'])
    assert history['transitions'] == []
    assert client.post(f'{url}/product-briefs', json={'problem': 'Lost tasks', 'scope': 'Task list', 'non_goals': 'Calendar',
                      'outcomes': ['List tasks'], 'success_measures': ['Tasks appear']}).status_code == 201
    req = client.post(f'{url}/requirements', json={'title': 'List tasks', 'description': 'Show saved tasks'}).json()
    assert client.post(f"/api/requirements/{req['id']}/acceptance-criteria", json={'text': 'Saved tasks appear', 'verification_method': 'test'}).status_code == 201
    current = next(v for v in client.get(f'{url}/sdlc').json()['stages'] if v['id'] == visit['id'])
    result = client.post(gate_url, json={'approve': True, 'qa_reviewed': True, 'evidence': current['evidence']})
    assert result.status_code == 200 and result.json()['status'] == 'passed'
    moved = client.post(f"/api/stage-visits/{visit['id']}/transition", json={'kind': 'forward', 'target_stage': 'PLANNING'})
    assert moved.status_code == 200
    history = client.get(f"/api/stage-visits/{visit['id']}/history").json()
    assert len(history['gates']) == 3 and history['transitions'][0]['to_visit_id'] == moved.json()['id']
    assert client.get('/api/stage-visits/missing/history').status_code == 404
