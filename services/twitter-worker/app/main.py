from typing import Any

from fastapi import FastAPI, HTTPException

from app.config import settings

app = FastAPI(title="Twitter Worker", version="0.1.0")


def _not_implemented() -> None:
    raise HTTPException(
        status_code=501,
        detail="Twitter/X worker belum diimplementasikan pada tahap ini.",
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
    }


@app.get("/session/status")
def session_status() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/open")
def session_open() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/refresh")
def session_refresh() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/next-table")
def session_next_table() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/prev-table")
def session_prev_table() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/find-next-buttons")
def session_find_next_buttons() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/set-next-button")
def session_set_next_button() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/click-next")
def session_click_next() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/scroll-once")
def session_scroll_once() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/close")
def session_close() -> dict[str, Any]:
    _not_implemented()


@app.post("/account/select")
def account_select() -> dict[str, Any]:
    _not_implemented()


@app.post("/session/set-extraction-mode")
def session_set_extraction_mode() -> dict[str, Any]:
    _not_implemented()


@app.post("/jobs/execute")
def execute_job() -> dict[str, Any]:
    _not_implemented()


@app.post("/auth/login/start")
def auth_login_start() -> dict[str, Any]:
    _not_implemented()


@app.get("/auth/login/status")
def auth_login_status() -> dict[str, Any]:
    _not_implemented()


@app.post("/auth/login/save")
def auth_login_save() -> dict[str, Any]:
    _not_implemented()


@app.post("/auth/login/cancel")
def auth_login_cancel() -> dict[str, Any]:
    _not_implemented()


@app.get("/auth/session/check")
def auth_session_check() -> dict[str, Any]:
    _not_implemented()


@app.post("/auth/logout")
def auth_logout() -> dict[str, Any]:
    _not_implemented()
