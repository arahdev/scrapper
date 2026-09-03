from __future__ import annotations

from datetime import datetime
from typing import Any

from psycopg.types.json import Jsonb

from app.db import db_connection
from app.features.portal.audit.models import PortalAuditEvent, PortalSecurityEvent


def insert_audit_event(event: PortalAuditEvent) -> int:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into portal_api_audit_logs (
                    timestamp, user_id, client_ip, method, endpoint, path,
                    response_status, duration_ms, result_count, resource_type,
                    resource_id, page, page_size, date_from, date_to,
                    requested_range_days, platform, topic, region, include_history,
                    query_params_json, user_agent, request_id
                ) values (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s
                )
                returning id
                """,
                (
                    event.timestamp,
                    event.user_id,
                    event.client_ip,
                    event.method,
                    event.endpoint,
                    event.path,
                    event.response_status,
                    event.duration_ms,
                    event.result_count,
                    event.resource_type,
                    event.resource_id,
                    event.page,
                    event.page_size,
                    event.date_from,
                    event.date_to,
                    event.requested_range_days,
                    event.platform,
                    event.topic,
                    event.region,
                    event.include_history,
                    Jsonb(event.query_params),
                    event.user_agent,
                    event.request_id,
                ),
            )
            row = cursor.fetchone()
        connection.commit()
    return int(row[0])


def insert_security_event(event: PortalSecurityEvent) -> int:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into portal_security_events (
                    event_type, severity, user_id, client_ip, endpoint,
                    detected_at, window_start, window_end, request_count,
                    metadata_json
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                returning id
                """,
                (
                    event.event_type,
                    event.severity,
                    event.user_id,
                    event.client_ip,
                    event.endpoint,
                    event.detected_at,
                    event.window_start,
                    event.window_end,
                    event.request_count,
                    Jsonb(event.metadata),
                ),
            )
            row = cursor.fetchone()
        connection.commit()
    return int(row[0])


def list_recent_pages(*, user_id: str, endpoint: str, since: datetime) -> list[int]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select page
                from portal_api_audit_logs
                where user_id = %s
                  and endpoint = %s
                  and timestamp >= %s
                  and page is not null
                order by page asc
                """,
                (user_id, endpoint, since),
            )
            rows = cursor.fetchall()
    return [int(row[0]) for row in rows]


def summarize_recent_resources(*, user_id: str, endpoint: str, since: datetime) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select resource_id
                from portal_api_audit_logs
                where user_id = %s
                  and endpoint = %s
                  and timestamp >= %s
                  and resource_id is not null
                """,
                (user_id, endpoint, since),
            )
            rows = cursor.fetchall()

    resource_ids = [str(row[0]) for row in rows if row[0] is not None]
    distinct_resource_ids = sorted(set(resource_ids))
    numeric_ids = [int(resource_id) for resource_id in distinct_resource_ids if resource_id.isdigit()]
    return {
        "request_count": len(resource_ids),
        "distinct_resource_count": len(distinct_resource_ids),
        "numeric_ids": numeric_ids,
    }


def count_recent_expensive_requests(
    *,
    user_id: str,
    endpoint: str,
    resource_id: str | None,
    since: datetime,
) -> dict[str, int]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select count(*), count(distinct resource_id)
                from portal_api_audit_logs
                where user_id = %s
                  and endpoint = %s
                  and timestamp >= %s
                  and (%s::text is null or resource_id = %s::text)
                """,
                (user_id, endpoint, since, resource_id, resource_id),
            )
            row = cursor.fetchone()
    return {
        "request_count": int(row[0] or 0),
        "distinct_resource_count": int(row[1] or 0),
    }


def count_recent_large_history_requests(
    *,
    user_id: str,
    endpoint: str,
    since: datetime,
    min_range_days: int,
) -> int:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select count(*)
                from portal_api_audit_logs
                where user_id = %s
                  and endpoint = %s
                  and timestamp >= %s
                  and requested_range_days >= %s
                """,
                (user_id, endpoint, since, min_range_days),
            )
            row = cursor.fetchone()
    return int(row[0] or 0)


def delete_audit_records_before(cutoff: datetime) -> dict[str, int]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                delete from portal_api_audit_logs
                where timestamp < %s
                """,
                (cutoff,),
            )
            audit_deleted = cursor.rowcount
            cursor.execute(
                """
                delete from portal_security_events
                where detected_at < %s
                """,
                (cutoff,),
            )
            security_deleted = cursor.rowcount
        connection.commit()
    return {
        "audit_logs_deleted": int(audit_deleted or 0),
        "security_events_deleted": int(security_deleted or 0),
    }
