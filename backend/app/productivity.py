"""Productivity logic shared by the HTTP routes and the agent tools."""

from datetime import datetime

from sqlalchemy import ColumnElement, case, func
from sqlalchemy.orm import Session

from app import models_db, schemas_productivity
from app.models_db import TaskStatus
from app.timeutils import iso_z, utcnow

_EPOCH = datetime(1970, 1, 1)


def coerce_status(value: str | None) -> TaskStatus:
    """Legacy rows may hold unknown statuses; treat them as TODO without rewriting them."""
    upper = (value or '').upper()
    return TaskStatus(upper) if upper in (TaskStatus.IN_PROGRESS, TaskStatus.DONE) else TaskStatus.TODO


def status_column() -> ColumnElement[str]:
    upper = func.upper(models_db.Task.status)
    known = [TaskStatus.IN_PROGRESS.value, TaskStatus.DONE.value]
    return case((upper.in_(known), upper), else_=TaskStatus.TODO.value)


def task_out(row: models_db.Task) -> schemas_productivity.Task:
    return schemas_productivity.Task(
        id=row.id,
        title=row.title or 'Untitled',
        description=row.description,
        status=coerce_status(row.status),
        due_date=row.due_date.isoformat() if row.due_date else None,
        created_at=iso_z(row.created_at or _EPOCH),
        completed_at=iso_z(row.completed_at) if row.completed_at else None,
        user_id=row.user_id or '',
    )


def add_task(db: Session, user_id: str, data: schemas_productivity.TaskCreate) -> models_db.Task:
    row = models_db.Task(
        title=data.title,
        description=data.description,
        status=data.status.value,
        due_date=data.due_date,
        completed_at=utcnow() if data.status == TaskStatus.DONE else None,
        user_id=user_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def add_routine(db: Session, user_id: str, data: schemas_productivity.RoutineCreate) -> models_db.Routine:
    row = models_db.Routine(
        title=data.title, frequency=data.frequency, time_of_day=data.time_of_day, user_id=user_id
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def routine_out(row: models_db.Routine, completed_today: bool) -> schemas_productivity.Routine:
    return schemas_productivity.Routine(
        id=row.id,
        title=row.title or 'Untitled',
        frequency=row.frequency or 'daily',
        time_of_day=row.time_of_day,
        user_id=row.user_id or '',
        completed_today=completed_today,
    )
