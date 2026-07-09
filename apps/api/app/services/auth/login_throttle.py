from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status

from app.config import settings
from app.repositories import login_throttle_repository


def _normalized_email_key(email: str) -> str:
    return email.strip().lower()


def _throttle_keys(email: str, client_ip: str | None) -> list[tuple[str, str]]:
    keys = [("email", _normalized_email_key(email))]
    if client_ip:
        keys.append(("ip", client_ip.strip()))
    return [(scope, identifier) for scope, identifier in keys if identifier]


def _lockout_exception(locked_until: datetime) -> HTTPException:
    retry_after = max(1, int((locked_until - datetime.now(UTC)).total_seconds()))
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Terlalu banyak percobaan login gagal. Coba lagi beberapa menit lagi.",
        headers={"Retry-After": str(retry_after)},
    )


def ensure_login_allowed(email: str, client_ip: str | None) -> None:
    now = datetime.now(UTC)
    for scope, identifier in _throttle_keys(email, client_ip):
        row = login_throttle_repository.get_login_throttle(scope, identifier)
        if row and row["locked_until"] and row["locked_until"] > now:
            raise _lockout_exception(row["locked_until"])


def record_login_failure(email: str, client_ip: str | None) -> datetime | None:
    now = datetime.now(UTC)
    window = timedelta(minutes=settings.auth_login_window_minutes)
    lockout_duration = timedelta(minutes=settings.auth_login_lockout_minutes)
    latest_lockout_until: datetime | None = None

    for scope, identifier in _throttle_keys(email, client_ip):
        row = login_throttle_repository.get_login_throttle(scope, identifier)
        if row and row["last_failed_at"] and now - row["last_failed_at"] <= window:
            failure_count = int(row["failure_count"]) + 1
        else:
            failure_count = 1

        locked_until = None
        if failure_count >= settings.auth_login_max_failures:
            locked_until = now + lockout_duration
            latest_lockout_until = locked_until

        login_throttle_repository.upsert_login_throttle(
            scope=scope,
            identifier=identifier,
            failure_count=failure_count,
            last_failed_at=now,
            locked_until=locked_until,
        )

    return latest_lockout_until


def reset_login_failures(email: str, client_ip: str | None) -> None:
    for scope, identifier in _throttle_keys(email, client_ip):
        login_throttle_repository.clear_login_throttle(scope, identifier)
