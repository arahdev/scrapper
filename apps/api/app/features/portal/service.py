from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from app.config import settings
from app.features.analytics import (
    comment_service as comment_analytics_service,
    engagement_service as engagement_analytics_service,
    geo_service as geo_analytics_service,
    issue_service as issue_analytics_service,
    repository as analytics_repository,
    service as analytics_service,
)
from app.features.analytics.schemas import (
    AnalyticsQuery,
    CommentAnalyticsSummary,
    GeoGrowthMetric,
    IssueGrowthMetric,
    TimeSeriesGranularity,
)
from app.features.comment_enrichment import service as comment_enrichment_service
from app.features.content_management import service as content_management_service
from app.features.content_management.schemas import SocialContentManagementFilters
from app.features.geo_intelligence import service as geo_service
from app.features.geo_intelligence.schemas import GeoRegionLevel
from app.features.issue_detection import service as issue_service
from app.features.portal.schemas import (
    PortalContentCommentResponse,
    PortalContentCommentAnalysisResponse,
    PortalContentDetail,
    PortalContentItem,
    PortalContentListResponse,
    PortalCountMetric,
    PortalGeoGrowthResponse,
    PortalGeoRegionDetailResponse,
    PortalGeoRegionIssuesResponse,
    PortalGeoRegionItem,
    PortalGeoRegionsResponse,
    PortalGeoSummary,
    PortalGrowthMetric,
    PortalHighEngagementContentsResponse,
    PortalIssueContentItem,
    PortalIssueContentsResponse,
    PortalIssueConversationResponse,
    PortalIssueCommentsResponse,
    PortalIssueDetailResponse,
    PortalIssueGeographicResponse,
    PortalIssueListItem,
    PortalIssueListResponse,
    PortalOverviewResponse,
    PortalQuery,
    PortalRepresentativeComment,
    PortalTopicDetailResponse,
    PortalTopicListResponse,
)
from app.features.shared.date_policy import EffectiveDateRange, resolve_effective_date_range
from app.features.shared.privacy import mask_username, mask_username_fields

NO_GEO_GROWTH_REASON = "Belum ada data wilayah pada periode pembanding yang dipilih."
NO_ISSUE_GROWTH_REASON = "Growth historis issue tersedia melalui endpoint growth khusus."


def get_overview(query: PortalQuery) -> PortalOverviewResponse:
    effective_query, effective_range = _query_with_effective_dates(query)
    analytics_query = _analytics_query(effective_query)
    analytics_filters = analytics_service.resolve_filters(analytics_query)
    analytics = analytics_service.get_overview(analytics_query)
    platform = _selected_platform(query.platform, _filter_value(analytics.get("filters"), "platform"))
    issue_rows = issue_service.list_issue_summaries(
        platform=platform,
        assignment_version=settings.issue_detection_assignment_version,
        limit=60,
        date_from=effective_range.date_from,
        date_to=effective_range.date_to,
    )
    trending_rows = issue_service.list_issue_summaries(
        platform=platform,
        assignment_version=settings.issue_detection_assignment_version,
        limit=4,
        date_from=effective_range.date_from,
        date_to=effective_range.date_to,
    )
    issues = [_issue_payload(row) for row in issue_rows]
    geo_summary = get_geo_summary(effective_query)
    geo_regions = list_geo_regions(effective_query, level="province", limit=60).items
    comment_stats = comment_enrichment_service.get_comment_enrichment_statistics(platform)
    high_engagement = _high_engagement_payload(
        engagement_analytics_service.get_top_contents(
            filters=analytics_filters,
            limit=8,
            sort="engagement",
        )
    )
    most_discussed = _high_engagement_payload(
        engagement_analytics_service.get_top_contents(
            filters=analytics_filters,
            limit=8,
            sort="comments",
        )
    )
    top_topics = analytics_service.get_top_topics(analytics_query, limit=8)
    return PortalOverviewResponse(
        **analytics,
        issues=issues,
        emerging_issues=[
            _issue_payload(row)
            for row in issue_service.select_recent_issue_summaries(issue_rows, limit=8)
        ],
        top_issues=[
            _issue_payload(row)
            for row in issue_service.select_top_issue_summaries(issue_rows, limit=8)
        ],
        trending_issues=[_issue_payload(row) for row in trending_rows],
        top_topics=top_topics["items"],
        high_engagement_contents=high_engagement,
        most_discussed_contents=most_discussed,
        comment_coverage=comment_stats.summary,
        geo_summary=geo_summary,
        geo_regions=geo_regions,
        unavailable_metrics=[],
    )


def get_analytics_breakdown(
    query: PortalQuery,
    *,
    dimension: str,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    analytics_query = _analytics_query(query)
    if dimension == "topics":
        return analytics_service.get_topics(analytics_query, page=page, page_size=page_size)
    if dimension == "entities":
        return analytics_service.get_entities(analytics_query, page=page, page_size=page_size)
    if dimension == "locations":
        return analytics_service.get_locations(analytics_query, page=page, page_size=page_size)
    raise HTTPException(status_code=404, detail="Dimensi analytics portal tidak ditemukan.")


def get_analytics_sources(query: PortalQuery, *, page: int, page_size: int) -> dict[str, Any]:
    return analytics_service.get_sources(_analytics_query(query), page=page, page_size=page_size)


def get_analytics_engagement(query: PortalQuery, *, granularity: TimeSeriesGranularity = "day") -> dict[str, Any]:
    return analytics_service.get_engagement(_analytics_query(query), granularity=granularity)


def get_topics(query: PortalQuery, *, limit: int = 8) -> PortalTopicListResponse:
    payload = analytics_service.get_top_topics(_analytics_query(query), limit=limit)
    return PortalTopicListResponse(**payload)


def get_topic_detail(
    query: PortalQuery,
    *,
    topic: str,
    subtopic_limit: int = 8,
    issue_limit: int = 8,
) -> PortalTopicDetailResponse:
    topic_query = query.model_copy(update={"topic": topic})
    payload = analytics_service.get_topic_detail(
        _analytics_query(topic_query),
        topic=topic,
        subtopic_limit=subtopic_limit,
    )
    filters = analytics_service.resolve_filters(_analytics_query(topic_query))
    issues = issue_service.list_issue_summaries(
        platform=_selected_platform(topic_query.platform, filters.platform),
        assignment_version=settings.issue_detection_assignment_version,
        limit=issue_limit,
        sort="most_engaged",
        date_from=filters.date_from,
        date_to=filters.date_to,
        primary_topic=topic,
    )
    return PortalTopicDetailResponse(
        **payload,
        issues=[_issue_payload(row) for row in issues],
    )


def list_issues(
    *,
    query: PortalQuery | None = None,
    platform: str = "instagram",
    limit: int = 100,
    page: int = 1,
    page_size: int | None = None,
    status: str | None = None,
    rapid_growth: bool | None = None,
    sort: str = "recommended",
    include_history: bool = False,
) -> PortalIssueListResponse:
    resolved_platform = platform
    date_from = None
    date_to = None
    primary_topic = None
    search = None
    if query is not None:
        filters = analytics_service.resolve_filters(_analytics_query(query))
        resolved_platform = _selected_platform(query.platform, filters.platform)
        date_from = filters.date_from
        date_to = filters.date_to
        primary_topic = filters.topic
        search = filters.search

    rows = issue_service.list_issue_summaries(
        platform=resolved_platform,
        assignment_version=settings.issue_detection_assignment_version,
        limit=limit,
        page=page,
        page_size=page_size,
        sort=sort,
        include_history=include_history,
        status=status,
        rapid_growth=rapid_growth,
        date_from=date_from,
        date_to=date_to,
        primary_topic=primary_topic,
        search=search,
    )
    normalized_page_size = max(1, min(page_size if page_size is not None else limit, 500))
    should_count_total = page_size is not None or page > 1
    totals = (
        issue_service.count_issue_summaries(
            platform=resolved_platform,
            assignment_version=settings.issue_detection_assignment_version,
            page_size=normalized_page_size,
            include_history=include_history,
            status=status,
            rapid_growth=rapid_growth,
            date_from=date_from,
            date_to=date_to,
            primary_topic=primary_topic,
            search=search,
        )
        if should_count_total
        else {
            "total_items": len(rows),
            "total_pages": 1 if rows else 0,
        }
    )
    return PortalIssueListResponse(
        items=[_issue_payload(row) for row in rows],
        page=max(1, page),
        page_size=normalized_page_size,
        total_items=totals["total_items"],
        total_pages=totals["total_pages"],
    )


def get_issue(*, issue_id: int, platform: str = "instagram") -> PortalIssueDetailResponse:
    try:
        detail = issue_service.get_issue_detail_with_cluster_view(
            issue_id=issue_id,
            platform=platform,
            assignment_version=settings.issue_detection_assignment_version,
        )
    except issue_service.SocialIssueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    conversation = comment_analytics_service.get_issue_comments(issue_id=issue_id, platform=platform)
    issue = _issue_payload(detail)
    contents = [_issue_content_payload(item) for item in detail.get("contents", [])]
    return PortalIssueDetailResponse(
        **issue.model_dump(),
        contents=contents,
        analyzed_comment_count=_count_metric(conversation.analyzed_comment_count),
        conversation=_issue_conversation_payload(conversation),
    )


def get_issue_contents(*, issue_id: int, platform: str = "instagram") -> PortalIssueContentsResponse:
    try:
        detail = issue_service.get_issue_detail_with_cluster_view(
            issue_id=issue_id,
            platform=platform,
            assignment_version=settings.issue_detection_assignment_version,
        )
    except issue_service.SocialIssueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    contents = [_issue_content_payload(item) for item in detail.get("contents", [])]
    return PortalIssueContentsResponse(
        issue_id=issue_id,
        items=contents,
        total_items=len(contents),
    )


def get_issue_growth(*, issue_id: int, platform: str = "instagram") -> PortalGrowthMetric:
    _ensure_issue_exists(issue_id=issue_id, platform=platform)
    return _growth_payload(issue_analytics_service.get_issue_growth(issue_id=issue_id, platform=platform))


def get_issue_conversation(*, issue_id: int, platform: str = "instagram") -> PortalIssueConversationResponse:
    _ensure_issue_exists(issue_id=issue_id, platform=platform)
    return _issue_conversation_payload(comment_analytics_service.get_issue_comments(issue_id=issue_id, platform=platform))


def get_issue_audience(*, issue_id: int, platform: str = "instagram") -> PortalIssueConversationResponse:
    return get_issue_conversation(issue_id=issue_id, platform=platform)


def list_issue_analyzed_comments(
    *,
    issue_id: int,
    platform: str = "instagram",
    page: int = 1,
    page_size: int = 20,
) -> PortalIssueCommentsResponse:
    _ensure_issue_exists(issue_id=issue_id, platform=platform)
    comments = analytics_repository.list_issue_analyzed_comments(
        issue_id=issue_id,
        platform=platform,
        assignment_version=settings.issue_detection_assignment_version,
        page=page,
        page_size=page_size,
    )
    return PortalIssueCommentsResponse(
        available=True,
        status="available",
        issue_id=issue_id,
        page=comments["page"],
        page_size=comments["page_size"],
        total_items=comments["total_items"],
        total_pages=comments["total_pages"],
        items=[_representative_comment_payload(item) for item in comments["items"]],
    )


def get_issue_geographic(*, issue_id: int, platform: str = "instagram") -> PortalIssueGeographicResponse:
    try:
        detail = issue_service.get_issue_detail_with_cluster_view(
            issue_id=issue_id,
            platform=platform,
            assignment_version=settings.issue_detection_assignment_version,
        )
    except issue_service.SocialIssueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    payload = analytics_repository.get_issue_geographic_analytics(
        issue_id=issue_id,
        platform=platform,
        assignment_version=settings.issue_detection_assignment_version,
    )
    issue = _issue_payload(detail)
    return _issue_geographic_payload(
        issue_id=issue_id,
        primary_location=issue.primary_location or issue.location,
        payload=payload,
    )


def get_issue_comment_word_cloud_svg(*, issue_id: int, platform: str = "instagram") -> str | None:
    _ensure_issue_exists(issue_id=issue_id, platform=platform)
    try:
        return comment_analytics_service.get_issue_comment_word_cloud_svg(issue_id=issue_id, platform=platform)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def list_contents(
    *,
    platform: str = "instagram",
    page: int = 1,
    page_size: int = 20,
    published_from: Any = None,
    published_to: Any = None,
    should_enrich: bool | None = None,
    skip_reason: str | None = None,
    primary_topic: str | None = None,
    subtopic: str | None = None,
    main_entity: str | None = None,
    location: str | None = None,
    keyword: str | None = None,
    author_username: str | None = None,
) -> PortalContentListResponse:
    effective_range = resolve_effective_date_range(
        date_from=published_from,
        date_to=published_to,
        default_days=settings.portal_default_date_range_days,
        max_days=settings.portal_max_date_range_days,
    )
    response = content_management_service.list_social_contents(
        SocialContentManagementFilters(
            platform=platform,
            published_from=effective_range.date_from,
            published_to=effective_range.date_to,
            should_enrich=should_enrich,
            skip_reason=skip_reason,
            primary_topic=primary_topic,
            subtopic=subtopic,
            main_entity=main_entity,
            location=location,
            keyword=keyword,
            author_username=author_username,
        ),
        page=page,
        page_size=page_size,
    )
    return PortalContentListResponse(
        items=[PortalContentItem(**_content_item_payload(item)) for item in response.items],
        page=response.page,
        page_size=response.page_size,
        total_items=response.total_items,
        total_pages=response.total_pages,
    )


def get_content(*, content_id: int, platform: str = "instagram") -> PortalContentDetail:
    try:
        detail = content_management_service.get_social_content_detail(
            content_id,
            SocialContentManagementFilters(platform=platform),
        )
    except content_management_service.SocialContentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return PortalContentDetail(**_content_detail_payload(detail))


def get_content_comments(
    *,
    content_id: int,
    platform: str = "instagram",
    page: int = 1,
    page_size: int = 20,
    cluster_label: int | None = None,
) -> PortalContentCommentResponse:
    get_content(content_id=content_id, platform=platform)
    comments = content_management_service.list_social_content_comments(
        content_id,
        SocialContentManagementFilters(platform=platform),
        page=page,
        page_size=page_size,
        cluster_label=cluster_label,
    )
    return _content_comments_payload(
        comment_analytics_service.get_content_comments(content_id=content_id, platform=platform),
        comments=comments,
    )


def get_content_comment_analysis(*, content_id: int, platform: str = "instagram") -> PortalContentCommentAnalysisResponse:
    try:
        analysis = content_management_service.get_social_content_comment_analysis(
            content_id,
            SocialContentManagementFilters(platform=platform),
        )
    except content_management_service.SocialContentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return PortalContentCommentAnalysisResponse(**mask_username_fields(analysis.model_dump()))


def get_content_comment_word_cloud_svg(*, content_id: int, platform: str = "instagram") -> str | None:
    try:
        return content_management_service.get_social_content_comment_word_cloud_svg(
            content_id,
            SocialContentManagementFilters(platform=platform),
        )
    except content_management_service.SocialContentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def get_high_engagement_contents(
    *,
    platform: str = "instagram",
    published_from: Any = None,
    published_to: Any = None,
    page_size: int = 8,
) -> PortalHighEngagementContentsResponse:
    effective_range = resolve_effective_date_range(
        date_from=published_from,
        date_to=published_to,
        default_days=settings.portal_default_date_range_days,
        max_days=settings.portal_max_date_range_days,
    )
    return _high_engagement_payload(
        engagement_analytics_service.get_top_contents(
            filters=analytics_service.resolve_filters(
                AnalyticsQuery(
                    date_from=effective_range.date_from,
                    date_to=effective_range.date_to,
                    platform=platform,
                )
            ),
            limit=page_size,
            sort="engagement",
        )
    )


def get_geo_summary(query: PortalQuery) -> PortalGeoSummary:
    filters = _geo_filters(query)
    summary = geo_service.get_summary(filters)
    fastest_growth = geo_analytics_service.get_fastest_growing_region(
        filters=_geo_analytics_filters(query),
        level="province",
    )
    top_province = _geo_region_payloads(
        query,
        level="province",
        rows=[summary["top_province"]] if summary.get("top_province") else [],
    )
    top_regency = _geo_region_payloads(
        query,
        level="regency",
        rows=[summary["top_regency"]] if summary.get("top_regency") else [],
    )
    return PortalGeoSummary(
        filters=summary["filters"],
        total_geocoded_content=summary.get("total_geocoded_content", 0),
        matched=summary.get("matched", 0),
        partial_match=summary.get("partial_match", 0),
        ambiguous=summary.get("ambiguous", 0),
        region_count=summary.get("region_count", 0),
        issue_count=summary.get("issue_count", 0),
        top_province=top_province[0] if top_province else None,
        top_regency=top_regency[0] if top_regency else None,
        fastest_growing_region=_growth_payload(fastest_growth)
        if fastest_growth is not None
        else PortalGrowthMetric(reason=NO_GEO_GROWTH_REASON),
    )


def list_geo_regions(
    query: PortalQuery,
    *,
    level: GeoRegionLevel = "province",
    limit: int = 50,
    parent_code: str | None = None,
    search: str | None = None,
) -> PortalGeoRegionsResponse:
    payload = geo_service.list_regions(
        _geo_filters(query),
        level=level,
        limit=limit,
        parent_code=parent_code,
        search=search,
    )
    return PortalGeoRegionsResponse(
        filters=payload["filters"],
        level=payload["level"],
        items=_geo_region_payloads(query, level=level, rows=payload["items"]),
    )


def get_geo_region(
    query: PortalQuery,
    *,
    level: GeoRegionLevel,
    region_code: str,
) -> PortalGeoRegionDetailResponse:
    regions = list_geo_regions(query, level=level, limit=100).items
    region = next((item for item in regions if item.region_code == region_code), None)
    if region is None:
        raise HTTPException(status_code=404, detail="Wilayah tidak ditemukan pada filter portal.")
    return PortalGeoRegionDetailResponse(**region.model_dump(), level=level)


def get_geo_region_issues(
    query: PortalQuery,
    *,
    level: GeoRegionLevel,
    region_code: str,
    page: int = 1,
    page_size: int = 100,
) -> PortalGeoRegionIssuesResponse:
    response = geo_analytics_service.list_region_issues(
        filters=_geo_analytics_filters(query),
        level=level,
        region_code=region_code,
        page=page,
        page_size=page_size,
    )
    issues = [_issue_payload(item) for item in response["items"]]
    return PortalGeoRegionIssuesResponse(
        level=level,
        region_code=region_code,
        items=issues,
        total_items=response["total_items"],
        page=response["page"],
        page_size=response["page_size"],
        total_pages=response["total_pages"],
    )


def get_geo_growth(query: PortalQuery) -> PortalGeoGrowthResponse:
    items = geo_analytics_service.list_region_growth(
        filters=_geo_analytics_filters(query),
        level="province",
        limit=50,
    )
    return PortalGeoGrowthResponse(
        available=bool(items),
        items=[_growth_payload(item) for item in items],
        reason=None if items else NO_GEO_GROWTH_REASON,
    )


def get_comment_coverage(*, platform: str = "instagram"):
    return comment_enrichment_service.get_comment_enrichment_statistics(platform)


def _analytics_query(query: PortalQuery) -> AnalyticsQuery:
    return AnalyticsQuery(
        date_from=query.date_from,
        date_to=query.date_to,
        platform=query.platform,
        topic=query.topic,
        entity=query.entity,
        location=query.location,
        search=query.search,
    )


def _query_with_effective_dates(query: PortalQuery) -> tuple[PortalQuery, EffectiveDateRange]:
    effective_range = resolve_effective_date_range(
        date_from=query.date_from,
        date_to=query.date_to,
        default_days=settings.portal_default_date_range_days,
        max_days=settings.portal_max_date_range_days,
    )
    return (
        query.model_copy(
            update={
                "date_from": effective_range.date_from,
                "date_to": effective_range.date_to,
            }
        ),
        effective_range,
    )


def _geo_filters(query: PortalQuery):
    effective_query, _ = _query_with_effective_dates(query)
    return geo_service.build_filters(
        start_date=effective_query.date_from,
        end_date=effective_query.date_to,
        platform=effective_query.platform,
        primary_topic=effective_query.topic,
        subtopic=None,
        issue_id=effective_query.issue_id,
    )


def _geo_analytics_filters(query: PortalQuery):
    effective_query, _ = _query_with_effective_dates(query)
    return geo_analytics_service.build_filters(
        start_date=effective_query.date_from,
        end_date=effective_query.date_to,
        platform=effective_query.platform,
        primary_topic=effective_query.topic,
        subtopic=None,
        issue_id=effective_query.issue_id,
    )


def list_geo_points(
    query: PortalQuery,
    *,
    limit: int = 500,
    north: float | None = None,
    south: float | None = None,
    east: float | None = None,
    west: float | None = None,
):
    return geo_service.list_points(
        _geo_filters(query),
        limit=limit,
        north=north,
        south=south,
        east=east,
        west=west,
    )


def list_geo_region_contents(
    query: PortalQuery,
    *,
    level: GeoRegionLevel,
    region_code: str,
    page: int,
    page_size: int,
):
    return geo_service.list_contents(
        _geo_filters(query),
        level=level,
        region_code=region_code,
        page=page,
        page_size=page_size,
    )


def _selected_platform(requested: str | None, analytics_filter_platform: str | None) -> str:
    return requested or analytics_filter_platform or "instagram"


def _filter_value(filters: Any, key: str) -> str | None:
    if isinstance(filters, dict):
        value = filters.get(key)
    else:
        value = getattr(filters, key, None)
    return str(value) if value else None


def _issue_payload(row: dict[str, Any], *, growth: IssueGrowthMetric | None = None) -> PortalIssueListItem:
    status = row.get("status") or "ACTIVE"
    first_seen = row.get("first_seen_at") or _now()
    last_seen = row.get("last_seen_at") or first_seen
    payload = {
        "id": row["id"],
        "issue_name": row.get("issue_name") or f"Issue #{row['id']}",
        "issue_scope": row.get("issue_scope") or "UNKNOWN",
        "primary_topic": row.get("primary_topic") or "Uncategorized",
        "subtopic": row.get("subtopic"),
        "status": status,
        "content_count": row.get("content_count") or 0,
        "first_seen_at": first_seen,
        "last_seen_at": last_seen,
        "event_type": row.get("event_type"),
        "main_entity": row.get("main_entity"),
        "related_entities": row.get("related_entities") or [],
        "location": row.get("location"),
        "primary_location": row.get("primary_location"),
        "locations": row.get("locations") or [],
        "event_date": row.get("event_date"),
        "event_start_date": row.get("event_start_date"),
        "event_end_date": row.get("event_end_date"),
        "canonical_event_summary": row.get("canonical_event_summary"),
        "member_count": row.get("member_count") or row.get("content_count") or 0,
        "merged_into_issue_id": row.get("merged_into_issue_id"),
        "growth_level": row.get("growth_level") or "STABLE",
        "growth_rate": row.get("growth_rate") or 0,
        "absolute_growth": row.get("absolute_growth") or 0,
        "current_window_count": row.get("current_window_count") or 0,
        "previous_window_count": row.get("previous_window_count") or 0,
        "priority_score": row.get("priority_score") or 0,
        "metrics_calculated_at": row.get("metrics_calculated_at"),
        "warning_signal": row.get("warning_signal") or (growth.warning_signal if growth else None),
        "growth": _growth_payload(growth) if growth else PortalGrowthMetric(reason=NO_ISSUE_GROWTH_REASON),
    }
    return PortalIssueListItem(**payload)


def _issue_content_payload(item: dict[str, Any]) -> PortalIssueContentItem:
    return PortalIssueContentItem(
        content_id=item["content_id"],
        author_username=mask_username(item.get("author_username")),
        caption=item.get("caption"),
        published_at=item.get("published_at"),
        content_url=item.get("content_url") or "",
        content_type=item.get("content_type"),
        media_type=item.get("media_type"),
        media_url=item.get("media_url"),
        issue_assignment_status=item.get("issue_assignment_status") or "ASSIGNED",
        assigned_at=item.get("assigned_at"),
        primary_topic=item.get("primary_topic"),
        subtopic=item.get("subtopic"),
        main_entity=item.get("main_entity"),
        main_event=item.get("main_event"),
        location=item.get("location"),
        event_date=item.get("event_date"),
    )


def _content_item_payload(item: Any) -> dict[str, Any]:
    row = item.model_dump() if hasattr(item, "model_dump") else dict(item)
    payload = {
        key: row.get(key)
        for key in (
            "id",
            "platform",
            "author_username",
            "caption",
            "published_at",
            "should_enrich",
            "skip_reason",
            "primary_topic",
            "subtopic",
            "main_entity",
            "main_event",
            "location",
            "event_date",
            "enrichment_status",
            "issue_id",
            "issue_name",
            "issue_scope",
            "issue_status",
            "issue_assignment_status",
            "engagement_score",
            "audience_reaction_available",
        )
    }
    payload["author_username"] = mask_username(payload.get("author_username"))
    return payload


def _content_detail_payload(detail: Any) -> dict[str, Any]:
    row = detail.model_dump() if hasattr(detail, "model_dump") else dict(detail)
    return _content_detail_payload_from_item(row)


def _content_detail_payload_from_item(row: dict[str, Any]) -> dict[str, Any]:
    payload = _content_item_payload(row)
    for key in (
        "content_url",
        "content_type",
        "media_type",
        "media_url",
        "like_count",
        "comment_count",
        "share_count",
        "view_count",
        "repost_count",
        "engagement_score",
        "audience_reaction_available",
        "processed_at",
    ):
        payload[key] = row.get(key)
    payload["content_url"] = payload["content_url"] or ""
    payload["audience_reaction_available"] = bool(payload.get("audience_reaction_available"))
    return payload


def _geo_region_payloads(
    query: PortalQuery,
    *,
    level: GeoRegionLevel,
    rows: list[dict[str, Any]],
) -> list[PortalGeoRegionItem]:
    if not rows:
        return []
    analytics_filters = _geo_analytics_filters(query)
    region_codes = [str(row["region_code"]) for row in rows]
    growth = geo_analytics_service.get_region_growth_map(
        filters=analytics_filters,
        level=level,
        region_codes=region_codes,
    )
    top_issues = geo_analytics_service.get_top_issue_by_region(
        filters=analytics_filters,
        level=level,
        region_codes=region_codes,
    )
    return [
        _geo_region_payload(
            row,
            growth=growth.get(str(row["region_code"]))
            or geo_analytics_service.empty_growth_metric(
                region_code=str(row["region_code"]),
                region_name=row.get("region_name"),
                parent_code=row.get("parent_code"),
                filters=analytics_filters,
            ),
            top_issue=top_issues.get(str(row["region_code"])),
        )
        for row in rows
    ]


def _geo_region_payload(
    row: dict[str, Any],
    *,
    growth: GeoGrowthMetric,
    top_issue: dict[str, Any] | None = None,
) -> PortalGeoRegionItem:
    return PortalGeoRegionItem(
        region_code=row["region_code"],
        region_name=row["region_name"],
        parent_code=row.get("parent_code"),
        content_count=row.get("content_count") or 0,
        issue_count=row.get("issue_count") or 0,
        matched_count=row.get("matched_count") or 0,
        partial_match_count=row.get("partial_match_count") or 0,
        ambiguous_count=row.get("ambiguous_count") or 0,
        latitude=row.get("latitude"),
        longitude=row.get("longitude"),
        boundary_geojson=row.get("boundary_geojson"),
        growth=_growth_payload(growth),
        top_issue=_issue_payload(top_issue) if top_issue else None,
    )


def _growth_payload(metric: IssueGrowthMetric | GeoGrowthMetric | None) -> PortalGrowthMetric:
    if metric is None:
        return PortalGrowthMetric(reason=NO_GEO_GROWTH_REASON)
    return PortalGrowthMetric(**metric.model_dump())


def _count_metric(value: int) -> PortalCountMetric:
    return PortalCountMetric(available=True, status="available", value=value)


def _issue_conversation_payload(summary: CommentAnalyticsSummary) -> PortalIssueConversationResponse:
    sentiment_trend = getattr(summary, "sentiment_trend", [])
    return PortalIssueConversationResponse(
        available=summary.available,
        status=summary.status,
        reason=summary.reason,
        issue_id=int(summary.issue_id or 0),
        total_comments=summary.total_comments,
        analyzed_comment_count=summary.analyzed_comment_count,
        analyzed_content_count=getattr(summary, "analyzed_content_count", 0),
        negative_sentiment_percentage=getattr(summary, "negative_sentiment_percentage", 0.0) or 0.0,
        dominant_emotion=getattr(summary, "dominant_emotion", None),
        sentiment_distribution=summary.sentiment_distribution,
        emotion_distribution=summary.emotion_distribution,
        sentiment_trend=[
            item.model_dump() if hasattr(item, "model_dump") else dict(item)
            for item in sentiment_trend
        ],
        representative_comments=[
            _representative_comment_payload(item)
            for item in summary.representative_comments
        ],
    )


def _issue_geographic_payload(
    *,
    issue_id: int,
    primary_location: str | None,
    payload: dict[str, Any],
) -> PortalIssueGeographicResponse:
    return PortalIssueGeographicResponse(
        available=True,
        status="available",
        issue_id=issue_id,
        primary_location=primary_location,
        geolocated_contents=payload.get("geolocated_contents") or 0,
        total_issue_contents=payload.get("total_issue_contents") or 0,
        locations=payload.get("locations") or [],
    )


def _content_comments_payload(
    summary: CommentAnalyticsSummary,
    *,
    comments: Any,
) -> PortalContentCommentResponse:
    return PortalContentCommentResponse(
        available=summary.available,
        status=summary.status,
        reason=summary.reason,
        content_id=int(summary.content_id or 0),
        total_comments=summary.total_comments,
        analyzed_comment_count=summary.analyzed_comment_count,
        page=comments.page,
        page_size=comments.page_size,
        total_items=comments.total_items,
        total_pages=comments.total_pages,
        sentiment_distribution=summary.sentiment_distribution,
        emotion_distribution=summary.emotion_distribution,
        items=[_content_comment_payload(item) for item in comments.items],
    )


def _representative_comment_payload(item: Any) -> PortalRepresentativeComment:
    row = item.model_dump() if hasattr(item, "model_dump") else dict(item)
    row["username"] = mask_username(row.get("username"))
    return PortalRepresentativeComment(**row)


def _content_comment_payload(item: Any) -> PortalRepresentativeComment:
    row = item.model_dump() if hasattr(item, "model_dump") else dict(item)
    return PortalRepresentativeComment(
        comment_id=row.get("id") or row.get("comment_id"),
        content_id=row.get("content_id"),
        username=mask_username(row.get("username")),
        text=row.get("comment_text") or row.get("text"),
        like_count=row.get("like_count"),
        commented_at=row.get("commented_at"),
        sentiment=row.get("sentiment"),
        emotion=row.get("emotion"),
    )


def _high_engagement_payload(payload: Any) -> PortalHighEngagementContentsResponse:
    return PortalHighEngagementContentsResponse(
        available=payload.available,
        reason=payload.reason,
        items=[PortalContentDetail(**_content_detail_payload(item)) for item in payload.items],
    )


def _ensure_issue_exists(*, issue_id: int, platform: str) -> None:
    try:
        issue_service.get_issue_detail_with_cluster_view(
            issue_id=issue_id,
            platform=platform,
            assignment_version=settings.issue_detection_assignment_version,
        )
    except issue_service.SocialIssueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _now() -> datetime:
    return datetime.now(UTC)
