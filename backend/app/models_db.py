import enum
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.timeutils import utcnow


class TaskStatus(enum.StrEnum):
    TODO = 'TODO'
    IN_PROGRESS = 'IN_PROGRESS'
    DONE = 'DONE'


class Task(Base):
    __tablename__ = 'tasks'
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str | None] = mapped_column(String, index=True)
    description: Mapped[str | None] = mapped_column(String)
    status: Mapped[str | None] = mapped_column(String, default=TaskStatus.TODO.value)
    due_date: Mapped[datetime | None]
    created_at: Mapped[datetime | None] = mapped_column(default=utcnow)
    completed_at: Mapped[datetime | None]
    user_id: Mapped[str | None] = mapped_column(String, index=True)


class Routine(Base):
    __tablename__ = 'routines'
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str | None] = mapped_column(String, index=True)
    frequency: Mapped[str | None] = mapped_column(String, default='daily')
    time_of_day: Mapped[str | None] = mapped_column(String)
    user_id: Mapped[str | None] = mapped_column(String, index=True)
    logs: Mapped[list['HabitLog']] = relationship(back_populates='routine')


class HabitLog(Base):
    __tablename__ = 'habit_logs'
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    routine_id: Mapped[int | None] = mapped_column(ForeignKey('routines.id'))
    completed_at: Mapped[datetime | None] = mapped_column(default=utcnow)
    routine: Mapped[Routine] = relationship(back_populates='logs')


class AgentAction(Base):
    __tablename__ = 'agent_actions'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True)
    tool: Mapped[str] = mapped_column(String)
    args: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String, default='pending', index=True)
    result: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    decided_at: Mapped[datetime | None]
