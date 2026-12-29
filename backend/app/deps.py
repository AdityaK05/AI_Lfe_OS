from typing import Annotated

from fastapi import Depends, Request

from app.config import get_settings
from app.errors import AppError


def current_user(request: Request) -> str:
    """The only source of identity: set by the auth middleware from the verified token."""
    user_id = getattr(request.state, 'user_id', None)
    if not user_id:
        raise AppError(401, 'Authentication required')
    return user_id


UserId = Annotated[str, Depends(current_user)]


def integration_user(user_id: UserId) -> str:
    if not get_settings().integrations_allowed(user_id):
        raise AppError(403, 'Integrations are not available for this account', 'integration_forbidden')
    return user_id


IntegrationUserId = Annotated[str, Depends(integration_user)]
