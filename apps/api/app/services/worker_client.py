import json
from typing import Any
from urllib import error, request

from app.config import settings


class WorkerClientError(Exception):
    pass


def _request_json(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    endpoint = f"{settings.instagram_worker_url.rstrip('/')}{path}"
    body = None
    headers: dict[str, str] = {}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = request.Request(
        endpoint,
        data=body,
        headers=headers,
        method=method,
    )
    try:
        with request.urlopen(req, timeout=120) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise WorkerClientError(
            f"Worker returned HTTP {exc.code}: {detail or exc.reason}"
        ) from exc
    except error.URLError as exc:
        raise WorkerClientError(f"Worker unreachable: {exc.reason}") from exc


def execute_instagram_job(payload: dict[str, Any]) -> dict[str, Any]:
    return _request_json("POST", "/jobs/execute", payload)


def get_instagram_session_status() -> dict[str, Any]:
    return _request_json("GET", "/session/status")


def post_instagram_session_action(path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return _request_json("POST", path, payload)


def get_instagram_auth_status(path: str) -> dict[str, Any]:
    return _request_json("GET", path)


def post_instagram_auth_action(path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return _request_json("POST", path, payload)


def select_instagram_account(storage_state_path: str) -> dict[str, Any]:
    return _request_json(
        "POST",
        "/account/select",
        {"storage_state_path": storage_state_path},
    )
