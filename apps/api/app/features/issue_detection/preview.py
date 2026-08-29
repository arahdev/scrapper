# ruff: noqa: F403,F405
"""Build and read cluster preview snapshots for operator review."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def _replace_pending_cluster_members(
    payload: IssueDetectionRunRequest,
    clusters: list[IssueCluster],
    *,
    content_ids: list[int] | None = None,
) -> None:
    clear_pending_cluster_members(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        backfill_days=settings.issue_detection_backfill_days if payload.backfill_mode else _cluster_window_days(payload),
        content_ids=content_ids,
    )
    for cluster in clusters:
        mark_cluster_members(
            cluster_id=cluster.cluster_id,
            members=cluster.members,
            assignment_version=settings.issue_detection_assignment_version,
        )

def _cluster_member_id_groups(clusters: list[IssueCluster]) -> list[tuple[int, ...]]:
    return sorted(
        tuple(sorted(int(member["id"]) for member in cluster.members))
        for cluster in clusters
    )

def _annotate_duplicate_preview_clusters(
    clusters: list[IssueCluster],
    payload: IssueDetectionRunRequest,
) -> list[IssueCluster]:
    if payload.force_reprocess or not clusters:
        return clusters
    existing_fingerprints = list_cluster_member_fingerprint_statuses(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
    )
    annotated: list[IssueCluster] = []
    for cluster in clusters:
        fingerprint = _cluster_member_fingerprint(cluster.members)
        previous_status = existing_fingerprints.get(fingerprint)
        if previous_status is None:
            annotated.append(cluster)
            continue
        status = _duplicate_preview_status(previous_status)
        logger.warning(
            "Issue detection preview cluster duplicate fingerprint annotated: cluster_id=%s fingerprint=%s previous_status=%s status=%s member_count=%s",
            cluster.cluster_id,
            fingerprint,
            previous_status,
            status,
            len(cluster.members),
        )
        annotated.append(replace(cluster, preview_status=status))
    return annotated

def _duplicate_preview_status(previous_status: str) -> str:
    if previous_status in {"PREVIEW", "GENERATING", "FAILED"}:
        return "PREVIEW"
    if previous_status in {"GENERATED", "ALREADY_PROCESSED"}:
        return "ALREADY_PROCESSED"
    if previous_status in {"REJECTED", "PREVIOUSLY_REJECTED"}:
        return "PREVIOUSLY_REJECTED"
    return "ALREADY_PREVIEWED"

def get_issue_detail_with_cluster_view(*, issue_id: int, platform: str, assignment_version: str) -> dict[str, Any]:
    detail = get_social_issue_detail(
        issue_id=issue_id,
        platform=platform,
        assignment_version=assignment_version,
    )
    detail["cluster_view"] = _build_issue_cluster_view(detail.get("contents", []))
    detail["cluster_diagnostics"] = _build_issue_cluster_diagnostics(detail.get("contents", []))
    for item in detail.get("contents", []):
        item.pop("embedding", None)
    return detail

def get_pending_cluster_preview(*, platform: str, limit: int) -> dict[str, Any]:
    run = get_latest_cluster_preview_run(
        platform=platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
    )
    if run is None:
        return _legacy_pending_cluster_preview(platform=platform, limit=limit)

    stored_clusters = list_cluster_preview_snapshots(
        cluster_run_id=run["id"],
        limit=limit,
        statuses=["PREVIEW", "ALREADY_PREVIEWED", "PREVIOUSLY_REJECTED", "ALREADY_PROCESSED"],
    )
    clusters = [_cluster_from_stored(item) for item in stored_clusters]
    overall_contents: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    for cluster, stored in zip(clusters, stored_clusters, strict=True):
        cluster_contents = _cluster_contents_for_view(cluster)
        overall_contents.extend(cluster_contents)
        item = _preview_item_from_cluster(cluster, cluster_contents=cluster_contents)
        item["cluster_run_id"] = str(run["id"])
        item["status"] = stored.get("status") or "PREVIEW"
        item["generated_issue_id"] = stored.get("generated_issue_id")
        item["rejection_reason"] = stored.get("rejection_reason")
        items.append(item)
    return {
        "cluster_run_id": run["id"],
        "created_at": run["created_at"],
        "range_start": run["range_start"],
        "range_end": run["range_end"],
        "backfill_mode": run["backfill_mode"],
        "cluster_count": len(items),
        "content_count": len(overall_contents),
        "overall_view": _build_pending_cluster_overall_view(overall_contents),
        "items": items,
    }

def get_pending_cluster_preview_detail(*, platform: str, cluster_id: str) -> dict[str, Any]:
    run = get_latest_cluster_preview_run(
        platform=platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
    )
    if run is None:
        return _legacy_pending_cluster_preview_detail(platform=platform, cluster_id=cluster_id)

    stored_clusters = list_cluster_preview_snapshots(
        cluster_run_id=run["id"],
        limit=1,
        cluster_ids=[cluster_id],
    )
    if stored_clusters:
        stored = stored_clusters[0]
        cluster = _cluster_from_stored(stored)
        cluster_contents = _cluster_contents_for_view(cluster, include_published_at=True)
        item = _preview_item_from_cluster(cluster, cluster_contents=cluster_contents)
        item["cluster_run_id"] = str(run["id"])
        item["status"] = stored.get("status") or "PREVIEW"
        item["generated_issue_id"] = stored.get("generated_issue_id")
        item["rejection_reason"] = stored.get("rejection_reason")
        item["members"] = [
            {
                "content_id": content["content_id"],
                "author_username": content.get("author_username"),
                "caption": content.get("caption"),
                "published_at": content.get("published_at"),
                "cluster_probability": content.get("cluster_probability"),
                "cluster_outlier_score": content.get("cluster_outlier_score"),
                "issue_assignment_status": content.get("issue_assignment_status"),
                "primary_topic": content.get("primary_topic"),
                "subtopic": content.get("subtopic"),
                "main_entity": content.get("main_entity"),
                "main_event": content.get("main_event"),
                "location": content.get("location"),
                "event_date": content.get("event_date"),
            }
            for content in cluster_contents
        ]
        return item
    raise SocialIssueNotFoundError("Cluster preview tidak ditemukan untuk platform ini.")

def _legacy_pending_cluster_preview(*, platform: str, limit: int) -> dict[str, Any]:
    stored_clusters = list_pending_clusters(
        platform=platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=limit,
    )
    clusters = [_cluster_from_stored(item) for item in stored_clusters]
    overall_contents: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    for cluster in clusters:
        cluster_contents = _cluster_contents_for_view(cluster)
        overall_contents.extend(cluster_contents)
        items.append(_preview_item_from_cluster(cluster, cluster_contents=cluster_contents))
    return {
        "cluster_run_id": None,
        "created_at": None,
        "range_start": None,
        "range_end": None,
        "backfill_mode": None,
        "cluster_count": len(items),
        "content_count": len(overall_contents),
        "overall_view": _build_pending_cluster_overall_view(overall_contents),
        "items": items,
    }

def _legacy_pending_cluster_preview_detail(*, platform: str, cluster_id: str) -> dict[str, Any]:
    stored_clusters = list_pending_clusters(
        platform=platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=100,
    )
    for item in stored_clusters:
        if str(item["cluster_id"]) != cluster_id:
            continue
        cluster = _cluster_from_stored(item)
        cluster_contents = _cluster_contents_for_view(cluster, include_published_at=True)
        preview = _preview_item_from_cluster(cluster, cluster_contents=cluster_contents)
        preview["members"] = [
            {
                "content_id": content["content_id"],
                "author_username": content.get("author_username"),
                "caption": content.get("caption"),
                "published_at": content.get("published_at"),
                "cluster_probability": content.get("cluster_probability"),
                "cluster_outlier_score": content.get("cluster_outlier_score"),
                "issue_assignment_status": content.get("issue_assignment_status"),
                "primary_topic": content.get("primary_topic"),
                "subtopic": content.get("subtopic"),
                "main_entity": content.get("main_entity"),
                "main_event": content.get("main_event"),
                "location": content.get("location"),
                "event_date": content.get("event_date"),
            }
            for content in cluster_contents
        ]
        return preview
    raise SocialIssueNotFoundError("Cluster preview tidak ditemukan untuk platform ini.")

def _cluster_contents_for_view(
    cluster: IssueCluster,
    *,
    include_published_at: bool = False,
) -> list[dict[str, Any]]:
    contents: list[dict[str, Any]] = []
    for member in cluster.members:
        content = {
            "content_id": int(member["id"]),
            "author_username": member.get("author_username"),
            "caption": member.get("caption_clean"),
            "issue_assignment_status": member.get("assignment_status") or "PENDING",
            "similarity": None,
            "similarity_source": member.get("similarity_source"),
            "event_consistency_status": member.get("event_consistency_status"),
            "cluster_probability": member.get("cluster_probability"),
            "cluster_outlier_score": member.get("cluster_outlier_score"),
            "embedding": member.get("embedding"),
            "primary_topic": member.get("primary_topic") or cluster.primary_topic,
            "subtopic": member.get("subtopic") or cluster.subtopic,
            "main_entity": member.get("main_entity"),
            "main_event": member.get("main_event"),
            "location": member.get("location"),
            "event_date": member.get("event_date"),
            "cluster_id": cluster.cluster_id,
        }
        if include_published_at:
            content["published_at"] = member.get("published_at")
        contents.append(content)
    return contents

def _preview_item_from_cluster(
    cluster: IssueCluster,
    *,
    cluster_contents: list[dict[str, Any]],
) -> dict[str, Any]:
    representative_captions = [
        str(member.get("caption_clean") or "")
        for member in _representative_members(cluster.members, cluster.centroid)[:3]
        if str(member.get("caption_clean") or "").strip()
    ]
    return {
        "cluster_run_id": None,
        "cluster_id": cluster.cluster_id,
        "primary_topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "status": "PREVIEW",
        "generated_issue_id": None,
        "member_count": len(cluster.members),
        "mean_similarity": cluster.mean_pairwise_similarity,
        "min_similarity": cluster.min_pairwise_similarity,
        "p10_similarity": cluster.p10_pairwise_similarity,
        "mean_cluster_probability": _mean_or_none(
            [member.get("cluster_probability") for member in cluster.members]
        ),
        "max_cluster_outlier_score": _max_or_none(
            [member.get("cluster_outlier_score") for member in cluster.members]
        ),
        "representative_captions": representative_captions,
        "cluster_view": _build_issue_cluster_view(cluster_contents),
    }


__all__ = [name for name in globals() if not name.startswith("__")]
