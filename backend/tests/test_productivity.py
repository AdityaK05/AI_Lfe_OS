from datetime import datetime, timedelta

import pytest
from conftest import A, auth
from sqlalchemy import create_engine, text

from app import models_db
from app.database import SessionLocal, init_db


def create_task(client, **fields):
    response = client.post('/api/tasks', headers=A, json={'title': 'task', **fields})
    assert response.status_code == 200, response.text
    return response.json()


def test_task_lifecycle(client):
    task = create_task(client, title='  Write report  ', due_date='2030-05-01')
    assert task['title'] == 'Write report' and task['due_date'] == '2030-05-01T00:00:00'
    assert task['status'] == 'TODO' and task['completed_at'] is None and task['created_at'].endswith('Z')
    url = f'/api/tasks/{task["id"]}'
    done = client.put(url, headers=A, json={'status': 'DONE'}).json()
    assert done['completed_at'].endswith('Z')
    renamed = client.put(url, headers=A, json={'title': 'New', 'status': 'DONE'}).json()
    assert renamed['completed_at'] == done['completed_at']
    reopened = client.put(url, headers=A, json={'status': 'IN_PROGRESS', 'due_date': None}).json()
    assert reopened['completed_at'] is None and reopened['due_date'] is None
    assert client.delete(url, headers=A).json() == {'ok': True}
    assert client.delete(url, headers=A).status_code == 404


def test_task_search_filter_sort_and_paging(client):
    create_task(client, title='banana', due_date='2030-03-01')
    create_task(client, title='Apple', description='has 100% juice', status='DONE')
    create_task(client, title='cherry', due_date='2030-01-01T12:30:00', status='IN_PROGRESS')

    def titles(query=''):
        return [t['title'] for t in client.get(f'/api/tasks?{query}', headers=A).json()['items']]

    assert titles() == ['cherry', 'Apple', 'banana']
    assert titles('sort=title&order=asc') == ['Apple', 'banana', 'cherry']
    assert titles('sort=due_date&order=asc') == ['cherry', 'banana', 'Apple']
    assert titles('sort=due_date&order=desc') == ['banana', 'cherry', 'Apple']
    assert titles('status=DONE') == ['Apple']
    assert titles('q=APP') == ['Apple']
    assert titles('q=100%25') == ['Apple']
    assert titles('q=_') == []
    page = client.get('/api/tasks?limit=1&offset=1&sort=title&order=asc', headers=A).json()
    assert page['total'] == 3 and [t['title'] for t in page['items']] == ['banana']


@pytest.mark.parametrize(
    'payload',
    [
        {},
        {'title': '   '},
        {'title': 'x' * 201},
        {'title': 't', 'description': 'x' * 2001},
        {'title': 't', 'status': 'BANANA'},
        {'title': 't', 'due_date': 'soon'},
        {'title': 't', 'due_date': 1700000000},
        {'title': 't', 'due_date': '0001-01-01T00:00:00+05:00'},
        {'title': 't', 'nope': 1},
    ],
)
def test_task_validation(client, payload):
    assert client.post('/api/tasks', headers=A, json=payload).status_code == 422


def test_task_update_rejects_explicit_null(client):
    url = f'/api/tasks/{create_task(client)["id"]}'
    for payload in ({'title': None}, {'status': None}, {'title': ''}):
        assert client.put(url, headers=A, json=payload).status_code == 422
    assert client.put(url, headers=A, json={'description': None}).status_code == 200


@pytest.mark.parametrize(
    'path',
    [
        '/api/tasks?limit=101',
        '/api/tasks?limit=0',
        '/api/tasks?offset=-1',
        '/api/tasks?sort=user_id',
        '/api/routines?tz=Mars/Olympus',
        '/api/routines?tz=../etc/passwd',
        '/api/routines?tz=America',
        '/api/progress?tz=',
        '/api/actions?status=bogus',
        '/api/actions?limit=500',
    ],
)
def test_query_validation(client, path):
    assert client.get(path, headers=A).status_code == 422


def test_oversized_path_id(client):
    assert client.delete(f'/api/tasks/{10**30}', headers=A).status_code == 422


@pytest.mark.parametrize(
    'payload',
    [
        {'title': ''},
        {'title': 't', 'frequency': 'hourly'},
        {'title': 't', 'time_of_day': '25:00'},
        {'title': 't', 'time_of_day': 'morning'},
    ],
)
def test_routine_validation(client, payload):
    assert client.post('/api/routines', headers=A, json=payload).status_code == 422


def test_routine_flow(client):
    routine = client.post('/api/routines', headers=A, json={'title': 'Run', 'time_of_day': '07:30'}).json()
    assert routine['completed_today'] is False and routine['frequency'] == 'daily'
    base = f'/api/routines/{routine["id"]}'
    first = client.post(f'{base}/log?tz=Asia/Kolkata', headers=A).json()
    second = client.post(f'{base}/log?tz=Asia/Kolkata', headers=A).json()
    assert first == second and first['completed_at'].endswith('Z')
    assert len(client.get(f'{base}/logs', headers=A).json()) == 1
    assert client.get('/api/routines?tz=Asia/Kolkata', headers=A).json()[0]['completed_today'] is True
    assert client.delete(f'{base}/log/today?tz=Asia/Kolkata', headers=A).json() == {'ok': True}
    assert client.get('/api/routines?tz=Asia/Kolkata', headers=A).json()[0]['completed_today'] is False
    assert client.post(f'{base}/log?tz=Nope/Nope', headers=A).status_code == 422


def test_progress_uses_the_local_day(client, monkeypatch):
    now = datetime(2030, 3, 10, 20, 0)
    monkeypatch.setattr('app.routes_productivity.utcnow', lambda: now)
    routine = client.post('/api/routines', headers=A, json={'title': 'r'}).json()
    open_task = create_task(client)
    done = create_task(client, status='DONE')
    with SessionLocal() as db:
        row = db.get(models_db.Task, done['id'])
        assert row is not None
        # 19:00 UTC on the 9th is already the 10th in Kolkata.
        row.completed_at = datetime(2030, 3, 9, 19, 0)
        db.add(models_db.HabitLog(routine_id=routine['id'], completed_at=now - timedelta(days=6)))
        db.add(models_db.HabitLog(routine_id=routine['id'], completed_at=now - timedelta(days=30)))
        db.commit()

    utc = client.get('/api/progress?tz=UTC', headers=A).json()
    assert [d['date'] for d in utc['days']] == [f'2030-03-{n:02d}' for n in range(4, 11)]
    assert (utc['tasks_completed_today'], utc['tasks_open'], utc['tasks_total']) == (0, 1, 2)
    assert utc['days'][-2]['tasks_completed'] == 1
    assert utc['days'][0]['routines_completed'] == 1
    assert (utc['routines_completed_today'], utc['routines_total']) == (0, 1)
    assert utc['generated_at'] == '2030-03-10T20:00:00Z'
    local = client.get('/api/progress?tz=Asia/Kolkata', headers=A).json()
    assert local['days'][-1]['date'] == '2030-03-11'
    assert local['days'][-2]['tasks_completed'] == 1
    assert open_task['status'] == 'TODO'


def test_legacy_rows_are_coerced_but_not_modified(client):
    with SessionLocal() as db:
        db.add(models_db.Task(id=1, title=None, status='banana', user_id='user_a', created_at=None))
        db.add(models_db.Task(id=2, title='', status='done', user_id='user_a'))
        db.add(models_db.Routine(id=1, title=None, frequency='every full moon', time_of_day='dawn', user_id='user_a'))
        db.commit()
    items = client.get('/api/tasks?sort=title&order=asc', headers=A).json()['items']
    assert [(t['title'], t['status']) for t in items] == [('Untitled', 'TODO'), ('Untitled', 'DONE')]
    assert client.get('/api/tasks?status=TODO', headers=A).json()['total'] == 1
    routine = client.get('/api/routines', headers=A).json()[0]
    assert (routine['title'], routine['frequency'], routine['time_of_day']) == ('Untitled', 'every full moon', 'dawn')
    progress = client.get('/api/progress', headers=A).json()
    assert (progress['tasks_open'], progress['tasks_total']) == (1, 2)
    with SessionLocal() as db:
        row = db.get(models_db.Task, 1)
        assert row is not None and row.title is None and row.status == 'banana'


def test_migration_from_the_old_schema(make_client, tmp_path):
    url = f'sqlite:///{(tmp_path / "old" / "life_os.db").as_posix()}'
    (tmp_path / 'old').mkdir()
    old = create_engine(url)
    with old.begin() as db:
        db.execute(
            text(
                'CREATE TABLE tasks (id INTEGER PRIMARY KEY, title VARCHAR, description VARCHAR, status VARCHAR, '
                'due_date DATETIME, created_at DATETIME, user_id VARCHAR)'
            )
        )
        db.execute(
            text(
                "INSERT INTO tasks VALUES (7, 'kept', NULL, 'DONE', NULL, '2024-01-02 03:04:05.000000', "
                "'user_a')"
            )
        )
    old.dispose()
    client = make_client(DATABASE_URL=url)
    init_db()
    task = client.get('/api/tasks', headers=A).json()['items'][0]
    assert (task['id'], task['title'], task['completed_at']) == (7, 'kept', None)
    assert task['created_at'] == '2024-01-02T03:04:05Z'
    assert client.get('/api/actions', headers=auth('user_a')).json() == {'items': []}
    assert client.put('/api/tasks/7', headers=A, json={'status': 'TODO'}).status_code == 200
