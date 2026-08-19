from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status

from app.config import settings
from app.repositories import login_throttle_repository


def _totp_keys(user_id: UUID, client_ip: str | None) -> list[tuple[str, str]]:
    keys = [("totp_user", str(user_id))]
    if client_ip and client_ip.strip():
        keys.append(("totp_ip", client_ip.strip()))
    return keys


def _totp_lockout_exception(locked_until: datetime) -> HTTPException:
    retry_after = max(1, int((locked_until - datetime.now(UTC)).total_seconds()))
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Terlalu banyak percobaan OTP gagal. Coba lagi beberapa menit lagi.",
        headers={"Retry-After": str(retry_after)},
    )


def ensure_totp_allowed(user_id: UUID, client_ip: str | None) -> None:
    now = datetime.now(UTC)
    for scope, identifier in _totp_keys(user_id, client_ip):
        row = login_throttle_repository.get_login_throttle(scope, identifier)
        if row and row["locked_until"] and row["locked_until"] > now:
            raise _totp_lockout_exception(row["locked_until"])


def record_totp_failure(user_id: UUID, client_ip: str | None) -> datetime | None:
    now = datetime.now(UTC)
    window = timedelta(minutes=settings.auth_totp_window_minutes)
    lockout_duration = timedelta(minutes=settings.auth_totp_lockout_minutes)
    latest_lockout_until: datetime | None = None

    for scope, identifier in _totp_keys(user_id, client_ip):
        row = login_throttle_repository.get_login_throttle(scope, identifier)
        if row and row["last_failed_at"] and now - row["last_failed_at"] <= window:
            failure_count = int(row["failure_count"]) + 1
        else:
            failure_count = 1

        locked_until = None
        if failure_count >= settings.auth_totp_max_failures:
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


def reset_totp_failures(user_id: UUID, client_ip: str | None) -> None:
    for scope, identifier in _totp_keys(user_id, client_ip):
        login_throttle_repository.clear_login_throttle(scope, identifier)
