from __future__ import annotations

from typing import Any

from app.clients.worker_client import get_platform_auth_status, post_platform_auth_action
from app.schemas.platforms import PlatformName

from .helpers import LabPayload


def run_auth_action(
    path: str,
    *,
    platform: PlatformName = "instagram",
    payload: dict[str, Any] | None = None,
) -> LabPayload:
    return post_platform_auth_action(platform, path, payload)


def get_auth_status(platform: PlatformName = "instagram", path: str = "/auth/session/check") -> LabPayload:
    return get_platform_auth_status(platform, path)
