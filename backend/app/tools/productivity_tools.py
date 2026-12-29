import logging

from langchain_core.tools import BaseTool, tool
from pydantic import ValidationError
from sqlalchemy import select

from app import models_db
from app.database import SessionLocal
from app.errors import log_exception
from app.models_db import TaskStatus
from app.productivity import add_routine, add_task, status_column
from app.schemas_productivity import RoutineCreate, TaskCreate

logger = logging.getLogger(__name__)


def validation_message(exc: ValidationError) -> str:
    return '; '.join(f'{".".join(map(str, e["loc"]))}: {e["msg"]}' for e in exc.errors()[:5])


def build_productivity_tools(user_id: str) -> list[BaseTool]:
    """Tools bound to the authenticated user; the model cannot choose whose data it touches."""

    @tool
    def create_task(title: str, description: str | None = None, due_date: str | None = None) -> str:
        """Create a new pending task with a title, optional description, and optional due date (ISO string)."""
        try:
            data = TaskCreate.model_validate({'title': title, 'description': description, 'due_date': due_date})
            with SessionLocal() as db:
                row = add_task(db, user_id, data)
                return f"Successfully created task '{row.title}' with ID {row.id}."
        except ValidationError as exc:
            return f'Failed to create task: {validation_message(exc)}'
        except Exception as exc:
            log_exception(logger, 'create_task failed', exc)
            return 'Failed to create task.'

    @tool
    def list_tasks() -> str:
        """List all pending tasks for the current user."""
        try:
            with SessionLocal() as db:
                task = models_db.Task
                query = select(task).where(task.user_id == user_id, status_column() != TaskStatus.DONE.value)
                tasks = list(db.scalars(query.order_by(task.id).limit(100)))
                if not tasks:
                    return 'You have no pending tasks.'
                return 'Pending tasks:\n' + ''.join(
                    f'- [{t.id}] {t.title or "Untitled"} (Due: {t.due_date})\n' for t in tasks
                )
        except Exception as exc:
            log_exception(logger, 'list_tasks failed', exc)
            return 'Failed to list tasks.'

    @tool
    def create_routine(title: str, frequency: str = 'daily', time_of_day: str | None = None) -> str:
        """Create a routine/habit to track. frequency is 'daily' or 'weekly'; time_of_day is HH:MM."""
        try:
            data = RoutineCreate.model_validate(
                {'title': title, 'frequency': frequency, 'time_of_day': time_of_day}
            )
            with SessionLocal() as db:
                row = add_routine(db, user_id, data)
                return f"Successfully created routine '{row.title}' with ID {row.id}."
        except ValidationError as exc:
            return f'Failed to create routine: {validation_message(exc)}'
        except Exception as exc:
            log_exception(logger, 'create_routine failed', exc)
            return 'Failed to create routine.'

    return [create_task, list_tasks, create_routine]
