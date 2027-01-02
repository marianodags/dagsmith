from dagsmith import db


def test_portfolio_uses_latest_project_records_and_labels_evidence(client, dbs):
    p = db.Project(slug='study', name='Study', description='Measure a value')
    other = db.Project(slug='other', name='Other')
    dbs.add_all([p, other])
    dbs.flush()
    task = db.EngineeringTask(project_id=p.id, round=1, position=1, key='T1', agent='a', title='Design')
    dbs.add(task)
    dbs.flush()
    def artifact(kind, version, content):
        a = db.Artifact(project_id=p.id, task_id=task.id, type=kind, version=version, author='a', model='m',
                        state='proposed', content=content)
        dbs.add(a)
        dbs.flush()
        return a
    artifact('ResearchReport', 1, {'parts': [{'name': 'Old', 'note': 'Old reason'}]})
    artifact('ResearchReport', 2, {'parts': [{'name': 'Sensor', 'note': 'Selected for range'}]})
    artifact('CircuitDesign', 1, {'components': [{'ref': 'U1', 'name': 'Sensor'}],
                                  'wiring': [{'net': 'SIGNAL', 'joins': ['U1', 'J1']}]})
    artifact('FirmwarePackage', 1, {'board': 'Board', 'pins': {'SIGNAL': 2}, 'limits': {'why': 'Recorded reason'},
                                    'files': {'src/main.cpp': 'abc'}})
    report = artifact('TestReport', 1, {'logic_tests': [{'name': 'Example', 'passed': True}], 'not_tested': ['Physical fit']})
    dbs.add(db.BenchResult(artifact_id=report.id, item=1, result='failed', note='User observation'))
    dbs.commit()
    url = f'/api/projects/{p.id}/portfolio'
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert 'Selected for range' in str(data) and 'Old reason' not in str(data)
    assert 'SIGNAL' in str(data['study']) and 'Recorded reason' in str(data['study'])
    assert 'Physical fit' in str(data) and 'User observation' in str(data)
    markdown = client.get(url + '/markdown')
    assert markdown.status_code == 200 and 'Study guide' in markdown.text and 'No new tests' in markdown.text
    assert 'Selected for range' not in client.get(f'/api/projects/{other.id}/portfolio').text
    assert client.get('/api/projects/missing/portfolio').status_code == 404
