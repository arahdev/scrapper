import threading
from typing import Any

from fastapi import APIRouter, HTTPException

from app.auth_runtime import AUTH_RUNTIME
from app.session_runtime import SESSION
from app.services.auto_scroll import run_auto_scroll_loop

router = APIRouter(tags=["session"])
AUTO_SCROLL_STOP_EVENT = threading.Event()


@router.get("/session/status")
def session_status() -> dict[str, Any]:
    return SESSION.status()


@router.post("/session/open")
def session_open(payload: dict[str, Any]) -> dict[str, Any]:
    url = str(payload.get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="url_required")
    headless = bool(payload.get("headless", True))
    extraction_mode = str(payload.get("extraction_mode") or "comment")
    extraction_profile = payload.get("extraction_profile")
    try:
        return SESSION.open(
            url,
            headless=headless,
            extraction_mode=extraction_mode,
            extraction_profile=extraction_profile,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/browser/start")
def session_browser_start(payload: dict[str, Any]) -> dict[str, Any]:
    headless = bool(payload.get("headless", True))
    try:
        return SESSION.start_browser(headless=headless)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/browser/restart")
def session_browser_restart(payload: dict[str, Any]) -> dict[str, Any]:
    headless = bool(payload.get("headless", True))
    try:
        return SESSION.restart_browser(headless=headless)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/browser/stop")
def session_browser_stop() -> dict[str, Any]:
    SESSION.close()
    return SESSION.status()


@router.post("/session/refresh")
def session_refresh(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        return SESSION.refresh(scroll_into_view=bool((payload or {}).get("scroll_into_view", True)))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/next-table")
def session_next_table() -> dict[str, Any]:
    try:
        return SESSION.next_candidate()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/prev-table")
def session_prev_table() -> dict[str, Any]:
    try:
        return SESSION.previous_candidate()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/find-next-buttons")
def session_find_next_buttons() -> dict[str, Any]:
    try:
        return SESSION.find_next_buttons()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/set-next-button")
def session_set_next_button(payload: dict[str, Any]) -> dict[str, Any]:
    selector = str(payload.get("selector") or "").strip()
    try:
        return SESSION.set_next_button(selector)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/click-next")
def session_click_next() -> dict[str, Any]:
    try:
        return SESSION.click_next()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/scroll-once")
def session_scroll_once(payload: dict[str, Any]) -> dict[str, Any]:
    min_delay = payload.get("min_delay", 1)
    max_delay = payload.get("max_delay", 2)
    try:
        return SESSION.scroll_once(min_delay=min_delay, max_delay=max_delay)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/scroll-auto")
def session_scroll_auto(payload: dict[str, Any]) -> dict[str, Any]:
    min_delay = payload.get("min_delay", 1)
    max_delay = payload.get("max_delay", 2)
    max_scroll = payload.get("max_scroll", 50)
    stop_after_no_new_items = payload.get("stop_after_no_new_items", 5)
    max_posts = payload.get("max_posts")
    try:
        initial_preview = SESSION.preview(scroll_into_view=False)
        AUTO_SCROLL_STOP_EVENT.clear()
        return run_auto_scroll_loop(
            initial_preview,
            {
                "min_delay": min_delay,
                "max_delay": max_delay,
                "max_scroll": max_scroll,
                "stop_after_no_new_items": stop_after_no_new_items,
                "max_posts": max_posts,
            },
            extraction_mode=str(initial_preview.get("extraction_mode") or "comment"),
            should_stop=AUTO_SCROLL_STOP_EVENT.is_set,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/scroll-auto/stop")
def session_scroll_auto_stop() -> dict[str, Any]:
    AUTO_SCROLL_STOP_EVENT.set()
    return {"stopped": True}


@router.post("/session/close")
def session_close() -> dict[str, bool]:
    SESSION.close()
    return {"closed": True}


@router.post("/account/select")
def account_select(payload: dict[str, Any]) -> dict[str, Any]:
    storage_state_path = str(payload.get("storage_state_path") or "").strip()
    if not storage_state_path:
        raise HTTPException(status_code=400, detail="storage_state_path_required")
    return {
        "selected": True,
        "storage_state_path": storage_state_path,
        "session": SESSION.set_storage_state_path(storage_state_path),
        "auth": AUTH_RUNTIME.set_storage_state_path(storage_state_path),
    }


@router.post("/session/set-extraction-mode")
def session_set_extraction_mode(payload: dict[str, Any]) -> dict[str, Any]:
    extraction_mode = str(payload.get("extraction_mode") or "comment")
    try:
        return SESSION.set_extraction_mode(extraction_mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/session/set-extraction-profile")
def session_set_extraction_profile(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return SESSION.set_extraction_profile(payload.get("extraction_profile"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
