import json
import socket
from typing import Any
from urllib import error, request

from app.config import settings
from app.features.shared.platforms import PlatformName
from app.services.platform_registry import get_worker_url


class WorkerClientError(Exception):
    pass


def _request_json(
    platform: PlatformName,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        endpoint = f"{get_worker_url(platform).rstrip('/')}{path}"
    except ValueError as exc:
        raise WorkerClientError(str(exc)) from exc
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
        with request.urlopen(req, timeout=settings.worker_request_timeout_seconds) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise WorkerClientError(
            f"Worker returned HTTP {exc.code}: {detail or exc.reason}"
        ) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise WorkerClientError(
            f"Worker request timed out after {settings.worker_request_timeout_seconds} seconds"
        ) from exc
    except error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise WorkerClientError(
                f"Worker request timed out after {settings.worker_request_timeout_seconds} seconds"
            ) from exc
        raise WorkerClientError(f"Worker unreachable: {exc.reason}") from exc


def execute_platform_job(platform: PlatformName, payload: dict[str, Any]) -> dict[str, Any]:
    return _request_json(platform, "POST", "/jobs/execute", payload)


def get_platform_session_status(platform: PlatformName) -> dict[str, Any]:
    return _request_json(platform, "GET", "/session/status")


def post_platform_session_action(
    platform: PlatformName,
    path: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _request_json(platform, "POST", path, payload)


def get_platform_auth_status(platform: PlatformName, path: str) -> dict[str, Any]:
    return _request_json(platform, "GET", path)


def post_platform_auth_action(
    platform: PlatformName,
    path: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _request_json(platform, "POST", path, payload)


def select_platform_account(platform: PlatformName, storage_state_path: str) -> dict[str, Any]:
    return _request_json(
        platform,
        "POST",
        "/account/select",
        {"storage_state_path": storage_state_path},
    )


def execute_instagram_job(payload: dict[str, Any]) -> dict[str, Any]:
    return execute_platform_job("instagram", payload)


def get_instagram_session_status() -> dict[str, Any]:
    return get_platform_session_status("instagram")


def post_instagram_session_action(path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return post_platform_session_action("instagram", path, payload)


def get_instagram_auth_status(path: str) -> dict[str, Any]:
    return get_platform_auth_status("instagram", path)


def post_instagram_auth_action(path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return post_platform_auth_action("instagram", path, payload)


def select_instagram_account(storage_state_path: str) -> dict[str, Any]:
    return select_platform_account("instagram", storage_state_path)
