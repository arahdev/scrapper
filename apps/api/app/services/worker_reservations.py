from __future__ import annotations

from typing import Any

from redis import Redis

from app.clients.worker_client import WorkerClientError, _get_worker_session_status_by_url, _worker_label
from app.config import settings
from app.features.shared.platforms import PlatformName
from app.services.platform_registry import list_worker_urls


_redis_client: Redis | None = None


def _redis() -> Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


def _reservation_map_key(platform: PlatformName) -> str:
    return f"{settings.redis_key_prefix}worker-reservations:{platform}"


def _reservation_count_key(platform: PlatformName) -> str:
    return f"{settings.redis_key_prefix}worker-reservation-counts:{platform}"


def _reservation_lock_key(platform: PlatformName) -> str:
    return f"{settings.redis_key_prefix}worker-reservation-lock:{platform}"


def claim_worker_reservation(
    platform: PlatformName,
    reservation_key: str,
) -> tuple[str, str]:
    redis_client = _redis()
    lock = redis_client.lock(_reservation_lock_key(platform), timeout=30, blocking_timeout=10)
    with lock:
        existing_worker_url = redis_client.hget(_reservation_map_key(platform), reservation_key)
        if existing_worker_url:
            return existing_worker_url, describe_reserved_worker(existing_worker_url)

        worker_urls = list_worker_urls(platform)
        if not worker_urls:
            raise WorkerClientError(f"No worker URLs configured for platform={platform}")

        candidates: list[dict[str, Any]] = []
        for index, worker_url in enumerate(worker_urls):
            reservation_count = int(redis_client.hget(_reservation_count_key(platform), worker_url) or 0)
            try:
                status = _get_worker_session_status_by_url(worker_url)
                queue_depth = int(status.get("worker_queue_depth") or 0)
                worker_busy = bool(status.get("worker_busy"))
                label = _worker_label(worker_url, status)
                rank = (reservation_count + queue_depth + (1 if worker_busy else 0), reservation_count, index)
            except WorkerClientError:
                label = _worker_label(worker_url)
                rank = (999999, 999999, index)
            candidates.append(
                {
                    "worker_url": worker_url,
                    "label": label,
                    "reservation_count": reservation_count,
                    "rank": rank,
                }
            )

        candidates.sort(key=lambda item: item["rank"])
        selected = candidates[0]
        worker_url = str(selected["worker_url"])
        worker_label = str(selected["label"])

        pipe = redis_client.pipeline()
        pipe.hset(_reservation_map_key(platform), reservation_key, worker_url)
        pipe.hincrby(_reservation_count_key(platform), worker_url, 1)
        pipe.execute()
        return worker_url, worker_label


def release_worker_reservation(platform: PlatformName, reservation_key: str) -> None:
    redis_client = _redis()
    lock = redis_client.lock(_reservation_lock_key(platform), timeout=30, blocking_timeout=10)
    with lock:
        worker_url = redis_client.hget(_reservation_map_key(platform), reservation_key)
        if not worker_url:
            return
        pipe = redis_client.pipeline()
        pipe.hdel(_reservation_map_key(platform), reservation_key)
        pipe.hincrby(_reservation_count_key(platform), worker_url, -1)
        pipe.execute()
        remaining = int(redis_client.hget(_reservation_count_key(platform), worker_url) or 0)
        if remaining <= 0:
            redis_client.hdel(_reservation_count_key(platform), worker_url)


def describe_reserved_worker(worker_url: str) -> str:
    try:
        status = _get_worker_session_status_by_url(worker_url)
    except WorkerClientError:
        return _worker_label(worker_url)
    return _worker_label(worker_url, status)
