"""Compatibility facade for auth login throttling."""

from app.features.auth import login_throttle as _impl
from app.features.auth.login_throttle import (
    _lockout_exception,
    ensure_login_allowed,
    record_login_failure,
    reset_login_failures,
)

login_throttle_repository = _impl.login_throttle_repository
