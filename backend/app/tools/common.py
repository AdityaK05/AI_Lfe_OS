import logging
import re

from app.errors import log_exception

_NOTION_ID = re.compile(r'[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')


class IntegrationNotConfigured(ValueError):
    pass


def notion_id(value: str) -> str:
    if not isinstance(value, str) or not _NOTION_ID.fullmatch(value):
        raise ValueError('Invalid Notion id')
    return value


def failure(logger: logging.Logger, service: str, exc: Exception) -> dict[str, str]:
    """Safe error payload: upstream messages can echo credentials or content."""
    if isinstance(exc, IntegrationNotConfigured):
        return {'error': f'{service} integration is not configured on the server.'}
    log_exception(logger, f'{service} request failed', exc)
    return {'error': f'{service} request failed ({type(exc).__name__}).'}
