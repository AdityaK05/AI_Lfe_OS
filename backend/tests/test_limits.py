import logging

import pytest
from conftest import A, B

from app.middleware import QueryStringLogFilter


def upload(client, name: str, data: bytes):
    return client.post('/documents/upload', headers=A, files={'file': (name, data)})


def test_upload_response_and_filename_sanitising(client):
    response = upload(client, '..\\..\\etc/.hidden<name>.md', b'# hello')
    assert response.status_code == 200
    assert set(response.json()) == {'doc_id', 'title', 'source', 'chunks_added', 'total_chars'}
    assert response.json()['source'] == 'hiddenname.md'
    documents = client.get('/documents/list', headers=A).json()
    assert documents['count'] == 1 and documents['documents'][0]['chunks'] == 1


@pytest.mark.parametrize(
    ('name', 'data'),
    [
        ('x.exe', b'MZ'),
        ('noextension', b'text'),
        ('x.pdf', b'not a pdf'),
        ('x.pdf', b'%PDF-1.7 garbage'),
        ('x.txt', b'abc\x00def'),
        ('x.txt', b'\x01\x02\x03\x04'),
        ('x.txt', b'   '),
        ('x.txt', b''),
    ],
)
def test_upload_rejects_bad_files(client, name, data):
    response = upload(client, name, data)
    assert response.status_code == 400, response.text
    assert response.json()['code'] == 'bad_request'


def test_file_over_10mb_is_rejected_by_default(client):
    for size in (10 * 1024 * 1024 + 1, 11 * 1024 * 1024):
        response = upload(client, 'big.txt', b'a' * size)
        assert (response.status_code, response.json()['code']) == (413, 'too_large')


def test_chunk_cap(make_client):
    client = make_client(MAX_DOCUMENT_CHUNKS='2')
    response = upload(client, 'long.txt', b'word ' * 1000)
    assert (response.status_code, response.json()['code']) == (413, 'too_large')
    assert client.get('/documents/list', headers=A).json()['count'] == 0


def test_json_body_limit_with_and_without_content_length(client):
    big = b'{"text": "' + b'a' * (1024 * 1024) + b'"}'
    headers = {**A, 'Content-Type': 'application/json'}
    declared = client.post('/memory/store', headers=headers, content=big)
    chunked = client.post('/memory/store', headers=headers, content=iter([big[:600_000], big[600_000:]]))
    assert 'content-length' not in chunked.request.headers
    for response in (declared, chunked):
        assert (response.status_code, response.json()['code']) == (413, 'too_large')
    small = client.post('/memory/store', headers=headers, content=iter([b'{"text":', b'"ok"}']))
    assert small.status_code == 200


def test_upload_limit_without_content_length(make_client):
    client = make_client(MAX_UPLOAD_BYTES='1024')
    head = b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\n'
    parts = [head, b'a' * 100_000, b'\r\n--x--\r\n']
    headers = {**A, 'Content-Type': 'multipart/form-data; boundary=x'}
    response = client.post('/documents/upload', headers=headers, content=iter(parts))
    assert response.status_code == 413
    assert upload(client, 'a.txt', b'a' * 2000).status_code == 413


@pytest.mark.parametrize(
    'payload',
    [
        {'messages': []},
        {'messages': [{'role': 'system', 'content': 'x'}]},
        {'messages': [{'role': 'user', 'content': ''}]},
        {'messages': [{'role': 'user', 'content': 'x' * 32_001}]},
        {'messages': [{'role': 'user', 'content': 'x'}] * 101},
        {'messages': [{'role': 'user', 'content': 'x', 'extra': 1}]},
        {'messages': [{'role': 'user', 'content': 'x'}], 'model': 'openai/gpt'},
    ],
)
@pytest.mark.parametrize('path', ['/chat', '/agent/run'])
def test_chat_validation(client, path, payload):
    assert client.post(path, headers=A, json=payload).status_code == 422


@pytest.mark.parametrize(
    ('path', 'payload'),
    [
        ('/memory/store', {'text': ''}),
        ('/memory/store', {'text': 'x' * 10_001}),
        ('/memory/store', {'text': 'x', 'metadata': {'a': {'nested': 1}}}),
        ('/memory/store', {'text': 'x', 'metadata': {'a': [1]}}),
        ('/memory/store', {'text': 'x', 'metadata': {'a': 'y' * 1001}}),
        ('/memory/store', {'text': 'x', 'metadata': {f'k{i}': i for i in range(21)}}),
        ('/memory/query', {'query': 'x', 'k': 21}),
        ('/memory/query', {'query': ''}),
    ],
)
def test_memory_validation(client, path, payload):
    assert client.post(path, headers=A, json=payload).status_code == 422


def test_validation_errors_do_not_echo_input(client):
    response = client.post('/chat', headers=A, json={'messages': [{'role': 'user', 'content': 'x'}], 'model': 'zzz9'})
    assert 'zzz9' not in response.text
    assert isinstance(response.json()['detail'], str)


def test_storage_failure_is_503(client, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError('disk')

    monkeypatch.setattr('app.memory_manager.get_chroma_client', broken)
    for response in (
        client.get('/memory/recent', headers=A),
        client.get('/documents/list', headers=A),
        client.post('/memory/store', headers=A, json={'text': 'x'}),
        client.post('/memory/query', headers=A, json={'query': 'x'}),
        upload(client, 'a.txt', b'text'),
    ):
        assert (response.status_code, response.json()['code']) == (503, 'storage_unavailable')


def test_rate_limit_is_per_user(make_client):
    client = make_client(RATE_LIMIT_DEFAULT='2')
    assert [client.get('/api/tasks', headers=A).status_code for _ in range(3)] == [200, 200, 429]
    limited = client.get('/api/tasks', headers={**A, 'Origin': 'http://localhost:3000'})
    assert limited.json()['code'] == 'rate_limited'
    assert 1 <= int(limited.headers['retry-after']) <= 60
    assert limited.headers['access-control-allow-origin'] == 'http://localhost:3000'
    assert limited.headers['x-request-id']
    assert client.get('/api/tasks', headers=B).status_code == 200


def test_unauthenticated_requests_are_limited_by_ip(make_client):
    client = make_client(RATE_LIMIT_DEFAULT='2')
    assert [client.get('/api/tasks').status_code for _ in range(3)] == [401, 401, 429]
    assert client.get('/api/tasks', headers=A).status_code == 200


def test_llm_and_upload_limits_are_stricter(make_client, llm):
    client = make_client(RATE_LIMIT_LLM='1', RATE_LIMIT_UPLOAD='1')
    body = {'messages': [{'role': 'user', 'content': 'x'}]}
    assert client.post('/chat', headers=A, json=body).status_code == 200
    assert client.post('/agent/run', headers=A, json=body).status_code == 429
    assert upload(client, 'a.txt', b'text').status_code == 200
    assert upload(client, 'a.txt', b'text').status_code == 429
    assert client.get('/api/tasks', headers=A).status_code == 200


def test_sliding_window_recovers(monkeypatch):
    from app import rate_limit

    now = [100.0]
    monkeypatch.setattr(rate_limit.time, 'monotonic', lambda: now[0])
    limiter = rate_limit.SlidingWindowLimiter(60, {'default': 1})
    assert limiter.check('default', 'u') is None
    now[0] = 130.0
    assert limiter.check('default', 'u') == 30
    now[0] = 160.0
    assert limiter.check('default', 'u') is None


def test_access_log_drops_query_strings():
    record = logging.LogRecord('uvicorn.access', 20, '', 0, '%s %s %s %s %d', None, None)
    record.args = ('1.1.1.1', 'GET', '/api/tasks?q=private', '1.1', 200)
    QueryStringLogFilter().filter(record)
    assert 'private' not in record.getMessage()
