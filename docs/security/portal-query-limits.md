# Portal API Hard Query Limits

Hard query limits protect authenticated `/portal/*` endpoints from one request asking for too much data. This is separate from rate limiting: rate limiting controls request frequency, while hard query limits control request size, history range, and pagination depth.

## Current Policy

| Control | Limit |
| --- | --- |
| General `page_size` | `PORTAL_MAX_PAGE_SIZE=100` |
| General `limit`, `subtopic_limit`, `issue_limit` | `PORTAL_MAX_LIMIT=100` |
| Default date range when omitted | `PORTAL_DEFAULT_DATE_RANGE_DAYS=7` |
| Maximum date range | `PORTAL_MAX_DATE_RANGE_DAYS=90` |
| Geographic points | `PORTAL_MAX_GEOGRAPHIC_POINTS=2000` |
| Comments page size | `PORTAL_MAX_COMMENTS_PER_PAGE=100` |
| Comment analysis / wordcloud / clustering input | `PORTAL_MAX_COMMENT_ANALYSIS_ITEMS=1000` |
| Page-based pagination offset | `PORTAL_MAX_OFFSET=10000` |

Requests that exceed these limits are rejected with HTTP `422` using the standard API error envelope. Values are rejected rather than silently clamped so API clients can fix invalid requests.

## Endpoint Audit Summary

| Endpoint | Current limit | Missing protection found | Action |
| --- | --- | --- | --- |
| `/portal/overview` | Date policy already defaults to 7 days and caps at 90 days | None | Reused existing shared date policy with config values |
| `/portal/topics`, `/portal/topics/{topic}` | `page_size <= 100`, subtopic/issue limits guarded | Deep offset guard was missing | Added centralized dependency guard |
| `/portal/issues` | Previously allowed `page_size` and `limit` up to 500 | Limit too high and deep offset guard missing | Reduced to config-backed 100 and added centralized guard |
| `/portal/issues/{issue_id}` family | Date policy and small page limits already present | Deep offset guard missing for paged comments/audience | Added centralized guard; kept stricter `page_size <= 50` where existing |
| `/portal/conversations` | `page_size <= 100`, date policy through analytics service | Deep offset guard missing | Added centralized guard |
| `/portal/contents` | `page_size <= 100`, date policy already present | Deep offset guard missing | Added centralized guard |
| `/portal/contents/{content_id}/comments` | `page_size <= 100` | Deep offset guard missing | Added comments-specific centralized guard |
| `/portal/contents/{content_id}/comment-analysis` | Authenticated endpoint, no public page size | Raw comment inputs could be unbounded | Added SQL-level source limits for wordcloud and clustering inputs |
| `/portal/contents/{content_id}/comment-wordcloud.svg` | Authenticated endpoint, no public page size | Wordcloud could read all comments | Added SQL-level source limit |
| `/portal/geo/*` | Summary and region endpoints use date policy; points endpoint applies SQL `LIMIT` | Deep offset guard missing for paged region lists | Added centralized guard; kept geo points max at 2000 |

## Enforcement

`require_portal_user` now calls `enforce_portal_query_limits()` after authentication and active-user validation, before rate limiting and before endpoint service code runs. The guard inspects raw query parameters for:

- `page_size`
- `limit`, `subtopic_limit`, `issue_limit`
- `date_from`, `date_to`, `start_date`, `end_date`, `published_from`, `published_to`, `from_date`, `to_date`
- page-based offset from `(page - 1) * page_size`

The guard uses FastAPI route templates for normalized endpoints, for example `/portal/contents/{content_id}/comments`, so resource ids do not bypass endpoint-level policy.

## Database-Level Protections

List and geographic endpoints already pass bounded `LIMIT` and `OFFSET` values to repository/service calls. Comment analytics now also limits source rows before processing:

- `get_content_comment_analysis(..., word_cloud_source_limit=1000)`
- `get_content_comment_word_cloud(..., source_limit=1000)`
- `list_comment_clustering_candidates(..., limit=1000)`
- `get_cached_comment_cluster_result(..., point_limit=1000)`

Aggregate comment counts still count the full dataset for the content item because those queries return small aggregate rows, not raw comment collections.

## Audit Logging

Hard-limit violations create dedicated `portal_security_events` when user context is available:

- `PORTAL_QUERY_LIMIT_EXCEEDED`
- `PORTAL_DATE_RANGE_EXCEEDED`
- `PORTAL_DEEP_PAGINATION_REJECTED`

Metadata is intentionally limited to safe operational fields: user id, client IP, endpoint, normalized endpoint, path, violation type, requested value, allowed value, method, request id, user agent, and detected timestamp. Tokens, cookies, authorization headers, request bodies, and response bodies are not stored.

Generic portal request audit still records rejected requests with `response_status=422`. If dedicated security-event persistence fails, the client still receives the intended `422` response.

## Known Limitation

Invalid date formats can be rejected by FastAPI validation before custom hard-limit logic has parsed them on strongly typed endpoints. These still return validation errors and can be visible through generic portal audit when middleware has enough context, but they may not always create a dedicated hard-limit security event.
