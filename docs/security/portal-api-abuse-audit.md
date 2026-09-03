# Portal API Abuse Audit

Portal API audit logging records observability data for `/portal/*` requests so developers can detect scraping, resource enumeration, repeated expensive requests, and repeated large historical queries. This stage is detection-only: it records and logs suspicious events, but it does not block, ban, log out, or change user permissions.

## Recorded Fields

Audit events are persisted in `portal_api_audit_logs` with:

- `timestamp`, `user_id`, `client_ip`, `method`, `endpoint`, `path`
- `response_status`, `duration_ms`, `result_count`
- `resource_type`, `resource_id`
- `page`, `page_size`
- `date_from`, `date_to`, `requested_range_days`
- `platform`, `topic`, `region`, `include_history`
- `query_params_json`, `user_agent`, `request_id`

`endpoint` stores the normalized FastAPI route template, such as `/portal/issues/{issue_id}`, while `path` keeps the requested path. This lets detection group detail requests without treating every resource id as a different endpoint.

## Excluded Fields

The audit logger does not persist request or response bodies, access tokens, refresh tokens, `Authorization`, cookies, passwords, session values, or arbitrary headers. Query parameters are captured through an allowlist only. `search` is truncated before storage.

Client IP is taken from the ASGI client address. The logger does not trust `X-Forwarded-For`; if the deployment later requires proxy-aware IP extraction, add it only behind an explicit trusted-proxy configuration.

## Detection Rules

Suspicious events are stored in `portal_security_events` and emitted as structured warning logs with message `portal_security_event`.

- `PORTAL_PAGINATION_SCRAPING`: same user and endpoint request many consecutive pages within the configured window.
- `PORTAL_RESOURCE_ENUMERATION`: same user and endpoint request many distinct resource ids within the configured window. Numeric sequential ids are included as metadata when present, but UUID-style ids are still covered by distinct-id volume.
- `PORTAL_EXPENSIVE_ENDPOINT_ABUSE`: repeated access to expensive portal endpoints such as `comment-analysis`, `comments`, `audience`, `geographic`, or `wordcloud`, either for the same resource or many resources in a short window.
- `PORTAL_MAX_HISTORY_ABUSE`: repeated queries whose requested date range is near the configured maximum historical range.
- `PORTAL_RATE_LIMIT_EXCEEDED`: portal rate limiter returned HTTP 429. This event is created by the limiter integration, not by scanning audit history.
- `PORTAL_QUERY_LIMIT_EXCEEDED`: hard query limit rejected an oversized `page_size`, generic `limit`, `subtopic_limit`, or `issue_limit`.
- `PORTAL_DATE_RANGE_EXCEEDED`: hard query limit rejected a date range over the configured maximum.
- `PORTAL_DEEP_PAGINATION_REJECTED`: hard query limit rejected page-based pagination whose computed offset exceeded the configured maximum.

## Rate Limit Security Event

When `/portal/*` rate limiting blocks a request, the generic request audit still records the request with `response_status=429`. In addition, `portal_security_events` receives a semantic detection event:

```text
event_type=PORTAL_RATE_LIMIT_EXCEEDED
severity=medium
endpoint=/portal/contents/{content_id}/comment-analysis
request_count=11
metadata_json.rate_limit_scope=USER_ENDPOINT
metadata_json.limit=10
metadata_json.window_seconds=60
metadata_json.current_count=11
```

`rate_limit_scope` can be:

- `USER_ENDPOINT`: primary quota for one user and one normalized endpoint.
- `GLOBAL_IP`: secondary high-ceiling guard for one client IP across portal requests.

The event metadata may also include `request_id`, `method`, `resource_id`, and `user_agent` when already available on the request. Sensitive headers, cookies, tokens, request bodies, and response bodies are not stored in this metadata.

Dedicated rate-limit security events are deduplicated in Redis for the limiter window. The target is one security event per limiter bucket per window, while the generic request audit can still contain each individual 429 request. If security event persistence fails, the 429 response is still returned to the client and the failure is logged best-effort. This event is detection-only and does not auto-ban, disable, or log out users.

## Hard Query Limit Security Events

When `/portal/*` hard query validation rejects a request, the generic request audit records the request with `response_status=422`. The query-limit guard also creates a dedicated security event when the authenticated portal user is known:

```text
event_type=PORTAL_QUERY_LIMIT_EXCEEDED
severity=medium
endpoint=/portal/contents
request_count=1
metadata_json.violation_type=QUERY_LIMIT_EXCEEDED
metadata_json.requested_value=1000000
metadata_json.allowed_value=100
```

The same path emits `PORTAL_DATE_RANGE_EXCEEDED` for ranges above `PORTAL_MAX_DATE_RANGE_DAYS` and `PORTAL_DEEP_PAGINATION_REJECTED` for offsets above `PORTAL_MAX_OFFSET`. Metadata is limited to safe operational fields and does not include sensitive query parameters, auth headers, cookies, tokens, or request bodies. Persistence failures are logged best-effort and do not change the client rejection response.

## Configuration

Environment variables:

```text
PORTAL_AUDIT_ENABLED=true
PORTAL_AUDIT_PAGINATION_THRESHOLD=50
PORTAL_AUDIT_WINDOW_MINUTES=10
PORTAL_AUDIT_RESOURCE_ENUMERATION_THRESHOLD=50
PORTAL_AUDIT_EXPENSIVE_REQUEST_THRESHOLD=20
PORTAL_AUDIT_EXPENSIVE_DISTINCT_RESOURCE_THRESHOLD=15
PORTAL_AUDIT_HISTORY_THRESHOLD_RATIO=0.9
PORTAL_AUDIT_HISTORY_REQUEST_THRESHOLD=10
PORTAL_AUDIT_MAX_HISTORY_RANGE_DAYS=90
PORTAL_AUDIT_RETENTION_DAYS=30
```

## Retention

The Celery Beat task `app.tasks.portal_audit.cleanup_old_portal_audit_records` runs daily and deletes audit logs and security events older than `PORTAL_AUDIT_RETENTION_DAYS`.

## Investigation Queries

Recent suspicious events:

```sql
select event_type, severity, user_id, client_ip, endpoint, detected_at, request_count, metadata_json
from portal_security_events
order by detected_at desc
limit 50;
```

Investigate one user:

```sql
select timestamp, client_ip, method, endpoint, response_status, page, resource_type, resource_id, requested_range_days
from portal_api_audit_logs
where user_id = '00000000-0000-0000-0000-000000000000'
order by timestamp desc
limit 200;
```

High-volume endpoints:

```sql
select endpoint, count(*) as request_count, count(distinct user_id) as users
from portal_api_audit_logs
where timestamp >= now() - interval '1 hour'
group by endpoint
order by request_count desc;
```

## Performance Notes

The middleware attaches audit persistence as a Starlette background task so the portal response path does not wait on audit inserts during normal responses. Failures are best-effort and logged without failing the API response. Result counts are inferred from the in-memory data object passed to `success_response()` for portal requests; the middleware does not deserialize or copy large response bodies to compute counts.
