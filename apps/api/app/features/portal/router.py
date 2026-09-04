from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response

from app.config import settings
from app.features.analytics.schemas import (
    AnalyticsBreakdownResponse,
    AnalyticsEngagementResponse,
    AnalyticsSourcesResponse,
    TimeSeriesGranularity,
)
from app.features.comment_enrichment.schemas import CommentEnrichmentStatisticsResponse
from app.features.geo_intelligence.schemas import GeoContentsResponse, GeoPointsResponse, GeoRegionLevel
from app.features.conversations import service as conversations_service
from app.features.conversations.schemas import ConversationListResponse, ConversationSort
from app.features.portal import service
from app.features.portal.dependencies import require_portal_user
from app.features.portal.schemas import (
    PortalContentCommentResponse,
    PortalContentCommentAnalysisResponse,
    PortalContentDetail,
    PortalContentListResponse,
    PortalGeoGrowthResponse,
    PortalGeoRegionDetailResponse,
    PortalGeoRegionIssuesResponse,
    PortalGeoRegionsResponse,
    PortalGeoSummary,
    PortalGrowthMetric,
    IssueLifecycleFilter,
    IssueSort,
    PortalHighEngagementContentsResponse,
    PortalIssueCommentsResponse,
    PortalIssueContentsResponse,
    PortalIssueConversationResponse,
    PortalIssueDetailResponse,
    PortalIssueGeographicResponse,
    PortalIssueListResponse,
    PortalOverviewResponse,
    PortalQuery,
    PortalTopicDetailResponse,
    PortalTopicListResponse,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response

router = APIRouter(
    prefix="/portal",
    tags=["portal"],
    dependencies=[Depends(require_portal_user)],
    responses=STANDARD_ERROR_RESPONSES,
)


def portal_query(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    issue_id: int | None = Query(default=None, ge=1),
    platform: str | None = Query(default=None, max_length=50),
    topic: str | None = Query(default=None, max_length=60),
    entity: str | None = Query(default=None, max_length=180),
    location: str | None = Query(default=None, max_length=180),
    search: str | None = Query(default=None, max_length=120),
) -> PortalQuery:
    return PortalQuery(
        date_from=date_from or start_date,
        date_to=date_to or end_date,
        issue_id=issue_id,
        platform=platform,
        topic=topic,
        entity=entity,
        location=location,
        search=search,
    )


def portal_topic_detail_query(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    issue_id: int | None = Query(default=None, ge=1),
    platform: str | None = Query(default=None, max_length=50),
    entity: str | None = Query(default=None, max_length=180),
    location: str | None = Query(default=None, max_length=180),
    search: str | None = Query(default=None, max_length=120),
) -> PortalQuery:
    return PortalQuery(
        date_from=date_from or start_date,
        date_to=date_to or end_date,
        issue_id=issue_id,
        platform=platform,
        topic=None,
        entity=entity,
        location=location,
        search=search,
    )


@router.get("/overview", response_model=ApiSuccessResponse[PortalOverviewResponse])
def get_portal_overview(query: PortalQuery = Depends(portal_query)):
    return success_response(service.get_overview(query), message="Overview portal berhasil diambil.")


@router.get("/topics", response_model=ApiSuccessResponse[PortalTopicListResponse])
def get_portal_topics(
    limit: int = Query(default=8, ge=1, le=50),
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        service.get_topics(query, limit=limit),
        message="Top topics portal berhasil diambil.",
    )


@router.get("/topics/{topic}", response_model=ApiSuccessResponse[PortalTopicDetailResponse])
def get_portal_topic_detail(
    topic: str = Path(..., max_length=60),
    subtopic_limit: int = Query(default=8, ge=1, le=50),
    issue_limit: int = Query(default=8, ge=1, le=50),
    query: PortalQuery = Depends(portal_topic_detail_query),
):
    return success_response(
        service.get_topic_detail(
            query,
            topic=topic,
            subtopic_limit=subtopic_limit,
            issue_limit=issue_limit,
        ),
        message="Detail topic portal berhasil diambil.",
    )


@router.get("/analytics/sources", response_model=ApiSuccessResponse[AnalyticsSourcesResponse])
def get_portal_analytics_sources(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=settings.portal_max_page_size),
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        service.get_analytics_sources(query, page=page, page_size=page_size),
        message="Source analytics portal berhasil diambil.",
    )


@router.get("/analytics/engagement", response_model=ApiSuccessResponse[AnalyticsEngagementResponse])
def get_portal_analytics_engagement(
    query: PortalQuery = Depends(portal_query),
    granularity: TimeSeriesGranularity = Query(default="day"),
):
    return success_response(
        service.get_analytics_engagement(query, granularity=granularity),
        message="Engagement analytics portal berhasil diambil.",
    )


@router.get("/analytics/{dimension}", response_model=ApiSuccessResponse[AnalyticsBreakdownResponse])
def get_portal_analytics_breakdown(
    dimension: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=settings.portal_max_page_size),
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        service.get_analytics_breakdown(query, dimension=dimension, page=page, page_size=page_size),
        message="Breakdown analytics portal berhasil diambil.",
    )


@router.get("/issues", response_model=ApiSuccessResponse[PortalIssueListResponse])
def list_portal_issues(
    page: int = Query(default=1, ge=1),
    page_size: int | None = Query(default=None, ge=1, le=settings.portal_max_page_size),
    status: IssueLifecycleFilter | None = Query(default=None),
    rapid_growth: bool | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=settings.portal_max_limit),
    sort: IssueSort = "recommended",
    include_history: bool = False,
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        service.list_issues(
            query=query,
            page=page,
            page_size=page_size,
            limit=limit,
            status=status,
            rapid_growth=rapid_growth,
            sort=sort,
            include_history=include_history,
        ),
        message="Daftar issue portal berhasil diambil.",
    )


@router.get("/issues/{issue_id}", response_model=ApiSuccessResponse[PortalIssueDetailResponse])
def get_portal_issue(issue_id: int, platform: PlatformName = "instagram"):
    return success_response(
        service.get_issue(issue_id=issue_id, platform=platform),
        message="Detail issue portal berhasil diambil.",
    )


@router.get("/issues/{issue_id}/contents", response_model=ApiSuccessResponse[PortalIssueContentsResponse])
def get_portal_issue_contents(issue_id: int, platform: PlatformName = "instagram"):
    return success_response(
        service.get_issue_contents(issue_id=issue_id, platform=platform),
        message="Konten issue portal berhasil diambil.",
    )


@router.get("/issues/{issue_id}/growth", response_model=ApiSuccessResponse[PortalGrowthMetric])
def get_portal_issue_growth(issue_id: int, platform: PlatformName = "instagram"):
    return success_response(
        service.get_issue_growth(issue_id=issue_id, platform=platform),
        message="Growth issue portal berhasil diambil.",
    )


@router.get("/issues/{issue_id}/audience", response_model=ApiSuccessResponse[PortalIssueConversationResponse])
def get_portal_issue_audience(issue_id: int, platform: PlatformName = "instagram"):
    return success_response(
        service.get_issue_audience(issue_id=issue_id, platform=platform),
        message="Audience issue portal berhasil diambil.",
    )


@router.get("/issues/{issue_id}/geographic", response_model=ApiSuccessResponse[PortalIssueGeographicResponse])
def get_portal_issue_geographic(issue_id: int, platform: PlatformName = "instagram"):
    return success_response(
        service.get_issue_geographic(issue_id=issue_id, platform=platform),
        message="Geographic issue portal berhasil diambil.",
    )


@router.get("/issues/{issue_id}/comments", response_model=ApiSuccessResponse[PortalIssueCommentsResponse])
def list_portal_issue_analyzed_comments(
    issue_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    platform: PlatformName = "instagram",
):
    return success_response(
        service.list_issue_analyzed_comments(issue_id=issue_id, platform=platform, page=page, page_size=page_size),
        message="Komentar audience issue berhasil diambil.",
    )


@router.get("/issues/{issue_id}/conversation", response_model=ApiSuccessResponse[PortalIssueConversationResponse])
def get_portal_issue_conversation(issue_id: int, platform: PlatformName = "instagram"):
    return success_response(
        service.get_issue_conversation(issue_id=issue_id, platform=platform),
        message="Conversation issue portal berhasil diambil.",
    )


@router.get("/issues/{issue_id}/comment-wordcloud.svg", response_class=Response)
def get_portal_issue_comment_word_cloud_svg(issue_id: int, platform: PlatformName = "instagram"):
    svg = service.get_issue_comment_word_cloud_svg(issue_id=issue_id, platform=platform)
    if svg is None:
        return Response(status_code=204)
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.get("/conversations", response_model=ApiSuccessResponse[ConversationListResponse])
def list_portal_conversations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=settings.portal_max_page_size),
    sort: ConversationSort = "most_discussed",
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        conversations_service.list_conversations(
            query=query,
            page=page,
            page_size=page_size,
            sort=sort,
        ),
        message="Conversation intelligence portal berhasil diambil.",
    )


@router.get("/contents", response_model=ApiSuccessResponse[PortalContentListResponse])
def list_portal_contents(
    platform: PlatformName = "instagram",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=settings.portal_max_page_size),
    published_from: date | None = None,
    published_to: date | None = None,
    should_enrich: bool | None = None,
    skip_reason: str | None = Query(default=None, max_length=60),
    primary_topic: str | None = Query(default=None, max_length=60),
    subtopic: str | None = Query(default=None, max_length=60),
    main_entity: str | None = Query(default=None, max_length=180),
    location: str | None = Query(default=None, max_length=180),
    keyword: str | None = Query(default=None, max_length=200),
    author_username: str | None = Query(default=None, max_length=255),
):
    return success_response(
        service.list_contents(
            platform=platform,
            page=page,
            page_size=page_size,
            published_from=published_from,
            published_to=published_to,
            should_enrich=should_enrich,
            skip_reason=skip_reason,
            primary_topic=primary_topic,
            subtopic=subtopic,
            main_entity=main_entity,
            location=location,
            keyword=keyword,
            author_username=author_username,
        ),
        message="Daftar konten portal berhasil diambil.",
    )


@router.get("/contents/high-engagement", response_model=ApiSuccessResponse[PortalHighEngagementContentsResponse])
def get_portal_high_engagement_contents(
    platform: PlatformName = "instagram",
    published_from: date | None = None,
    published_to: date | None = None,
    page_size: int = Query(default=8, ge=1, le=50),
):
    return success_response(
        service.get_high_engagement_contents(
            platform=platform,
            published_from=published_from,
            published_to=published_to,
            page_size=page_size,
        ),
        message="Konten high-engagement portal berhasil diambil.",
    )


@router.get("/contents/{content_id}", response_model=ApiSuccessResponse[PortalContentDetail])
def get_portal_content(content_id: int, platform: PlatformName = "instagram"):
    return success_response(
        service.get_content(content_id=content_id, platform=platform),
        message="Detail konten portal berhasil diambil.",
    )


@router.get("/contents/{content_id}/comments", response_model=ApiSuccessResponse[PortalContentCommentResponse])
def get_portal_content_comments(
    content_id: int,
    platform: PlatformName = "instagram",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=settings.portal_max_comments_per_page),
    cluster_label: int | None = None,
):
    return success_response(
        service.get_content_comments(
            content_id=content_id,
            platform=platform,
            page=page,
            page_size=page_size,
            cluster_label=cluster_label,
        ),
        message="Komentar konten portal berhasil diambil.",
    )


@router.get(
    "/contents/{content_id}/comment-analysis",
    response_model=ApiSuccessResponse[PortalContentCommentAnalysisResponse],
)
def get_portal_content_comment_analysis(content_id: int, platform: PlatformName = "instagram"):
    return success_response(
        service.get_content_comment_analysis(content_id=content_id, platform=platform),
        message="Analisis komentar konten portal berhasil diambil.",
    )


@router.get("/contents/{content_id}/comment-wordcloud.svg", response_class=Response)
def get_portal_content_comment_word_cloud_svg(content_id: int, platform: PlatformName = "instagram"):
    svg = service.get_content_comment_word_cloud_svg(content_id=content_id, platform=platform)
    if svg is None:
        return Response(status_code=204)
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.get("/comment-coverage", response_model=ApiSuccessResponse[CommentEnrichmentStatisticsResponse])
def get_portal_comment_coverage(platform: PlatformName = "instagram"):
    return success_response(
        service.get_comment_coverage(platform=platform),
        message="Coverage comment enrichment portal berhasil diambil.",
    )


@router.get("/geo/summary", response_model=ApiSuccessResponse[PortalGeoSummary])
def get_portal_geo_summary(query: PortalQuery = Depends(portal_query)):
    return success_response(
        service.get_geo_summary(query),
        message="Ringkasan geo portal berhasil diambil.",
    )


@router.get("/geo/regions", response_model=ApiSuccessResponse[PortalGeoRegionsResponse])
def list_portal_geo_regions(
    level: GeoRegionLevel = Query(default="province"),
    limit: int = Query(default=50, ge=1, le=settings.portal_max_limit),
    parent_code: str | None = Query(default=None, max_length=40),
    search: str | None = Query(default=None, max_length=120),
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        service.list_geo_regions(query, level=level, limit=limit, parent_code=parent_code, search=search),
        message="Daftar wilayah portal berhasil diambil.",
    )


@router.get("/geo/regions/{region_code}", response_model=ApiSuccessResponse[PortalGeoRegionDetailResponse])
def get_portal_geo_region(
    region_code: str,
    level: GeoRegionLevel = Query(default="province"),
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        service.get_geo_region(query, level=level, region_code=region_code),
        message="Detail wilayah portal berhasil diambil.",
    )


@router.get("/geo/regions/{region_code}/contents", response_model=ApiSuccessResponse[GeoContentsResponse])
def list_portal_geo_region_contents(
    region_code: str,
    level: GeoRegionLevel = Query(default="province"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=settings.portal_max_page_size),
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        service.list_geo_region_contents(
            query,
            level=level,
            region_code=region_code,
            page=page,
            page_size=page_size,
        ),
        message="Konten wilayah portal berhasil diambil.",
    )


@router.get("/geo/regions/{region_code}/issues", response_model=ApiSuccessResponse[PortalGeoRegionIssuesResponse])
def get_portal_geo_region_issues(
    region_code: str,
    level: GeoRegionLevel = Query(default="province"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=settings.portal_max_page_size),
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        service.get_geo_region_issues(query, level=level, region_code=region_code, page=page, page_size=page_size),
        message="Issue wilayah portal berhasil diambil.",
    )


@router.get("/geo/points", response_model=ApiSuccessResponse[GeoPointsResponse])
def list_portal_geo_points(
    limit: int = Query(default=500, ge=1, le=settings.portal_max_geographic_points),
    north: float | None = Query(default=None, ge=-90, le=90),
    south: float | None = Query(default=None, ge=-90, le=90),
    east: float | None = Query(default=None, ge=-180, le=180),
    west: float | None = Query(default=None, ge=-180, le=180),
    query: PortalQuery = Depends(portal_query),
):
    return success_response(
        service.list_geo_points(
            query,
            limit=limit,
            north=north,
            south=south,
            east=east,
            west=west,
        ),
        message="Titik geo portal berhasil diambil.",
    )


@router.get("/geo/growth", response_model=ApiSuccessResponse[PortalGeoGrowthResponse])
def get_portal_geo_growth(query: PortalQuery = Depends(portal_query)):
    return success_response(
        service.get_geo_growth(query),
        message="Growth wilayah portal berhasil diambil.",
    )
