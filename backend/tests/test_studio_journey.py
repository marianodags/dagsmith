import io
import json
import zipfile

from dagsmith import spice


def test_saved_studio_journey(client, monkeypatch):
    project = client.post('/api/projects', json={
        'name': 'Indicator reference', 'description': 'Button-controlled indicator',
        'disciplines': ['Embedded', 'Electronics'],
    })
    assert project.status_code == 201
    project_id = project.json()['id']
    spec = {'board': 'esp32dev', 'led_pin': '18', 'button_pin': '19', 'resistor_ohms': 330}
    preview = client.post('/api/studio/preview', json=spec).json()
    assert preview['passed'] and preview['evidence'] == 'digital rules only'
    saved = client.post(f'/api/studio/projects/{project_id}/designs', json=spec)
    assert saved.status_code == 201
    design = saved.json()
    assert design['project_id'] == project_id
    pack = client.get(f"/api/studio/designs/{design['id']}/pack")
    assert pack.status_code == 200
    with zipfile.ZipFile(io.BytesIO(pack.content)) as archive:
        manifest = json.loads(archive.read('design.json'))
        assert manifest['project_id'] == project_id and manifest['spec'] == spec
        assert 'LED_PIN = 18' in archive.read('src/main.cpp').decode()
        assert 'physical behavior' in archive.read('README.md').decode()

    def unavailable(netlist, analysis, measures, variation, simulator):
        return {'simulator': simulator, 'version': '', 'status': 'refused', 'detail': 'Unavailable in test',
                'analysis': analysis, 'netlist': netlist, 'netlist_sha256': 'test', 'measurements': [],
                'waveforms': None, 'family': None, 'warnings': [], 'assumptions': [], 'log': '', 'seconds': 0}

    monkeypatch.setattr(spice, 'simulate', unavailable)
    run = client.post(f"/api/studio/designs/{design['id']}/simulation")
    assert run.status_code == 201
    assert run.json()['status'] == 'refused' and run.json()['project_id'] == project_id
    history = client.get('/api/electronics/runs', params={'project_id': project_id}).json()
    assert history[0]['id'] == run.json()['id']
