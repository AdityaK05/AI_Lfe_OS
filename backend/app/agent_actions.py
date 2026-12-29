"""Side-effecting agent tools are stored as pending actions and only run after user approval."""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import models_db
from app.database import SessionLocal
from app.errors import log_exception
from app.timeutils import iso_z, utcnow
from app.tools import calendar_tool, gmail_tool, notion_tool
from app.tools.common import notion_id
from app.tools.productivity_tools import validation_message

logger = logging.getLogger(__name__)
# Parallel tool calls run in threads; the duplicate check and insert must not interleave.
_propose_lock = threading.Lock()

EmailAddress = Annotated[str, StringConstraints(max_length=320, pattern=r'^[^@\s,;<>"]+@[^@\s,;<>"]+\.[^@\s,;<>"]+$')]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r'^[^\r\n]+$')]
LongText = Annotated[str, StringConstraints(min_length=1, max_length=20_000)]
NotionText = Annotated[str, StringConstraints(min_length=1, max_length=2000)]
NotionId = Annotated[str, AfterValidator(notion_id)]


class ActionArgs(BaseModel):
    model_config = ConfigDict(extra='forbid')


class SendEmailArgs(ActionArgs):
    to: EmailAddress
    subject: Line
    body: LongText


class DraftReplyArgs(ActionArgs):
    thread_id: Line
    body: LongText


class CreateEventArgs(ActionArgs):
    title: Line
    start: str
    end: str
    description: Annotated[str, StringConstraints(max_length=5000)] = ''

    @field_validator('start', 'end')
    @classmethod
    def _explicit_offset(cls, value: str) -> str:
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            parsed = None
        if parsed is None or parsed.tzinfo is None:
            raise ValueError(
                "must be an ISO 8601 date-time with an explicit UTC offset or 'Z', e.g. 2030-01-02T10:00:00+01:00"
            )
        return parsed.isoformat()

    @model_validator(mode='after')
    def _valid_range(self) -> 'CreateEventArgs':
        if datetime.fromisoformat(self.end) <= datetime.fromisoformat(self.start):
            raise ValueError('end must be after start')
        return self


class NotionCreatePageArgs(ActionArgs):
    title: Line
    content: NotionText
    parent_page_id: NotionId


class NotionAppendArgs(ActionArgs):
    page_id: NotionId
    text: NotionText


@dataclass(frozen=True)
class ActionSpec:
    args_model: type[ActionArgs]
    summarise: Callable[[dict[str, Any]], str]
    execute: Callable[[dict[str, Any]], dict]


ACTIONS: dict[str, ActionSpec] = {
    'gmail_draft_reply': ActionSpec(
        DraftReplyArgs,
        lambda a: f'Save a draft reply in Gmail thread {a.get("thread_id")} (not sent)',
        lambda a: gmail_tool.draft_reply(**a),
    ),
    'gmail_send_email': ActionSpec(
        SendEmailArgs,
        lambda a: f'Send email to {a.get("to")}: "{a.get("subject")}"',
        lambda a: gmail_tool.send_email(**a),
    ),
    'cal_create_event': ActionSpec(
        CreateEventArgs,
        lambda a: f'Create calendar event "{a.get("title")}" from {a.get("start")} to {a.get("end")}',
        lambda a: calendar_tool.create_event(**a),
    ),
    'notion_create_page': ActionSpec(
        NotionCreatePageArgs,
        lambda a: f'Create Notion page "{a.get("title")}"',
        lambda a: notion_tool.create_page(**a),
    ),
    'notion_append_block': ActionSpec(
        NotionAppendArgs,
        lambda a: f'Append text to Notion page {a.get("page_id")}',
        lambda a: notion_tool.append_block(**a),
    ),
}


def summarise(tool: str, args: dict[str, Any]) -> str:
    spec = ACTIONS.get(tool)
    return spec.summarise(args) if spec else tool


def to_item(row: models_db.AgentAction) -> dict[str, Any]:
    return {
        'id': row.id,
        'tool': row.tool,
        'summary': summarise(row.tool, row.args),
        'args': row.args,
        # Rows claimed by the previous version stayed 'pending' while executing.
        'status': 'executing' if row.status == 'pending' and row.decided_at else row.status,
        'result': row.result,
        'created_at': iso_z(row.created_at),
        'decided_at': iso_z(row.decided_at) if row.decided_at else None,
    }


def propose(user_id: str, tool: str, args: dict[str, Any]) -> dict[str, Any]:
    """Validate and store a pending action. Raises ValueError on invalid arguments."""
    validated = ACTIONS[tool].args_model.model_validate(args).model_dump()
    action = models_db.AgentAction
    with _propose_lock, SessionLocal() as db:
        unclaimed = db.scalars(
            select(action).where(
                action.user_id == user_id,
                action.tool == tool,
                action.status == 'pending',
                action.decided_at.is_(None),
            )
        )
        row = next((r for r in unclaimed if r.args == validated), None)
        if row is None:
            row = action(user_id=user_id, tool=tool, args=validated, status='pending')
            db.add(row)
            db.commit()
            db.refresh(row)
        return to_item(row)


def claim(db: Session, user_id: str, action_id: int, status: str) -> bool:
    """Atomically take ownership of an undecided action, so it can be decided only once."""
    action = models_db.AgentAction
    result = db.execute(
        update(action)
        .where(
            action.id == action_id,
            action.user_id == user_id,
            action.status == 'pending',
            action.decided_at.is_(None),
        )
        .values(status=status, decided_at=utcnow())
    )
    db.commit()
    return result.rowcount == 1  # type: ignore[attr-defined]


def execute(tool: str, args: dict[str, Any]) -> tuple[str, str]:
    """Run an approved action; returns (status, user-safe result)."""
    try:
        spec = ACTIONS[tool]
        outcome = spec.execute(spec.args_model.model_validate(args).model_dump())
    except ValidationError as exc:
        return 'failed', f'Invalid arguments: {validation_message(exc)}'
    except Exception as exc:
        log_exception(logger, f'Action {tool} failed', exc)
        return 'failed', 'The action could not be executed. Check the server logs.'
    if 'error' in outcome:
        return 'failed', str(outcome['error'])
    detail = str(outcome.get('status', 'Done'))
    if outcome.get('link'):
        detail = f'{detail}: {outcome["link"]}'
    return 'executed', detail
