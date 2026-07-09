from typing import Any

from fastapi import APIRouter, HTTPException

from app.contracts import AuthSessionImportRequest
from app.auth_runtime import AUTH_RUNTIME

router = APIRouter(tags=["auth"])


@router.post("/auth/login/start")
def auth_login_start() -> dict[str, Any]:
    try:
        return AUTH_RUNTIME.start_login()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/auth/login/status")
def auth_login_status() -> dict[str, Any]:
    try:
        return AUTH_RUNTIME.get_login_status()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/auth/login/save")
def auth_login_save() -> dict[str, Any]:
    try:
        return AUTH_RUNTIME.save_login_session()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/auth/login/cancel")
def auth_login_cancel() -> dict[str, Any]:
    return AUTH_RUNTIME.cancel_login()


@router.get("/auth/session/check")
def auth_session_check() -> dict[str, Any]:
    try:
        return AUTH_RUNTIME.check_saved_session()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/auth/session/import")
def auth_session_import(payload: AuthSessionImportRequest) -> dict[str, Any]:
    try:
        return AUTH_RUNTIME.import_session(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/auth/logout")
def auth_logout() -> dict[str, Any]:
    return AUTH_RUNTIME.logout()
