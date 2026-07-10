"""Compatibility facade for auth security helpers."""

from app.features.auth.security import (
    AuthTokenError,
    PASSWORD_HASH_ALGORITHM,
    PASSWORD_HASH_ITERATIONS,
    JWT_ALGORITHM,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    refresh_cookie_max_age,
    refresh_token_expires_at,
    verify_password,
)
