from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException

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
from app.response import success_response
from app.schemas.platforms import PlatformName
from app.schemas.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.services.accounts.sessions import check_saved_session_for_account, select_account_for_worker
from app.services.extraction_profiles import build_extraction_profile_payload

LabPayload = dict[str, Any]

router = APIRouter(prefix="/lab/instagram", tags=["lab"], responses=STANDARD_ERROR_RESPONSES)

ACTIVE_JOB_CONFLICT_DETAIL = (
    "Instagram Lab dikunci sementara karena masih ada running job atau queued job aktif. "
    "Tunggu Running Jobs selesai sebelum membuka session Lab."
)


def _resolve_account(account_id: str, platform: PlatformName = "instagram"):
    try:
        parsed_account_id = UUID(account_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="account_id_invalid") from exc

    try:
        account = get_social_account(parsed_account_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if account is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    return account


def _preflight_account_session(
    account_id: str,
    platform: PlatformName = "instagram",
    *,
    require_valid_session: bool = True,
) -> None:
    account = _resolve_account(account_id, platform)
    try:
        if require_valid_session:
            auth_status = check_saved_session_for_account(account)
        else:
            select_account_for_worker(account)
            return
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    session_status = str(auth_status.get("status") or "UNKNOWN_ERROR")
    if session_status in {"NETWORK_TIMEOUT", "UNKNOWN_ERROR"}:
        raise HTTPException(
            status_code=502,
            detail=f"Gagal memverifikasi session social account: {session_status}",
        )
    if session_status != "VALID":
        raise HTTPException(
            status_code=409,
            detail=f"Session untuk social account ini tidak valid: {session_status}",
        )


def _ensure_lab_unlocked(platform: PlatformName = "instagram") -> None:
    if job_store.has_active_jobs(platform):
        raise HTTPException(status_code=409, detail=ACTIVE_JOB_CONFLICT_DETAIL)


@router.get("/status", response_model=ApiSuccessResponse[LabPayload])
def lab_status(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            get_platform_session_status(platform),
            message="Status lab berhasil diambil.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/open", response_model=ApiSuccessResponse[LabPayload])
def lab_open(payload: dict[str, Any]) -> dict[str, Any]:
    platform = str(payload.get("platform") or "instagram")
    account_id = str(payload.get("account_id") or "").strip()
    if not account_id:
        raise HTTPException(status_code=400, detail="account_id_required")
    _ensure_lab_unlocked(platform)
    _preflight_account_session(account_id, platform)
    extraction_config_id = str(payload.get("extraction_config_id") or "").strip()
    if extraction_config_id:
        try:
            config = get_extraction_config(UUID(extraction_config_id), platform)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="extraction_config_id_invalid") from exc
        if config is None:
            raise HTTPException(status_code=404, detail="Social extraction config not found")
        requested_mode = str(payload.get("extraction_mode") or "comment")
        if config.extraction_mode != requested_mode:
            raise HTTPException(status_code=400, detail="Extraction config mode mismatch")
        payload = {
            **payload,
            "extraction_profile": build_extraction_profile_payload(config),
        }
    try:
        return success_response(
            post_platform_session_action(platform, "/session/open", payload),
            message="Lab berhasil dibuka.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/browser/start", response_model=ApiSuccessResponse[LabPayload])
def lab_browser_start(payload: dict[str, Any]) -> dict[str, Any]:
    platform = str(payload.get("platform") or "instagram")
    account_id = str(payload.get("account_id") or "").strip()
    if not account_id:
        raise HTTPException(status_code=400, detail="account_id_required")
    _ensure_lab_unlocked(platform)
    _preflight_account_session(account_id, platform, require_valid_session=False)
    try:
        return success_response(
            post_platform_session_action(
                platform,
                "/session/browser/start",
                {"headless": bool(payload.get("headless", True))},
            ),
            message="Browser lab berhasil dijalankan.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/browser/restart", response_model=ApiSuccessResponse[LabPayload])
def lab_browser_restart(payload: dict[str, Any]) -> dict[str, Any]:
    platform = str(payload.get("platform") or "instagram")
    account_id = str(payload.get("account_id") or "").strip()
    if not account_id:
        raise HTTPException(status_code=400, detail="account_id_required")
    _ensure_lab_unlocked(platform)
    _preflight_account_session(account_id, platform, require_valid_session=False)
    try:
        return success_response(
            post_platform_session_action(
                platform,
                "/session/browser/restart",
                {"headless": bool(payload.get("headless", True))},
            ),
            message="Browser lab berhasil direstart.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/browser/stop", response_model=ApiSuccessResponse[LabPayload])
def lab_browser_stop(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_session_action(platform, "/session/browser/stop"),
            message="Browser lab berhasil dihentikan.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/refresh", response_model=ApiSuccessResponse[LabPayload])
def lab_refresh(payload: dict[str, Any] | None = None, platform: PlatformName = "instagram") -> dict[str, Any]:
    request_payload = dict(payload or {})
    resolved_platform = str(request_payload.get("platform") or platform)
    try:
        return success_response(
            post_platform_session_action(resolved_platform, "/session/refresh", request_payload),
            message="Lab berhasil direfresh.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/next-table", response_model=ApiSuccessResponse[LabPayload])
def lab_next_table(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_session_action(platform, "/session/next-table"),
            message="Navigasi ke tabel berikutnya berhasil.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/prev-table", response_model=ApiSuccessResponse[LabPayload])
def lab_prev_table(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_session_action(platform, "/session/prev-table"),
            message="Navigasi ke tabel sebelumnya berhasil.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/find-next-buttons", response_model=ApiSuccessResponse[LabPayload])
def lab_find_next_buttons(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_session_action(platform, "/session/find-next-buttons"),
            message="Pencarian tombol next berhasil.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/set-next-button", response_model=ApiSuccessResponse[LabPayload])
def lab_set_next_button(payload: dict[str, Any]) -> dict[str, Any]:
    platform = str(payload.get("platform") or "instagram")
    try:
        return success_response(
            post_platform_session_action(platform, "/session/set-next-button", payload),
            message="Selector tombol next berhasil disimpan.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/click-next", response_model=ApiSuccessResponse[LabPayload])
def lab_click_next(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_session_action(platform, "/session/click-next"),
            message="Tombol next berhasil diklik.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/scroll-once", response_model=ApiSuccessResponse[LabPayload])
def lab_scroll_once(payload: dict[str, Any]) -> dict[str, Any]:
    platform = str(payload.get("platform") or "instagram")
    try:
        return success_response(
            post_platform_session_action(platform, "/session/scroll-once", payload),
            message="Scroll sekali berhasil dijalankan.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/scroll-auto", response_model=ApiSuccessResponse[LabPayload])
def lab_scroll_auto(payload: dict[str, Any]) -> dict[str, Any]:
    platform = str(payload.get("platform") or "instagram")
    try:
        return success_response(
            post_platform_session_action(platform, "/session/scroll-auto", payload),
            message="Auto scroll berhasil dijalankan.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/scroll-auto/stop", response_model=ApiSuccessResponse[LabPayload])
def lab_scroll_auto_stop(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_session_action(platform, "/session/scroll-auto/stop"),
            message="Auto scroll berhasil dihentikan.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/close", response_model=ApiSuccessResponse[LabPayload])
def lab_close(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_session_action(platform, "/session/close"),
            message="Lab berhasil ditutup.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/set-extraction-mode", response_model=ApiSuccessResponse[LabPayload])
def lab_set_extraction_mode(payload: dict[str, Any]) -> dict[str, Any]:
    platform = str(payload.get("platform") or "instagram")
    try:
        return success_response(
            post_platform_session_action(platform, "/session/set-extraction-mode", payload),
            message="Mode ekstraksi berhasil diperbarui.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/set-extraction-profile", response_model=ApiSuccessResponse[LabPayload])
def lab_set_extraction_profile(payload: dict[str, Any]) -> dict[str, Any]:
    platform = str(payload.get("platform") or "instagram")
    extraction_config_id = str(payload.get("extraction_config_id") or "").strip()
    extraction_profile = None
    if extraction_config_id:
        try:
            config = get_extraction_config(UUID(extraction_config_id), platform)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="extraction_config_id_invalid") from exc
        if config is None:
            raise HTTPException(status_code=404, detail="Social extraction config not found")
        extraction_profile = build_extraction_profile_payload(config)

    try:
        return success_response(
            post_platform_session_action(
                platform,
                "/session/set-extraction-profile",
                {"extraction_profile": extraction_profile},
            ),
            message="Profil ekstraksi berhasil diperbarui.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/account/select", response_model=ApiSuccessResponse[LabPayload])
def lab_select_account(payload: dict[str, Any]) -> dict[str, Any]:
    storage_state_path = str(payload.get("storage_state_path") or "").strip()
    if not storage_state_path:
        raise HTTPException(status_code=400, detail="storage_state_path_required")
    platform = str(payload.get("platform") or "instagram")
    try:
        return success_response(
            select_platform_account(platform, storage_state_path),
            message="Account lab berhasil dipilih.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/login/start", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_login_start(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_auth_action(platform, "/auth/login/start"),
            message="Login auth lab berhasil dimulai.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/auth/login/status", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_login_status(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            get_platform_auth_status(platform, "/auth/login/status"),
            message="Status login auth lab berhasil diambil.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/login/save", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_login_save(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_auth_action(platform, "/auth/login/save"),
            message="Session auth lab berhasil disimpan.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/login/cancel", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_login_cancel(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_auth_action(platform, "/auth/login/cancel"),
            message="Login auth lab berhasil dibatalkan.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/auth/session/check", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_session_check(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            get_platform_auth_status(platform, "/auth/session/check"),
            message="Status session auth lab berhasil diperiksa.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/session/import", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_session_import(payload: dict[str, Any], platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_auth_action(platform, "/auth/session/import", payload),
            message="Session auth lab berhasil diimpor.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/logout", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_logout(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            post_platform_auth_action(platform, "/auth/logout"),
            message="Logout auth lab berhasil.",
        )
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
