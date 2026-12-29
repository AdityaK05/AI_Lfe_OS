import logging
import os
from datetime import UTC, datetime, timedelta

from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.tools.common import IntegrationNotConfigured, failure

load_dotenv()
logger = logging.getLogger(__name__)


def _get_calendar_service():
    token = os.environ.get('GOOGLE_ACCESS_TOKEN')
    refresh_token = os.environ.get('GOOGLE_REFRESH_TOKEN')
    client_id = os.environ.get('GOOGLE_CLIENT_ID')
    client_secret = os.environ.get('GOOGLE_CLIENT_SECRET')
    if not all([token, refresh_token, client_id, client_secret]):
        raise IntegrationNotConfigured('Missing Google OAuth environment variables')
    creds = Credentials(
        token=token,
        refresh_token=refresh_token,
        client_id=client_id,
        client_secret=client_secret,
        token_uri='https://oauth2.googleapis.com/token',
    )
    return build('calendar', 'v3', credentials=creds)


def fetch_events(days: int = 7) -> list[dict]:
    service = _get_calendar_service()
    now = datetime.now(UTC)
    events_result = (
        service.events()
        .list(
            calendarId='primary',
            timeMin=now.isoformat(),
            timeMax=(now + timedelta(days=days)).isoformat(),
            maxResults=50,
            singleEvents=True,
            orderBy='startTime',
        )
        .execute()
    )
    structured_events = []
    for event in events_result.get('items', []):
        start = event['start'].get('dateTime', event['start'].get('date'))
        end_t = event['end'].get('dateTime', event['end'].get('date'))
        structured_events.append(
            {'id': event['id'], 'summary': event.get('summary', 'Untitled'), 'start': start, 'end': end_t}
        )
    return structured_events


def list_events(days: int = 7) -> list[dict]:
    try:
        return fetch_events(days)
    except Exception as exc:
        return [failure(logger, 'Google', exc)]


def create_event(title: str, start: str, end: str, description: str = '') -> dict:
    try:
        service = _get_calendar_service()
        event = {
            'summary': title,
            'description': description,
            'start': {'dateTime': start},
            'end': {'dateTime': end},
        }
        event = service.events().insert(calendarId='primary', body=event).execute()
        return {'status': 'Event created', 'link': event.get('htmlLink')}
    except Exception as exc:
        return failure(logger, 'Google', exc)


def check_free_slots(date: str) -> dict:
    try:
        service = _get_calendar_service()
        start_time = datetime.fromisoformat(date).replace(hour=0, minute=0, second=0).isoformat() + 'Z'
        end_time = datetime.fromisoformat(date).replace(hour=23, minute=59, second=59).isoformat() + 'Z'
        body = {'timeMin': start_time, 'timeMax': end_time, 'items': [{'id': 'primary'}]}
        events_result = service.freebusy().query(body=body).execute()
        busy = events_result['calendars']['primary']['busy']
        return {'busy_slots': busy, 'message': 'Assume free time outside these slots.'}
    except Exception as exc:
        return failure(logger, 'Google', exc)
