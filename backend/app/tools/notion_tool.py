import logging
import os

import httpx
from dotenv import load_dotenv

from app.tools.common import IntegrationNotConfigured, failure, notion_id

load_dotenv()
logger = logging.getLogger(__name__)


def _get_headers():
    notion_token = os.environ.get('NOTION_API_KEY')
    if not notion_token:
        raise IntegrationNotConfigured('Missing NOTION_API_KEY')
    return {
        'Authorization': f'Bearer {notion_token}',
        'Content-Type': 'application/json',
        'Notion-Version': '2022-06-28',
    }


def get_pages(database_id: str) -> list[dict]:
    try:
        url = f'https://api.notion.com/v1/databases/{notion_id(database_id)}/query'
        headers = _get_headers()
        with httpx.Client() as client:
            res = client.post(url, headers=headers)
            res.raise_for_status()
            results = res.json().get('results', [])
            pages = []
            for page in results:
                title_prop = page['properties'].get('Name', {}).get('title', [])
                title = title_prop[0]['plain_text'] if title_prop else 'Untitled'
                pages.append({'id': page['id'], 'title': title, 'url': page.get('url')})
            return pages
    except Exception as exc:
        return [failure(logger, 'Notion', exc)]


def create_page(title: str, content: str, parent_page_id: str) -> dict:
    try:
        parent = notion_id(parent_page_id)
        headers = _get_headers()
        url = 'https://api.notion.com/v1/pages'
        payload = {
            'parent': {'page_id': parent},
            'properties': {'title': [{'text': {'content': title}}]},
            'children': [
                {
                    'object': 'block',
                    'type': 'paragraph',
                    'paragraph': {'rich_text': [{'type': 'text', 'text': {'content': content}}]},
                }
            ],
        }
        with httpx.Client() as client:
            res = client.post(url, headers=headers, json=payload)
            res.raise_for_status()
            return {'status': 'Page created', 'id': res.json()['id']}
    except Exception as exc:
        return failure(logger, 'Notion', exc)


def append_block(page_id: str, text: str) -> dict:
    try:
        url = f'https://api.notion.com/v1/blocks/{notion_id(page_id)}/children'
        headers = _get_headers()
        payload = {
            'children': [
                {
                    'object': 'block',
                    'type': 'paragraph',
                    'paragraph': {'rich_text': [{'type': 'text', 'text': {'content': text}}]},
                }
            ]
        }
        with httpx.Client() as client:
            res = client.patch(url, headers=headers, json=payload)
            res.raise_for_status()
            return {'status': 'Block appended'}
    except Exception as exc:
        return failure(logger, 'Notion', exc)
