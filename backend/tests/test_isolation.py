"""Two users against every per-user endpoint."""

import pytest
from conftest import OWNER_AUTH, A, B, sse_events

from app import agent_actions
from app.memory_manager import _collection_name
from app.tools.tool_registry import get_tools


def test_tasks(client):
    task = client.post('/api/tasks', headers=B, json={'title': 'b task'}).json()
    assert task['user_id'] == 'user_b'
    assert client.get('/api/tasks', headers=A).json() == {'items': [], 'total': 0}
    assert client.get('/api/tasks?q=task&user_id=user_b', headers=A).json()['total'] == 0
    assert client.put(f'/api/tasks/{task["id"]}', headers=A, json={'title': 'x'}).status_code == 404
    assert client.delete(f'/api/tasks/{task["id"]}', headers=A).status_code == 404
    assert client.get('/api/tasks', headers=B).json()['items'][0]['title'] == 'b task'


def test_routines_and_progress(client):
    routine = client.post('/api/routines', headers=B, json={'title': 'b routine'}).json()
    client.post(f'/api/routines/{routine["id"]}/log', headers=B)
    client.post('/api/tasks', headers=B, json={'title': 'done', 'status': 'DONE'})
    assert client.get('/api/routines', headers=A).json() == []
    assert client.post(f'/api/routines/{routine["id"]}/log', headers=A).status_code == 404
    assert client.delete(f'/api/routines/{routine["id"]}/log/today', headers=A).status_code == 404
    assert client.get(f'/api/routines/{routine["id"]}/logs', headers=A).status_code == 404
    progress = client.get('/api/progress', headers=A).json()
    assert (progress['tasks_total'], progress['routines_total'], progress['routines_completed_today']) == (0, 0, 0)
    assert client.get('/api/progress', headers=B).json()['routines_completed_today'] == 1


def test_memory_and_documents(client):
    assert client.post('/memory/store', headers=B, json={'text': 'b private goals'}).status_code == 200
    upload = client.post('/documents/upload', headers=B, files={'file': ('b.txt', b'b private resume')})
    assert upload.status_code == 200
    assert client.get('/memory/recent', headers=A).json() == {'results': [], 'count': 0}
    assert client.get('/memory/recent?user_id=user_b', headers=A).json()['count'] == 0
    assert client.post('/memory/query', headers=A, json={'query': 'goals'}).json()['count'] == 0
    assert client.get('/documents/list?user_id=user_b', headers=A).json() == {'documents': [], 'count': 0}
    assert client.get('/memory/recent', headers=B).json()['count'] == 1
    assert client.get('/documents/list', headers=B).json()['count'] == 1


@pytest.mark.parametrize(
    ('path', 'body'),
    [
        ('/memory/store', {'text': 'x', 'user_id': 'user_b'}),
        ('/memory/query', {'query': 'x', 'user_id': 'user_b'}),
        ('/chat', {'messages': [{'role': 'user', 'content': 'x'}], 'user_id': 'user_b'}),
        ('/agent/run', {'messages': [{'role': 'user', 'content': 'x'}], 'user_id': 'user_b'}),
        ('/api/tasks', {'title': 'x', 'user_id': 'user_b'}),
        ('/api/routines', {'title': 'x', 'user_id': 'user_b'}),
    ],
)
def test_user_id_is_rejected_in_bodies(client, path, body):
    response = client.post(path, headers=A, json=body)
    assert response.status_code == 422
    assert response.json()['code'] == 'validation_error'


def test_removed_history_endpoint(client):
    assert client.delete('/memory/user_b', headers=A).status_code == 404


def test_rag_only_sees_the_token_users_knowledge(client, llm):
    client.post('/memory/store', headers=B, json={'text': 'b-secret-fact'})
    body = {'messages': [{'role': 'user', 'content': 'what do you know'}], 'use_rag': True}
    assert sse_events(client.post('/chat', headers=A, json=body).text)[-1]['done']
    assert 'b-secret-fact' not in llm.calls[-1][0].content
    client.post('/chat', headers=B, json=body)
    assert 'b-secret-fact' in llm.calls[-1][0].content


def test_actions(client, monkeypatch):
    sent: list = []

    def fake_send(**kwargs):
        sent.append(kwargs)
        return {'status': 'sent'}

    monkeypatch.setattr('app.tools.gmail_tool.send_email', fake_send)
    item = agent_actions.propose('user_owner', 'gmail_send_email', {'to': 'x@y.test', 'subject': 's', 'body': 'b'})
    assert client.get('/api/actions?status=all', headers=A).json() == {'items': []}
    assert client.post(f'/api/actions/{item["id"]}/approve', headers=A).status_code == 404
    assert client.post(f'/api/actions/{item["id"]}/reject', headers=A).status_code == 404
    assert client.get('/api/actions', headers=OWNER_AUTH).json()['items'][0]['status'] == 'pending'
    assert sent == []


def test_agent_tools_are_bound_to_their_user(client):
    tools_a = {t.name: t for t in get_tools('user_a', lambda item: None)}
    tools_b = {t.name: t for t in get_tools('user_b', lambda item: None)}
    tools_a['create_task'].invoke({'title': 'from agent'})
    tools_a['create_routine'].invoke({'title': 'agent routine'})
    assert client.get('/api/tasks', headers=A).json()['total'] == 1
    assert client.get('/api/tasks', headers=B).json()['total'] == 0
    assert len(client.get('/api/routines', headers=A).json()) == 1
    assert client.get('/api/routines', headers=B).json() == []
    assert 'from agent' in tools_a['list_tasks'].invoke({})
    assert 'from agent' not in tools_b['list_tasks'].invoke({})


def test_integrations_are_owner_only(client, llm):
    for path in ('/api/emails', '/calendar/events'):
        response = client.get(path, headers=A)
        assert (response.status_code, response.json()['code']) == (403, 'integration_forbidden')
    names = {t.name for t in get_tools('user_a', lambda item: None)}
    assert names == {'search_knowledge_base', 'create_task', 'list_tasks', 'create_routine'}
    client.post('/agent/run', headers=A, json={'messages': [{'role': 'user', 'content': 'hi'}]})
    assert set(llm.tool_names) == names
    assert 'gmail_send_email' in {t.name for t in get_tools('user_owner', lambda item: None)}


def test_no_owner_configured_means_nobody(make_client):
    client = make_client(INTEGRATIONS_OWNER_ID='')
    assert client.get('/api/emails', headers=OWNER_AUTH).status_code == 403


def test_collection_names():
    assert _collection_name('default_dev_user') == 'memory_default_dev_user'
    assert _collection_name('user_2abcDEF', 'documents') == 'documents_user_2abcDEF'
    assert _collection_name('a-b-c') == 'memory_a_b_c'
    odd = ['user@example.com', 'auth0|123', 'trailing_', 'a..b', 'x' * 41, 'x' * 40 + 'y']
    names = [_collection_name(u) for u in odd]
    assert len(set(names)) == len(odd)
    assert all(n.startswith('memory.h.') for n in names)


def test_unusual_user_ids_can_use_memory(client):
    from conftest import auth

    headers = auth('auth0|abc@example.com')
    assert client.post('/memory/store', headers=headers, json={'text': 'hello'}).status_code == 200
    assert client.get('/memory/recent', headers=headers).json()['count'] == 1
