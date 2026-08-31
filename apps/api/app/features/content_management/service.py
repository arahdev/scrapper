from __future__ import annotations

from app.features.content_management.repository import (
    get_classified_social_content_detail,
    get_content_comment_analysis,
    list_content_comments,
    list_classified_social_contents,
)
from app.features.content_management.schemas import (
    SocialContentCommentAnalysisResponse,
    SocialContentCommentListResponse,
    SocialContentManagementDetail,
    SocialContentManagementFilters,
    SocialContentManagementListResponse,
)


def list_social_contents(
    filters: SocialContentManagementFilters,
    *,
    page: int,
    page_size: int,
) -> SocialContentManagementListResponse:
    return SocialContentManagementListResponse(
        **list_classified_social_contents(
            platform=filters.platform,
            page=page,
            page_size=page_size,
            published_from=filters.published_from,
            published_to=filters.published_to,
            should_enrich=filters.should_enrich,
            skip_reason=filters.skip_reason,
            primary_topic=filters.primary_topic,
            subtopic=filters.subtopic,
            comment_crawl_enabled=filters.comment_crawl_enabled,
            main_entity=filters.main_entity,
            location=filters.location,
            keyword=filters.keyword,
            author_username=filters.author_username,
        )
    )


def get_social_content_detail(content_id: int, filters: SocialContentManagementFilters) -> SocialContentManagementDetail:
    return SocialContentManagementDetail(
        **get_classified_social_content_detail(
            content_id=content_id,
            platform=filters.platform,
        )
    )


def list_social_content_comments(
    content_id: int,
    filters: SocialContentManagementFilters,
    *,
    page: int,
    page_size: int,
) -> SocialContentCommentListResponse:
    get_classified_social_content_detail(content_id=content_id, platform=filters.platform)
    return SocialContentCommentListResponse(
        **list_content_comments(
            content_id=content_id,
            platform=filters.platform,
            page=page,
            page_size=page_size,
        )
    )


def get_social_content_comment_analysis(
    content_id: int,
    filters: SocialContentManagementFilters,
) -> SocialContentCommentAnalysisResponse:
    get_classified_social_content_detail(content_id=content_id, platform=filters.platform)
    return SocialContentCommentAnalysisResponse(
        **get_content_comment_analysis(
            content_id=content_id,
            platform=filters.platform,
        )
    )
