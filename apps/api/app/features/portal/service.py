from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from app.config import settings
from app.features.analytics import service as analytics_service
from app.features.analytics.schemas import AnalyticsQuery
from app.features.comment_enrichment import service as comment_enrichment_service
from app.features.content_management import service as content_management_service
from app.features.content_management.schemas import SocialContentManagementFilters
from app.features.geo_intelligence import service as geo_service
from app.features.geo_intelligence.schemas import GeoRegionLevel
from app.features.issue_detection import service as issue_service
from app.features.portal.schemas import (
    PortalContentCommentResponse,
    PortalContentDetail,
    PortalContentItem,
    PortalContentListResponse,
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
    PortalIssueDetailResponse,
    PortalIssueListItem,
    PortalIssueListResponse,
    PortalOverviewResponse,
    PortalQuery,
    PortalUnavailableMetric,
)

MISSING_GROWTH_REASON = "Growth dan velocity membutuhkan agregasi time-series issue/region yang belum tersedia di shared repository."
MISSING_CONVERSATION_REASON = "Komentar belum memiliki query terfilter per issue/content pada facade portal."
MISSING_HIGH_ENGAGEMENT_REASON = "Ranking engagement belum tersedia sebagai kontrak shared service/repository; endpoint aktif tetapi belum mengklaim ranking."


def get_overview(query: PortalQuery) -> PortalOverviewResponse:
    analytics = analytics_service.get_overview(_analytics_query(query))
    platform = _selected_platform(query.platform, _filter_value(analytics.get("filters"), "platform"))
    issue_rows = issue_service.list_issue_summaries(
        platform=platform,
        assignment_version=settings.issue_detection_assignment_version,
        limit=60,
    )
    issues = [_issue_payload(row) for row in issue_rows]
    geo_summary = get_geo_summary(query)
    geo_regions = list_geo_regions(query, level="province", limit=60).items
    comment_stats = comment_enrichment_service.get_comment_enrichment_statistics(platform)
    high_engagement = PortalHighEngagementContentsResponse(
        items=[],
        available=False,
        reason=MISSING_HIGH_ENGAGEMENT_REASON,
    )
    unavailable = [
        _unavailable(MISSING_GROWTH_REASON),
        _unavailable(MISSING_CONVERSATION_REASON),
        _unavailable(MISSING_HIGH_ENGAGEMENT_REASON),
    ]
    return PortalOverviewResponse(
        **analytics,
        issues=issues,
        emerging_issues=[_issue_payload(row) for row in issue_service.select_recent_issue_summaries(issue_rows, limit=8)],
        top_issues=[_issue_payload(row) for row in issue_service.select_top_issue_summaries(issue_rows, limit=8)],
        high_engagement_contents=high_engagement,
        comment_coverage=comment_stats.summary,
        geo_summary=geo_summary,
        geo_regions=geo_regions,
        unavailable_metrics=unavailable,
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


def get_analytics_engagement(query: PortalQuery) -> dict[str, Any]:
    return analytics_service.get_engagement(_analytics_query(query))


def list_issues(*, platform: str = "instagram", limit: int = 100) -> PortalIssueListResponse:
    rows = issue_service.list_issue_summaries(
        platform=platform,
        assignment_version=settings.issue_detection_assignment_version,
        limit=limit,
    )
    return PortalIssueListResponse(items=[_issue_payload(row) for row in rows])


def get_issue(*, issue_id: int, platform: str = "instagram") -> PortalIssueDetailResponse:
    try:
        detail = issue_service.get_issue_detail_with_cluster_view(
            issue_id=issue_id,
            platform=platform,
            assignment_version=settings.issue_detection_assignment_version,
        )
    except issue_service.SocialIssueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    issue = _issue_payload(detail)
    contents = [_issue_content_payload(item) for item in detail.get("contents", [])]
    return PortalIssueDetailResponse(
        **issue.model_dump(),
        contents=contents,
        analyzed_comment_count=_unavailable(MISSING_CONVERSATION_REASON),
        conversation=_unavailable(MISSING_CONVERSATION_REASON),
    )


def get_issue_contents(*, issue_id: int, platform: str = "instagram") -> PortalIssueContentsResponse:
    detail = get_issue(issue_id=issue_id, platform=platform)
    return PortalIssueContentsResponse(
        issue_id=issue_id,
        items=detail.contents,
        total_items=len(detail.contents),
    )


def get_issue_growth(*, issue_id: int, platform: str = "instagram") -> PortalGrowthMetric:
    _ensure_issue_exists(issue_id=issue_id, platform=platform)
    return PortalGrowthMetric(
        issue_id=issue_id,
        reason=MISSING_GROWTH_REASON,
    )


def get_issue_conversation(*, issue_id: int, platform: str = "instagram") -> PortalIssueConversationResponse:
    _ensure_issue_exists(issue_id=issue_id, platform=platform)
    return PortalIssueConversationResponse(
        issue_id=issue_id,
        reason=MISSING_CONVERSATION_REASON,
    )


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
    keyword: str | None = None,
) -> PortalContentListResponse:
    response = content_management_service.list_social_contents(
        SocialContentManagementFilters(
            platform=platform,
            published_from=published_from,
            published_to=published_to,
            should_enrich=should_enrich,
            skip_reason=skip_reason,
            primary_topic=primary_topic,
            subtopic=subtopic,
            keyword=keyword,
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


def get_content_comments(*, content_id: int, platform: str = "instagram") -> PortalContentCommentResponse:
    get_content(content_id=content_id, platform=platform)
    return PortalContentCommentResponse(content_id=content_id, reason=MISSING_CONVERSATION_REASON)


def get_high_engagement_contents(
    *,
    platform: str = "instagram",
    page_size: int = 8,
) -> PortalHighEngagementContentsResponse:
    return PortalHighEngagementContentsResponse(
        items=[],
        available=False,
        reason=MISSING_HIGH_ENGAGEMENT_REASON,
    )


def get_geo_summary(query: PortalQuery) -> PortalGeoSummary:
    filters = _geo_filters(query)
    summary = geo_service.get_summary(filters)
    return PortalGeoSummary(
        filters=summary["filters"],
        total_geocoded_content=summary.get("total_geocoded_content", 0),
        matched=summary.get("matched", 0),
        partial_match=summary.get("partial_match", 0),
        ambiguous=summary.get("ambiguous", 0),
        region_count=summary.get("region_count", 0),
        issue_count=summary.get("issue_count", 0),
        top_province=_geo_region_payload(summary["top_province"]) if summary.get("top_province") else None,
        top_regency=_geo_region_payload(summary["top_regency"]) if summary.get("top_regency") else None,
        fastest_growing_region=_unavailable(MISSING_GROWTH_REASON),
    )


def list_geo_regions(
    query: PortalQuery,
    *,
    level: GeoRegionLevel = "province",
    limit: int = 50,
) -> PortalGeoRegionsResponse:
    payload = geo_service.list_regions(_geo_filters(query), level=level, limit=limit)
    return PortalGeoRegionsResponse(
        filters=payload["filters"],
        level=payload["level"],
        items=[_geo_region_payload(item) for item in payload["items"]],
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
    page_size: int = 100,
) -> PortalGeoRegionIssuesResponse:
    payload = geo_service.list_region_issues(
        _geo_filters(query),
        level=level,
        region_code=region_code,
        page_size=page_size,
    )
    issues = [_issue_payload(item) for item in payload.get("items", [])]
    return PortalGeoRegionIssuesResponse(
        level=level,
        region_code=region_code,
        items=issues,
        total_items=len(issues),
    )


def get_geo_growth(query: PortalQuery) -> PortalGeoGrowthResponse:
    _geo_filters(query)
    return PortalGeoGrowthResponse(reason=MISSING_GROWTH_REASON)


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


def _geo_filters(query: PortalQuery):
    return geo_service.build_filters(
        start_date=query.date_from,
        end_date=query.date_to,
        platform=query.platform,
        primary_topic=query.topic,
        subtopic=None,
        issue_id=query.issue_id,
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


def _issue_payload(row: dict[str, Any]) -> PortalIssueListItem:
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
        "warning_signal": row.get("warning_signal"),
        "growth": PortalGrowthMetric(issue_id=row["id"], reason=MISSING_GROWTH_REASON),
    }
    return PortalIssueListItem(**payload)


def _issue_content_payload(item: dict[str, Any]) -> PortalIssueContentItem:
    return PortalIssueContentItem(
        content_id=item["content_id"],
        author_username=item.get("author_username"),
        caption=item.get("caption"),
        published_at=item.get("published_at"),
        content_url=item.get("content_url") or "",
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
    return {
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
        )
    }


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
        "processed_at",
    ):
        payload[key] = row.get(key)
    payload["content_url"] = payload["content_url"] or ""
    return payload


def _geo_region_payload(row: dict[str, Any]) -> PortalGeoRegionItem:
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
        growth=PortalGrowthMetric(region_code=row["region_code"], reason=MISSING_GROWTH_REASON),
    )


def _unavailable(reason: str) -> PortalUnavailableMetric:
    return PortalUnavailableMetric(reason=reason)


def _ensure_issue_exists(*, issue_id: int, platform: str) -> None:
    get_issue(issue_id=issue_id, platform=platform)


def _now() -> datetime:
    return datetime.now(UTC)
