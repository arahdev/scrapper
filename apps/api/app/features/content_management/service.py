from __future__ import annotations

import logging
import time
from typing import Any

from app.config import settings
from app.features.content_management.comment_clustering import (
    COMMENT_CLUSTERING_VERSION,
    MIN_VALID_COMMENT_EMBEDDINGS,
    CommentClusteringError,
    build_comment_cluster_result,
    build_empty_comment_cluster_result,
)
from app.features.content_management.comment_word_cloud import build_comment_word_cloud_svg
from app.features.content_management.repository import (
    get_classified_social_content_detail,
    get_cached_comment_cluster_result,
    get_comment_clustering_source_snapshot,
    get_content_comment_analysis,
    get_content_comment_word_cloud,
    get_social_content_media_url as get_social_content_media_url_from_repository,
    list_comment_clustering_candidates,
    list_content_comments,
    list_classified_social_contents,
    save_comment_cluster_result,
)
from app.features.content_management.schemas import (
    SocialContentCommentAnalysisResponse,
    SocialContentCommentListResponse,
    SocialContentManagementDetail,
    SocialContentManagementFilters,
    SocialContentManagementListResponse,
)
from app.features.shared.privacy import mask_username, mask_username_fields

logger = logging.getLogger(__name__)


def list_social_contents(
    filters: SocialContentManagementFilters,
    *,
    page: int,
    page_size: int,
) -> SocialContentManagementListResponse:
    result = list_classified_social_contents(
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
    return SocialContentManagementListResponse(**_mask_content_list_response(result))


def get_social_content_detail(content_id: int, filters: SocialContentManagementFilters) -> SocialContentManagementDetail:
    result = get_classified_social_content_detail(
        content_id=content_id,
        platform=filters.platform,
    )
    return SocialContentManagementDetail(**_mask_content_author(result))


def get_social_content_media_url(content_id: int, filters: SocialContentManagementFilters) -> str:
    media_url = get_social_content_media_url_from_repository(
        content_id=content_id,
        platform=filters.platform,
    )
    if not media_url:
        raise SocialContentNotFoundError("Media konten tidak ditemukan.")
    return media_url


def list_social_content_comments(
    content_id: int,
    filters: SocialContentManagementFilters,
    *,
    page: int,
    page_size: int,
    cluster_label: int | None = None,
) -> SocialContentCommentListResponse:
    get_classified_social_content_detail(content_id=content_id, platform=filters.platform)
    source_signature = None
    if cluster_label is not None:
        source_signature = _comment_cluster_result_for_analysis(content_id=content_id, platform=filters.platform)[
            "source_signature"
        ]
    result = list_content_comments(
        content_id=content_id,
        platform=filters.platform,
        page=page,
        page_size=page_size,
        cluster_label=cluster_label,
        clustering_version=COMMENT_CLUSTERING_VERSION if cluster_label is not None else None,
        source_signature=source_signature,
    )
    return SocialContentCommentListResponse(**_mask_comment_list_response(result))


def get_social_content_comment_analysis(
    content_id: int,
    filters: SocialContentManagementFilters,
) -> SocialContentCommentAnalysisResponse:
    get_classified_social_content_detail(content_id=content_id, platform=filters.platform)
    started_at = time.monotonic()
    analysis = get_content_comment_analysis(
        content_id=content_id,
        platform=filters.platform,
        word_cloud_source_limit=settings.portal_max_comment_analysis_items,
    )
    cluster_result = _comment_cluster_result_for_analysis(content_id=content_id, platform=filters.platform)
    analysis["clusters"] = cluster_result["clusters"]
    analysis["cluster_summary"] = cluster_result["cluster_summary"]
    analysis["cluster_groups"] = cluster_result["cluster_groups"]
    logger.warning(
        "Comment analysis loaded: content_id=%s platform=%s total_comments=%s valid_embeddings=%s embedding_dimension=%s cluster_count=%s clustered_comments=%s noise_comments=%s duration_ms=%s",
        content_id,
        filters.platform,
        analysis["total_comments"],
        cluster_result["valid_embedding_count"],
        cluster_result["embedding_dimension"],
        cluster_result["cluster_summary"]["cluster_count"],
        cluster_result["cluster_summary"]["clustered_comments"],
        cluster_result["cluster_summary"]["noise_comments"],
        round((time.monotonic() - started_at) * 1000),
    )
    return SocialContentCommentAnalysisResponse(**_mask_comment_analysis_response(analysis))


def get_social_content_comment_word_cloud_svg(content_id: int, filters: SocialContentManagementFilters) -> str | None:
    get_classified_social_content_detail(content_id=content_id, platform=filters.platform)
    frequencies = get_content_comment_word_cloud(
        content_id=content_id,
        platform=filters.platform,
        limit=40,
        source_limit=settings.portal_max_comment_analysis_items,
    )
    return build_comment_word_cloud_svg(frequencies)


def _comment_cluster_result_for_analysis(*, content_id: int, platform: str) -> dict[str, Any]:
    snapshot = get_comment_clustering_source_snapshot(content_id=content_id, platform=platform)
    cached = get_cached_comment_cluster_result(
        content_id=content_id,
        platform=platform,
        clustering_version=COMMENT_CLUSTERING_VERSION,
        source_signature=snapshot["source_signature"],
        point_limit=settings.portal_max_comment_analysis_items,
    )
    if cached is not None and _cached_comment_cluster_result_is_complete(cached):
        cached["source_signature"] = snapshot["source_signature"]
        return cached

    if int(snapshot["valid_embedding_count"]) < MIN_VALID_COMMENT_EMBEDDINGS:
        empty_result = build_empty_comment_cluster_result()
        empty_result["valid_embedding_count"] = int(snapshot["valid_embedding_count"])
        empty_result["embedding_dimension"] = snapshot["embedding_dimension"]
        empty_result["source_signature"] = snapshot["source_signature"]
        save_comment_cluster_result(
            content_id=content_id,
            platform=platform,
            clustering_version=COMMENT_CLUSTERING_VERSION,
            source_signature=snapshot["source_signature"],
            valid_embedding_count=empty_result["valid_embedding_count"],
            embedding_dimension=empty_result["embedding_dimension"],
            cluster_summary=empty_result["cluster_summary"],
            cluster_groups=empty_result["cluster_groups"],
            points=[],
        )
        return empty_result

    candidates = list_comment_clustering_candidates(
        content_id=content_id,
        platform=platform,
        limit=settings.portal_max_comment_analysis_items,
    )
    try:
        result = build_comment_cluster_result(candidates)
    except CommentClusteringError:
        logger.exception(
            "Comment clustering failed: content_id=%s platform=%s valid_embedding_count=%s source_signature=%s",
            content_id,
            platform,
            snapshot["valid_embedding_count"],
            snapshot["source_signature"],
        )
        failed_result = build_empty_comment_cluster_result()
        failed_result["valid_embedding_count"] = int(snapshot["valid_embedding_count"])
        failed_result["embedding_dimension"] = snapshot["embedding_dimension"]
        failed_result["source_signature"] = snapshot["source_signature"]
        return failed_result

    result["source_signature"] = snapshot["source_signature"]
    save_comment_cluster_result(
        content_id=content_id,
        platform=platform,
        clustering_version=COMMENT_CLUSTERING_VERSION,
        source_signature=snapshot["source_signature"],
        valid_embedding_count=result["valid_embedding_count"],
        embedding_dimension=result["embedding_dimension"],
        cluster_summary=result["cluster_summary"],
        cluster_groups=result["cluster_groups"],
        points=result["clusters"],
    )
    return result


def _cached_comment_cluster_result_is_complete(cached: dict[str, Any]) -> bool:
    summary = cached.get("cluster_summary") or {}
    cluster_count = int(summary.get("cluster_count") or 0)
    return cluster_count <= 0 or bool(cached.get("cluster_groups"))


def _mask_content_list_response(response: dict[str, Any]) -> dict[str, Any]:
    return {
        **response,
        "items": [_mask_content_author(item) for item in response.get("items", [])],
    }


def _mask_content_author(item: dict[str, Any]) -> dict[str, Any]:
    masked = {
        **item,
        "author_username": mask_username(item.get("author_username")),
    }
    if "raw_data" in masked:
        masked["raw_data"] = mask_username_fields(masked["raw_data"])
    return masked


def _mask_comment_list_response(response: dict[str, Any]) -> dict[str, Any]:
    return {
        **response,
        "items": [_mask_comment_username(item) for item in response.get("items", [])],
    }


def _mask_comment_username(item: dict[str, Any]) -> dict[str, Any]:
    return {
        **item,
        "username": mask_username(item.get("username")),
    }


def _mask_comment_analysis_response(response: dict[str, Any]) -> dict[str, Any]:
    return {
        **response,
        "top_comments": [_mask_comment_username(item) for item in response.get("top_comments", [])],
        "clusters": [_mask_comment_username(item) for item in response.get("clusters", [])],
        "cluster_groups": [_mask_cluster_group(group) for group in response.get("cluster_groups", [])],
    }


def _mask_cluster_group(group: dict[str, Any]) -> dict[str, Any]:
    return {
        **group,
        "representative_comments": [
            _mask_comment_username(comment) for comment in group.get("representative_comments", [])
        ],
    }
