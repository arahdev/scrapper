from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from app.config import settings
from app.features.portal.audit import detector, repository
from app.features.portal.audit.models import PortalAuditEvent, PortalAuditSettings, PortalSecurityEvent

logger = logging.getLogger(__name__)


def record_portal_audit_event(event: PortalAuditEvent) -> None:
    if not settings.portal_audit_enabled:
        return

    try:
        repository.insert_audit_event(event)
        for security_event in detector.detect_security_events(event, _audit_settings()):
            repository.insert_security_event(security_event)
            _log_security_event(security_event)
    except Exception:
        logger.exception(
            "Portal audit logging failed",
            extra={
                "event": "portal_audit_logging_failed",
                "user_id": event.user_id,
                "endpoint": event.endpoint,
                "request_id": event.request_id,
            },
        )


def cleanup_old_portal_audit_records(*, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(days=settings.portal_audit_retention_days)
    return repository.delete_audit_records_before(cutoff)


def record_portal_rate_limit_security_event(event: PortalSecurityEvent) -> None:
    if not settings.portal_audit_enabled:
        return

    try:
        repository.insert_security_event(event)
        _log_security_event(event)
    except Exception:
        logger.exception(
            "Portal rate limit security event logging failed",
            extra={
                "event": "portal_rate_limit_security_event_logging_failed",
                "user_id": event.user_id,
                "endpoint": event.endpoint,
            },
        )


def record_portal_query_limit_security_event(event: PortalSecurityEvent) -> None:
    if not settings.portal_audit_enabled:
        return

    try:
        repository.insert_security_event(event)
        _log_security_event(event)
    except Exception:
        logger.exception(
            "Portal query limit security event logging failed",
            extra={
                "event": "portal_query_limit_security_event_logging_failed",
                "user_id": event.user_id,
                "endpoint": event.endpoint,
            },
        )


def _audit_settings() -> PortalAuditSettings:
    return PortalAuditSettings(
        pagination_threshold=settings.portal_audit_pagination_threshold,
        window_minutes=settings.portal_audit_window_minutes,
        resource_enumeration_threshold=settings.portal_audit_resource_enumeration_threshold,
        expensive_request_threshold=settings.portal_audit_expensive_request_threshold,
        expensive_distinct_resource_threshold=settings.portal_audit_expensive_distinct_resource_threshold,
        history_threshold_ratio=settings.portal_audit_history_threshold_ratio,
        history_request_threshold=settings.portal_audit_history_request_threshold,
        max_history_range_days=settings.portal_audit_max_history_range_days,
    )


def _log_security_event(event: PortalSecurityEvent) -> None:
    logger.warning(
        "portal_security_event",
        extra={
            "event_type": event.event_type,
            "severity": event.severity,
            "user_id": event.user_id,
            "ip": event.client_ip,
            "endpoint": event.endpoint,
            "request_count": event.request_count,
            "window_start": event.window_start.isoformat(),
            "window_end": event.window_end.isoformat(),
            "metadata": event.metadata,
        },
    )
