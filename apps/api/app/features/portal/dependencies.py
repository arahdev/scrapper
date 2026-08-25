from __future__ import annotations

from fastapi import Depends, HTTPException, status

from app.features.auth.dependencies import get_current_user
from app.features.auth.schemas import AuthUserResponse


def require_portal_user(current_user: AuthUserResponse = Depends(get_current_user)) -> AuthUserResponse:
    """Authorize portal users without tightening the existing role model yet."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun tidak aktif.",
        )
    return current_user
