from __future__ import annotations

from typing import Any
from uuid import UUID

from app.clients.worker_client import (
    WorkerClientError,
    get_platform_auth_status,
    get_platform_session_status,
    post_platform_auth_action,
    post_platform_session_action,
    select_platform_account,
)
from app.repositories.account_repository import get_social_account
from app.repositories.extraction_config_repository import get_extraction_config
from app.repositories.job_repository import job_store
from app.schemas.platforms import PlatformName
from app.services.accounts.sessions import check_saved_session_for_account, select_account_for_worker
from app.services.extraction_profiles import build_extraction_profile_payload

LabPayload = dict[str, Any]


class LabServiceError(ValueError):
    status_code = 400


class LabBadRequestError(LabServiceError):
    status_code = 400


class LabNotFoundError(LabServiceError):
    status_code = 404


class LabConflictError(LabServiceError):
    status_code = 409


class LabUpstreamError(LabServiceError):
    status_code = 502


ACTIVE_JOB_CONFLICT_DETAIL = (
    "Instagram Lab dikunci sementara karena masih ada running job atau queued job aktif. "
    "Tunggu Running Jobs selesai sebelum membuka session Lab."
)


def _resolve_account(account_id: str, platform: PlatformName = "instagram"):
    try:
        parsed_account_id = UUID(account_id)
    except ValueError as exc:
        raise LabBadRequestError("account_id_invalid") from exc

    try:
        account = get_social_account(parsed_account_id, platform)
    except ValueError as exc:
        raise LabBadRequestError(str(exc)) from exc
    if account is None:
        raise LabNotFoundError("Social account not found")
    return account


def _require_account_id(payload: dict[str, Any]) -> str:
    account_id = str(payload.get("account_id") or "").strip()
    if not account_id:
        raise LabBadRequestError("account_id_required")
    return account_id


def _get_platform(payload: dict[str, Any], fallback: PlatformName = "instagram") -> str:
    return str(payload.get("platform") or fallback)


def _preflight_account_session(
    account_id: str,
    platform: PlatformName = "instagram",
    *,
    require_valid_session: bool = True,
) -> None:
    account = _resolve_account(account_id, platform)
    if require_valid_session:
        auth_status = check_saved_session_for_account(account)
        session_status = str(auth_status.get("status") or "UNKNOWN_ERROR")
        if session_status in {"NETWORK_TIMEOUT", "UNKNOWN_ERROR"}:
            raise LabUpstreamError(f"Gagal memverifikasi session social account: {session_status}")
        if session_status != "VALID":
            raise LabConflictError(f"Session untuk social account ini tidak valid: {session_status}")
        return
    select_account_for_worker(account)


def ensure_lab_unlocked(platform: PlatformName = "instagram") -> None:
    if job_store.has_active_jobs(platform):
        raise LabConflictError(ACTIVE_JOB_CONFLICT_DETAIL)


def get_lab_status(platform: PlatformName = "instagram") -> LabPayload:
    return get_platform_session_status(platform)


def open_lab(payload: dict[str, Any]) -> LabPayload:
    platform = _get_platform(payload)
    account_id = _require_account_id(payload)
    ensure_lab_unlocked(platform)
    _preflight_account_session(account_id, platform)
    extraction_config_id = str(payload.get("extraction_config_id") or "").strip()
    if extraction_config_id:
        try:
            config = get_extraction_config(UUID(extraction_config_id), platform)
        except ValueError as exc:
            raise LabBadRequestError("extraction_config_id_invalid") from exc
        if config is None:
            raise LabNotFoundError("Social extraction config not found")
        requested_mode = str(payload.get("extraction_mode") or "comment")
        if config.extraction_mode != requested_mode:
            raise LabBadRequestError("Extraction config mode mismatch")
        payload = {
            **payload,
            "extraction_profile": build_extraction_profile_payload(config),
        }
    return post_platform_session_action(platform, "/session/open", payload)


def start_browser(payload: dict[str, Any]) -> LabPayload:
    platform = _get_platform(payload)
    account_id = _require_account_id(payload)
    ensure_lab_unlocked(platform)
    _preflight_account_session(account_id, platform, require_valid_session=False)
    return post_platform_session_action(
        platform,
        "/session/browser/start",
        {"headless": bool(payload.get("headless", True))},
    )


def restart_browser(payload: dict[str, Any]) -> LabPayload:
    platform = _get_platform(payload)
    account_id = _require_account_id(payload)
    ensure_lab_unlocked(platform)
    _preflight_account_session(account_id, platform, require_valid_session=False)
    return post_platform_session_action(
        platform,
        "/session/browser/restart",
        {"headless": bool(payload.get("headless", True))},
    )


def stop_browser(platform: PlatformName = "instagram") -> LabPayload:
    return post_platform_session_action(platform, "/session/browser/stop")


def refresh_lab(payload: dict[str, Any] | None = None, platform: PlatformName = "instagram") -> LabPayload:
    request_payload = dict(payload or {})
    resolved_platform = _get_platform(request_payload, platform)
    return post_platform_session_action(resolved_platform, "/session/refresh", request_payload)


def run_session_action(
    path: str,
    *,
    platform: PlatformName = "instagram",
    payload: dict[str, Any] | None = None,
) -> LabPayload:
    return post_platform_session_action(platform, path, payload)


def set_extraction_profile(payload: dict[str, Any]) -> LabPayload:
    platform = _get_platform(payload)
    extraction_config_id = str(payload.get("extraction_config_id") or "").strip()
    extraction_profile = None
    if extraction_config_id:
        try:
            config = get_extraction_config(UUID(extraction_config_id), platform)
        except ValueError as exc:
            raise LabBadRequestError("extraction_config_id_invalid") from exc
        if config is None:
            raise LabNotFoundError("Social extraction config not found")
        extraction_profile = build_extraction_profile_payload(config)

    return post_platform_session_action(
        platform,
        "/session/set-extraction-profile",
        {"extraction_profile": extraction_profile},
    )


def select_lab_account(payload: dict[str, Any]) -> LabPayload:
    storage_state_path = str(payload.get("storage_state_path") or "").strip()
    if not storage_state_path:
        raise LabBadRequestError("storage_state_path_required")
    platform = _get_platform(payload)
    return select_platform_account(platform, storage_state_path)


def run_auth_action(
    path: str,
    *,
    platform: PlatformName = "instagram",
    payload: dict[str, Any] | None = None,
) -> LabPayload:
    return post_platform_auth_action(platform, path, payload)


def get_auth_status(platform: PlatformName = "instagram", path: str = "/auth/session/check") -> LabPayload:
    return get_platform_auth_status(platform, path)
