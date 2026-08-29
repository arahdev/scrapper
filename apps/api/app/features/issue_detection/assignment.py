# ruff: noqa: F403,F405
"""Score content members against issues and persist assignment decisions."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def assign_existing_issues(payload: IssueDetectionRunRequest) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection assignment started: platform=%s batch_size=%s force_reprocess=%s threshold=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
        settings.issue_detection_existing_issue_threshold,
    )
    candidates = list_assignment_candidates(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=min(payload.batch_size, settings.issue_detection_max_assignments_per_run),
        window_days=settings.issue_detection_candidate_window_days,
        force_reprocess=payload.force_reprocess,
    )
    if not candidates:
        logger.warning("Issue detection assignment no candidates: platform=%s", payload.platform)
        _log_candidate_diagnostics(payload.platform)
        return IssueDetectionRunResponse(step="assign_existing_issues")

    assigned = 0
    issue_cache: dict[str, list[dict[str, Any]]] = {}
    for item in candidates:
        topic = str(item["primary_topic"])
        issues = issue_cache.setdefault(
            topic,
            list_active_issues(
                primary_topic=topic,
                window_days=settings.issue_detection_candidate_window_days,
            ),
        )
        candidate_facts = _extract_event_facts(
            caption=str(item.get("caption_clean") or ""),
            published_at=item.get("published_at"),
            main_event=item.get("main_event"),
            main_entity=item.get("main_entity"),
            location=item.get("location"),
            event_date=item.get("event_date"),
        )
        compatible_issues = [
            issue
            for issue in issues
            if _should_compare_despite_subtopic_mismatch(
                left_subtopic=item.get("subtopic"),
                right_subtopic=issue.get("subtopic"),
                left_facts=candidate_facts,
                right_facts=_issue_facts(issue),
                left_scope=None,
                right_scope=issue.get("issue_scope"),
            )
        ]
        match = _best_issue_match(item, compatible_issues, topic=topic)
        if match is None:
            continue
        match_similarity = float(match["similarity"])
        if not _is_existing_issue_match_assignable(match):
            logger.warning(
                "Issue detection assignment skipped incompatible existing issue: content_id=%s issue_id=%s similarity=%.4f relation_type=%s case_anchor_compatible=%s shared_case_anchors=%s conflict_reasons=%s",
                int(item["id"]),
                match["issue_id"],
                match_similarity,
                match.get("relation_type"),
                match.get("case_anchor_compatible"),
                match.get("shared_case_anchors"),
                match.get("event_consistency_reasons"),
            )
            continue
        event_consistency_status = str(match.get("event_consistency_status") or "UNKNOWN")
        event_consistency_reasons = list(match.get("event_consistency_reasons") or [])

        assign_content_to_issue(
            content_id=int(item["id"]),
            issue_id=int(match["issue_id"]),
            similarity=float(match["similarity"]),
            assignment_version=settings.issue_detection_assignment_version,
            update_centroid=(
                float(match["similarity"]) >= settings.issue_detection_centroid_update_threshold
                and event_consistency_status != "INCONSISTENT"
            ),
            content_embedding=item["embedding"],
            similarity_source="EXISTING_ISSUE_CENTROID",
            event_consistency_status=event_consistency_status,
            event_consistency_reasons=event_consistency_reasons,
            relation_type=str(match.get("relation_type") or "CORE_EVENT"),
            shared_case_anchors=list(match.get("shared_case_anchors") or []),
            assignment_reason=str(match.get("assignment_reason") or "existing_issue_match"),
        )
        assigned += 1

    logger.warning(
        "Issue detection assignment finished: platform=%s processed=%s assigned=%s pending=%s topics=%s",
        payload.platform,
        len(candidates),
        assigned,
        len(candidates) - assigned,
        sorted(issue_cache.keys()),
    )
    return IssueDetectionRunResponse(
        step="assign_existing_issues",
        processed=len(candidates),
        assigned=assigned,
        pending=len(candidates) - assigned,
    )

def _results_without_issue_assignment(
    results: list[dict[str, Any]],
    *,
    reason_prefix: str,
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in results:
        similarity = float(item.get("similarity") or 0.0)
        if similarity >= settings.issue_detection_member_borderline_threshold:
            status = "LOW_CONFIDENCE"
            relation_type = "LOW_CONFIDENCE"
        else:
            status = "PENDING"
            relation_type = "REJECTED"
        normalized.append(
            {
                **item,
                "assignment_status": status,
                "relation_type": relation_type,
                "assignment_reason": f"{reason_prefix}:{item.get('assignment_reason') or 'no_issue_selected'}",
            }
        )
    return normalized

def _score_cluster_members_against_issue(
    cluster: IssueCluster,
    representation_embedding: list[float],
    *,
    issue_metadata: dict[str, Any],
    similarity_source: str = "NEW_ISSUE_CANONICAL_REPRESENTATION",
    assignment_reason_prefix: str | None = None,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    issue_facts = _issue_facts(issue_metadata)
    for member in cluster.members:
        semantic_similarity = _cosine(member["embedding"], representation_embedding)
        content_facts = _extract_event_facts(
            caption=str(member.get("caption_clean") or ""),
            published_at=member.get("published_at"),
            main_event=member.get("main_event"),
            main_entity=member.get("main_entity"),
            location=member.get("location"),
            event_date=member.get("event_date"),
        )
        consistency = _check_event_consistency(
            content_facts,
            issue_facts,
        )
        shared_case_anchors = _sanitize_shared_case_anchors(
            _shared_case_anchors(content_facts, issue_facts),
            consistency["reasons"],
        )
        assignment_reason = "below_threshold"
        if (
            semantic_similarity >= settings.issue_detection_assignment_threshold
            and consistency["status"] in {"CONSISTENT", "UNKNOWN"}
        ):
            relation_type = "CORE_EVENT"
            status = "ASSIGNED"
            assignment_reason = "similarity_above_threshold_no_conflict"
        elif (
            semantic_similarity >= settings.issue_detection_member_borderline_threshold
            and consistency["status"] in {"CONSISTENT", "UNKNOWN", "PARTIAL"}
            and shared_case_anchors
        ):
            relation_type = "RELATED_UPDATE"
            status = "ASSIGNED"
            assignment_reason = "borderline_similarity_shared_case_anchor"
        elif semantic_similarity >= settings.issue_detection_member_borderline_threshold:
            relation_type = "LOW_CONFIDENCE"
            status = "LOW_CONFIDENCE"
            assignment_reason = "borderline_similarity_without_case_anchor"
        else:
            relation_type = "REJECTED"
            status = "PENDING"
        stored_assignment_reason = (
            f"{assignment_reason_prefix}:{assignment_reason}" if assignment_reason_prefix else assignment_reason
        )
        consistency_reason = ",".join(consistency["reasons"]) if consistency["reasons"] else ""
        logger.warning(
            "Issue detection issue member scored: cluster_id=%s content_id=%s similarity=%.4f relation_type=%s shared_case_anchors=%s assignment_status=%s assignment_reason=%s",
            cluster.cluster_id,
            int(member["id"]),
            semantic_similarity,
            relation_type,
            shared_case_anchors,
            status,
            stored_assignment_reason if not consistency_reason else f"{stored_assignment_reason}:{consistency_reason}",
        )
        results.append(
            {
                "id": int(member["id"]),
                "assignment_status": status,
                "similarity": float(semantic_similarity),
                "similarity_source": similarity_source,
                "event_consistency_status": consistency["status"],
                "event_consistency_reasons": consistency["reasons"],
                "relation_type": relation_type,
                "shared_case_anchors": shared_case_anchors,
                "assignment_reason": stored_assignment_reason,
                "cluster_probability": member.get("cluster_probability"),
                "cluster_outlier_score": member.get("cluster_outlier_score"),
            }
        )
    return results


__all__ = [name for name in globals() if not name.startswith("__")]
