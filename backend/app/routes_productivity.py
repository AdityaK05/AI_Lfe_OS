import threading
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from app import models_db, schemas_productivity
from app.database import get_db
from app.deps import UserId
from app.errors import AppError
from app.models_db import TaskStatus
from app.productivity import add_routine, add_task, coerce_status, routine_out, status_column, task_out
from app.timeutils import day_bounds, iso_z, local_date, parse_tz, utcnow

router = APIRouter(prefix='/api', tags=['productivity'])

Db = Annotated[Session, Depends(get_db)]
RowId = Annotated[int, Path(ge=1, le=2**62)]
TimeZoneName = Annotated[str, Query(min_length=1, max_length=64)]

# Serialises check-then-insert so a day cannot be logged twice.
_log_lock = threading.Lock()


def _owned_task(db: Session, user_id: str, task_id: int) -> models_db.Task:
    row = db.scalar(select(models_db.Task).where(models_db.Task.id == task_id, models_db.Task.user_id == user_id))
    if row is None:
        raise AppError(404, 'Task not found')
    return row


def _owned_routine(db: Session, user_id: str, routine_id: int) -> models_db.Routine:
    row = db.scalar(
        select(models_db.Routine).where(models_db.Routine.id == routine_id, models_db.Routine.user_id == user_id)
    )
    if row is None:
        raise AppError(404, 'Routine not found')
    return row


def _today_logs(db: Session, routine_ids: list[int], tz: str) -> list[models_db.HabitLog]:
    zone = parse_tz(tz)
    start, end = day_bounds(local_date(utcnow(), zone), zone)
    log = models_db.HabitLog
    query = select(log).where(log.routine_id.in_(routine_ids), log.completed_at >= start, log.completed_at < end)
    return list(db.scalars(query.order_by(log.completed_at)))


def _log_out(row: models_db.HabitLog) -> schemas_productivity.HabitLog:
    assert row.routine_id is not None and row.completed_at is not None
    return schemas_productivity.HabitLog(id=row.id, routine_id=row.routine_id, completed_at=iso_z(row.completed_at))


@router.get('/tasks', response_model=schemas_productivity.TaskList)
def read_tasks(
    user_id: UserId,
    db: Db,
    q: Annotated[str | None, Query(max_length=200)] = None,
    status: TaskStatus | None = None,
    sort: Literal['created_at', 'due_date', 'title'] = 'created_at',
    order: Literal['asc', 'desc'] = 'desc',
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
):
    task = models_db.Task
    filters = [task.user_id == user_id]
    if q and q.strip():
        needle = q.strip().lower()
        filters.append(
            or_(
                func.lower(task.title).contains(needle, autoescape=True),
                func.lower(task.description).contains(needle, autoescape=True),
            )
        )
    if status is not None:
        filters.append(status_column() == status.value)

    sort_column = {
        'created_at': task.created_at,
        'due_date': task.due_date,
        'title': func.lower(func.coalesce(func.nullif(task.title, ''), 'Untitled')),
    }[sort]
    ascending = order == 'asc'
    ordering: list[ColumnElement[Any]] = [
        sort_column.asc() if ascending else sort_column.desc(),
        task.id.asc() if ascending else task.id.desc(),
    ]
    if sort == 'due_date':
        ordering.insert(0, task.due_date.is_(None))

    total = db.scalar(select(func.count()).select_from(task).where(*filters)) or 0
    rows = db.scalars(select(task).where(*filters).order_by(*ordering).limit(limit).offset(offset))
    return schemas_productivity.TaskList(items=[task_out(r) for r in rows], total=total)


@router.post('/tasks', response_model=schemas_productivity.Task)
def create_task(payload: schemas_productivity.TaskCreate, user_id: UserId, db: Db):
    return task_out(add_task(db, user_id, payload))


@router.put('/tasks/{task_id}', response_model=schemas_productivity.Task)
def update_task(task_id: RowId, payload: schemas_productivity.TaskUpdate, user_id: UserId, db: Db):
    row = _owned_task(db, user_id, task_id)
    changes = payload.model_dump(exclude_unset=True)
    previous = coerce_status(row.status)
    for key, value in changes.items():
        setattr(row, key, value.value if isinstance(value, TaskStatus) else value)
    if 'status' in changes:
        if changes['status'] != TaskStatus.DONE:
            row.completed_at = None
        elif previous != TaskStatus.DONE:
            row.completed_at = utcnow()
    db.commit()
    db.refresh(row)
    return task_out(row)


@router.delete('/tasks/{task_id}')
def delete_task(task_id: RowId, user_id: UserId, db: Db):
    db.delete(_owned_task(db, user_id, task_id))
    db.commit()
    return {'ok': True}


@router.get('/routines', response_model=list[schemas_productivity.Routine])
def read_routines(user_id: UserId, db: Db, tz: TimeZoneName = 'UTC'):
    query = select(models_db.Routine).where(models_db.Routine.user_id == user_id).order_by(models_db.Routine.id)
    rows = list(db.scalars(query.limit(500)))
    done = {log.routine_id for log in _today_logs(db, [r.id for r in rows], tz)}
    return [routine_out(r, r.id in done) for r in rows]


@router.post('/routines', response_model=schemas_productivity.Routine)
def create_routine(payload: schemas_productivity.RoutineCreate, user_id: UserId, db: Db):
    return routine_out(add_routine(db, user_id, payload), False)


@router.post('/routines/{routine_id}/log', response_model=schemas_productivity.HabitLog)
def log_routine(routine_id: RowId, user_id: UserId, db: Db, tz: TimeZoneName = 'UTC'):
    _owned_routine(db, user_id, routine_id)
    with _log_lock:
        existing = _today_logs(db, [routine_id], tz)
        if existing:
            return _log_out(existing[0])
        row = models_db.HabitLog(routine_id=routine_id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return _log_out(row)


@router.delete('/routines/{routine_id}/log/today')
def undo_routine_log(routine_id: RowId, user_id: UserId, db: Db, tz: TimeZoneName = 'UTC'):
    _owned_routine(db, user_id, routine_id)
    for row in _today_logs(db, [routine_id], tz):
        db.delete(row)
    db.commit()
    return {'ok': True}


@router.get('/routines/{routine_id}/logs', response_model=list[schemas_productivity.HabitLog])
def get_routine_logs(routine_id: RowId, user_id: UserId, db: Db):
    _owned_routine(db, user_id, routine_id)
    log = models_db.HabitLog
    query = select(log).where(log.routine_id == routine_id, log.completed_at.is_not(None))
    return [_log_out(r) for r in db.scalars(query.order_by(log.completed_at))]


@router.get('/progress', response_model=schemas_productivity.ProgressStats)
def get_progress(user_id: UserId, db: Db, tz: TimeZoneName = 'UTC'):
    zone = parse_tz(tz)
    now = utcnow()
    today = local_date(now, zone)
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    window_start = day_bounds(days[0], zone)[0]
    window_end = day_bounds(today, zone)[1]
    task, routine, log = models_db.Task, models_db.Routine, models_db.HabitLog

    tasks_total = db.scalar(select(func.count()).select_from(task).where(task.user_id == user_id)) or 0
    tasks_open = (
        db.scalar(
            select(func.count())
            .select_from(task)
            .where(task.user_id == user_id, status_column() != TaskStatus.DONE.value)
        )
        or 0
    )
    completions = db.scalars(
        select(task.completed_at).where(
            task.user_id == user_id,
            status_column() == TaskStatus.DONE.value,
            task.completed_at >= window_start,
            task.completed_at < window_end,
        )
    )
    tasks_by_day = dict.fromkeys(days, 0)
    for completed_at in completions:
        if completed_at is not None:
            tasks_by_day[local_date(completed_at, zone)] += 1

    routines_total = db.scalar(select(func.count()).select_from(routine).where(routine.user_id == user_id)) or 0
    logs = db.execute(
        select(log.routine_id, log.completed_at)
        .join(routine, routine.id == log.routine_id)
        .where(routine.user_id == user_id, log.completed_at >= window_start, log.completed_at < window_end)
    )
    routines_by_day: dict = {day: set() for day in days}
    for routine_id, completed_at in logs:
        if completed_at is not None:
            routines_by_day[local_date(completed_at, zone)].add(routine_id)

    return schemas_productivity.ProgressStats(
        tasks_completed_today=tasks_by_day[today],
        tasks_open=tasks_open,
        tasks_total=tasks_total,
        routines_completed_today=len(routines_by_day[today]),
        routines_total=routines_total,
        days=[
            schemas_productivity.ProgressDay(
                date=day.isoformat(),
                tasks_completed=tasks_by_day[day],
                routines_completed=len(routines_by_day[day]),
            )
            for day in days
        ],
        generated_at=iso_z(now),
    )
