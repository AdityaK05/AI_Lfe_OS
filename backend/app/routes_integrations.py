"""Read-only views of the server-wide Google account. Plain `def` routes: the SDK blocks."""

import logging
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import IntegrationUserId
from app.errors import AppError, log_exception
from app.timeutils import iso_z, utcnow
from app.tools import calendar_tool, gmail_tool
from app.tools.common import IntegrationNotConfigured

logger = logging.getLogger(__name__)
router = APIRouter(tags=['integrations'])


def _call(fetch: Callable[[], list[dict]]) -> list[dict]:
    try:
        return fetch()
    except IntegrationNotConfigured:
        raise AppError(503, 'Google integration is not configured', 'integration_not_configured') from None
    except Exception as exc:
        log_exception(logger, 'Google request failed', exc)
        raise AppError(502, 'The Google request failed. Try again later.', 'integration_failed') from None


def _unread_or_inbox() -> list[dict]:
    try:
        unread = gmail_tool.fetch_search('is:unread')
    except IntegrationNotConfigured:
        raise
    except Exception as exc:
        log_exception(logger, 'Unread search failed, falling back to inbox', exc)
        unread = []
    return unread or gmail_tool.fetch_inbox(limit=5)


@router.get('/api/emails')
def get_emails(user_id: IntegrationUserId):
    return {'emails': _call(_unread_or_inbox), 'fetched_at': iso_z(utcnow())}


@router.get('/calendar/events')
def get_calendar_events(user_id: IntegrationUserId, days: Annotated[int, Query(ge=1, le=31)] = 7):
    events = _call(lambda: calendar_tool.fetch_events(days=days))
    return {'events': events, 'fetched_at': iso_z(utcnow())}
