from typing import Any

from fastapi import FastAPI, HTTPException

from app.auth_runtime import AUTH_RUNTIME
from app.config import settings
from app.contracts import ScrapeJob, WorkerExecutionResult
from app.session_runtime import SESSION

app = FastAPI(title="Instagram Worker", version="0.1.0")


def _run_comment_scroll_loop(
    initial_preview: dict[str, Any],
    execution_options: dict[str, Any] | None,
) -> dict[str, Any]:
    options = execution_options or {}
    if not options.get("auto_scroll_comments"):
        return initial_preview

    max_scroll = max(0, int(options.get("max_scroll") or 0))
    stop_after_no_new_items = max(1, int(options.get("stop_after_no_new_items") or 3))
    target_comment_count = options.get("target_comment_count")
    if target_comment_count is not None:
        target_comment_count = max(0, int(target_comment_count))
    min_delay = max(0.0, float(options.get("min_delay") or 0.75))
    max_delay = max(min_delay, float(options.get("max_delay") or 1.5))

    preview = initial_preview
    current_count = int(preview.get("extracted_row_count") or 0)
    no_new_streak = 0
    stop_reason = "max_scroll_reached"

    if target_comment_count == 0:
        preview["scroll_plan"] = {
            "enabled": True,
            "performed_scrolls": 0,
            "target_comment_count": 0,
            "stop_reason": "comment_count_zero",
        }
        return preview

    for attempt in range(max_scroll):
        if target_comment_count is not None and current_count >= target_comment_count:
            stop_reason = "target_comment_count_reached"
            break

        preview = SESSION.scroll_once(min_delay=min_delay, max_delay=max_delay)
        next_count = int(preview.get("extracted_row_count") or 0)
        if next_count > current_count:
            no_new_streak = 0
        else:
            no_new_streak += 1
        current_count = max(current_count, next_count)

        if target_comment_count is not None and current_count >= target_comment_count:
            stop_reason = "target_comment_count_reached"
            break
        if no_new_streak >= stop_after_no_new_items:
            stop_reason = "stop_after_no_new_items"
            break
        if bool((preview.get("scroll") or {}).get("reached_end")):
            stop_reason = "reached_end"
            break
    else:
        attempt = max_scroll - 1 if max_scroll > 0 else -1

    preview["scroll_plan"] = {
        "enabled": True,
        "performed_scrolls": max(0, attempt + 1),
        "target_comment_count": target_comment_count,
        "stop_after_no_new_items": stop_after_no_new_items,
        "max_scroll": max_scroll,
        "stop_reason": stop_reason,
    }
    return preview


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
    }


@app.get("/session/status")
def session_status() -> dict[str, Any]:
    return SESSION.status()


@app.post("/session/open")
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


@app.post("/session/browser/start")
def session_browser_start(payload: dict[str, Any]) -> dict[str, Any]:
    headless = bool(payload.get("headless", True))
    try:
        return SESSION.start_browser(headless=headless)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/browser/restart")
def session_browser_restart(payload: dict[str, Any]) -> dict[str, Any]:
    headless = bool(payload.get("headless", True))
    try:
        return SESSION.restart_browser(headless=headless)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/browser/stop")
def session_browser_stop() -> dict[str, Any]:
    SESSION.close()
    return SESSION.status()


@app.post("/session/refresh")
def session_refresh() -> dict[str, Any]:
    try:
        return SESSION.refresh()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/next-table")
def session_next_table() -> dict[str, Any]:
    try:
        return SESSION.next_candidate()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/prev-table")
def session_prev_table() -> dict[str, Any]:
    try:
        return SESSION.previous_candidate()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/find-next-buttons")
def session_find_next_buttons() -> dict[str, Any]:
    try:
        return SESSION.find_next_buttons()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/set-next-button")
def session_set_next_button(payload: dict[str, Any]) -> dict[str, Any]:
    selector = str(payload.get("selector") or "").strip()
    try:
        return SESSION.set_next_button(selector)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/click-next")
def session_click_next() -> dict[str, Any]:
    try:
        return SESSION.click_next()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/scroll-once")
def session_scroll_once(payload: dict[str, Any]) -> dict[str, Any]:
    min_delay = payload.get("min_delay", 1)
    max_delay = payload.get("max_delay", 2)
    try:
        return SESSION.scroll_once(min_delay=min_delay, max_delay=max_delay)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/close")
def session_close() -> dict[str, bool]:
    SESSION.close()
    return {"closed": True}


@app.post("/account/select")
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


@app.post("/session/set-extraction-mode")
def session_set_extraction_mode(payload: dict[str, Any]) -> dict[str, Any]:
    extraction_mode = str(payload.get("extraction_mode") or "comment")
    try:
        return SESSION.set_extraction_mode(extraction_mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session/set-extraction-profile")
def session_set_extraction_profile(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return SESSION.set_extraction_profile(payload.get("extraction_profile"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/jobs/execute", response_model=WorkerExecutionResult)
def execute_job(job: ScrapeJob) -> WorkerExecutionResult:
    try:
        preview = SESSION.open(
            str(job.target_url),
            headless=True,
            extraction_mode=job.extraction_mode,
            extraction_profile=job.extraction_profile,
        )
        if job.extraction_mode == "comment":
            preview = _run_comment_scroll_loop(preview, job.execution_options)
        return WorkerExecutionResult(
            job_id=job.job_id,
            status="succeeded",
            result=preview,
        )
    except Exception as exc:
        return WorkerExecutionResult(
            job_id=job.job_id,
            status="failed",
            error=str(exc),
        )


@app.post("/auth/login/start")
def auth_login_start() -> dict[str, Any]:
    try:
        return AUTH_RUNTIME.start_login()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/auth/login/status")
def auth_login_status() -> dict[str, Any]:
    try:
        return AUTH_RUNTIME.get_login_status()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/auth/login/save")
def auth_login_save() -> dict[str, Any]:
    try:
        return AUTH_RUNTIME.save_login_session()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/auth/login/cancel")
def auth_login_cancel() -> dict[str, Any]:
    return AUTH_RUNTIME.cancel_login()


@app.get("/auth/session/check")
def auth_session_check() -> dict[str, Any]:
    try:
        return AUTH_RUNTIME.check_saved_session()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/auth/logout")
def auth_logout() -> dict[str, Any]:
    return AUTH_RUNTIME.logout()
