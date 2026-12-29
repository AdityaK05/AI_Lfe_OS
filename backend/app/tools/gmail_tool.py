import base64
import logging
import os
from email.message import EmailMessage

from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.tools.common import IntegrationNotConfigured, failure

load_dotenv()
logger = logging.getLogger(__name__)


def _get_gmail_service():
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
    return build('gmail', 'v1', credentials=creds)


def _fetch_messages(**list_args) -> list[dict]:
    service = _get_gmail_service()
    results = service.users().messages().list(userId='me', **list_args).execute()
    emails = []
    for msg in results.get('messages', []):
        msg_data = (
            service.users()
            .messages()
            .get(userId='me', id=msg['id'], format='metadata', metadataHeaders=['Subject', 'From', 'Date'])
            .execute()
        )
        headers = msg_data.get('payload', {}).get('headers', [])
        subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'No Subject')
        sender = next((h['value'] for h in headers if h['name'] == 'From'), 'Unknown')
        date = next((h['value'] for h in headers if h['name'] == 'Date'), '')
        emails.append(
            {
                'id': msg['id'],
                'snippet': msg_data.get('snippet', ''),
                'subject': subject,
                'sender': sender,
                'date': date,
            }
        )
    return emails


def fetch_inbox(limit: int = 10) -> list[dict]:
    return _fetch_messages(labelIds=['INBOX'], maxResults=limit)


def fetch_search(query: str) -> list[dict]:
    return _fetch_messages(q=query, maxResults=5)


def get_inbox(limit: int = 10) -> list[dict]:
    try:
        return fetch_inbox(limit)
    except Exception as exc:
        return [failure(logger, 'Google', exc)]


def search_emails(query: str) -> list[dict]:
    try:
        return fetch_search(query)
    except Exception as exc:
        return [failure(logger, 'Google', exc)]


def draft_reply(thread_id: str, body: str) -> dict:
    try:
        service = _get_gmail_service()
        message = EmailMessage()
        message.set_content(body)
        encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
        draft = {'message': {'raw': encoded_message, 'threadId': thread_id}}
        draft_res = service.users().drafts().create(userId='me', body=draft).execute()
        return {'status': 'Draft created', 'draft_id': draft_res['id']}
    except Exception as exc:
        return failure(logger, 'Google', exc)


def send_email(to: str, subject: str, body: str) -> dict:
    try:
        service = _get_gmail_service()
        message = EmailMessage()
        message.set_content(body)
        message['To'] = to
        message['Subject'] = subject
        encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
        send_req = {'raw': encoded_message}
        res = service.users().messages().send(userId='me', body=send_req).execute()
        return {'status': 'Email sent successfully', 'message_id': res['id']}
    except Exception as exc:
        return failure(logger, 'Google', exc)
