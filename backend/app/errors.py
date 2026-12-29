import logging
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

STATUS_CODES = {
    400: 'bad_request',
    401: 'unauthorized',
    403: 'forbidden',
    404: 'not_found',
    405: 'method_not_allowed',
    409: 'conflict',
    413: 'too_large',
    422: 'validation_error',
    429: 'rate_limited',
    500: 'internal_error',
    503: 'unavailable',
}


class AppError(Exception):
    def __init__(self, status_code: int, detail: str, code: str | None = None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.code = code or STATUS_CODES.get(status_code, 'error')


def log_exception(log: logging.Logger, message: str, exc: BaseException) -> None:
    """Log type and stack only: exception messages can carry user content or secrets."""
    frames = ''.join(traceback.format_tb(exc.__traceback__))
    log.error('%s: %s\n%s', message, type(exc).__name__, frames)


def error_response(
    request_id: str, status_code: int, detail: str, code: str | None = None, headers: dict[str, str] | None = None
) -> JSONResponse:
    body = {'detail': detail, 'code': code or STATUS_CODES.get(status_code, 'error'), 'request_id': request_id}
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def get_request_id(request: Request) -> str:
    return getattr(request.state, 'request_id', '')


async def _app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return error_response(get_request_id(request), exc.status_code, exc.detail, exc.code)


async def _http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    headers = dict(exc.headers) if exc.headers else None
    return error_response(get_request_id(request), exc.status_code, str(exc.detail), headers=headers)


async def _validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # Only location and message: the rejected input is never echoed back.
    parts = []
    for err in exc.errors()[:5]:
        location = '.'.join(str(p)[:64] for p in err.get('loc', ()))
        parts.append(f'{location}: {err.get("msg", "invalid value")}')
    return error_response(get_request_id(request), 422, '; '.join(parts) or 'Invalid request')


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
