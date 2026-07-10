from __future__ import annotations

from typing import Any

from app.clients.worker_client import get_platform_session_status, post_platform_session_action, select_platform_account
from app.features.shared.platforms import PlatformName

from .helpers import (
    build_profile_payload,
    ensure_lab_unlocked,
    get_platform,
    preflight_account_session,
    require_account_id,
    resolve_extraction_profile,
)
from .schemas import LabPayload


def get_lab_status(platform: PlatformName = "instagram") -> LabPayload:
    return get_platform_session_status(platform)


def open_lab(payload: dict[str, Any]) -> LabPayload:
    platform = get_platform(payload)
    account_id = require_account_id(payload)
    ensure_lab_unlocked(platform)
    preflight_account_session(account_id, platform)
    platform, request_payload = build_profile_payload(payload)
    return post_platform_session_action(platform, "/session/open", request_payload)


def start_browser(payload: dict[str, Any]) -> LabPayload:
    platform = get_platform(payload)
    account_id = require_account_id(payload)
    ensure_lab_unlocked(platform)
    preflight_account_session(account_id, platform, require_valid_session=False)
    return post_platform_session_action(
        platform,
        "/session/browser/start",
        {"headless": bool(payload.get("headless", True))},
    )


def restart_browser(payload: dict[str, Any]) -> LabPayload:
    platform = get_platform(payload)
    account_id = require_account_id(payload)
    ensure_lab_unlocked(platform)
    preflight_account_session(account_id, platform, require_valid_session=False)
    return post_platform_session_action(
        platform,
        "/session/browser/restart",
        {"headless": bool(payload.get("headless", True))},
    )


def stop_browser(platform: PlatformName = "instagram") -> LabPayload:
    return post_platform_session_action(platform, "/session/browser/stop")


def refresh_lab(payload: dict[str, Any] | None = None, platform: PlatformName = "instagram") -> LabPayload:
    request_payload = dict(payload or {})
    resolved_platform = get_platform(request_payload, platform)
    return post_platform_session_action(resolved_platform, "/session/refresh", request_payload)


def run_session_action(
    path: str,
    *,
    platform: PlatformName = "instagram",
    payload: dict[str, Any] | None = None,
) -> LabPayload:
    return post_platform_session_action(platform, path, payload)


def set_extraction_profile(payload: dict[str, Any]) -> LabPayload:
    platform, request_payload = resolve_extraction_profile(payload)
    return post_platform_session_action(
        platform,
        "/session/set-extraction-profile",
        request_payload,
    )


def select_lab_account(payload: dict[str, Any]) -> LabPayload:
    storage_state_path = str(payload.get("storage_state_path") or "").strip()
    if not storage_state_path:
        from .errors import LabBadRequestError

        raise LabBadRequestError("storage_state_path_required")
    platform = get_platform(payload)
    return select_platform_account(platform, storage_state_path)
