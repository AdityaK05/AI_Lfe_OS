import logging
import re
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import Settings
from app.errors import AppError, error_response
from app.rate_limit import SlidingWindowLimiter

logger = logging.getLogger(__name__)

DEV_USER_ID = 'default_dev_user'
LLM_PATHS = {'/chat', '/agent/run'}
UPLOAD_PATHS = {'/documents/upload'}
MAX_SUBJECT_LENGTH = 200
SAFE_METHODS = {'GET', 'HEAD', 'OPTIONS'}
LOCAL_HOST = re.compile(r'(localhost|127\.0\.0\.1|\[::1\]|testserver)(:[0-9]{1,5})?', re.IGNORECASE)


def _load_public_key(raw: str) -> RSAPublicKey | None:
    pem = raw.strip().replace('\\n', '\n')
    if not pem:
        return None
    if not pem.startswith('-----BEGIN'):
        pem = f'-----BEGIN PUBLIC KEY-----\n{pem}\n-----END PUBLIC KEY-----'
    try:
        key = serialization.load_pem_public_key(pem.encode())
    except ValueError:
        logger.error('CLERK_PEM_PUBLIC_KEY is not a valid PEM public key')
        return None
    if not isinstance(key, RSAPublicKey):
        logger.error('CLERK_PEM_PUBLIC_KEY is not an RSA key')
        return None
    return key


class ClerkMiddleware:
    """Authenticates and rate limits every request; fails closed when auth is unconfigured."""

    def __init__(self, app: ASGIApp, settings: Settings, limiter: SlidingWindowLimiter, public_routes: set[str]):
        self.app = app
        self.limiter = limiter
        self.public_routes = public_routes
        self.authorized_parties = settings.authorized_parties
        self.cors_origins = settings.cors_origin_list
        self.cors_origin_regex = settings.cors_origin_regex
        self.public_key = _load_public_key(settings.clerk_pem_public_key)
        # A configured but broken key must not fall back to the dev user.
        self.dev_bypass = settings.auth_dev_mode and not settings.clerk_pem_public_key.strip()
        if self.dev_bypass:
            logger.warning('AUTH_DEV_MODE is on without a Clerk key: all requests act as %s', DEV_USER_ID)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope['type'] == 'lifespan':
            await self.app(scope, receive, send)
            return
        if scope['type'] != 'http':
            return
        path = scope['path']
        user_id: str | None = None
        failure: AppError | None = None
        headers = Headers(scope=scope)
        try:
            if self.dev_bypass:
                self._require_local(scope['method'], headers)
            if path not in self.public_routes:
                user_id = self._authenticate(headers)
        except AppError as exc:
            failure = exc

        bucket = 'llm' if path in LLM_PATHS else 'upload' if path in UPLOAD_PATHS else 'default'
        client = scope.get('client')
        identity = f'user:{user_id}' if user_id else f'ip:{client[0] if client else "unknown"}'
        retry_after = self.limiter.check(bucket, identity)
        state = scope.setdefault('state', {})
        request_id = state.get('request_id', '')
        if retry_after is not None:
            response = error_response(
                request_id,
                429,
                'Too many requests, slow down and retry shortly',
                headers={'Retry-After': str(retry_after)},
            )
            await response(scope, receive, send)
            return
        if failure is not None:
            challenge = {'WWW-Authenticate': 'Bearer'} if failure.status_code == 401 else None
            response = error_response(request_id, failure.status_code, failure.detail, failure.code, challenge)
            await response(scope, receive, send)
            return
        if user_id:
            state['user_id'] = user_id
        await self.app(scope, receive, send)

    def _require_local(self, method: str, headers: Headers) -> None:
        """Without tokens, only the Host and Origin headers keep other websites out."""
        hosts = headers.getlist('host')
        if len(hosts) != 1 or not LOCAL_HOST.fullmatch(hosts[0]):
            raise AppError(400, 'Host is not allowed in development mode')
        origin = headers.get('origin')
        if method in SAFE_METHODS or origin is None or origin in self.cors_origins:
            return
        if self.cors_origin_regex and re.fullmatch(self.cors_origin_regex, origin):
            return
        raise AppError(403, 'Origin is not allowed', 'origin_not_allowed')

    def _authenticate(self, headers: Headers) -> str:
        if self.dev_bypass:
            return DEV_USER_ID
        if self.public_key is None:
            raise AppError(503, 'Authentication is not configured on the server', 'auth_not_configured')
        scheme, _, token = headers.get('authorization', '').partition(' ')
        if scheme.lower() != 'bearer' or not token.strip():
            raise AppError(401, 'Missing or invalid credentials')
        try:
            claims: dict[str, Any] = jwt.decode(
                token.strip(),
                self.public_key,
                algorithms=['RS256'],
                options={'require': ['exp', 'sub']},
                leeway=5,
            )
        except jwt.PyJWTError as exc:
            logger.info('Rejected token: %s', type(exc).__name__)
            raise AppError(401, 'Missing or invalid credentials') from None
        subject = claims.get('sub')
        if not isinstance(subject, str) or not 0 < len(subject) <= MAX_SUBJECT_LENGTH:
            raise AppError(401, 'Missing or invalid credentials')
        if self.authorized_parties and claims.get('azp') not in self.authorized_parties:
            raise AppError(401, 'Missing or invalid credentials')
        return subject
