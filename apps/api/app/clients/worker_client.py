import json
import socket
from contextvars import ContextVar
from typing import Any
from urllib.parse import urlparse
from urllib import error, request

from app.config import settings
from app.features.shared.platforms import PlatformName
from app.features.pipeline.schemas import WorkerPoolSessionStatus
from app.services.platform_registry import get_worker_url, list_worker_urls


class WorkerClientError(Exception):
    pass


_worker_url_override: ContextVar[str | None] = ContextVar("worker_url_override", default=None)


def _request_json_to_endpoint(
    endpoint: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    endpoint = f"{endpoint.rstrip('/')}{path}"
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


def _request_json(
    platform: PlatformName,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        endpoint = get_worker_url(platform)
    except ValueError as exc:
        raise WorkerClientError(str(exc)) from exc
    return _request_json_to_endpoint(endpoint, method, path, payload)


def _get_worker_session_status_by_url(endpoint: str) -> dict[str, Any]:
    return _request_json_to_endpoint(endpoint, "GET", "/session/status")


def _select_worker_account_by_url(endpoint: str, storage_state_path: str) -> dict[str, Any]:
    return _request_json_to_endpoint(
        endpoint,
        "POST",
        "/account/select",
        {"storage_state_path": storage_state_path},
    )


def _pick_job_worker_url(platform: PlatformName) -> str:
    override_url = _worker_url_override.get()
    if override_url:
        return override_url
    worker_urls = list_worker_urls(platform)
    best_url = worker_urls[0]
    best_rank: tuple[int, int] | None = None

    for worker_url in worker_urls:
        try:
            status = _get_worker_session_status_by_url(worker_url)
        except WorkerClientError:
            continue
        worker_busy = bool(status.get("worker_busy"))
        queue_depth = int(status.get("worker_queue_depth") or 0)
        rank = (1 if worker_busy else 0, queue_depth)
        if best_rank is None or rank < best_rank:
            best_rank = rank
            best_url = worker_url
            if rank == (0, 0):
                break

    return best_url


def assign_platform_job_workers(platform: PlatformName, job_count: int) -> list[str | None]:
    if job_count <= 0:
        return []

    worker_urls = list_worker_urls(platform)
    if not worker_urls:
        return [None] * job_count

    candidates: list[dict[str, Any]] = []
    for index, worker_url in enumerate(worker_urls):
        try:
            status = _get_worker_session_status_by_url(worker_url)
            queue_depth = int(status.get("worker_queue_depth") or 0)
            worker_busy = bool(status.get("worker_busy"))
            rank = (1 if worker_busy else 0, queue_depth, index)
            candidates.append(
                {
                    "worker_url": worker_url,
                    "queue_depth": queue_depth,
                    "busy": worker_busy,
                    "rank": rank,
                }
            )
        except WorkerClientError:
            candidates.append(
                {
                    "worker_url": worker_url,
                    "queue_depth": 999999,
                    "busy": True,
                    "rank": (2, 999999, index),
                }
            )

    assignments: list[str | None] = []
    for _ in range(job_count):
        candidates.sort(key=lambda item: item["rank"])
        selected = candidates[0]
        assignments.append(str(selected["worker_url"]))
        selected["queue_depth"] = int(selected["queue_depth"]) + 1
        selected["busy"] = True
        selected["rank"] = (1, int(selected["queue_depth"]), worker_urls.index(str(selected["worker_url"])))

    return assignments


def _worker_label(worker_url: str, status: dict[str, Any] | None = None) -> str:
    worker_name = str((status or {}).get("worker_name") or "").strip()
    if worker_name:
        return worker_name
    parsed = urlparse(worker_url)
    return parsed.netloc or worker_url


def describe_worker_endpoint(worker_url: str) -> str:
    try:
        status = _get_worker_session_status_by_url(worker_url)
    except WorkerClientError:
        return _worker_label(worker_url)
    return _worker_label(worker_url, status)


def pick_platform_job_worker(platform: PlatformName) -> tuple[str, str]:
    worker_url = _pick_job_worker_url(platform)
    try:
        status = _get_worker_session_status_by_url(worker_url)
    except WorkerClientError:
        return worker_url, _worker_label(worker_url)
    return worker_url, _worker_label(worker_url, status)


def set_worker_url_override(worker_url: str):
    return _worker_url_override.set(worker_url)


def reset_worker_url_override(token) -> None:
    _worker_url_override.reset(token)


def execute_platform_job(
    platform: PlatformName,
    payload: dict[str, Any],
    *,
    storage_state_path: str | None = None,
    worker_url: str | None = None,
) -> dict[str, Any]:
    worker_url = worker_url or _pick_job_worker_url(platform)
    if storage_state_path:
        _select_worker_account_by_url(worker_url, storage_state_path)
    return _request_json_to_endpoint(worker_url, "POST", "/jobs/execute", payload)


def get_platform_session_status(platform: PlatformName) -> dict[str, Any]:
    return _request_json(platform, "GET", "/session/status")


def list_platform_session_statuses(platform: PlatformName) -> list[WorkerPoolSessionStatus]:
    items: list[WorkerPoolSessionStatus] = []
    for worker_url in list_worker_urls(platform):
        try:
            status = dict(_get_worker_session_status_by_url(worker_url))
            worker_name = str(status.pop("worker_name", "") or "").strip() or None
            items.append(
                WorkerPoolSessionStatus(
                    worker_url=worker_url,
                    worker_name=worker_name,
                    available=True,
                    error=None,
                    **status,
                )
            )
        except WorkerClientError as exc:
            items.append(
                WorkerPoolSessionStatus(
                    worker_url=worker_url,
                    worker_name=None,
                    available=False,
                    error=str(exc),
                )
            )
    return items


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
