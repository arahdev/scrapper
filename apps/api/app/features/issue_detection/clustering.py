# ruff: noqa: F403,F405
"""Load pending candidates and build coarse issue clusters."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def cluster_pending_contents(payload: IssueDetectionRunRequest) -> IssueDetectionRunResponse:
    cluster_window_days = _cluster_window_days(payload)
    logger.warning(
        "Issue detection clustering started: platform=%s backfill_mode=%s backfill_days=%s cluster_window_days=%s min_contents=%s cohesion_threshold=%s",
        payload.platform,
        payload.backfill_mode,
        settings.issue_detection_backfill_days,
        cluster_window_days,
        settings.issue_detection_cluster_min_contents,
        settings.issue_detection_cluster_cohesion_threshold,
    )
    clusters = _cluster_pending(payload)
    _replace_pending_cluster_members(payload, clusters)
    logger.warning(
        "Issue detection clustering finished: platform=%s clusters=%s clustered_contents=%s",
        payload.platform,
        len(clusters),
        sum(len(cluster.members) for cluster in clusters),
    )
    return IssueDetectionRunResponse(
        step="cluster_pending_contents",
        processed=sum(len(cluster.members) for cluster in clusters),
        clusters=len(clusters),
    )

def _cluster_range(payload: IssueDetectionRunRequest) -> tuple[datetime, datetime]:
    range_days = settings.issue_detection_backfill_days if payload.backfill_mode else _cluster_window_days(payload)
    range_end = datetime.now(UTC)
    return range_end - timedelta(days=range_days), range_end

def _cluster_window_days(payload: IssueDetectionRunRequest) -> int:
    configured_window_days = int(settings.issue_detection_cluster_window_days)
    if payload.backfill_mode and configured_window_days == DEFAULT_CLUSTER_WINDOW_DAYS:
        return DEFAULT_BACKFILL_CLUSTER_WINDOW_DAYS
    return configured_window_days

def _cluster_snapshot_payload(cluster: IssueCluster) -> dict[str, Any]:
    return {
        "cluster_id": cluster.cluster_id,
        "primary_topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "status": cluster.preview_status,
        "dominant_subtopic": cluster.subtopic,
        "subtopic_distribution": cluster.subtopic_distribution or {},
        "subtopic_consistency_ratio": cluster.subtopic_consistency_ratio,
        "mean_pairwise_similarity": cluster.mean_pairwise_similarity,
        "min_pairwise_similarity": cluster.min_pairwise_similarity,
        "p10_pairwise_similarity": cluster.p10_pairwise_similarity,
        "cluster_diameter": cluster.cluster_diameter,
        "detected_subcluster_count": cluster.detected_subcluster_count,
        "members": cluster.members,
    }

def _cluster_pending(payload: IssueDetectionRunRequest) -> list[IssueCluster]:
    try:
        import hdbscan
    except ImportError as exc:
        raise IssueDetectionError("hdbscan belum terpasang.") from exc

    cluster_window_days = _cluster_window_days(payload)
    candidates = list_cluster_candidates(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        backfill_days=settings.issue_detection_backfill_days if payload.backfill_mode else cluster_window_days,
        limit=None,
        force_reprocess=payload.force_reprocess,
    )
    grouped = _group_cluster_candidates_by_window(candidates, payload=payload)
    candidate_status_counts = _assignment_status_distribution(candidates)
    logger.warning(
        "Issue detection clustering candidates loaded: platform=%s backfill_mode=%s cluster_window_days=%s groups=%s total_contents=%s assignment_status_distribution=%s low_confidence_retry_limit=%s",
        payload.platform,
        payload.backfill_mode,
        cluster_window_days,
        len(grouped),
        sum(len(members) for members in grouped.values()),
        candidate_status_counts,
        settings.issue_detection_low_confidence_cluster_retry_limit,
    )
    if grouped:
        logger.warning(
            "Issue detection clustering topic distribution: platform=%s distribution=%s",
            payload.platform,
            {topic: len(members) for topic, members in grouped.items()},
        )
    if not grouped:
        _log_candidate_diagnostics(payload.platform)
    clusters: list[IssueCluster] = []
    clustered_content_ids: set[int] = set()
    for group_key, members in grouped.items():
        topic, window_start, window_end = _parse_group_key(group_key)
        subtopic_distribution = _subtopic_distribution(members)
        logger.warning(
            "Issue detection clustering group candidates: topic=%s window=%s..%s candidate_count=%s subtopic_distribution=%s",
            topic,
            window_start.isoformat(),
            window_end.isoformat(),
            len(members),
            subtopic_distribution,
        )
        members = [member for member in members if int(member["id"]) not in clustered_content_ids]
        if len(members) < settings.issue_detection_cluster_min_contents:
            logger.warning(
                "Issue detection cluster rejected: topic=%s window=%s..%s reason=below_min_contents member_count=%s min_contents=%s subtopic_distribution=%s",
                topic,
                window_start.isoformat(),
                window_end.isoformat(),
                len(members),
                settings.issue_detection_cluster_min_contents,
                _subtopic_distribution(members),
            )
            continue
        clusterer = hdbscan.HDBSCAN(
            min_cluster_size=settings.issue_detection_cluster_min_contents,
            min_samples=settings.issue_detection_hdbscan_min_samples,
            metric="euclidean",
            prediction_data=False,
        )
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=".*force_all_finite.*ensure_all_finite.*",
                category=FutureWarning,
            )
            labels = clusterer.fit_predict([member["embedding"] for member in members])
        probabilities = getattr(clusterer, "probabilities_", [None] * len(members))
        outlier_scores = getattr(clusterer, "outlier_scores_", [None] * len(members))
        logger.warning(
            "Issue detection clustering labels: topic=%s window=%s..%s candidates=%s subtopic_distribution=%s labels=%s noise_count=%s cluster_count=%s",
            topic,
            window_start.isoformat(),
            window_end.isoformat(),
            len(members),
            _subtopic_distribution(members),
            _cluster_label_distribution(labels),
            _cluster_label_distribution(labels).get(-1, 0),
            len([label for label in set(labels) if int(label) != -1]),
        )
        for label in sorted(set(labels)):
            if label == -1:
                continue
            labeled_members = []
            for member, member_label, probability, outlier_score in zip(
                members,
                labels,
                probabilities,
                outlier_scores,
                strict=True,
            ):
                if int(member_label) != int(label):
                    continue
                labeled = dict(member)
                labeled["cluster_probability"] = float(probability) if probability is not None else None
                labeled["cluster_outlier_score"] = float(outlier_score) if outlier_score is not None else None
                labeled_members.append(labeled)
            subclusters = _split_cluster_with_agglomerative(
                topic=topic,
                subtopic=_dominant_subtopic(labeled_members),
                label=int(label),
                members=labeled_members,
                window_start=window_start,
                window_end=window_end,
            )
            for subcluster_index, subcluster_members in enumerate(subclusters, start=1):
                cluster = _build_valid_cluster(
                    topic,
                    _dominant_subtopic(subcluster_members),
                    int(label),
                    subcluster_members,
                    subcluster_index=subcluster_index,
                    detected_subcluster_count=len(subclusters),
                    window_start=window_start,
                    window_end=window_end,
                )
                if cluster is not None:
                    refined_clusters = _refine_candidate_clusters([cluster])
                    clusters.extend(refined_clusters)
                    clustered_content_ids.update(
                        int(item["id"])
                        for refined_cluster in refined_clusters
                        for item in refined_cluster.members
                    )
                    if len(clusters) >= settings.issue_detection_max_clusters_per_run:
                        return clusters[: settings.issue_detection_max_clusters_per_run]
    return clusters

def _build_valid_cluster(
    topic: str,
    subtopic: str | None,
    label: int,
    members: list[dict[str, Any]],
    *,
    subcluster_index: int,
    detected_subcluster_count: int,
    window_start: datetime,
    window_end: datetime,
) -> IssueCluster | None:
    if len(members) < settings.issue_detection_cluster_min_contents:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s window=%s..%s reason=below_min_contents member_count=%s min_contents=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            len(members),
            settings.issue_detection_cluster_min_contents,
        )
        return None
    valid_members, excluded_members = _exclude_low_membership_members(members)
    if excluded_members:
        logger.warning(
            "Issue detection cluster membership filtered: topic=%s subtopic=%s label=%s window=%s..%s excluded_ids=%s probabilities=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            [int(item["id"]) for item in excluded_members],
            {int(item["id"]): item.get("cluster_probability") for item in excluded_members},
        )
    if len(valid_members) < settings.issue_detection_cluster_min_contents:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s window=%s..%s reason=low_membership member_count=%s min_contents=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            len(valid_members),
            settings.issue_detection_cluster_min_contents,
        )
        return None
    valid_members, metadata_excluded_members = _refine_cluster_members_by_event_metadata(valid_members)
    if metadata_excluded_members:
        logger.warning(
            "Issue detection cluster metadata refined: topic=%s subtopic=%s label=%s window=%s..%s excluded_ids=%s remaining_count=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            [int(item["id"]) for item in metadata_excluded_members],
            len(valid_members),
        )
    vectors = [member["embedding"] for member in valid_members]
    metrics = _cluster_quality_metrics(vectors)
    cohesion = metrics["mean_pairwise_similarity"]
    if cohesion < settings.issue_detection_cluster_cohesion_threshold:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s window=%s..%s reason=low_cohesion cohesion=%.4f threshold=%.4f member_count=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            cohesion,
            settings.issue_detection_cluster_cohesion_threshold,
            len(valid_members),
        )
        return None
    if metrics["p10_pairwise_similarity"] < settings.issue_detection_cluster_p10_similarity_threshold:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s subcluster=%s window=%s..%s reason=low_p10_similarity p10=%.4f threshold=%.4f member_count=%s",
            topic,
            subtopic,
            label,
            subcluster_index,
            window_start.isoformat(),
            window_end.isoformat(),
            metrics["p10_pairwise_similarity"],
            settings.issue_detection_cluster_p10_similarity_threshold,
            len(valid_members),
        )
        return None
    duplicate_dominance = _duplicate_dominance(vectors)
    if duplicate_dominance > settings.issue_detection_duplicate_dominance_threshold:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s window=%s..%s reason=duplicate_dominance dominance=%.4f threshold=%.4f member_count=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            duplicate_dominance,
            settings.issue_detection_duplicate_dominance_threshold,
            len(valid_members),
        )
        return None
    subtopic_distribution = _subtopic_distribution(valid_members)
    dominant_subtopic = _dominant_subtopic(valid_members)
    dominant_ratio = _subtopic_consistency_ratio(valid_members)
    if dominant_ratio < settings.issue_detection_cluster_dominant_subtopic_ratio_threshold:
        logger.warning(
            "Issue detection cluster subtopic diagnostic: topic=%s dominant_subtopic=%s label=%s window=%s..%s subtopic_consistency_ratio=%.4f threshold=%s member_count=%s subtopic_distribution=%s",
            topic,
            dominant_subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            dominant_ratio,
            settings.issue_detection_cluster_dominant_subtopic_ratio_threshold,
            len(valid_members),
            subtopic_distribution,
        )
    centroid = _centroid(vectors)
    representatives = _representative_members(valid_members, centroid)
    logger.warning(
        "Issue detection cluster accepted: topic=%s dominant_subtopic=%s label=%s subcluster=%s/%s window=%s..%s member_count=%s mean_pairwise_similarity=%.4f min_pairwise_similarity=%.4f p10_pairwise_similarity=%.4f cluster_diameter=%.4f subtopic_consistency_ratio=%.4f subtopic_distribution=%s representative_content_ids=%s",
        topic,
        dominant_subtopic,
        label,
        subcluster_index,
        detected_subcluster_count,
        window_start.isoformat(),
        window_end.isoformat(),
        len(valid_members),
        metrics["mean_pairwise_similarity"],
        metrics["min_pairwise_similarity"],
        metrics["p10_pairwise_similarity"],
        metrics["cluster_diameter"],
        dominant_ratio,
        subtopic_distribution,
        [int(item["id"]) for item in representatives],
    )
    return IssueCluster(
        cluster_id=_build_cluster_id(
            topic=topic,
            subtopic=subtopic,
            window_start=window_start,
            window_end=window_end,
            label=(label * 100) + subcluster_index,
            members=valid_members,
        ),
        primary_topic=topic,
        subtopic=dominant_subtopic,
        members=valid_members,
        centroid=centroid,
        cohesion=cohesion,
        mean_pairwise_similarity=metrics["mean_pairwise_similarity"],
        min_pairwise_similarity=metrics["min_pairwise_similarity"],
        p10_pairwise_similarity=metrics["p10_pairwise_similarity"],
        cluster_diameter=metrics["cluster_diameter"],
        detected_subcluster_count=detected_subcluster_count,
        representative_content_ids=[int(item["id"]) for item in representatives],
        window_start=window_start,
        window_end=window_end,
        subtopic_distribution=subtopic_distribution,
        subtopic_consistency_ratio=dominant_ratio,
    )

def _group_cluster_candidates_by_window(
    candidates: list[dict[str, Any]],
    *,
    payload: IssueDetectionRunRequest,
) -> dict[str, list[dict[str, Any]]]:
    if not candidates:
        return {}
    now = datetime.now(UTC)
    window_days = _cluster_window_days(payload)
    range_days = settings.issue_detection_backfill_days if payload.backfill_mode else window_days
    windows = _build_cluster_windows(
        now=now,
        range_days=range_days,
        window_days=window_days,
        step_days=window_days,
    )
    grouped: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        seen_at = _coerce_datetime_utc(candidate.get("seen_at"))
        if seen_at is None:
            continue
        topic = str(candidate["primary_topic"])
        for window_start, window_end in windows:
            if window_start <= seen_at < window_end:
                key = _group_key(topic, window_start, window_end)
                bucket = grouped.setdefault(key, [])
                if len(bucket) < settings.issue_detection_max_cluster_contents_per_topic:
                    bucket.append(candidate)
    return grouped

def _cluster_from_stored(item: dict[str, Any]) -> IssueCluster:
    members = list(item["members"])
    vectors = [member["embedding"] for member in members]
    centroid = _centroid(vectors)
    metrics = _cluster_quality_metrics(vectors)
    representatives = _representative_members(members, centroid)
    return IssueCluster(
        cluster_id=str(item["cluster_id"]),
        primary_topic=str(item["primary_topic"]),
        subtopic=item.get("subtopic") or _dominant_subtopic(members),
        members=members,
        centroid=centroid,
        cohesion=metrics["mean_pairwise_similarity"],
        mean_pairwise_similarity=metrics["mean_pairwise_similarity"],
        min_pairwise_similarity=metrics["min_pairwise_similarity"],
        p10_pairwise_similarity=metrics["p10_pairwise_similarity"],
        cluster_diameter=metrics["cluster_diameter"],
        detected_subcluster_count=int(item.get("detected_subcluster_count") or 1),
        representative_content_ids=[int(member["id"]) for member in representatives],
        subtopic_distribution=_subtopic_distribution(members),
        subtopic_consistency_ratio=_subtopic_consistency_ratio(members),
    )

def _micro_clusters_from_pending(
    payload: IssueDetectionRunRequest,
    *,
    excluded_content_ids: set[int],
    limit: int,
) -> list[IssueCluster]:
    if limit <= 0:
        return []
    candidates = [
        item
        for item in list_cluster_candidates(
            platform=payload.platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            backfill_days=settings.issue_detection_backfill_days if payload.backfill_mode else _cluster_window_days(payload),
            limit=None,
            force_reprocess=False,
        )
        if int(item["id"]) not in excluded_content_ids
    ]
    grouped = _group_cluster_candidates_by_window(candidates, payload=payload)
    micro_clusters: list[IssueCluster] = []
    for group_key, members in grouped.items():
        if len(members) < 1 or len(members) >= settings.issue_detection_cluster_min_contents:
            continue
        topic, window_start, window_end = _parse_group_key(group_key)
        vectors = [member["embedding"] for member in members]
        metrics = _cluster_quality_metrics(vectors)
        centroid = _centroid(vectors)
        label = int(sha1(f"micro:{group_key}:{_ids_hash(members)}".encode("utf-8")).hexdigest()[:6], 16)
        cluster = IssueCluster(
            cluster_id=_build_cluster_id(
                topic=topic,
                subtopic=_dominant_subtopic(members),
                window_start=window_start,
                window_end=window_end,
                label=label,
                members=members,
            ),
            primary_topic=topic,
            subtopic=_dominant_subtopic(members),
            members=members,
            centroid=centroid,
            cohesion=metrics["mean_pairwise_similarity"],
            mean_pairwise_similarity=metrics["mean_pairwise_similarity"],
            min_pairwise_similarity=metrics["min_pairwise_similarity"],
            p10_pairwise_similarity=metrics["p10_pairwise_similarity"],
            cluster_diameter=metrics["cluster_diameter"],
            detected_subcluster_count=1,
            representative_content_ids=[int(item["id"]) for item in _representative_members(members, centroid)],
            window_start=window_start,
            window_end=window_end,
            subtopic_distribution=_subtopic_distribution(members),
            subtopic_consistency_ratio=_subtopic_consistency_ratio(members),
            source_type="MICRO_CLUSTER",
        )
        micro_clusters.append(cluster)
        if len(micro_clusters) >= limit:
            break
    if micro_clusters:
        logger.warning(
            "Issue detection micro clusters prepared: platform=%s micro_clusters=%s contents=%s",
            payload.platform,
            len(micro_clusters),
            sum(len(cluster.members) for cluster in micro_clusters),
        )
    return micro_clusters

def _split_cluster_with_agglomerative(
    *,
    topic: str,
    subtopic: str | None,
    label: int,
    members: list[dict[str, Any]],
    window_start: datetime,
    window_end: datetime,
) -> list[list[dict[str, Any]]]:
    if len(members) < settings.issue_detection_cluster_min_contents:
        return [members]
    try:
        import numpy as np
        from sklearn.cluster import AgglomerativeClustering
    except ImportError:
        return [members]

    matrix = np.array([member["embedding"] for member in members], dtype="float64")
    similarity = matrix @ matrix.T
    distance = 1.0 - similarity
    try:
        clusterer = AgglomerativeClustering(
            n_clusters=None,
            metric="precomputed",
            linkage="average",
            distance_threshold=settings.issue_detection_subcluster_distance_threshold,
        )
    except TypeError:
        clusterer = AgglomerativeClustering(
            n_clusters=None,
            affinity="precomputed",
            linkage="average",
            distance_threshold=settings.issue_detection_subcluster_distance_threshold,
        )
    labels = clusterer.fit_predict(distance)
    grouped: dict[int, list[dict[str, Any]]] = {}
    for member, sublabel in zip(members, labels, strict=True):
        grouped.setdefault(int(sublabel), []).append(member)
    strong = [
        group
        for group in grouped.values()
        if len(group) >= settings.issue_detection_subcluster_min_contents
    ]
    logger.warning(
        "Issue detection subcluster validation: topic=%s subtopic=%s label=%s window=%s..%s candidates=%s detected_subclusters=%s strong_subclusters=%s",
        topic,
        subtopic,
        label,
        window_start.isoformat(),
        window_end.isoformat(),
        len(members),
        len(grouped),
        [len(group) for group in strong],
    )
    return strong if len(strong) > 1 else [members]

def _build_cluster_windows(
    *,
    now: datetime,
    range_days: int,
    window_days: int,
    step_days: int,
) -> list[tuple[datetime, datetime]]:
    effective_end = now
    earliest_start = effective_end - timedelta(days=range_days)
    cursor = effective_end - timedelta(days=window_days)
    windows: list[tuple[datetime, datetime]] = []
    while cursor >= earliest_start:
        windows.append((cursor, cursor + timedelta(days=window_days)))
        cursor -= timedelta(days=step_days)
    if not windows:
        windows.append((earliest_start, effective_end))
    return sorted(windows, key=lambda item: item[0])

def _build_cluster_id(
    *,
    topic: str,
    subtopic: str | None,
    window_start: datetime,
    window_end: datetime,
    label: int,
    members: list[dict[str, Any]],
) -> str:
    raw = "|".join(
        [
            settings.issue_detection_assignment_version,
            topic,
            subtopic or "NONE",
            window_start.strftime("%Y%m%d"),
            window_end.strftime("%Y%m%d"),
            str(label),
            _ids_hash(members),
        ]
    )
    digest = sha1(raw.encode("utf-8")).hexdigest()[:12]
    topic_part = _safe_index_name(topic)[:18] or "TOPIC"
    subtopic_part = _safe_index_name(subtopic or "NONE")[:18] or "NONE"
    return f"{settings.issue_detection_assignment_version}:{topic_part}:{subtopic_part}:{label}:{digest}"[:80]

def _coerce_datetime_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, datetime):
        raise IssueDetectionError(f"Nilai datetime issue detection tidak valid: {value!r}")
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)

def _group_key(topic: str, window_start: datetime, window_end: datetime) -> str:
    return "|".join(
        [
            topic,
            window_start.isoformat(),
            window_end.isoformat(),
        ]
    )

def _parse_group_key(value: str) -> tuple[str, datetime, datetime]:
    topic, raw_start, raw_end = value.split("|", 2)
    return (
        topic,
        datetime.fromisoformat(raw_start),
        datetime.fromisoformat(raw_end),
    )

def _exclude_low_membership_members(
    members: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    valid: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for member in members:
        probability = member.get("cluster_probability")
        if probability is not None and float(probability) < settings.issue_detection_membership_probability_threshold:
            excluded.append(member)
            continue
        valid.append(member)
    return valid, excluded


__all__ = [name for name in globals() if not name.startswith("__")]
