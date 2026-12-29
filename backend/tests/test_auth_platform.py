import logging

import pytest
from conftest import PRIVATE_KEY, A, make_token
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from app.config import Settings

PROTECTED = [
    ('GET', '/api/tasks'),
    ('POST', '/api/tasks'),
    ('PUT', '/api/tasks/1'),
    ('DELETE', '/api/tasks/1'),
    ('GET', '/api/routines'),
    ('POST', '/api/routines'),
    ('POST', '/api/routines/1/log'),
    ('DELETE', '/api/routines/1/log/today'),
    ('GET', '/api/routines/1/logs'),
    ('GET', '/api/progress'),
    ('GET', '/api/actions'),
    ('POST', '/api/actions/1/approve'),
    ('POST', '/api/actions/1/reject'),
    ('GET', '/api/emails'),
    ('GET', '/calendar/events'),
    ('POST', '/chat'),
    ('POST', '/agent/run'),
    ('POST', '/memory/store'),
    ('POST', '/memory/query'),
    ('GET', '/memory/recent'),
    ('POST', '/documents/upload'),
    ('GET', '/documents/list'),
]
SECURITY_HEADERS = {
    'x-content-type-options': 'nosniff',
    'x-frame-options': 'DENY',
    'referrer-policy': 'strict-origin-when-cross-origin',
    'cache-control': 'no-store',
}
ORIGIN = {'Origin': 'http://localhost:3000'}


@pytest.mark.parametrize(('method', 'path'), PROTECTED)
def test_fails_closed_without_auth_configuration(make_client, method, path):
    client = make_client(CLERK_PEM_PUBLIC_KEY='')
    response = client.request(method, path, headers=A)
    assert response.status_code == 503
    assert response.json()['code'] == 'auth_not_configured'


@pytest.mark.parametrize(('method', 'path'), PROTECTED)
def test_protected_routes_need_a_token(client, method, path):
    response = client.request(method, path)
    assert response.status_code == 401
    assert response.json()['code'] == 'unauthorized'


def test_public_routes(make_client):
    client = make_client(CLERK_PEM_PUBLIC_KEY='')
    assert client.get('/health').json()['status'] == 'ok'
    assert {m['id'] for m in client.get('/models').json()['models']}
    assert client.get('/docs').status_code != 200
    assert client.get('/openapi.json').status_code != 200


def test_broken_key_does_not_fall_back_to_dev_user(make_client):
    client = make_client(CLERK_PEM_PUBLIC_KEY='garbage', AUTH_DEV_MODE='true')
    assert client.get('/api/tasks').status_code == 503


def test_dev_mode_uses_the_existing_dev_user_and_exposes_docs(make_client):
    client = make_client(CLERK_PEM_PUBLIC_KEY='', AUTH_DEV_MODE='true')
    assert client.post('/api/tasks', json={'title': 't'}).json()['user_id'] == 'default_dev_user'
    assert client.get('/openapi.json').status_code == 200


def test_dev_mode_with_a_key_still_requires_tokens(make_client):
    client = make_client(AUTH_DEV_MODE='true')
    assert client.get('/api/tasks').status_code == 401


def test_bad_tokens_get_one_generic_message(client):
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tokens = [
        'not-a-jwt',
        make_token(key=other_key),
        make_token(exp=1),
        make_token(exp=None),
        make_token(sub=None),
        make_token(sub=''),
        make_token(key='x' * 64, algorithm='HS256'),
    ]
    details = set()
    for token in tokens:
        response = client.get('/api/tasks', headers={'Authorization': f'Bearer {token}'})
        assert response.status_code == 401, token
        details.add(response.json()['detail'])
    assert details == {'Missing or invalid credentials'}


def test_authorized_parties(make_client):
    client = make_client(CLERK_AUTHORIZED_PARTIES='http://localhost:3000, https://app.example')

    def get(**claims):
        token = make_token(key=PRIVATE_KEY, **claims)
        return client.get('/api/tasks', headers={'Authorization': f'Bearer {token}'}).status_code

    assert get(azp='https://app.example') == 200
    assert get(azp='https://evil.example') == 401
    assert get() == 401


def test_headers_and_error_shape(client):
    for response in (client.get('/api/tasks', headers=A), client.get('/api/tasks'), client.get('/nope', headers=A)):
        assert response.headers['x-request-id']
        for name, value in SECURITY_HEADERS.items():
            assert response.headers[name] == value
        assert 'max-age' in response.headers['strict-transport-security']
        assert response.headers['permissions-policy']
    body = client.get('/nope', headers=A).json()
    assert set(body) == {'detail', 'code', 'request_id'} and body['code'] == 'not_found'


def test_cors_on_errors_and_preflight(client):
    response = client.get('/api/tasks', headers=ORIGIN)
    assert response.status_code == 401
    assert response.headers['access-control-allow-origin'] == ORIGIN['Origin']
    assert 'X-Request-ID' in response.headers['access-control-expose-headers']
    assert 'Retry-After' in response.headers['access-control-expose-headers']
    wanted = {'Access-Control-Request-Method': 'DELETE', 'Access-Control-Request-Headers': 'authorization'}
    preflight = client.options('/api/tasks', headers={**ORIGIN, **wanted})
    assert preflight.status_code == 200
    assert preflight.headers['x-request-id']
    assert preflight.headers['access-control-allow-methods'] == 'GET, POST, PUT, DELETE, OPTIONS'
    stranger = client.get('/api/tasks', headers={'Origin': 'https://evil.example'})
    assert 'access-control-allow-origin' not in stranger.headers


def test_unhandled_error_is_generic_and_not_leaked_to_logs(client, monkeypatch, caplog):
    secret = '-'.join(['super', 'secret', 'detail'])

    def boom(*args, **kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr('app.routes_productivity.task_out', boom)
    client.post('/api/tasks', headers=A, json={'title': 't'})
    with caplog.at_level(logging.DEBUG):
        response = client.get('/api/tasks', headers={**A, **ORIGIN})
    assert response.status_code == 500
    assert response.json()['code'] == 'internal_error'
    assert response.json()['request_id'] == response.headers['x-request-id']
    assert response.headers['access-control-allow-origin'] == ORIGIN['Origin']
    assert secret not in response.text
    assert secret not in caplog.text
    assert 'RuntimeError' in caplog.text


@pytest.mark.parametrize(
    'kwargs',
    [
        {'cors_origins': '*'},
        {'cors_origins': 'http://localhost:3000,https://*.example'},
        {'cors_origin_regex': 'https://.*'},
        {'cors_origin_regex': '^.*$'},
    ],
)
def test_unsafe_cors_settings_are_rejected(kwargs):
    with pytest.raises(ValidationError):
        Settings(**kwargs)


def test_anchored_origin_regex(make_client):
    client = make_client(CORS_ORIGIN_REGEX=r'^https://[a-z0-9-]+\.preview\.example$')
    allowed = client.get('/health', headers={'Origin': 'https://pr-1.preview.example'})
    assert allowed.headers['access-control-allow-origin'] == 'https://pr-1.preview.example'
    denied = client.get('/health', headers={'Origin': 'https://pr-1.preview.example.evil.test'})
    assert 'access-control-allow-origin' not in denied.headers
