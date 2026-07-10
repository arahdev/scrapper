from __future__ import annotations

from typing import Any
from uuid import UUID

from app.repositories.account_repository import get_social_account
from app.repositories.extraction_config_repository import get_extraction_config
from app.repositories.job_repository import job_store
from app.schemas.platforms import PlatformName
from app.services.accounts.sessions import check_saved_session_for_account, select_account_for_worker
from app.services.extraction_profiles import build_extraction_profile_payload

from .errors import LabBadRequestError, LabConflictError, LabNotFoundError, LabUpstreamError

LabPayload = dict[str, Any]

ACTIVE_JOB_CONFLICT_DETAIL = (
    "Instagram Lab dikunci sementara karena masih ada running job atau queued job aktif. "
    "Tunggu Running Jobs selesai sebelum membuka session Lab."
)


def resolve_account(account_id: str, platform: PlatformName = "instagram"):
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


def require_account_id(payload: dict[str, Any]) -> str:
    account_id = str(payload.get("account_id") or "").strip()
    if not account_id:
        raise LabBadRequestError("account_id_required")
    return account_id


def get_platform(payload: dict[str, Any], fallback: PlatformName = "instagram") -> str:
    return str(payload.get("platform") or fallback)


def preflight_account_session(
    account_id: str,
    platform: PlatformName = "instagram",
    *,
    require_valid_session: bool = True,
) -> None:
    account = resolve_account(account_id, platform)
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


def build_profile_payload(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    platform = get_platform(payload)
    extraction_config_id = str(payload.get("extraction_config_id") or "").strip()
    if not extraction_config_id:
        return platform, payload

    try:
        config = get_extraction_config(UUID(extraction_config_id), platform)
    except ValueError as exc:
        raise LabBadRequestError("extraction_config_id_invalid") from exc
    if config is None:
        raise LabNotFoundError("Social extraction config not found")

    requested_mode = str(payload.get("extraction_mode") or "comment")
    if config.extraction_mode != requested_mode:
        raise LabBadRequestError("Extraction config mode mismatch")

    return platform, {
        **payload,
        "extraction_profile": build_extraction_profile_payload(config),
    }


def resolve_extraction_profile(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    platform = get_platform(payload)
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

    return platform, {"extraction_profile": extraction_profile}
