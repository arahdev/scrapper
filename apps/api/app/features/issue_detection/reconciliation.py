# ruff: noqa: F403,F405
"""Reconcile Job 5 new issues against the preexisting issue snapshot."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def _capture_preexisting_issue_ids() -> set[int]:
    issues = list_merge_candidate_issues(
        window_days=settings.issue_detection_merge_window_days,
        limit=settings.issue_detection_max_clusters_per_run * 20,
    )
    issue_ids = {int(issue["id"]) for issue in issues}
    logger.warning(
        "Issue detection preexisting issue snapshot captured: preexisting_snapshot_count=%s",
        len(issue_ids),
    )
    return issue_ids

def _reconcile_new_issues_with_preexisting(
    *,
    new_issue_ids: list[int],
    preexisting_issue_ids: set[int],
    llm_client: LlmClient | None,
    job_id: Any | None,
) -> int:
    normalized_new_ids = [int(issue_id) for issue_id in new_issue_ids]
    normalized_preexisting_ids = {int(issue_id) for issue_id in preexisting_issue_ids}
    if not normalized_new_ids or not normalized_preexisting_ids:
        logger.warning(
            "Issue detection new-preexisting reconciliation skipped: job_id=%s preexisting_snapshot_count=%s new_this_cycle_count=%s reason=empty_side",
            job_id,
            len(normalized_preexisting_ids),
            len(normalized_new_ids),
        )
        return 0

    loaded_issues = list_issues_by_ids(issue_ids=set(normalized_new_ids) | normalized_preexisting_ids)
    issue_by_id = {int(issue["id"]): issue for issue in loaded_issues}
    surviving_preexisting = [
        issue_by_id[issue_id]
        for issue_id in sorted(normalized_preexisting_ids)
        if issue_id in issue_by_id
    ]
    merged_count = 0
    candidate_pair_count = 0
    evaluated_pair_count = 0
    auto_merge_count = 0
    merge_candidate_count = 0
    do_not_merge_count = 0
    skipped_count = 0
    consumed_new_ids: set[int] = set()

    for new_issue_id in normalized_new_ids:
        if new_issue_id in consumed_new_ids:
            skipped_count += 1
            continue
        new_issue = issue_by_id.get(new_issue_id)
        if new_issue is None:
            skipped_count += 1
            logger.warning(
                "Issue detection new-preexisting reconciliation skipped: job_id=%s new_issue_id=%s reason=new_issue_not_eligible",
                job_id,
                new_issue_id,
            )
            continue
        ranked_candidates = _rank_preexisting_issue_candidates(
            new_issue,
            surviving_preexisting,
            top_k=settings.issue_merge_backfill_top_k,
        )
        candidate_pair_count += len(ranked_candidates)
        if not ranked_candidates:
            skipped_count += 1
            logger.warning(
                "Issue detection new-preexisting reconciliation skipped: job_id=%s new_issue_id=%s reason=no_preexisting_candidates",
                job_id,
                new_issue_id,
            )
            continue
        for preexisting_issue, candidate_similarity in ranked_candidates:
            preexisting_issue_id = int(preexisting_issue["id"])
            outcome = _evaluate_issue_merge_pair(
                new_issue,
                preexisting_issue,
                llm_client=llm_client,
                auto_merge_reason="job5_new_issue_merged_into_preexisting",
                llm_auto_merge_reason="job5_llm_validated_new_issue_merged_into_preexisting",
                record_final_do_not_merge=False,
                do_not_merge_reason="job5_new_preexisting_do_not_merge",
                preferred_survivor_issue_id=preexisting_issue_id,
            )
            if outcome["action"] == "SKIPPED_HISTORY":
                skipped_count += 1
                logger.warning(
                    "Issue detection new-preexisting pair skipped: job_id=%s new_issue_id=%s preexisting_issue_id=%s reason=guarded_by_previous_do_not_merge",
                    job_id,
                    new_issue_id,
                    preexisting_issue_id,
                )
                continue
            evaluated_pair_count += 1
            if outcome["action"] == "MERGE_CANDIDATE":
                merge_candidate_count += 1
            elif outcome["action"] == "DO_NOT_MERGE":
                do_not_merge_count += 1
            logger.warning(
                "Issue detection new-preexisting pair evaluated: job_id=%s new_issue_id=%s preexisting_issue_id=%s new_issue_scope=%s preexisting_issue_scope=%s candidate_similarity=%.4f merge_score=%s decision=%s new_event_date=%s new_event_start_date=%s new_event_end_date=%s preexisting_event_date=%s preexisting_event_start_date=%s preexisting_event_end_date=%s temporal_relation=%s shared_case_anchors=%s conflict_reasons=%s reason=%s survivor_issue_id=%s source_issue_id=%s",
                job_id,
                new_issue_id,
                preexisting_issue_id,
                new_issue.get("issue_scope"),
                preexisting_issue.get("issue_scope"),
                candidate_similarity,
                outcome.get("merge_score"),
                outcome["action"],
                new_issue.get("event_date"),
                new_issue.get("event_start_date"),
                new_issue.get("event_end_date"),
                preexisting_issue.get("event_date"),
                preexisting_issue.get("event_start_date"),
                preexisting_issue.get("event_end_date"),
                _specific_event_temporal_relation(new_issue, preexisting_issue),
                outcome.get("shared_case_anchors") or [],
                outcome.get("conflict_reasons") or [],
                outcome.get("reason"),
                outcome.get("survivor_issue_id"),
                outcome.get("source_issue_id"),
            )
            if outcome["action"] == "AUTO_MERGE":
                auto_merge_count += 1
                merged_count += 1
                consumed_new_ids.add(new_issue_id)
                refreshed_survivor = list_issues_by_ids(issue_ids=[preexisting_issue_id])
                if refreshed_survivor:
                    issue_by_id[preexisting_issue_id] = refreshed_survivor[0]
                    surviving_preexisting = [
                        refreshed_survivor[0] if int(issue["id"]) == preexisting_issue_id else issue
                        for issue in surviving_preexisting
                    ]
                break

    logger.warning(
        "Issue detection new-preexisting reconciliation finished: job_id=%s preexisting_snapshot_count=%s surviving_preexisting_count=%s new_this_cycle_count=%s candidate_pair_count=%s evaluated_pair_count=%s auto_merge_count=%s merge_candidate_count=%s do_not_merge_count=%s merged_count=%s skipped_count=%s",
        job_id,
        len(normalized_preexisting_ids),
        len(surviving_preexisting),
        len(normalized_new_ids),
        candidate_pair_count,
        evaluated_pair_count,
        auto_merge_count,
        merge_candidate_count,
        do_not_merge_count,
        merged_count,
        skipped_count,
    )
    return merged_count

def _rank_preexisting_issue_candidates(
    new_issue: dict[str, Any],
    preexisting_issues: list[dict[str, Any]],
    *,
    top_k: int,
) -> list[tuple[dict[str, Any], float]]:
    ranked: list[tuple[dict[str, Any], float]] = []
    new_canonical = list(new_issue.get("canonical_embedding") or new_issue.get("centroid_embedding") or [])
    new_centroid = list(new_issue.get("centroid_embedding") or new_canonical)
    for candidate in preexisting_issues:
        if int(candidate["id"]) == int(new_issue["id"]):
            continue
        if candidate.get("primary_topic") != new_issue.get("primary_topic"):
            continue
        candidate_canonical = list(candidate.get("canonical_embedding") or candidate.get("centroid_embedding") or [])
        candidate_centroid = list(candidate.get("centroid_embedding") or candidate_canonical)
        similarity = max(
            _cosine(new_canonical, candidate_canonical),
            _cosine(new_centroid, candidate_centroid),
        )
        if similarity < settings.issue_detection_member_borderline_threshold:
            continue
        ranked.append((candidate, float(similarity)))
    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked[: max(1, int(top_k))]


__all__ = [name for name in globals() if not name.startswith("__")]
