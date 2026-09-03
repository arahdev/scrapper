# Portal List/Aggregation Date Policy

Portal list and aggregation endpoints enforce date ranges on the server. Frontend filters may narrow the range, but they are not a security or query-policy boundary and cannot expand the request beyond the backend maximum.

## Policy

| Area | Default range | Maximum range |
| --- | --- | --- |
| Overview | 7 days | 90 days |
| Contents listing and high-engagement content listing | 7 days | 90 days |
| Conversation listing | 7 days | 90 days |
| Geographic summaries, regions, points, and region lists | 7 days | 90 days |
| Issue list | 7 days | 90 days |

Missing date filters do not mean all-history access for portal list or aggregation APIs. The backend resolves an effective `date_from` and `date_to` before calling repositories for these endpoints.

## Date Semantics

- If both dates are missing, the API uses the current UTC date and the previous 6 days, for 7 inclusive calendar days.
- If only `date_from` is provided, `date_to` defaults to the current UTC date.
- If only `date_to` is provided, `date_from` defaults to the previous 6 days ending at `date_to`.
- Requests where `date_from > date_to` are rejected with HTTP 422.
- Requests above 90 inclusive days are rejected with HTTP 422.
- Future dates follow the existing analytics convention and are not rejected solely because they are in the future.

## Detail Endpoints

Direct-ID issue and content detail endpoints intentionally keep full-history access for authenticated portal users under the current product policy:

- `/portal/issues/{issue_id}`
- `/portal/issues/{issue_id}/contents`
- `/portal/issues/{issue_id}/comments`
- `/portal/issues/{issue_id}/audience`
- `/portal/issues/{issue_id}/geographic`
- `/portal/contents/{content_id}`
- `/portal/contents/{content_id}/comments`
- `/portal/contents/{content_id}/comment-analysis`

Frontend date filters are not authorization controls for these resources. If the product later requires per-user, tenant, or resource-level scoping, that should be enforced as backend authorization rather than inferred from list filters.
