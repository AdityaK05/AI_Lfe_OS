import logging
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import error_response, log_exception

logger = logging.getLogger(__name__)

SECURITY_HEADERS = {
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=()',
    'Strict-Transport-Security': 'max-age=31536000; includeSubDomains',
    'Cache-Control': 'no-store',
}
MULTIPART_OVERHEAD = 64 * 1024
UPLOAD_PATH = '/documents/upload'


class RequestContextMiddleware:
    """Assigns the request id and stamps it, with security headers, on every response."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        scope.setdefault('state', {})['request_id'] = request_id

        async def send_with_headers(message: Message) -> None:
            if message['type'] == 'http.response.start':
                headers = MutableHeaders(scope=message)
                headers['X-Request-ID'] = request_id
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
            await send(message)

        await self.app(scope, receive, send_with_headers)


class UnhandledErrorMiddleware:
    """Sits inside CORS so that 500 responses still carry CORS headers."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message['type'] == 'http.response.start':
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            request_id = scope.get('state', {}).get('request_id', '')
            log_exception(logger, f'Unhandled error (request_id={request_id})', exc)
            if started:
                return
            response = error_response(request_id, 500, 'Internal server error')
            await response(scope, receive, send)


class BodyLimitMiddleware:
    """Buffers the request body so the limit holds with or without Content-Length."""

    def __init__(self, app: ASGIApp, max_json_bytes: int, max_upload_bytes: int):
        self.app = app
        self.max_json_bytes = max_json_bytes
        self.max_upload_bytes = max_upload_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        limit = self.max_json_bytes
        if scope['path'] == UPLOAD_PATH:
            limit = self.max_upload_bytes + MULTIPART_OVERHEAD

        async def reject() -> None:
            request_id = scope.get('state', {}).get('request_id', '')
            await error_response(request_id, 413, 'Request body is too large')(scope, receive, send)

        declared = Headers(scope=scope).get('content-length', '')
        if declared.isdigit() and int(declared) > limit:
            await reject()
            return

        body = bytearray()
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            body.extend(message.get('body', b''))
            if len(body) > limit:
                await reject()
                return
            if not message.get('more_body', False):
                break

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
            return await receive()

        await self.app(scope, replay, send)


class QueryStringLogFilter(logging.Filter):
    """Strips query strings (search text, ids) from uvicorn access log lines."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            record.args = (args[0], args[1], args[2].split('?', 1)[0], args[3], args[4])
        return True
