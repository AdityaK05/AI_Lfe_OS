from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from conftest import OWNER_AUTH, A, sse_events
from langchain_core.messages import AIMessage

from app import agent_actions, models_db
from app.database import SessionLocal
from app.timeutils import utcnow
from app.tools.tool_registry import get_tools

EMAIL = {'to': 'x@y.test', 'subject': 'Hello', 'body': 'Body'}
EVENT = {'title': 't', 'start': '2030-01-02T10:00:00+05:30', 'end': '2030-01-02T11:00:00+05:30'}
ALLOWED = 'http://localhost:3000'
EVIL = 'https://evil.example'


def chat_body(**extra):
    return {'messages': [{'role': 'user', 'content': 'hi'}], **extra}


def all_actions(client):
    return client.get('/api/actions?status=all', headers=OWNER_AUTH).json()['items']


def test_identical_pending_action_is_reused(client):
    first = agent_actions.propose('user_owner', 'gmail_send_email', EMAIL)
    assert agent_actions.propose('user_owner', 'gmail_send_email', dict(EMAIL))['id'] == first['id']
    assert agent_actions.propose('user_owner', 'gmail_send_email', {**EMAIL, 'body': 'x'})['id'] != first['id']
    assert agent_actions.propose('user_a', 'gmail_send_email', EMAIL)['id'] != first['id']
    client.post(f'/api/actions/{first["id"]}/reject', headers=OWNER_AUTH)
    assert agent_actions.propose('user_owner', 'gmail_send_email', EMAIL)['id'] != first['id']


def test_concurrent_identical_proposals_store_one_row(client):
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = set(pool.map(lambda _: agent_actions.propose('user_owner', 'gmail_send_email', EMAIL)['id'], range(16)))
    assert len(ids) == 1
    assert len(all_actions(client)) == 1


def test_repeated_tool_call_is_announced_once(client, llm):
    calls = [{'name': 'gmail_send_email', 'args': EMAIL, 'id': f'call_{i}'} for i in range(2)]
    llm.replies.append(AIMessage(content='', tool_calls=calls))
    events = sse_events(client.post('/agent/run', headers=OWNER_AUTH, json=chat_body()).text)
    assert len([e for e in events if 'action' in e]) == 1
    assert len(all_actions(client)) == 1


@pytest.fixture
def dev_client(make_client):
    return make_client(CLERK_PEM_PUBLIC_KEY='', AUTH_DEV_MODE='true')


@pytest.mark.parametrize('origin', [EVIL, 'null', 'http://localhost:3001'])
def test_dev_mode_rejects_writes_from_other_origins(dev_client, origin):
    for method, path in (('POST', '/api/tasks'), ('PUT', '/api/tasks/1'), ('DELETE', '/api/tasks/1')):
        response = dev_client.request(method, path, headers={'Origin': origin}, json={'title': 't'})
        assert (response.status_code, response.json()['code']) == (403, 'origin_not_allowed')
        assert 'access-control-allow-origin' not in response.headers
    assert dev_client.get('/api/tasks', headers={'Origin': origin}).json()['items'] == []


def test_dev_mode_allows_listed_origins_and_no_origin(make_client):
    client = make_client(
        CLERK_PEM_PUBLIC_KEY='', AUTH_DEV_MODE='true', CORS_ORIGIN_REGEX=r'^https://[a-z0-9-]+\.preview\.example$'
    )
    for headers in ({}, {'Origin': ALLOWED}, {'Origin': 'https://pr-1.preview.example'}):
        response = client.post('/api/tasks', headers=headers, json={'title': 't'})
        assert response.status_code == 200
        assert response.headers.get('access-control-allow-origin') == headers.get('Origin')


@pytest.mark.parametrize('host', ['localhost', 'localhost:8000', '127.0.0.1:9', '[::1]:8000', 'testserver:80'])
def test_dev_mode_accepts_local_hosts(dev_client, host):
    assert dev_client.get('/api/tasks', headers={'Host': host}).status_code == 200


@pytest.mark.parametrize('host', ['evil.example', 'localhost.evil.example', '127.0.0.1.nip.io', '::1', ''])
def test_dev_mode_rejects_rebound_hosts(dev_client, host):
    for path in ('/api/tasks', '/health'):
        response = dev_client.get(path, headers={'Host': host, 'Origin': ALLOWED})
        assert (response.status_code, response.json()['code']) == (400, 'bad_request')
        assert response.headers['access-control-allow-origin'] == ALLOWED
        assert response.headers['x-request-id'] == response.json()['request_id']


def test_origin_error_keeps_security_headers_and_tokens_are_unaffected(client, dev_client):
    rejected = dev_client.post('/api/tasks', headers={'Origin': EVIL}, json={'title': 't'})
    assert rejected.headers['x-content-type-options'] == 'nosniff'
    # With a Clerk key the bearer token is the protection, so neither header is restricted.
    response = client.post('/api/tasks', headers={**A, 'Origin': EVIL, 'Host': 'api.example'}, json={'title': 't'})
    assert response.status_code == 200


def test_draft_reply_runs_only_after_approval(client, monkeypatch):
    drafts: list = []

    def fake_draft(**kwargs):
        drafts.append(kwargs)
        return {'status': 'Draft created'}

    monkeypatch.setattr('app.tools.gmail_tool.draft_reply', fake_draft)
    queued: list = []
    tools = {t.name: t for t in get_tools('user_owner', queued.append)}
    args = {'thread_id': 'thread1', 'body': 'Thanks'}
    assert 'NOT been executed' in tools['gmail_draft_reply'].invoke(args)
    assert drafts == [] and queued[0]['status'] == 'pending'
    approved = client.post(f'/api/actions/{queued[0]["id"]}/approve', headers=OWNER_AUTH).json()
    assert (approved['status'], approved['result']) == ('executed', 'Draft created')
    assert drafts == [args]


@pytest.mark.parametrize('path', ['/chat', '/agent/run'])
def test_timezone_is_validated(client, llm, path):
    for zone in ('Europe/Paris', None):
        assert client.post(path, headers=A, json=chat_body(timezone=zone)).status_code == 200
    for bad in ('Mars/Olympus', '../etc/passwd', '', 'America', 'x' * 300, 5):
        response = client.post(path, headers=A, json=chat_body(timezone=bad))
        assert (response.status_code, response.json()['code']) == (422, 'validation_error'), bad


@pytest.mark.parametrize(
    ('extra', 'expected'),
    [
        ({'timezone': 'Asia/Kolkata'}, 'Wednesday 2030-01-02 01:30 in Asia/Kolkata (UTC+05:30)'),
        ({'timezone': 'America/New_York'}, 'Tuesday 2030-01-01 15:00 in America/New_York (UTC-05:00)'),
        ({}, 'Tuesday 2030-01-01 20:00 in UTC (UTC+00:00)'),
    ],
)
def test_agent_prompt_states_the_local_time(client, llm, monkeypatch, extra, expected):
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2030, 1, 1, 20, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr('app.graph.datetime', Frozen)
    client.post('/agent/run', headers=A, json=chat_body(**extra))
    assert expected in llm.calls[0][0].content


@pytest.mark.parametrize(
    ('start', 'end', 'reason'),
    [
        ('2030-01-02T10:00:00', '2030-01-02T11:00:00', 'explicit UTC offset'),
        ('2030-01-02T10:00:00Z', '2030-01-02T11:00:00', 'explicit UTC offset'),
        ('2030-01-02', '2030-01-03', 'explicit UTC offset'),
        ('tomorrow', 'later', 'explicit UTC offset'),
        ('2030-01-02T10:00:00Z', '2030-01-02T10:00:00+00:00', 'end must be after start'),
        ('2030-01-02T10:00:00Z', '2030-01-02T11:00:00+02:00', 'end must be after start'),
    ],
)
def test_event_times_are_rejected_with_a_reason(client, start, end, reason):
    queued: list = []
    tools = {t.name: t for t in get_tools('user_owner', queued.append)}
    reply = tools['cal_create_event'].invoke({'title': 't', 'start': start, 'end': end})
    assert 'Nothing was queued' in reply and reason in reply
    assert queued == []


@pytest.fixture
def inserted(monkeypatch) -> list:
    bodies: list = []

    class Service:
        def events(self):
            return self

        def insert(self, calendarId, body):
            bodies.append(body)
            return self

        def execute(self):
            return {'htmlLink': 'link'}

    monkeypatch.setattr('app.tools.calendar_tool._get_calendar_service', Service)
    return bodies


@pytest.mark.parametrize(
    ('start', 'end'),
    [
        ('2030-01-02T10:00:00+05:30', '2030-01-02T11:00:00+05:30'),
        ('2030-01-02T10:00:00Z', '2030-01-02T06:00:00-05:00'),
    ],
)
def test_google_event_keeps_the_instant(client, inserted, start, end):
    item = agent_actions.propose('user_owner', 'cal_create_event', {'title': 't', 'start': start, 'end': end})
    assert client.post(f'/api/actions/{item["id"]}/approve', headers=OWNER_AUTH).json()['status'] == 'executed'
    for key, value in (('start', start), ('end', end)):
        assert set(inserted[0][key]) == {'dateTime'}
        assert datetime.fromisoformat(inserted[0][key]['dateTime']) == datetime.fromisoformat(value)
        assert datetime.fromisoformat(inserted[0][key]['dateTime']).utcoffset() is not None


def _store(**values) -> int:
    with SessionLocal() as db:
        row = models_db.AgentAction(user_id='user_owner', **values)
        db.add(row)
        db.commit()
        return row.id


def test_stored_naive_event_fails_with_a_reason(client, inserted):
    args = {'title': 't', 'start': '2030-01-02T10:00:00', 'end': '2030-01-02T11:00:00', 'description': ''}
    action_id = _store(tool='cal_create_event', args=args)
    failed = client.post(f'/api/actions/{action_id}/approve', headers=OWNER_AUTH).json()
    assert failed['status'] == 'failed' and 'explicit UTC offset' in failed['result']
    assert inserted == []


def assert_locked_as_executing(client, action_id):
    assert client.get('/api/actions?status=pending', headers=OWNER_AUTH).json()['items'] == []
    assert [(i['id'], i['status']) for i in all_actions(client)] == [(action_id, 'executing')]
    for verb in ('approve', 'reject'):
        assert client.post(f'/api/actions/{action_id}/{verb}', headers=OWNER_AUTH).status_code == 409


@pytest.mark.parametrize(
    ('outcome', 'final'), [({'status': 'Sent'}, 'executed'), ({'error': 'upstream failed'}, 'failed')]
)
def test_status_is_executing_while_the_action_runs(client, monkeypatch, outcome, final):
    item = agent_actions.propose('user_owner', 'gmail_send_email', EMAIL)
    runs: list = []

    def fake_send(**kwargs):
        runs.append(kwargs)
        assert_locked_as_executing(client, item['id'])
        runs.append('checked')
        return outcome

    monkeypatch.setattr('app.tools.gmail_tool.send_email', fake_send)
    response = client.post(f'/api/actions/{item["id"]}/approve', headers=OWNER_AUTH).json()
    assert runs == [EMAIL, 'checked']
    assert response['status'] == final


def test_legacy_claimed_row_reads_as_executing(client):
    action_id = _store(tool='gmail_send_email', args=EMAIL, status='pending', decided_at=utcnow())
    assert_locked_as_executing(client, action_id)
    assert agent_actions.propose('user_owner', 'gmail_send_email', EMAIL)['id'] != action_id
