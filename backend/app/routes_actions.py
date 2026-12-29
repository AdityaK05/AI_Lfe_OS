from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import agent_actions, models_db
from app.database import get_db
from app.deps import UserId, integration_user
from app.errors import AppError

router = APIRouter(prefix='/api/actions', tags=['agent actions'])

Db = Annotated[Session, Depends(get_db)]
ActionId = Annotated[int, Path(ge=1, le=2**62)]


def _owned_action(db: Session, user_id: str, action_id: int) -> models_db.AgentAction:
    action = models_db.AgentAction
    row = db.scalar(select(action).where(action.id == action_id, action.user_id == user_id))
    if row is None:
        raise AppError(404, 'Action not found')
    return row


@router.get('')
def list_actions(
    user_id: UserId,
    db: Db,
    status: Literal['pending', 'all'] = 'pending',
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    action = models_db.AgentAction
    query = select(action).where(action.user_id == user_id)
    if status == 'pending':
        # Excludes legacy claimed rows, which kept status 'pending'.
        query = query.where(action.status == 'pending', action.decided_at.is_(None))
    rows = db.scalars(query.order_by(action.created_at.desc(), action.id.desc()).limit(limit))
    return {'items': [agent_actions.to_item(r) for r in rows]}


@router.post('/{action_id}/approve')
def approve_action(action_id: ActionId, user_id: UserId, db: Db):
    row = _owned_action(db, user_id, action_id)
    # Ownership is checked first so other users' ids stay indistinguishable from missing ones.
    integration_user(user_id)
    if not agent_actions.claim(db, user_id, action_id, 'executing'):
        raise AppError(409, 'Action is not pending')
    row.status, row.result = agent_actions.execute(row.tool, row.args)
    db.commit()
    db.refresh(row)
    return agent_actions.to_item(row)


@router.post('/{action_id}/reject')
def reject_action(action_id: ActionId, user_id: UserId, db: Db):
    row = _owned_action(db, user_id, action_id)
    if not agent_actions.claim(db, user_id, action_id, 'rejected'):
        raise AppError(409, 'Action is not pending')
    db.refresh(row)
    return agent_actions.to_item(row)
