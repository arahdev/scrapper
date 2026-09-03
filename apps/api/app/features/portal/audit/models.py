from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal


SecurityEventType = Literal[
    "PORTAL_PAGINATION_SCRAPING",
    "PORTAL_RESOURCE_ENUMERATION",
    "PORTAL_EXPENSIVE_ENDPOINT_ABUSE",
    "PORTAL_MAX_HISTORY_ABUSE",
    "PORTAL_RATE_LIMIT_EXCEEDED",
    "PORTAL_QUERY_LIMIT_EXCEEDED",
    "PORTAL_DATE_RANGE_EXCEEDED",
    "PORTAL_DEEP_PAGINATION_REJECTED",
]


@dataclass(frozen=True)
class PortalAuditSettings:
    pagination_threshold: int
    window_minutes: int
    resource_enumeration_threshold: int
    expensive_request_threshold: int
    expensive_distinct_resource_threshold: int
    history_threshold_ratio: float
    history_request_threshold: int
    max_history_range_days: int

    @property
    def large_history_min_days(self) -> int:
        return max(1, int(self.max_history_range_days * self.history_threshold_ratio))


@dataclass(frozen=True)
class PortalAuditEvent:
    timestamp: datetime
    user_id: str | None
    client_ip: str | None
    method: str
    endpoint: str
    path: str
    response_status: int
    duration_ms: int
    result_count: int | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    page: int | None = None
    page_size: int | None = None
    date_from: str | None = None
    date_to: str | None = None
    requested_range_days: int | None = None
    platform: str | None = None
    topic: str | None = None
    region: str | None = None
    include_history: bool | None = None
    query_params: dict[str, Any] = field(default_factory=dict)
    user_agent: str | None = None
    request_id: str | None = None


@dataclass(frozen=True)
class PortalSecurityEvent:
    event_type: SecurityEventType
    severity: str
    user_id: str | None
    client_ip: str | None
    endpoint: str
    detected_at: datetime
    window_start: datetime
    window_end: datetime
    request_count: int
    metadata: dict[str, Any] = field(default_factory=dict)
