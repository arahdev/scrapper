from __future__ import annotations

from datetime import timedelta

from app.features.portal.audit.models import PortalAuditEvent, PortalAuditSettings, PortalSecurityEvent
from app.features.portal.audit import repository

EXPENSIVE_ENDPOINT_KEYWORDS = (
    "comment-analysis",
    "comments",
    "audience",
    "geographic",
    "wordcloud",
)


def detect_security_events(event: PortalAuditEvent, settings: PortalAuditSettings) -> list[PortalSecurityEvent]:
    if not event.user_id:
        return []

    detections: list[PortalSecurityEvent] = []
    window_start = event.timestamp - timedelta(minutes=settings.window_minutes)
    window_end = event.timestamp

    if event.page is not None:
        pages = repository.list_recent_pages(user_id=event.user_id, endpoint=event.endpoint, since=window_start)
        consecutive_pages = _longest_consecutive_run(set(pages))
        if consecutive_pages >= settings.pagination_threshold:
            detections.append(
                PortalSecurityEvent(
                    event_type="PORTAL_PAGINATION_SCRAPING",
                    severity="medium",
                    user_id=event.user_id,
                    client_ip=event.client_ip,
                    endpoint=event.endpoint,
                    detected_at=event.timestamp,
                    window_start=window_start,
                    window_end=window_end,
                    request_count=len(pages),
                    metadata={
                        "window_minutes": settings.window_minutes,
                        "threshold": settings.pagination_threshold,
                        "distinct_pages": len(set(pages)),
                        "longest_consecutive_pages": consecutive_pages,
                    },
                )
            )

    if event.resource_id is not None:
        resource_summary = repository.summarize_recent_resources(
            user_id=event.user_id,
            endpoint=event.endpoint,
            since=window_start,
        )
        if resource_summary["distinct_resource_count"] >= settings.resource_enumeration_threshold:
            numeric_run = _longest_consecutive_run(set(resource_summary["numeric_ids"]))
            detections.append(
                PortalSecurityEvent(
                    event_type="PORTAL_RESOURCE_ENUMERATION",
                    severity="high",
                    user_id=event.user_id,
                    client_ip=event.client_ip,
                    endpoint=event.endpoint,
                    detected_at=event.timestamp,
                    window_start=window_start,
                    window_end=window_end,
                    request_count=resource_summary["request_count"],
                    metadata={
                        "window_minutes": settings.window_minutes,
                        "threshold": settings.resource_enumeration_threshold,
                        "distinct_resource_ids": resource_summary["distinct_resource_count"],
                        "longest_numeric_sequence": numeric_run,
                    },
                )
            )

    if _is_expensive_endpoint(event.endpoint):
        same_resource = repository.count_recent_expensive_requests(
            user_id=event.user_id,
            endpoint=event.endpoint,
            resource_id=event.resource_id,
            since=window_start,
        )
        all_resources = repository.count_recent_expensive_requests(
            user_id=event.user_id,
            endpoint=event.endpoint,
            resource_id=None,
            since=window_start,
        )
        if (
            same_resource["request_count"] >= settings.expensive_request_threshold
            or all_resources["distinct_resource_count"] >= settings.expensive_distinct_resource_threshold
        ):
            detections.append(
                PortalSecurityEvent(
                    event_type="PORTAL_EXPENSIVE_ENDPOINT_ABUSE",
                    severity="medium",
                    user_id=event.user_id,
                    client_ip=event.client_ip,
                    endpoint=event.endpoint,
                    detected_at=event.timestamp,
                    window_start=window_start,
                    window_end=window_end,
                    request_count=max(same_resource["request_count"], all_resources["request_count"]),
                    metadata={
                        "window_minutes": settings.window_minutes,
                        "same_resource_request_threshold": settings.expensive_request_threshold,
                        "distinct_resource_threshold": settings.expensive_distinct_resource_threshold,
                        "same_resource_request_count": same_resource["request_count"],
                        "distinct_resource_count": all_resources["distinct_resource_count"],
                        "resource_id": event.resource_id,
                    },
                )
            )

    if (
        event.requested_range_days is not None
        and event.requested_range_days >= settings.large_history_min_days
    ):
        request_count = repository.count_recent_large_history_requests(
            user_id=event.user_id,
            endpoint=event.endpoint,
            since=window_start,
            min_range_days=settings.large_history_min_days,
        )
        if request_count >= settings.history_request_threshold:
            detections.append(
                PortalSecurityEvent(
                    event_type="PORTAL_MAX_HISTORY_ABUSE",
                    severity="medium",
                    user_id=event.user_id,
                    client_ip=event.client_ip,
                    endpoint=event.endpoint,
                    detected_at=event.timestamp,
                    window_start=window_start,
                    window_end=window_end,
                    request_count=request_count,
                    metadata={
                        "window_minutes": settings.window_minutes,
                        "max_history_range_days": settings.max_history_range_days,
                        "threshold_ratio": settings.history_threshold_ratio,
                        "large_history_min_days": settings.large_history_min_days,
                        "requested_range_days": event.requested_range_days,
                    },
                )
            )

    return detections


def _is_expensive_endpoint(endpoint: str) -> bool:
    normalized = endpoint.lower()
    return any(keyword in normalized for keyword in EXPENSIVE_ENDPOINT_KEYWORDS)


def _longest_consecutive_run(values: set[int]) -> int:
    longest = 0
    for value in values:
        if value - 1 in values:
            continue
        current = value
        length = 1
        while current + 1 in values:
            current += 1
            length += 1
        longest = max(longest, length)
    return longest
