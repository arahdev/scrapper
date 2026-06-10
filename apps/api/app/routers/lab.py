from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.services.account_store import get_instagram_account, update_instagram_account_status
from app.services.extraction_config_store import get_extraction_config
from app.services.worker_client import (
    WorkerClientError,
    get_instagram_auth_status,
    get_instagram_session_status,
    post_instagram_auth_action,
    post_instagram_session_action,
    select_instagram_account,
)

router = APIRouter(prefix="/lab/instagram", tags=["lab"])


def _build_extraction_profile_payload(config) -> dict[str, object]:
    return {
        "name": config.name,
        "extraction_mode": config.extraction_mode,
        "candidate_selector": config.candidate_selector,
        "next_button_selector": config.next_button_selector,
        "columns": [column.model_dump() for column in config.columns],
    }


def _preflight_account_session(account_id: str) -> None:
    try:
        parsed_account_id = UUID(account_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="account_id_invalid") from exc

    account = get_instagram_account(parsed_account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Instagram account not found")

    try:
        select_instagram_account(account.storage_state_path)
        auth_status = get_instagram_auth_status("/auth/session/check")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    session_status = str(auth_status.get("status") or "UNKNOWN_ERROR")
    update_instagram_account_status(account.id, session_status=session_status)
    if session_status != "VALID":
        raise HTTPException(
            status_code=409,
            detail=f"Instagram session untuk account ini tidak valid: {session_status}",
        )


@router.get("/status")
def lab_status() -> dict[str, Any]:
    try:
        return get_instagram_session_status()
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/open")
def lab_open(payload: dict[str, Any]) -> dict[str, Any]:
    account_id = str(payload.get("account_id") or "").strip()
    if not account_id:
        raise HTTPException(status_code=400, detail="account_id_required")
    _preflight_account_session(account_id)
    extraction_config_id = str(payload.get("extraction_config_id") or "").strip()
    if extraction_config_id:
        try:
            config = get_extraction_config(UUID(extraction_config_id))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="extraction_config_id_invalid") from exc
        if config is None:
            raise HTTPException(status_code=404, detail="Instagram extraction config not found")
        requested_mode = str(payload.get("extraction_mode") or "generic")
        if config.extraction_mode != requested_mode:
            raise HTTPException(status_code=400, detail="Extraction config mode mismatch")
        payload = {
            **payload,
            "extraction_profile": _build_extraction_profile_payload(config),
        }
    try:
        return post_instagram_session_action("/session/open", payload)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/refresh")
def lab_refresh() -> dict[str, Any]:
    try:
        return post_instagram_session_action("/session/refresh")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/next-table")
def lab_next_table() -> dict[str, Any]:
    try:
        return post_instagram_session_action("/session/next-table")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/prev-table")
def lab_prev_table() -> dict[str, Any]:
    try:
        return post_instagram_session_action("/session/prev-table")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/find-next-buttons")
def lab_find_next_buttons() -> dict[str, Any]:
    try:
        return post_instagram_session_action("/session/find-next-buttons")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/set-next-button")
def lab_set_next_button(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return post_instagram_session_action("/session/set-next-button", payload)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/click-next")
def lab_click_next() -> dict[str, Any]:
    try:
        return post_instagram_session_action("/session/click-next")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/scroll-once")
def lab_scroll_once(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return post_instagram_session_action("/session/scroll-once", payload)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/close")
def lab_close() -> dict[str, Any]:
    try:
        return post_instagram_session_action("/session/close")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/set-extraction-mode")
def lab_set_extraction_mode(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return post_instagram_session_action("/session/set-extraction-mode", payload)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/account/select")
def lab_select_account(payload: dict[str, Any]) -> dict[str, Any]:
    storage_state_path = str(payload.get("storage_state_path") or "").strip()
    if not storage_state_path:
        raise HTTPException(status_code=400, detail="storage_state_path_required")
    try:
        return select_instagram_account(storage_state_path)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/login/start")
def lab_auth_login_start() -> dict[str, Any]:
    try:
        return post_instagram_auth_action("/auth/login/start")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/auth/login/status")
def lab_auth_login_status() -> dict[str, Any]:
    try:
        return get_instagram_auth_status("/auth/login/status")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/login/save")
def lab_auth_login_save() -> dict[str, Any]:
    try:
        return post_instagram_auth_action("/auth/login/save")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/login/cancel")
def lab_auth_login_cancel() -> dict[str, Any]:
    try:
        return post_instagram_auth_action("/auth/login/cancel")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/auth/session/check")
def lab_auth_session_check() -> dict[str, Any]:
    try:
        return get_instagram_auth_status("/auth/session/check")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auth/logout")
def lab_auth_logout() -> dict[str, Any]:
    try:
        return post_instagram_auth_action("/auth/logout")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
