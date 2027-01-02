from sqlalchemy import event

from dagsmith import db


def test_work_batches_project_queries(client, dbs):
    for i in range(4):
        p = db.Project(slug=f'work-{i}', name=f'Work {i}')
        dbs.add(p)
        dbs.flush()
        dbs.add(db.EngineeringTask(project_id=p.id, round=1, position=0, key='T1', agent='planner', title='Plan'))
    dbs.commit()
    statements = []

    def count(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith('SELECT'):
            statements.append(statement)

    event.listen(db.engine, 'before_cursor_execute', count)
    try:
        response = client.get('/api/work')
    finally:
        event.remove(db.engine, 'before_cursor_execute', count)
    assert response.status_code == 200
    assert len(response.json()) == 4
    assert len(statements) <= 4, f'{len(statements)} SELECTs for four projects'


def test_work_returns_latest_tasks_dependencies_and_results(client, dbs):
    p = db.Project(slug='rounds', name='Rounds')
    dbs.add(p)
    dbs.flush()
    old = db.EngineeringTask(project_id=p.id, round=1, position=0, key='old', agent='planner', title='Old')
    first = db.EngineeringTask(project_id=p.id, round=2, position=0, key='first', agent='planner', title='First')
    second = db.EngineeringTask(project_id=p.id, round=2, position=1, key='second', agent='planner', title='Second')
    dbs.add_all([old, first, second])
    dbs.flush()
    dbs.add(db.TaskDependency(task_id=second.id, needs_id=first.id))
    dbs.add(db.Artifact(project_id=p.id, task_id=second.id, type='EngineeringPlan', version=1,
                        author='planner', model='test', content={}))
    dbs.commit()
    work = next(x for x in client.get('/api/work').json() if x['id'] == p.id)
    assert work['tasks'] == client.get(f'/api/projects/{p.id}/tasks').json()
    assert [t['key'] for t in work['tasks']] == ['first', 'second']
    assert work['tasks'][1]['needs'] == ['first']
    assert len(work['results']) == 1 and work['results'][0]['task_id'] == second.id
