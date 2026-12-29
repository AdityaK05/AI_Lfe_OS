from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, StringConstraints, model_validator

from app.models import RequestModel
from app.models_db import TaskStatus


def _parse_due_date(value: object) -> datetime | None:
    """Accept 'YYYY-MM-DD' or an ISO datetime; return naive (UTC if an offset was given)."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError('must be an ISO date or datetime string')
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        raise ValueError('must be an ISO date or datetime string') from None
    if not 1900 <= parsed.year <= 9000:
        raise ValueError('year is out of range')
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed


DueDate = Annotated[datetime | None, BeforeValidator(_parse_due_date)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(max_length=2000)]
TimeOfDay = Annotated[str, StringConstraints(pattern=r'^([01]\d|2[0-3]):[0-5]\d$')]


class TaskCreate(RequestModel):
    title: Title
    description: Description | None = None
    status: TaskStatus = TaskStatus.TODO
    due_date: DueDate = None


class TaskUpdate(RequestModel):
    title: Title | None = None
    description: Description | None = None
    status: TaskStatus | None = None
    due_date: DueDate = None

    @model_validator(mode='after')
    def _no_explicit_null(self) -> 'TaskUpdate':
        for name in ('title', 'status'):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f'{name} cannot be null')
        return self


class Task(BaseModel):
    id: int
    title: str
    description: str | None
    status: TaskStatus
    due_date: str | None
    created_at: str
    completed_at: str | None
    user_id: str


class TaskList(BaseModel):
    items: list[Task]
    total: int


class RoutineCreate(RequestModel):
    title: Title
    frequency: Literal['daily', 'weekly'] = 'daily'
    time_of_day: TimeOfDay | None = None


class Routine(BaseModel):
    id: int
    title: str
    frequency: str
    time_of_day: str | None
    user_id: str
    completed_today: bool


class HabitLog(BaseModel):
    id: int
    routine_id: int
    completed_at: str


class ProgressDay(BaseModel):
    date: str
    tasks_completed: int
    routines_completed: int


class ProgressStats(BaseModel):
    tasks_completed_today: int
    tasks_open: int
    tasks_total: int
    routines_completed_today: int
    routines_total: int
    days: list[ProgressDay]
    generated_at: str
