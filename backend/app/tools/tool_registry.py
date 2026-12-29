import logging
from collections.abc import Callable
from typing import Any

from langchain_core.tools import BaseTool, tool
from pydantic import ValidationError

from app import agent_actions
from app.config import get_settings
from app.errors import log_exception
from app.tools.calendar_tool import check_free_slots, list_events
from app.tools.gmail_tool import get_inbox, search_emails
from app.tools.notion_tool import get_pages
from app.tools.productivity_tools import build_productivity_tools, validation_message

logger = logging.getLogger(__name__)
ActionCallback = Callable[[dict[str, Any]], None]


def _knowledge_tool(user_id: str) -> BaseTool:
    from app.rag_chain import _build_context, retrieve_context

    @tool
    def search_knowledge_base(query: str) -> str:
        """Search the user's uploaded documents (like resumes) and past memories."""
        try:
            return _build_context(retrieve_context(user_id, query[:2000], k=5))
        except Exception as exc:
            log_exception(logger, 'Knowledge base search failed', exc)
            return 'The knowledge base is currently unavailable.'

    return search_knowledge_base


def _integration_tools(user_id: str, on_action: ActionCallback) -> list[BaseTool]:
    def propose(name: str, args: dict[str, Any]) -> str:
        try:
            item = agent_actions.propose(user_id, name, args)
        except ValidationError as exc:
            return f'Nothing was queued. Invalid arguments: {validation_message(exc)}'
        except Exception as exc:
            log_exception(logger, f'Could not queue {name}', exc)
            return 'Nothing was queued because of a server error.'
        on_action(item)
        return f'Action {item["id"]} has NOT been executed. It is waiting for the user to approve it.'

    @tool
    def gmail_get_inbox(limit: int = 10):
        """Fetch the latest emails from the user's Gmail inbox. Provide a limit to restrict the number of emails."""
        return get_inbox(min(max(limit, 1), 50))

    @tool
    def gmail_search_emails(query: str):
        """Search Gmail using a search query (e.g., 'is:unread', 'from:boss@company.com')."""
        return search_emails(query[:500])

    @tool
    def gmail_draft_reply(thread_id: str, body: str) -> str:
        """Propose saving a draft reply to a Gmail thread. The user must approve it."""
        return propose('gmail_draft_reply', {'thread_id': thread_id, 'body': body})

    @tool
    def gmail_send_email(to: str, subject: str, body: str) -> str:
        """Propose sending an email. The user must approve it before it is sent."""
        return propose('gmail_send_email', {'to': to, 'subject': subject, 'body': body})

    @tool
    def cal_list_events(days: int = 7):
        """List upcoming calendar events for the next specified number of days."""
        return list_events(min(max(days, 1), 31))

    @tool
    def cal_create_event(title: str, start: str, end: str, description: str = '') -> str:
        """Propose a Google Calendar event. The user must approve it.

        start and end are ISO 8601 date-times with an explicit UTC offset or 'Z'; end is after start.
        """
        return propose('cal_create_event', {'title': title, 'start': start, 'end': end, 'description': description})

    @tool
    def cal_check_free_slots(date: str):
        """Check for free time slots in the user's Google Calendar on a specific date (ISO format)."""
        return check_free_slots(date)

    @tool
    def notion_get_pages(database_id: str):
        """Get pages from a specific Notion database."""
        return get_pages(database_id)

    @tool
    def notion_create_page(title: str, content: str, parent_page_id: str) -> str:
        """Propose a new Notion page under a parent page ID. The user must approve it."""
        return propose(
            'notion_create_page', {'title': title, 'content': content, 'parent_page_id': parent_page_id}
        )

    @tool
    def notion_append_block(page_id: str, text: str) -> str:
        """Propose appending a text block to a Notion page. The user must approve it."""
        return propose('notion_append_block', {'page_id': page_id, 'text': text})

    return [
        gmail_get_inbox,
        gmail_search_emails,
        gmail_draft_reply,
        gmail_send_email,
        cal_list_events,
        cal_create_event,
        cal_check_free_slots,
        notion_get_pages,
        notion_create_page,
        notion_append_block,
    ]


def get_tools(user_id: str, on_action: ActionCallback) -> list[BaseTool]:
    settings = get_settings()
    tools: list[BaseTool] = []
    if settings.rag_enabled:
        tools.append(_knowledge_tool(user_id))
    if settings.integrations_allowed(user_id):
        tools.extend(_integration_tools(user_id, on_action))
    tools.extend(build_productivity_tools(user_id))
    return tools
