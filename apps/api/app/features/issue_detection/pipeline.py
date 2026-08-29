# ruff: noqa: F403,F405
"""Orchestrate issue detection and cluster preview pipeline steps."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def run_issue_detection_pipeline(
    payload: IssueDetectionRunRequest,
    *,
    llm_client: LlmClient | None = None,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection pipeline started: platform=%s batch_size=%s force_reprocess=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
    )
    embeddings = generate_pending_embeddings(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", embeddings.step, embeddings.model_dump(mode="json"))
    clustering = cluster_pending_contents(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", clustering.step, clustering.model_dump(mode="json"))
    generated = generate_issues(payload, llm_client=llm_client, job_id=job_id)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", generated.step, generated.model_dump(mode="json"))
    merged = int(getattr(generated, "issues_updated", 0) or 0)
    lifecycle = update_issue_lifecycle(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", lifecycle.step, lifecycle.model_dump(mode="json"))
    logger.warning(
        "Issue detection pipeline finished: platform=%s processed=%s assigned=%s clusters=%s issues_created=%s merged=%s issues_updated=%s",
        payload.platform,
        embeddings.processed + generated.processed,
        generated.assigned,
        generated.clusters,
        generated.issues_created,
        merged,
        lifecycle.issues_updated,
    )
    return IssueDetectionRunResponse(
        step="run_issue_detection_pipeline",
        processed=embeddings.processed + generated.processed,
        assigned=generated.assigned,
        pending=generated.pending,
        low_confidence=generated.low_confidence,
        failed=embeddings.failed + generated.failed,
        clusters=generated.clusters,
        issues_created=generated.issues_created,
        issues_updated=lifecycle.issues_updated + merged,
        rejected_clusters=generated.rejected_clusters,
    )

def run_cluster_preview_pipeline(
    payload: IssueDetectionRunRequest,
    *,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection preview pipeline started: platform=%s batch_size=%s force_reprocess=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
    )
    embeddings = generate_pending_embeddings(payload)
    clusters = _cluster_pending(payload)
    range_start, range_end = _cluster_range(payload)
    cluster_payloads = [_cluster_snapshot_payload(cluster) for cluster in clusters]
    cluster_run_id = None
    if not payload.force_reprocess:
        cluster_run_id = find_reusable_cluster_preview_run(
            platform=payload.platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            backfill_mode=payload.backfill_mode,
            range_start=range_start,
            range_end=range_end,
            source_job_id=job_id,
            payload=payload.model_dump(mode="json"),
            clusters=cluster_payloads,
        )
    if cluster_run_id is None:
        clusters = _annotate_duplicate_preview_clusters(clusters, payload)
        cluster_payloads = [_cluster_snapshot_payload(cluster) for cluster in clusters]
        cluster_run_id = create_cluster_preview_run(
            platform=payload.platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            backfill_mode=payload.backfill_mode,
            range_start=range_start,
            range_end=range_end,
            source_job_id=job_id,
            payload=payload.model_dump(mode="json"),
            clusters=cluster_payloads,
        )
    else:
        logger.warning(
            "Issue detection preview pipeline reused existing run: platform=%s cluster_run_id=%s clusters=%s",
            payload.platform,
            cluster_run_id,
            len(clusters),
        )
    logger.warning(
        "Issue detection preview pipeline finished: platform=%s processed=%s pending=%s clusters=%s cluster_run_id=%s",
        payload.platform,
        embeddings.processed + sum(len(cluster.members) for cluster in clusters),
        0,
        len(clusters),
        cluster_run_id,
    )
    return IssueDetectionRunResponse(
        step="run_cluster_preview_pipeline",
        processed=embeddings.processed + sum(len(cluster.members) for cluster in clusters),
        pending=0,
        failed=embeddings.failed,
        clusters=len(clusters),
    )


__all__ = [name for name in globals() if not name.startswith("__")]
