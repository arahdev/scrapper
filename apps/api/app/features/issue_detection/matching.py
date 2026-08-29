# ruff: noqa: F403,F405
"""Find compatible existing issues for content, clusters, and reopen checks."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def _best_issue_match(
    content: dict[str, Any],
    issues: list[dict[str, Any]],
    *,
    topic: str,
) -> dict[str, Any] | None:
    if not issues:
        return None
    _write_faiss_index(
        name=f"issues-{_safe_index_name(topic)}",
        vectors=[list(map(float, item["centroid_embedding"])) for item in issues],
        ids=[int(item["id"]) for item in issues],
    )
    candidate_facts = _extract_event_facts(
        caption=str(content.get("caption_clean") or ""),
        published_at=content.get("published_at"),
        main_event=content.get("main_event"),
        main_entity=content.get("main_entity"),
        location=content.get("location"),
        event_date=content.get("event_date"),
    )
    best_match: dict[str, Any] | None = None
    for issue in issues:
        subtopic_mismatch = not _subtopic_compatible(content.get("subtopic"), issue.get("subtopic"))
        candidate_match = _score_issue_candidate(
            query_embedding=list(content["embedding"]),
            query_facts=candidate_facts,
            issue=issue,
            subtopic_mismatch=subtopic_mismatch,
        )
        logger.warning(
            "Issue detection existing issue candidate scored: content_id=%s issue_id=%s canonical_similarity=%.4f centroid_similarity=%.4f similarity=%.4f shared_case_anchors=%s conflict_reasons=%s relation_type=%s decision=%s subtopic_mismatch=%s",
            int(content["id"]),
            candidate_match["issue_id"],
            candidate_match["canonical_similarity"],
            candidate_match["centroid_similarity"],
            candidate_match["similarity"],
            candidate_match["shared_case_anchors"],
            candidate_match["event_consistency_reasons"],
            candidate_match["relation_type"],
            "MATCH" if candidate_match["event_consistency_status"] != "INCONSISTENT" else "CONFLICT",
            subtopic_mismatch,
        )
        if (
            best_match is None
            or float(candidate_match["similarity"]) > float(best_match["similarity"])
        ):
            best_match = candidate_match
    return best_match

def _is_existing_issue_match_assignable(match: dict[str, Any] | None) -> bool:
    if match is None:
        return False
    if bool(match.get("reopen_candidate")):
        return _is_closed_issue_reopen_match(match)
    issue_level_decision = match.get("issue_level_decision")
    if issue_level_decision is not None and str(issue_level_decision) not in _ISSUE_REUSE_ALLOWED_DECISIONS:
        return False
    if not bool(match.get("case_anchor_compatible")):
        return False
    conflict_reasons = list(match.get("event_consistency_reasons") or [])
    blocking_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=bool(match.get("same_parent_event")),
    )
    if _has_hard_case_conflict(blocking_conflicts):
        return False
    similarity = float(match.get("similarity") or 0.0)
    relation_type = str(match.get("relation_type") or "")
    if relation_type == "CORE_EVENT":
        return similarity >= settings.issue_detection_existing_issue_threshold
    if relation_type == "RELATED_UPDATE":
        threshold = (
            settings.issue_detection_member_borderline_threshold
            if bool(match.get("same_parent_event"))
            else settings.issue_detection_assignment_threshold
        )
        return (
            similarity >= threshold
            and bool(match.get("shared_case_anchors"))
        )
    return False

def _is_closed_issue_reopen_match(match: dict[str, Any] | None) -> bool:
    if match is None:
        return False
    merge_score = float(match.get("merge_score") or 0.0)
    reopen_threshold = min(0.99, settings.issue_detection_existing_issue_threshold + _REOPEN_THRESHOLD_MARGIN)
    if merge_score < reopen_threshold:
        return False
    conflict_reasons = list(match.get("event_consistency_reasons") or [])
    blocking_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=False,
    )
    if set(blocking_conflicts) & _REOPEN_HARD_CONFLICTS:
        return False
    anchors = set(match.get("shared_case_anchors") or [])
    if not anchors & _REOPEN_STRONG_CASE_ANCHORS:
        return False
    return _case_anchor_compatible(
        anchors,
        blocking_conflicts,
        allow_context_only=False,
        parent_event_compatible=False,
    )

def _score_issue_candidate(
    *,
    query_embedding: list[float],
    query_facts: dict[str, Any],
    issue: dict[str, Any],
    subtopic_mismatch: bool = False,
) -> dict[str, Any]:
    canonical_similarity = _cosine(query_embedding, list(issue.get("canonical_embedding") or issue["centroid_embedding"]))
    centroid_similarity = _cosine(query_embedding, list(issue["centroid_embedding"]))
    issue_facts = _issue_facts(issue)
    consistency = _check_event_consistency(query_facts, issue_facts)
    conflict_reasons = list(consistency["reasons"])
    raw_shared_case_anchors = _shared_case_anchors(query_facts, issue_facts)
    same_parent_event = _same_parent_event_compatible(
        query_facts,
        issue_facts,
        raw_shared_case_anchors,
        conflict_reasons,
    )
    shared_case_anchors = _sanitize_shared_case_anchors(
        raw_shared_case_anchors,
        _compatibility_conflicts(
            conflict_reasons,
            parent_event_compatible=same_parent_event,
        ),
    )
    case_anchor_compatible = _case_anchor_compatible(
        shared_case_anchors,
        conflict_reasons,
        allow_context_only=True,
        parent_event_compatible=same_parent_event,
    )
    similarity = max(canonical_similarity, centroid_similarity)
    if consistency["status"] == "INCONSISTENT" or not case_anchor_compatible:
        similarity = min(similarity, settings.issue_detection_member_borderline_threshold - 0.01)
    elif shared_case_anchors:
        similarity = min(1.0, similarity + 0.02)
    if subtopic_mismatch:
        similarity = max(0.0, similarity - 0.01)
    query_main_entity = _normalize_fact_text(query_facts.get("main_entity"))
    issue_main_entity = _normalize_fact_text(issue_facts.get("main_entity"))
    has_main_entity_shift = bool(
        query_main_entity
        and issue_main_entity
        and not _facts_similar(query_main_entity, issue_main_entity)
        and "entity" in shared_case_anchors
    )
    has_update_level_difference = same_parent_event and bool(
        set(conflict_reasons) & _PARENT_EVENT_UPDATE_CONFLICTS
    )
    has_update_level_difference = has_update_level_difference or has_main_entity_shift
    relation_type = (
        "CORE_EVENT"
        if (
            similarity >= settings.issue_detection_assignment_threshold
            and consistency["status"] in {"CONSISTENT", "UNKNOWN"}
            and case_anchor_compatible
            and not has_update_level_difference
        )
        else "RELATED_UPDATE"
        if (
            similarity >= settings.issue_detection_member_borderline_threshold
            and shared_case_anchors
            and case_anchor_compatible
        )
        else "LOW_CONFIDENCE"
    )
    assignment_reason = (
        "existing_issue_canonical_or_centroid_match"
        if case_anchor_compatible
        else "case_anchor_incompatible"
    )
    return {
        "issue_id": int(issue["id"]),
        "similarity": float(similarity),
        "canonical_similarity": float(canonical_similarity),
        "centroid_similarity": float(centroid_similarity),
        "event_consistency_status": consistency["status"],
        "event_consistency_reasons": conflict_reasons,
        "shared_case_anchors": shared_case_anchors,
        "case_anchor_compatible": case_anchor_compatible,
        "same_parent_event": same_parent_event,
        "relation_type": relation_type,
        "assignment_reason": assignment_reason,
    }

def _cluster_same_event_reuse_decision(
    *,
    candidate_issue: dict[str, Any],
    existing_issue: dict[str, Any],
    candidate_match: dict[str, Any],
    source_type: str,
) -> dict[str, Any]:
    left_facts = _issue_facts(candidate_issue)
    right_facts = _issue_facts(existing_issue)
    conflict_reasons = list(candidate_match.get("event_consistency_reasons") or [])
    anchors = set(candidate_match.get("shared_case_anchors") or [])
    same_parent_event = bool(candidate_match.get("same_parent_event"))
    temporal_relation = _specific_event_temporal_relation(candidate_issue, existing_issue)
    if temporal_relation != "NOT_APPLICABLE" and temporal_relation != "STRONG":
        anchors.discard("event_date")
        if temporal_relation == "SEPARATED" and "specific_event_temporal_mismatch" not in conflict_reasons:
            conflict_reasons.append("specific_event_temporal_mismatch")
        same_parent_event = _same_parent_event_compatible(
            left_facts,
            right_facts,
            anchors,
            conflict_reasons,
        )
    blocking_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=same_parent_event,
    )
    semantic_similarity = float(candidate_match.get("similarity") or 0.0)
    threshold = settings.issue_detection_existing_issue_threshold
    if source_type == "MICRO_CLUSTER":
        threshold = min(0.95, settings.issue_detection_existing_issue_threshold + 0.03)
    has_strong_anchor = _has_sufficient_same_event_anchor(
        left_facts=left_facts,
        right_facts=right_facts,
        shared_case_anchors=anchors,
        same_parent_event=same_parent_event,
        micro_cluster=source_type == "MICRO_CLUSTER",
    )
    localized_location_conflict = _has_localized_location_conflict(
        left_facts=left_facts,
        right_facts=right_facts,
        conflict_reasons=blocking_conflicts,
    )
    topic_conflict = _has_strong_topic_conflict(candidate_issue, existing_issue, anchors)
    specific_event_guard = _specific_event_merge_guard_reason(candidate_issue, existing_issue) is not None
    hard_conflict = (
        str(candidate_match.get("event_consistency_status") or "") == "INCONSISTENT"
        or _has_hard_case_conflict(blocking_conflicts)
        or localized_location_conflict
        or topic_conflict
        or specific_event_guard
    )
    if hard_conflict:
        decision = "DIFFERENT_ISSUE"
    elif semantic_similarity >= threshold and has_strong_anchor:
        decision = "SAME_CASE_UPDATE" if same_parent_event or _is_case_update_scope_pair(candidate_issue, existing_issue) else "SAME_ISSUE"
    elif anchors:
        decision = "RELATED_CONTEXT"
    else:
        decision = "UNKNOWN"
    return {
        "issue_level_decision": decision,
        "issue_reuse_allowed": decision in _ISSUE_REUSE_ALLOWED_DECISIONS,
        "issue_level_merge_decision": decision,
        "issue_level_merge_score": semantic_similarity,
        "same_event_anchor_sufficient": has_strong_anchor,
        "localized_location_conflict": localized_location_conflict,
        "topic_conflict": topic_conflict,
        "shared_case_anchors": list(anchors),
        "event_consistency_reasons": conflict_reasons,
        "same_parent_event": same_parent_event,
    }

def _has_sufficient_same_event_anchor(
    *,
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    shared_case_anchors: set[str],
    same_parent_event: bool,
    micro_cluster: bool,
) -> bool:
    if same_parent_event:
        return True
    if "identifying_detail" in shared_case_anchors:
        return True
    if "location" in shared_case_anchors and (
        "event_type" in shared_case_anchors
        or "event_context" in shared_case_anchors
        or "event_date" in shared_case_anchors
    ):
        return True
    if "entity" in shared_case_anchors and (
        "event_type" in shared_case_anchors
        or "event_context" in shared_case_anchors
        or (not micro_cluster and "event_date" in shared_case_anchors)
    ):
        return True
    if not _facts_have_geographic_identity(left_facts, right_facts):
        return "event_type" in shared_case_anchors and "event_context" in shared_case_anchors
    return False

def _facts_have_geographic_identity(left_facts: dict[str, Any], right_facts: dict[str, Any]) -> bool:
    return bool(
        _fact_values(left_facts, "location", "locations")
        or _fact_values(right_facts, "location", "locations")
    )

def _has_localized_location_conflict(
    *,
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    conflict_reasons: list[str],
) -> bool:
    if "location_mismatch" not in set(conflict_reasons):
        return False
    return _is_localized_event_facts(left_facts) or _is_localized_event_facts(right_facts)

def _is_localized_event_facts(facts: dict[str, Any]) -> bool:
    if not _fact_values(facts, "location", "locations"):
        return False
    localized_terms = {
        "banjir",
        "flood",
        "kebakaran",
        "fire",
        "gempa",
        "earthquake",
        "longsor",
        "landslide",
        "kecelakaan",
        "accident",
        "ledakan",
        "explosion",
        "evakuasi",
        "tsunami",
    }
    tokens = set(facts.get("event_tokens") or []) | set(_fact_tokens(facts.get("event_type")))
    return bool(tokens & localized_terms)

def _has_strong_topic_conflict(
    candidate_issue: dict[str, Any],
    existing_issue: dict[str, Any],
    shared_case_anchors: set[str],
) -> bool:
    if candidate_issue.get("primary_topic") == existing_issue.get("primary_topic"):
        return False
    return not bool(shared_case_anchors & {"entity", "location", "event_context", "event_type", "identifying_detail"})

def _is_case_update_scope_pair(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return bool(_issue_scope_pair(left, right) & _CASE_UPDATE_SCOPES)

def _candidate_issue_payload(
    *,
    cluster: IssueCluster,
    issue_metadata: dict[str, Any],
    representation_embedding: list[float],
) -> dict[str, Any]:
    location = issue_metadata.get("location")
    main_entity = issue_metadata.get("main_entity")
    event_date = issue_metadata.get("event_date")
    related_entities = list(issue_metadata.get("related_entities") or [])
    if main_entity and main_entity not in related_entities:
        related_entities.append(main_entity)
    locations = list(issue_metadata.get("locations") or [])
    if location and location not in locations:
        locations.append(location)
    return {
        "id": int(issue_metadata.get("id") or 0),
        "centroid_embedding": representation_embedding,
        "canonical_embedding": representation_embedding,
        "content_count": max(1, len(cluster.members)),
        "member_count": max(1, len(cluster.members)),
        "issue_name": issue_metadata.get("issue_name"),
        "issue_scope": issue_metadata.get("issue_scope"),
        "primary_topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "event_type": issue_metadata.get("event_type"),
        "main_entity": main_entity,
        "related_entities": related_entities,
        "location": location,
        "primary_location": location,
        "locations": locations,
        "event_date": event_date,
        "event_start_date": event_date,
        "event_end_date": event_date,
        "canonical_event_summary": issue_metadata.get("canonical_event_summary"),
    }

def _issue_level_reuse_decision(candidate_issue: dict[str, Any], existing_issue: dict[str, Any]) -> dict[str, Any]:
    merge_decision = _issue_merge_decision(candidate_issue, existing_issue)
    left_facts = _issue_facts(candidate_issue)
    right_facts = _issue_facts(existing_issue)
    anchors = set(merge_decision.get("shared_case_anchors") or [])
    conflict_reasons = list(merge_decision.get("conflict_reasons") or [])
    same_parent_event = bool(merge_decision.get("same_parent_event"))
    blocking_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=same_parent_event,
    )
    semantic_similarity = max(
        float(merge_decision.get("canonical_similarity") or 0.0),
        float(merge_decision.get("centroid_similarity") or 0.0),
    )
    merge_score = float(merge_decision.get("merge_score") or 0.0)
    left_event_type_tokens = _event_type_token_set(left_facts.get("event_type"))
    right_event_type_tokens = _event_type_token_set(right_facts.get("event_type"))
    event_type_compared = bool(left_event_type_tokens and right_event_type_tokens)
    event_type_compatible = "event_type" in anchors or _event_type_anchor_present(left_facts, right_facts)
    has_core_event_anchor = (
        event_type_compatible
        or "identifying_detail" in anchors
        or ("event_context" in anchors and not event_type_compared)
    )
    scope_values = {str(candidate_issue.get("issue_scope") or ""), str(existing_issue.get("issue_scope") or "")}
    ongoing_or_series_reuse = "ONGOING_CASE" in scope_values or scope_values == {"EVENT_SERIES"}
    has_context = bool(anchors)
    hard_conflict = _has_hard_case_conflict(blocking_conflicts)
    decision = "UNKNOWN"
    if hard_conflict:
        decision = "DIFFERENT_ISSUE"
    elif event_type_compared and not event_type_compatible and "identifying_detail" not in anchors:
        if (
            ongoing_or_series_reuse
            and bool(merge_decision.get("case_anchor_compatible"))
            and semantic_similarity >= settings.issue_detection_member_borderline_threshold
            and {"entity", "event_context"}.issubset(anchors)
        ):
            decision = "SAME_CASE_UPDATE"
        else:
            decision = "RELATED_CONTEXT" if has_context else "UNKNOWN"
    elif not bool(merge_decision.get("case_anchor_compatible")):
        decision = "RELATED_CONTEXT" if has_context else "UNKNOWN"
    elif not has_core_event_anchor:
        decision = "RELATED_CONTEXT" if has_context else "UNKNOWN"
    elif same_parent_event:
        decision = (
            "SAME_CASE_UPDATE"
            if blocking_conflicts or merge_decision.get("decision") == "MERGE_CANDIDATE"
            else "SAME_ISSUE"
        )
    elif (
        merge_decision.get("decision") in {"AUTO_MERGE", "MERGE_CANDIDATE"}
        and semantic_similarity >= settings.issue_detection_member_borderline_threshold
        and (anchors & {"entity", "identifying_detail", "event_context", "event_type"})
    ):
        decision = (
            "SAME_ISSUE"
            if merge_score >= settings.issue_detection_existing_issue_threshold
            and not _has_auto_action_conflict(blocking_conflicts)
            else "SAME_CASE_UPDATE"
        )
    elif has_context:
        decision = "RELATED_CONTEXT"
    return {
        "issue_level_decision": decision,
        "issue_reuse_allowed": decision in _ISSUE_REUSE_ALLOWED_DECISIONS,
        "issue_level_merge_decision": merge_decision.get("decision"),
        "issue_level_merge_score": merge_score,
    }

def _best_cluster_issue_match(
    *,
    cluster: IssueCluster,
    issue_metadata: dict[str, Any],
    representation_embedding: list[float],
    platform: str | None = None,
    source_type: str = "CLUSTER",
) -> dict[str, Any] | None:
    cluster_facts = _issue_facts(issue_metadata)
    active_issues = list_active_issues(
        primary_topic=None if platform else cluster.primary_topic,
        window_days=settings.issue_detection_candidate_window_days,
        platform=platform,
        assignment_version=settings.issue_detection_assignment_version if platform else None,
        limit=settings.issue_detection_max_clusters_per_run * 20 if platform else None,
    )
    normal_match = _best_cluster_issue_match_from_candidates(
        cluster=cluster,
        issue_metadata=issue_metadata,
        representation_embedding=representation_embedding,
        cluster_facts=cluster_facts,
        issues=active_issues,
        reopen_closed=False,
        source_type=source_type,
    )
    if _is_existing_issue_match_assignable(normal_match):
        return normal_match
    closed_match = _best_cluster_issue_match_from_candidates(
        cluster=cluster,
        issue_metadata=issue_metadata,
        representation_embedding=representation_embedding,
        cluster_facts=cluster_facts,
        issues=list_recent_closed_issues(
            primary_topic=cluster.primary_topic,
            window_days=settings.issue_detection_reopen_window_days,
        ),
        reopen_closed=True,
        source_type=source_type,
    )
    return closed_match or normal_match

def _best_cluster_issue_match_from_candidates(
    *,
    cluster: IssueCluster,
    issue_metadata: dict[str, Any],
    representation_embedding: list[float],
    cluster_facts: dict[str, Any],
    issues: list[dict[str, Any]],
    reopen_closed: bool,
    source_type: str,
) -> dict[str, Any] | None:
    best_match: dict[str, Any] | None = None
    best_valid_match: dict[str, Any] | None = None
    candidate_issue = _candidate_issue_payload(
        cluster=cluster,
        issue_metadata=issue_metadata,
        representation_embedding=representation_embedding,
    )
    for issue in issues:
        subtopic_mismatch = not _subtopic_compatible(cluster.subtopic, issue.get("subtopic"))
        if not _should_compare_despite_subtopic_mismatch(
            left_subtopic=cluster.subtopic,
            right_subtopic=issue.get("subtopic"),
            left_facts=cluster_facts,
            right_facts=_issue_facts(issue),
            left_scope=issue_metadata.get("issue_scope"),
            right_scope=issue.get("issue_scope"),
        ):
            logger.warning(
                "Issue detection cluster existing issue skipped: cluster_id=%s issue_id=%s reason=subtopic_mismatch_without_case_anchor cluster_subtopic=%s issue_subtopic=%s reopen_closed=%s",
                cluster.cluster_id,
                issue["id"],
                cluster.subtopic,
                issue.get("subtopic"),
                reopen_closed,
            )
            continue
        candidate_match = _score_issue_candidate(
            query_embedding=representation_embedding,
            query_facts=cluster_facts,
            issue=issue,
            subtopic_mismatch=subtopic_mismatch,
        )
        candidate_match = {**candidate_match, "target_issue": issue}
        if reopen_closed:
            reopen_decision = _closed_issue_reopen_decision(
                cluster=cluster,
                issue_metadata=issue_metadata,
                representation_embedding=representation_embedding,
                issue=issue,
            )
            candidate_match = {
                **candidate_match,
                "reopen_candidate": True,
                "merge_score": float(reopen_decision["merge_score"]),
                "shared_case_anchors": list(reopen_decision["shared_case_anchors"]),
                "event_consistency_reasons": list(reopen_decision["conflict_reasons"]),
                "case_anchor_compatible": bool(reopen_decision["case_anchor_compatible"]),
                "same_parent_event": bool(reopen_decision["same_parent_event"]),
                "assignment_reason": "reopen_closed_issue_by_strong_cluster_match",
            }
            logger.warning(
                "Issue detection closed issue reopen candidate scored: cluster_id=%s issue_id=%s merge_score=%.4f canonical_similarity=%.4f centroid_similarity=%.4f similarity=%.4f shared_case_anchors=%s conflict_reasons=%s valid_reopen=%s subtopic_mismatch=%s",
                cluster.cluster_id,
                candidate_match["issue_id"],
                candidate_match["merge_score"],
                candidate_match["canonical_similarity"],
                candidate_match["centroid_similarity"],
                candidate_match["similarity"],
                candidate_match["shared_case_anchors"],
                candidate_match["event_consistency_reasons"],
                _is_closed_issue_reopen_match(candidate_match),
                subtopic_mismatch,
            )
        else:
            issue_reuse_decision = _cluster_same_event_reuse_decision(
                candidate_issue=candidate_issue,
                existing_issue=issue,
                candidate_match=candidate_match,
                source_type=source_type,
            )
            candidate_match = {**candidate_match, **issue_reuse_decision}
            logger.warning(
                "Issue detection cluster existing issue candidate scored: cluster_id=%s issue_id=%s canonical_similarity=%.4f centroid_similarity=%.4f similarity=%.4f shared_case_anchors=%s conflict_reasons=%s relation_type=%s issue_level_decision=%s issue_reuse_allowed=%s subtopic_mismatch=%s",
                cluster.cluster_id,
                candidate_match["issue_id"],
                candidate_match["canonical_similarity"],
                candidate_match["centroid_similarity"],
                candidate_match["similarity"],
                candidate_match["shared_case_anchors"],
                candidate_match["event_consistency_reasons"],
                candidate_match["relation_type"],
                candidate_match["issue_level_decision"],
                candidate_match["issue_reuse_allowed"],
                subtopic_mismatch,
            )
        score_key = "merge_score" if reopen_closed else "similarity"
        if best_match is None or float(candidate_match.get(score_key) or 0.0) > float(best_match.get(score_key) or 0.0):
            best_match = candidate_match
        is_valid = (
            _is_closed_issue_reopen_match(candidate_match)
            if reopen_closed
            else _is_existing_issue_match_assignable(candidate_match)
        )
        if is_valid and (
            best_valid_match is None
            or float(candidate_match.get(score_key) or 0.0) > float(best_valid_match.get(score_key) or 0.0)
        ):
            best_valid_match = candidate_match
    return best_valid_match or best_match

def _closed_issue_reopen_decision(
    *,
    cluster: IssueCluster,
    issue_metadata: dict[str, Any],
    representation_embedding: list[float],
    issue: dict[str, Any],
) -> dict[str, Any]:
    proposed_issue = _candidate_issue_payload(
        cluster=cluster,
        issue_metadata=issue_metadata,
        representation_embedding=representation_embedding,
    )
    return _issue_merge_decision(proposed_issue, issue)


__all__ = [name for name in globals() if not name.startswith("__")]
