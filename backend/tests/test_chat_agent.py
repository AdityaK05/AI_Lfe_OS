import asyncio

import pytest
from conftest import OWNER_AUTH, A, sse_events
from langchain_core.messages import AIMessage

from app import agent_actions
from app.database import SessionLocal
from app.llm_router import FALLBACK_MODEL, LLMRouter
from app.tools.tool_registry import get_tools

GROQ = 'groq/llama-3.3-70b-versatile'
EMAIL = {'to': 'x@y.test', 'subject': 'Hello', 'body': 'Body'}
NOTION_ID = '0123456789abcdef0123456789abcdef'


def body(content: str = 'hi', **extra):
    return {'messages': [{'role': 'user', 'content': content}], **extra}


def tool_call(name: str, args: dict) -> AIMessage:
    return AIMessage(content='', tool_calls=[{'name': name, 'args': args, 'id': 'call_1'}])


@pytest.fixture
def sent(monkeypatch) -> list:
    calls: list = []

    def fake_send(**kwargs):
        calls.append(kwargs)
        return {'status': 'Email sent successfully'}

    monkeypatch.setattr('app.tools.gmail_tool.send_email', fake_send)
    return calls


def test_chat_uses_only_client_history_and_trims_it(make_client, llm):
    client = make_client(MEMORY_WINDOW='2')
    client.post('/chat', headers=A, json=body('first'))
    client.post('/chat', headers=A, json=body('fresh'))
    assert [m.content for m in llm.calls[-1][1:]] == ['fresh']
    messages = [{'role': 'user' if i % 2 == 0 else 'assistant', 'content': str(i)} for i in range(9)]
    client.post('/chat', headers=A, json={'messages': messages})
    assert [m.content for m in llm.calls[-1][1:]] == ['5', '6', '7', '8']
    assert 'untrusted' in llm.calls[-1][0].content


def test_chat_sse_shape(client, llm):
    llm.replies.append(AIMessage(content='hello'))
    response = client.post('/chat', headers=A, json=body(model='ollama/mistral'))
    assert response.headers['content-type'].startswith('text/event-stream')
    assert response.headers['cache-control'] == 'no-store'
    assert sse_events(response.text) == [
        {'token': 'hello', 'done': False},
        {'token': '', 'done': True, 'model': 'ollama/mistral'},
    ]


@pytest.mark.parametrize('path', ['/chat', '/agent/run'])
def test_stream_errors_are_safe(client, monkeypatch, path, caplog):
    secret = '-'.join(['api', 'key', '123'])

    def broken(self, model_name):
        raise RuntimeError(secret)

    monkeypatch.setattr(LLMRouter, 'get_llm', broken)
    monkeypatch.setattr(asyncio, 'sleep', _no_sleep)
    response = client.post(path, headers=A, json=body('private question'))
    event = sse_events(response.text)[-1]
    assert event['done'] and event['token'] == '' and event['error']
    assert event['request_id'] == response.headers['x-request-id']
    assert secret not in response.text + caplog.text
    assert 'private question' not in caplog.text


async def _no_sleep(_: float) -> None:
    return None


def test_rag_braces_disabled_and_failure_fallback(make_client, llm, monkeypatch):
    client = make_client()
    client.post('/documents/upload', headers=A, files={'file': ('c.txt', b'config = {"a": {0}} {context}')})
    client.post('/chat', headers=A, json=body('config {x}', use_rag=True))
    assert '{"a": {0}} {context}' in llm.calls[-1][0].content
    assert 'RETRIEVED CONTEXT' in llm.calls[-1][0].content

    def broken(*args, **kwargs):
        raise RuntimeError('chroma down')

    with monkeypatch.context() as patch:
        patch.setattr('app.rag_chain.retrieve_context', broken)
        events = sse_events(client.post('/chat', headers=A, json=body(use_rag=True)).text)
        assert 'error' not in events[-1]
        assert 'RETRIEVED CONTEXT' not in llm.calls[-1][0].content

    disabled = make_client(RAG_ENABLED='false')
    disabled.post('/chat', headers=A, json=body(use_rag=True))
    assert 'RETRIEVED CONTEXT' not in llm.calls[-1][0].content


def _drain(router: LLMRouter, model: str) -> list[str]:
    async def run():
        return [t async for t in router.stream_with_fallback(model, [])]

    return asyncio.run(run())


def test_router_falls_back_before_the_first_token(monkeypatch):
    attempts: list[str] = []

    async def direct(self, name, messages):
        self.model_used = name
        attempts.append(name)
        if name == GROQ:
            raise ConnectionError('down')
        yield 'fallback'

    monkeypatch.setattr(LLMRouter, '_stream_direct', direct)
    monkeypatch.setattr(asyncio, 'sleep', _no_sleep)
    router = LLMRouter()
    assert _drain(router, GROQ) == ['fallback']
    assert router.model_used == FALLBACK_MODEL
    assert attempts == [GROQ, GROQ, GROQ, FALLBACK_MODEL]


def test_router_never_retries_after_a_token(monkeypatch):
    attempts: list[str] = []

    async def direct(self, name, messages):
        attempts.append(name)
        yield 'partial'
        raise ConnectionError('dropped')

    monkeypatch.setattr(LLMRouter, '_stream_direct', direct)
    with pytest.raises(ConnectionError):
        _drain(LLMRouter(), GROQ)
    assert attempts == [GROQ]


def test_agent_queues_instead_of_executing(client, llm, sent):
    llm.replies.extend([tool_call('gmail_send_email', EMAIL), AIMessage(content='Waiting for approval.')])
    response = client.post('/agent/run', headers=OWNER_AUTH, json=body('send it', model='ollama/mistral'))
    events = sse_events(response.text)
    action = next(e for e in events if 'action' in e)
    assert action['token'] == '' and action['done'] is False
    assert set(action['action']) == {'id', 'tool', 'summary', 'args', 'status'}
    assert action['action']['status'] == 'pending' and action['action']['args'] == EMAIL
    assert {'token': 'Waiting for approval.', 'done': False} in events
    assert events[-1] == {'token': '', 'done': True, 'model': 'ollama/mistral'}
    assert llm.requested == ['ollama/mistral']
    assert 'untrusted data' in llm.calls[0][0].content
    assert sent == []

    url = f'/api/actions/{action["action"]["id"]}/approve'
    approved = client.post(url, headers=OWNER_AUTH).json()
    assert approved['status'] == 'executed' and approved['decided_at'].endswith('Z')
    assert approved['result'] == 'Email sent successfully'
    again = client.post(url, headers=OWNER_AUTH)
    assert (again.status_code, again.json()['code']) == (409, 'conflict')
    assert sent == [EMAIL]
    assert client.get('/api/actions', headers=OWNER_AUTH).json()['items'] == []
    assert len(client.get('/api/actions?status=all', headers=OWNER_AUTH).json()['items']) == 1


def test_agent_trims_history_and_keeps_identity(make_client, llm):
    client = make_client(MEMORY_WINDOW='1')
    llm.replies.extend([tool_call('create_task', {'title': 'agent task'}), AIMessage(content='done')])
    messages = [{'role': 'user', 'content': str(i)} for i in range(5)]
    client.post('/agent/run', headers=A, json={'messages': messages})
    assert [m.content for m in llm.calls[0][1:]] == ['3', '4']
    assert client.get('/api/tasks', headers=A).json()['items'][0]['user_id'] == 'user_a'


def test_approve_while_already_claimed_does_not_execute(client, sent):
    item = agent_actions.propose('user_owner', 'gmail_send_email', EMAIL)
    with SessionLocal() as db:
        assert agent_actions.claim(db, 'user_owner', item['id'], 'executing')
        assert not agent_actions.claim(db, 'user_owner', item['id'], 'executing')
    assert client.get('/api/actions', headers=OWNER_AUTH).json()['items'] == []
    for verb in ('approve', 'reject'):
        assert client.post(f'/api/actions/{item["id"]}/{verb}', headers=OWNER_AUTH).status_code == 409
    assert sent == []


def test_concurrent_approvals_send_once(client, sent):
    from concurrent.futures import ThreadPoolExecutor

    item = agent_actions.propose('user_owner', 'gmail_send_email', EMAIL)
    with ThreadPoolExecutor(max_workers=8) as pool:
        url = f'/api/actions/{item["id"]}/approve'
        codes = list(pool.map(lambda _: client.post(url, headers=OWNER_AUTH).status_code, range(8)))
    assert sorted(codes) == [200] + [409] * 7
    assert len(sent) == 1


def test_reject_and_failure(client, sent):
    item = agent_actions.propose('user_owner', 'gmail_send_email', EMAIL)
    rejected = client.post(f'/api/actions/{item["id"]}/reject', headers=OWNER_AUTH).json()
    assert rejected['status'] == 'rejected' and rejected['decided_at']
    assert client.post(f'/api/actions/{item["id"]}/approve', headers=OWNER_AUTH).status_code == 409
    # Notion is not configured, so executing must record a failure.
    page = agent_actions.propose('user_owner', 'notion_append_block', {'page_id': NOTION_ID, 'text': 't'})
    failed = client.post(f'/api/actions/{page["id"]}/approve', headers=OWNER_AUTH).json()
    assert failed['status'] == 'failed' and 'not configured' in failed['result']
    assert sent == []


def test_non_owner_cannot_approve_own_action(client, sent):
    item = agent_actions.propose('user_a', 'gmail_send_email', EMAIL)
    response = client.post(f'/api/actions/{item["id"]}/approve', headers=A)
    assert (response.status_code, response.json()['code']) == (403, 'integration_forbidden')
    assert sent == []


@pytest.mark.parametrize(
    ('name', 'args'),
    [
        ('gmail_send_email', {**EMAIL, 'to': 'a@b.test, c@d.test'}),
        ('gmail_send_email', {**EMAIL, 'subject': 'a\r\nBcc: c@d.test'}),
        ('cal_create_event', {'title': 't', 'start': '2030-01-02T10:00:00', 'end': '2030-01-02T09:00:00'}),
        ('cal_create_event', {'title': 't', 'start': 'tomorrow', 'end': 'later'}),
        ('notion_create_page', {'title': 't', 'content': 'c', 'parent_page_id': '../../users'}),
        ('notion_append_block', {'page_id': f'{NOTION_ID}/../x', 'text': 't'}),
    ],
)
def test_invalid_proposals_are_not_stored(client, name, args):
    queued: list = []
    tools = {t.name: t for t in get_tools('user_owner', queued.append)}
    assert 'Nothing was queued' in tools[name].invoke(args)
    assert queued == []
    assert client.get('/api/actions?status=all', headers=OWNER_AUTH).json()['items'] == []


def test_notion_ids_are_validated_before_any_request(monkeypatch):
    from app.tools import notion_tool

    monkeypatch.setenv('NOTION_API_KEY', 'test')
    monkeypatch.setattr(notion_tool.httpx, 'Client', lambda: pytest.fail('request attempted'))
    assert 'error' in notion_tool.get_pages('../users')[0]
    assert 'error' in notion_tool.append_block('x?y', 't')
    assert 'error' in notion_tool.create_page('t', 'c', 'abc')


def test_every_side_effect_tool_only_proposes(client, monkeypatch):
    for target in ('gmail_tool.draft_reply', 'gmail_tool.send_email', 'calendar_tool.create_event',
                   'notion_tool.create_page', 'notion_tool.append_block'):
        monkeypatch.setattr(f'app.tools.{target}', lambda **kw: pytest.fail('executed without approval'))
    queued: list = []
    tools = {t.name: t for t in get_tools('user_owner', queued.append)}
    tools['gmail_draft_reply'].invoke({'thread_id': 'thread1', 'body': 'b'})
    tools['gmail_send_email'].invoke(EMAIL)
    tools['cal_create_event'].invoke({'title': 't', 'start': '2030-01-02T10:00:00Z', 'end': '2030-01-02T11:00:00Z'})
    tools['notion_create_page'].invoke({'title': 't', 'content': 'c', 'parent_page_id': NOTION_ID})
    tools['notion_append_block'].invoke({'page_id': NOTION_ID, 'text': 't'})
    items = client.get('/api/actions', headers=OWNER_AUTH).json()['items']
    assert [i['id'] for i in items] == [q['id'] for q in reversed(queued)]
    assert all(i['status'] == 'pending' and i['summary'] and i['result'] is None for i in items)


def test_integration_read_endpoints(client, monkeypatch):
    for path in ('/api/emails', '/calendar/events'):
        response = client.get(path, headers=OWNER_AUTH)
        assert (response.status_code, response.json()['code']) == (503, 'integration_not_configured')

    def broken(*args, **kwargs):
        raise RuntimeError('upstream secret')

    monkeypatch.setattr('app.tools.gmail_tool.fetch_search', broken)
    monkeypatch.setattr('app.tools.gmail_tool.fetch_inbox', broken)
    monkeypatch.setattr('app.tools.calendar_tool.fetch_events', broken)
    for path in ('/api/emails', '/calendar/events'):
        response = client.get(path, headers=OWNER_AUTH)
        assert (response.status_code, response.json()['code']) == (502, 'integration_failed')
        assert 'upstream secret' not in response.text

    email = {'id': '1', 'sender': 's', 'subject': 'j', 'snippet': 'n', 'date': 'd'}
    event = {'id': '1', 'summary': 's', 'start': 'a', 'end': 'b'}
    monkeypatch.setattr('app.tools.gmail_tool.fetch_search', lambda query: [email])
    monkeypatch.setattr('app.tools.calendar_tool.fetch_events', lambda days: [event])
    emails = client.get('/api/emails', headers=OWNER_AUTH).json()
    events = client.get('/calendar/events?days=31', headers=OWNER_AUTH).json()
    assert emails['emails'] == [email] and emails['fetched_at'].endswith('Z')
    assert events['events'] == [event] and events['fetched_at'].endswith('Z')
    assert client.get('/calendar/events?days=32', headers=OWNER_AUTH).status_code == 422
