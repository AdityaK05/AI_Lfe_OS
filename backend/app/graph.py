import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from langgraph.prebuilt import create_react_agent

from app.chain import UNTRUSTED_CONTENT_RULE
from app.config import get_settings
from app.llm_router import LLMRouter
from app.tools.tool_registry import get_tools

logger = logging.getLogger(__name__)


def _clock(timezone: str) -> str:
    now = datetime.now(ZoneInfo(timezone))
    offset = now.strftime('%z')
    return (
        f'Current local date and time: {now:%A %Y-%m-%d %H:%M} in {timezone} (UTC{offset[:3]}:{offset[3:5]}).\n'
        'Resolve relative dates against it. Give event times as ISO 8601 with an explicit UTC offset, '
        "using the offset in effect on the event's date (daylight saving can change it).\n"
    )


def _system_prompt(integrations: bool, timezone: str) -> str:
    suite = 'tasks, routines'
    if integrations:
        suite += ', Gmail, Google Calendar, Notion'
    prompt = (
        'You are Nova — an advanced AI Operating System.\n'
        f'You have access to tools for {suite} and a personal Knowledge Base.\n'
        'CRITICAL: The user uploads files (like resumes or documents) via a separate dashboard interface. '
        'You do NOT receive file attachments directly in this chat. '
        'Therefore, if the user asks about their resume, their skills, or any uploaded documents, '
        'use the `search_knowledge_base` tool (when available) to search for this information.\n'
        'Do not tell the user you cannot access files; simply use the search_knowledge_base tool to find them.\n'
        "You can execute actions on the user's behalf. Always inform the user of the result of your actions.\n"
        'Sending email, drafting replies, creating calendar events and changing Notion pages only creates a '
        'pending action that the user must approve. Never claim such an action has already happened.\n'
    ) + _clock(timezone)
    if not integrations:
        prompt += 'Email, calendar and Notion are not available for this account.\n'
    return prompt + UNTRUSTED_CONTENT_RULE


def get_graph(user_id: str, model_name: str, on_action: Callable[[dict[str, Any]], None], timezone: str = 'UTC'):
    llm = LLMRouter().get_llm(model_name)
    tools = get_tools(user_id=user_id, on_action=on_action)
    prompt = _system_prompt(get_settings().integrations_allowed(user_id), timezone)
    return create_react_agent(llm, tools=tools, prompt=prompt)
