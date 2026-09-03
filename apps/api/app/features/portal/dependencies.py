from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status

from app.features.auth.dependencies import get_current_user
from app.features.auth.schemas import AuthUserResponse
from app.features.portal.query_limits import enforce_portal_query_limits
from app.features.portal.rate_limit.limiter import ensure_portal_rate_limit


def require_portal_user(
    request: Request,
    current_user: AuthUserResponse = Depends(get_current_user),
) -> AuthUserResponse:
    """Authorize portal users without tightening the existing role model yet."""
    request.state.portal_user_id = current_user.id
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun tidak aktif.",
        )
    enforce_portal_query_limits(request, current_user.id)
    ensure_portal_rate_limit(request, current_user.id)
    return current_user
