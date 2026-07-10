"""Compatibility facade for auth service helpers."""

from app.features.auth.service import (
    authenticate_user,
    bootstrap_admin,
    get_user_for_subject,
    normalize_email,
    refresh_auth_session,
    revoke_refresh_token,
    validate_password_strength,
)
