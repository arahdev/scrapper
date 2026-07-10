from typing import Any

from fastapi import APIRouter, HTTPException

from app.clients.worker_client import WorkerClientError
from app.features.lab.service import (
    ACTIVE_JOB_CONFLICT_DETAIL,
    LabBadRequestError,
    LabConflictError,
    LabNotFoundError,
    LabPayload,
    LabUpstreamError,
    ensure_lab_unlocked as _ensure_lab_unlocked,
    get_auth_status,
    get_lab_status,
    open_lab,
    refresh_lab,
    restart_browser,
    run_auth_action,
    run_session_action,
    select_lab_account,
    set_extraction_profile,
    start_browser,
    stop_browser,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response

router = APIRouter(prefix="/lab/instagram", tags=["lab"], responses=STANDARD_ERROR_RESPONSES)


def _raise_lab_http_error(exc: Exception) -> None:
    if isinstance(exc, LabNotFoundError):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, LabConflictError):
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if isinstance(exc, LabBadRequestError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if isinstance(exc, LabUpstreamError):
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/status", response_model=ApiSuccessResponse[LabPayload])
def lab_status(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            get_lab_status(platform),
            message="Status lab berhasil diambil.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/open", response_model=ApiSuccessResponse[LabPayload])
def lab_open(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return success_response(
            open_lab(payload),
            message="Lab berhasil dibuka.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/browser/start", response_model=ApiSuccessResponse[LabPayload])
def lab_browser_start(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return success_response(
            start_browser(payload),
            message="Browser lab berhasil dijalankan.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/browser/restart", response_model=ApiSuccessResponse[LabPayload])
def lab_browser_restart(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return success_response(
            restart_browser(payload),
            message="Browser lab berhasil direstart.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/browser/stop", response_model=ApiSuccessResponse[LabPayload])
def lab_browser_stop(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            stop_browser(platform),
            message="Browser lab berhasil dihentikan.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/refresh", response_model=ApiSuccessResponse[LabPayload])
def lab_refresh(payload: dict[str, Any] | None = None, platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            refresh_lab(payload, platform),
            message="Lab berhasil direfresh.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/next-table", response_model=ApiSuccessResponse[LabPayload])
def lab_next_table(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_session_action("/session/next-table", platform=platform),
            message="Navigasi ke tabel berikutnya berhasil.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/prev-table", response_model=ApiSuccessResponse[LabPayload])
def lab_prev_table(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_session_action("/session/prev-table", platform=platform),
            message="Navigasi ke tabel sebelumnya berhasil.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/find-next-buttons", response_model=ApiSuccessResponse[LabPayload])
def lab_find_next_buttons(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_session_action("/session/find-next-buttons", platform=platform),
            message="Pencarian tombol next berhasil.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/set-next-button", response_model=ApiSuccessResponse[LabPayload])
def lab_set_next_button(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return success_response(
            run_session_action("/session/set-next-button", platform=str(payload.get("platform") or "instagram"), payload=payload),
            message="Selector tombol next berhasil disimpan.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/click-next", response_model=ApiSuccessResponse[LabPayload])
def lab_click_next(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_session_action("/session/click-next", platform=platform),
            message="Tombol next berhasil diklik.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/scroll-once", response_model=ApiSuccessResponse[LabPayload])
def lab_scroll_once(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return success_response(
            run_session_action("/session/scroll-once", platform=str(payload.get("platform") or "instagram"), payload=payload),
            message="Scroll sekali berhasil dijalankan.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/scroll-auto", response_model=ApiSuccessResponse[LabPayload])
def lab_scroll_auto(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return success_response(
            run_session_action("/session/scroll-auto", platform=str(payload.get("platform") or "instagram"), payload=payload),
            message="Auto scroll berhasil dijalankan.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/scroll-auto/stop", response_model=ApiSuccessResponse[LabPayload])
def lab_scroll_auto_stop(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_session_action("/session/scroll-auto/stop", platform=platform),
            message="Auto scroll berhasil dihentikan.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/close", response_model=ApiSuccessResponse[LabPayload])
def lab_close(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_session_action("/session/close", platform=platform),
            message="Lab berhasil ditutup.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/set-extraction-mode", response_model=ApiSuccessResponse[LabPayload])
def lab_set_extraction_mode(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return success_response(
            run_session_action(
                "/session/set-extraction-mode",
                platform=str(payload.get("platform") or "instagram"),
                payload=payload,
            ),
            message="Mode ekstraksi berhasil diperbarui.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/set-extraction-profile", response_model=ApiSuccessResponse[LabPayload])
def lab_set_extraction_profile(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return success_response(
            set_extraction_profile(payload),
            message="Profil ekstraksi berhasil diperbarui.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/account/select", response_model=ApiSuccessResponse[LabPayload])
def lab_select_account(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return success_response(
            select_lab_account(payload),
            message="Account lab berhasil dipilih.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/login/start", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_login_start(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_auth_action("/auth/login/start", platform=platform),
            message="Login auth lab berhasil dimulai.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError, LabUpstreamError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/auth/login/status", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_login_status(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            get_auth_status(platform, "/auth/login/status"),
            message="Status login auth lab berhasil diambil.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/login/save", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_login_save(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_auth_action("/auth/login/save", platform=platform),
            message="Session auth lab berhasil disimpan.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/login/cancel", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_login_cancel(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_auth_action("/auth/login/cancel", platform=platform),
            message="Login auth lab berhasil dibatalkan.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/auth/session/check", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_session_check(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            get_auth_status(platform, "/auth/session/check"),
            message="Status session auth lab berhasil diperiksa.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/session/import", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_session_import(payload: dict[str, Any], platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_auth_action("/auth/session/import", platform=platform, payload=payload),
            message="Session auth lab berhasil diimpor.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/logout", response_model=ApiSuccessResponse[LabPayload])
def lab_auth_logout(platform: PlatformName = "instagram") -> dict[str, Any]:
    try:
        return success_response(
            run_auth_action("/auth/logout", platform=platform),
            message="Logout auth lab berhasil.",
        )
    except (LabBadRequestError, LabNotFoundError, LabConflictError) as exc:
        _raise_lab_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
