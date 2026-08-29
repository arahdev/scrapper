# ruff: noqa: F403,F405
"""Evaluate issue-to-issue merge decisions and apply merge backfill workflows."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def detect_and_merge_existing_issues(
    *,
    llm_client: LlmClient | None = None,
    eligible_issue_ids: set[int] | list[int] | tuple[int, ...] | None = None,
) -> int:
    issues = list_merge_candidate_issues(
        window_days=settings.issue_detection_merge_window_days,
        limit=settings.issue_detection_max_clusters_per_run * 20,
    )
    if eligible_issue_ids is not None:
        eligible_ids = {int(issue_id) for issue_id in eligible_issue_ids}
        issues = [issue for issue in issues if int(issue["id"]) in eligible_ids]
    merged_count = 0
    evaluated_pair_count = 0
    merge_candidate_count = 0
    do_not_merge_count = 0
    skipped_consumed_count = 0
    skipped_guard_count = 0
    skipped_after_merge_count = 0
    consumed: set[int] = set()
    for left_index, left in enumerate(issues):
        left_id = int(left["id"])
        if left_id in consumed:
            for skipped_right in issues[left_index + 1 :]:
                skipped_right_id = int(skipped_right["id"])
                if skipped_right_id == left_id:
                    continue
                skipped_consumed_count += 1
                logger.warning(
                    "Issue detection normal merge pair skipped: left_issue_id=%s right_issue_id=%s reason=left_consumed",
                    left_id,
                    skipped_right_id,
                )
            continue
        for right_index, right in enumerate(issues[left_index + 1 :], start=left_index + 1):
            right_id = int(right["id"])
            if right_id in consumed:
                skipped_consumed_count += 1
                logger.warning(
                    "Issue detection normal merge pair skipped: left_issue_id=%s right_issue_id=%s reason=right_consumed",
                    left_id,
                    right_id,
                )
                continue
            outcome = _evaluate_issue_merge_pair(
                left,
                right,
                llm_client=llm_client,
                auto_merge_reason="auto_merge_by_embedding_and_metadata",
                llm_auto_merge_reason="llm_validated_ambiguous_merge",
                record_final_do_not_merge=False,
                do_not_merge_reason="incremental_merge_do_not_merge",
            )
            if outcome["action"] == "SKIPPED_HISTORY":
                skipped_guard_count += 1
                logger.warning(
                    "Issue detection normal merge pair skipped: left_issue_id=%s right_issue_id=%s reason=guarded_by_previous_do_not_merge",
                    left_id,
                    right_id,
                )
                continue
            evaluated_pair_count += 1
            if outcome["action"] == "MERGE_CANDIDATE":
                merge_candidate_count += 1
            elif outcome["action"] == "DO_NOT_MERGE":
                do_not_merge_count += 1
            logger.warning(
                "Issue detection normal merge pair evaluated: left_issue_id=%s right_issue_id=%s decision=%s merge_score=%s reason=%s shared_case_anchors=%s conflict_reasons=%s",
                left_id,
                right_id,
                outcome["action"],
                outcome.get("merge_score"),
                outcome.get("reason"),
                outcome.get("shared_case_anchors") or [],
                outcome.get("conflict_reasons") or [],
            )
            if outcome["action"] == "AUTO_MERGE":
                consumed.add(int(outcome["source_issue_id"]))
                merged_count += 1
                remaining_right_ids = [int(issue["id"]) for issue in issues[right_index + 1 :]]
                skipped_after_merge_count += len(remaining_right_ids)
                for skipped_right_id in remaining_right_ids:
                    logger.warning(
                        "Issue detection normal merge pair skipped: left_issue_id=%s right_issue_id=%s reason=loop_break_after_merge merged_survivor_issue_id=%s merged_source_issue_id=%s",
                        left_id,
                        skipped_right_id,
                        outcome["survivor_issue_id"],
                        outcome["source_issue_id"],
                    )
                break
    logger.warning(
        "Issue detection normal merge reconciliation finished: eligible_issue_count=%s evaluated_pair_count=%s auto_merge_count=%s merge_candidate_count=%s do_not_merge_count=%s skipped_consumed_count=%s skipped_guard_count=%s skipped_after_merge_count=%s",
        len(issues),
        evaluated_pair_count,
        merged_count,
        merge_candidate_count,
        do_not_merge_count,
        skipped_consumed_count,
        skipped_guard_count,
        skipped_after_merge_count,
    )
    return merged_count

def merge_issue_backfill(
    payload: IssueDetectionRunRequest | None = None,
    *,
    llm_client: LlmClient | None = None,
) -> IssueDetectionRunResponse:
    request = payload or IssueDetectionRunRequest()
    logger.warning(
        "Issue merge backfill started: platform=%s lookback_days=%s include_recent_closed=%s top_k=%s",
        request.platform,
        settings.issue_merge_backfill_lookback_days,
        settings.issue_merge_backfill_include_recent_closed,
        settings.issue_merge_backfill_top_k,
    )
    eligible_issues = list_issue_merge_backfill_candidates(
        platform=request.platform,
        assignment_version=settings.issue_detection_assignment_version,
        lookback_days=settings.issue_merge_backfill_lookback_days,
        include_recent_closed=settings.issue_merge_backfill_include_recent_closed,
        limit=max(100, settings.issue_detection_max_clusters_per_run * settings.issue_merge_backfill_top_k * 2),
    )
    eligible_issues = [
        issue
        for issue in eligible_issues
        if str(issue.get("status") or "") not in {"MERGED", "DELETED"}
    ]
    candidate_pairs = _issue_merge_backfill_candidate_pairs(
        eligible_issues,
        top_k=settings.issue_merge_backfill_top_k,
    )
    seen_pairs: set[tuple[int, int]] = set()
    consumed_sources: set[int] = set()
    protected_survivors: set[int] = set()
    evaluated_pairs = 0
    auto_merged = 0
    do_not_merge = 0
    failed = 0
    for left, right in candidate_pairs:
        left_id = int(left["id"])
        right_id = int(right["id"])
        pair_key = tuple(sorted((left_id, right_id)))
        if left_id == right_id or pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)
        if left_id in consumed_sources or right_id in consumed_sources:
            continue
        if str(left.get("status") or "") in {"MERGED", "DELETED"}:
            continue
        if str(right.get("status") or "") in {"MERGED", "DELETED"}:
            continue
        try:
            outcome = _evaluate_issue_merge_pair(
                left,
                right,
                llm_client=llm_client,
                auto_merge_reason="auto_merge_by_embedding_and_metadata",
                llm_auto_merge_reason="llm_validated_ambiguous_merge",
                record_final_do_not_merge=True,
                do_not_merge_reason="hard_reject_different_case",
                blocked_source_issue_ids=protected_survivors,
            )
        except Exception:
            failed += 1
            logger.exception(
                "Issue merge backfill pair failed: left_issue_id=%s right_issue_id=%s",
                left_id,
                right_id,
            )
            continue
        if outcome["action"] in {"SKIPPED_HISTORY", "SKIPPED_CHAIN"}:
            continue
        evaluated_pairs += 1
        if outcome["action"] == "AUTO_MERGE":
            consumed_sources.add(int(outcome["source_issue_id"]))
            protected_survivors.add(int(outcome["survivor_issue_id"]))
            auto_merged += 1
        elif outcome["action"] == "DO_NOT_MERGE":
            do_not_merge += 1
        elif outcome["action"] == "MERGE_CANDIDATE":
            failed += 1
    logger.warning(
        "Issue merge backfill finished: platform=%s processed_issues=%s candidate_pairs=%s auto_merged=%s do_not_merge=%s failed=%s",
        request.platform,
        len(eligible_issues),
        evaluated_pairs,
        auto_merged,
        do_not_merge,
        failed,
    )
    return IssueDetectionRunResponse(
        step="merge_issue_backfill",
        processed_issues=len(eligible_issues),
        candidate_pairs=evaluated_pairs,
        auto_merged=auto_merged,
        do_not_merge=do_not_merge,
        failed=failed,
        issues_updated=auto_merged,
    )

def _merge_pair_outcome(
    *,
    action: str,
    left_issue_id: int | None = None,
    right_issue_id: int | None = None,
    survivor_issue_id: int | None = None,
    source_issue_id: int | None = None,
    decision: dict[str, Any] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    outcome: dict[str, Any] = {"action": action}
    if left_issue_id is not None:
        outcome["left_issue_id"] = left_issue_id
    if right_issue_id is not None:
        outcome["right_issue_id"] = right_issue_id
    if survivor_issue_id is not None:
        outcome["survivor_issue_id"] = survivor_issue_id
    if source_issue_id is not None:
        outcome["source_issue_id"] = source_issue_id
    if decision is not None:
        outcome.update(
            {
                "merge_score": float(decision.get("merge_score") or 0.0),
                "shared_case_anchors": list(decision.get("shared_case_anchors") or []),
                "conflict_reasons": list(decision.get("conflict_reasons") or []),
                "reason": reason or str(decision.get("reason") or ""),
            }
        )
    elif reason is not None:
        outcome["reason"] = reason
    return outcome

def _evaluate_issue_merge_pair(
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    llm_client: LlmClient | None,
    auto_merge_reason: str,
    llm_auto_merge_reason: str,
    record_final_do_not_merge: bool,
    do_not_merge_reason: str,
    blocked_source_issue_ids: set[int] | None = None,
    preferred_survivor_issue_id: int | None = None,
) -> dict[str, Any]:
    left_id = int(left["id"])
    right_id = int(right["id"])
    if has_do_not_merge_history(left_issue_id=left_id, right_issue_id=right_id):
        logger.warning(
            "Issue detection merge skipped by do-not-merge history: left_issue_id=%s right_issue_id=%s",
            left_id,
            right_id,
        )
        return _merge_pair_outcome(
            action="SKIPPED_HISTORY",
            left_issue_id=left_id,
            right_issue_id=right_id,
            reason="guarded_by_previous_do_not_merge",
        )
    decision = _issue_merge_decision(left, right)
    logger.warning(
        "Issue detection merge candidate scored: left_issue_id=%s right_issue_id=%s merge_score=%.4f canonical_similarity=%.4f centroid_similarity=%.4f score_components=%s shared_case_anchors=%s conflict_reasons=%s decision=%s",
        left_id,
        right_id,
        decision["merge_score"],
        decision["canonical_similarity"],
        decision["centroid_similarity"],
        decision.get("score_components") or {},
        decision["shared_case_anchors"],
        decision["conflict_reasons"],
        decision["decision"],
    )
    if decision["decision"] == "AUTO_MERGE":
        survivor, source = _choose_merge_survivor(left, right)
        if preferred_survivor_issue_id in {left_id, right_id}:
            survivor = left if left_id == preferred_survivor_issue_id else right
            source = right if left_id == preferred_survivor_issue_id else left
        if blocked_source_issue_ids and int(source["id"]) in blocked_source_issue_ids:
            logger.warning(
                "Issue detection merge skipped to avoid inconsistent chain: survivor_issue_id=%s source_issue_id=%s",
                survivor["id"],
                source["id"],
            )
            return _merge_pair_outcome(
                action="SKIPPED_CHAIN",
                survivor_issue_id=int(survivor["id"]),
                source_issue_id=int(source["id"]),
                decision=decision,
                reason="blocked_source_issue_id",
            )
        merge_issues(
            survivor_issue_id=int(survivor["id"]),
            source_issue_id=int(source["id"]),
            assignment_version=settings.issue_detection_assignment_version,
            merge_score=float(decision["merge_score"]),
            shared_case_anchors=list(decision["shared_case_anchors"]),
            conflict_reasons=list(decision["conflict_reasons"]),
            reason=auto_merge_reason,
        )
        return _merge_pair_outcome(
            action="AUTO_MERGE",
            survivor_issue_id=int(survivor["id"]),
            source_issue_id=int(source["id"]),
            decision=decision,
            reason=auto_merge_reason,
        )
    if decision["decision"] == "MERGE_CANDIDATE":
        validated_decision = _validate_ambiguous_merge_with_llm(
            left=left,
            right=right,
            decision=decision,
            llm_client=llm_client,
        )
        if validated_decision == "AUTO_MERGE":
            specific_event_guard_reason = _specific_event_merge_guard_reason(left, right)
            if specific_event_guard_reason:
                record_issue_merge_decision(
                    left_issue_id=left_id,
                    right_issue_id=right_id,
                    decision="DO_NOT_MERGE",
                    merge_score=float(decision["merge_score"]),
                    shared_case_anchors=list(decision["shared_case_anchors"]),
                    conflict_reasons=list(decision["conflict_reasons"]),
                    reason=specific_event_guard_reason,
                )
                return _merge_pair_outcome(
                    action="DO_NOT_MERGE",
                    left_issue_id=left_id,
                    right_issue_id=right_id,
                    decision=decision,
                    reason=specific_event_guard_reason,
                )
            survivor, source = _choose_merge_survivor(left, right)
            if preferred_survivor_issue_id in {left_id, right_id}:
                survivor = left if left_id == preferred_survivor_issue_id else right
                source = right if left_id == preferred_survivor_issue_id else left
            if blocked_source_issue_ids and int(source["id"]) in blocked_source_issue_ids:
                logger.warning(
                    "Issue detection merge skipped to avoid inconsistent chain: survivor_issue_id=%s source_issue_id=%s",
                    survivor["id"],
                    source["id"],
                )
                return _merge_pair_outcome(
                    action="SKIPPED_CHAIN",
                    survivor_issue_id=int(survivor["id"]),
                    source_issue_id=int(source["id"]),
                    decision=decision,
                    reason="blocked_source_issue_id",
                )
            merge_issues(
                survivor_issue_id=int(survivor["id"]),
                source_issue_id=int(source["id"]),
                assignment_version=settings.issue_detection_assignment_version,
                merge_score=float(decision["merge_score"]),
                shared_case_anchors=list(decision["shared_case_anchors"]),
                conflict_reasons=list(decision["conflict_reasons"]),
                reason=llm_auto_merge_reason,
            )
            return _merge_pair_outcome(
                action="AUTO_MERGE",
                survivor_issue_id=int(survivor["id"]),
                source_issue_id=int(source["id"]),
                decision=decision,
                reason=llm_auto_merge_reason,
            )
        record_issue_merge_decision(
            left_issue_id=left_id,
            right_issue_id=right_id,
            decision=validated_decision,
            merge_score=float(decision["merge_score"]),
            shared_case_anchors=list(decision["shared_case_anchors"]),
            conflict_reasons=list(decision["conflict_reasons"]),
            reason="llm_validated_do_not_merge"
            if validated_decision == "DO_NOT_MERGE"
            else "merge_candidate_llm_validation",
        )
        return _merge_pair_outcome(
            action="DO_NOT_MERGE" if validated_decision == "DO_NOT_MERGE" else "MERGE_CANDIDATE",
            left_issue_id=left_id,
            right_issue_id=right_id,
            decision=decision,
            reason="llm_validated_do_not_merge"
            if validated_decision == "DO_NOT_MERGE"
            else "merge_candidate_llm_validation",
        )
    if record_final_do_not_merge:
        record_issue_merge_decision(
            left_issue_id=left_id,
            right_issue_id=right_id,
            decision="DO_NOT_MERGE",
            merge_score=float(decision["merge_score"]),
            shared_case_anchors=list(decision["shared_case_anchors"]),
            conflict_reasons=list(decision["conflict_reasons"]),
            reason=str(decision.get("reason") or do_not_merge_reason),
        )
        return _merge_pair_outcome(
            action="DO_NOT_MERGE",
            left_issue_id=left_id,
            right_issue_id=right_id,
            decision=decision,
            reason=str(decision.get("reason") or do_not_merge_reason),
        )
    return _merge_pair_outcome(
        action="DO_NOT_MERGE",
        left_issue_id=left_id,
        right_issue_id=right_id,
        decision=decision,
        reason=str(decision.get("reason") or do_not_merge_reason),
    )

def _issue_merge_backfill_candidate_pairs(
    issues: list[dict[str, Any]],
    *,
    top_k: int,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for topic in sorted({str(issue.get("primary_topic") or "") for issue in issues}):
        topic_issues = [issue for issue in issues if str(issue.get("primary_topic") or "") == topic]
        pairs.extend(_issue_merge_backfill_topic_pairs(topic_issues, top_k=top_k))
    return pairs

def _issue_merge_backfill_topic_pairs(
    issues: list[dict[str, Any]],
    *,
    top_k: int,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    indexed_vectors = [
        (index, list(issue.get("canonical_embedding") or issue.get("centroid_embedding") or []))
        for index, issue in enumerate(issues)
        if issue.get("canonical_embedding") or issue.get("centroid_embedding")
    ]
    if len(indexed_vectors) < 2:
        return []
    try:
        import faiss
        import numpy as np
    except ImportError:
        return _issue_merge_backfill_topic_pairs_with_sklearn(issues, indexed_vectors, top_k=top_k)
    matrix = np.array([vector for _, vector in indexed_vectors], dtype="float32")
    if matrix.ndim != 2 or matrix.shape[0] < 2:
        return []
    faiss.normalize_L2(matrix)
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    neighbor_count = min(matrix.shape[0], max(2, top_k + 1))
    _scores, neighbors = index.search(matrix, neighbor_count)
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    seen: set[tuple[int, int]] = set()
    for row_index, neighbor_row in enumerate(neighbors):
        left_issue_index = indexed_vectors[row_index][0]
        for neighbor_index in neighbor_row:
            if int(neighbor_index) < 0 or int(neighbor_index) == row_index:
                continue
            right_issue_index = indexed_vectors[int(neighbor_index)][0]
            pair_key = tuple(sorted((int(issues[left_issue_index]["id"]), int(issues[right_issue_index]["id"]))))
            if pair_key in seen:
                continue
            seen.add(pair_key)
            pairs.append((issues[left_issue_index], issues[right_issue_index]))
    return pairs

def _issue_merge_backfill_topic_pairs_with_sklearn(
    issues: list[dict[str, Any]],
    indexed_vectors: list[tuple[int, list[float]]],
    *,
    top_k: int,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    try:
        import numpy as np
        from sklearn.neighbors import NearestNeighbors
    except ImportError as exc:
        raise IssueDetectionError("FAISS atau scikit-learn dibutuhkan untuk merge issue backfill top-K.") from exc
    matrix = np.array([vector for _, vector in indexed_vectors], dtype="float32")
    if matrix.ndim != 2 or matrix.shape[0] < 2:
        return []
    logger.warning("Issue merge backfill FAISS unavailable; using sklearn nearest-neighbor top-k.")
    neighbor_count = min(matrix.shape[0], max(2, top_k + 1))
    nearest = NearestNeighbors(n_neighbors=neighbor_count, metric="cosine")
    nearest.fit(matrix)
    _distances, neighbors = nearest.kneighbors(matrix)
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    seen: set[tuple[int, int]] = set()
    for row_index, neighbor_row in enumerate(neighbors):
        left_issue_index = indexed_vectors[row_index][0]
        for neighbor_index in neighbor_row:
            if int(neighbor_index) < 0 or int(neighbor_index) == row_index:
                continue
            right_issue_index = indexed_vectors[int(neighbor_index)][0]
            pair_key = tuple(sorted((int(issues[left_issue_index]["id"]), int(issues[right_issue_index]["id"]))))
            if pair_key in seen:
                continue
            seen.add(pair_key)
            pairs.append((issues[left_issue_index], issues[right_issue_index]))
    return pairs

def _validate_ambiguous_merge_with_llm(
    *,
    left: dict[str, Any],
    right: dict[str, Any],
    decision: dict[str, Any],
    llm_client: LlmClient | None,
) -> str:
    try:
        client = llm_client
        if client is None:
            client = LlmClient(_build_issue_detection_llm_config())
    except LlmClientError as exc:
        logger.warning(
            "Issue detection merge LLM skipped: left_issue_id=%s right_issue_id=%s reason=%s",
            left["id"],
            right["id"],
            exc,
        )
        return "MERGE_CANDIDATE"

    prompt = {
        "instruction": (
            "Validate whether these two social-media issues describe the same issue or the same underlying ongoing case. "
            "Use only the issue-level metadata provided; no member content is included. "
            "Internally classify the relationship as SAME_ISSUE, SAME_CASE_UPDATE, SAME_EVENT_SERIES, RELATED_CONTEXT, DIFFERENT_ISSUE, or UNKNOWN. "
            "Return MERGE only for SAME_ISSUE or SAME_CASE_UPDATE. "
            "Return DO_NOT_MERGE for SAME_EVENT_SERIES, RELATED_CONTEXT, DIFFERENT_ISSUE, or UNKNOWN. "
            "Same broader context, same ceremony series, same institution, overlapping participants, same location, or nearby dates do not by themselves mean the same issue. "
            "For SPECIFIC_EVENT, merge only when both issues refer to the same concrete event. "
            "If the primary action/event is different, return DO_NOT_MERGE even if both events belong to the same broader event series. "
            "Examples of different primary actions: pengukuhan != kirab, sidang != upacara, pelantikan != penggeledahan, penangkapan != konferensi pers, peluncuran != seremoni lain. "
            "For ONGOING_CASE, different updates, stages, consequences, or response actions may still belong to the same underlying case when case anchors are compatible. "
            "For EVENT_SERIES, do not merge a series with a separate specific event only because the event is part of the series. "
            "Return minified JSON only, exactly like {\"relationship\":\"SAME_CASE_UPDATE\",\"decision\":\"MERGE\",\"confidence\":0.97} "
            "or {\"relationship\":\"DIFFERENT_ISSUE\",\"decision\":\"DO_NOT_MERGE\",\"confidence\":0.99}. "
            "Allowed relationship values are SAME_ISSUE, SAME_CASE_UPDATE, SAME_EVENT_SERIES, RELATED_CONTEXT, DIFFERENT_ISSUE, and UNKNOWN. "
            "Do not include reasoning or extra keys."
        ),
        "left_issue": _merge_llm_issue_payload(left),
        "right_issue": _merge_llm_issue_payload(right),
        "allowed_decisions": ["MERGE", "DO_NOT_MERGE"],
        "merge_relationships": ["SAME_ISSUE", "SAME_CASE_UPDATE"],
        "do_not_merge_relationships": ["SAME_EVENT_SERIES", "RELATED_CONTEXT", "DIFFERENT_ISSUE", "UNKNOWN"],
    }
    attempts = [
        {"attempt_mode": "normal", "max_tokens": _issue_detection_llm_normal_max_tokens()},
    ]
    recovery_used = False
    normal_retry_used = False
    attempt_index = 0
    parsed: dict[str, Any] | None = None
    while attempt_index < len(attempts):
        attempt = attempts[attempt_index]
        attempt_index += 1
        provider_options = _issue_detection_provider_options()
        response_format = {"type": "json_object"}
        logger.warning(
            "Issue detection LLM request options: task_type=merge_validation left_issue_id=%s right_issue_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s reasoning_enabled=%s reasoning_disable_mode=%s provider_options=%s response_format=%s",
            left["id"],
            right["id"],
            attempt_index,
            attempt["attempt_mode"],
            getattr(getattr(client, "config", None), "provider", None),
            getattr(getattr(client, "config", None), "model", None),
            attempt["max_tokens"],
            settings.issue_detection_reasoning_enabled,
            settings.issue_detection_reasoning_disable_mode,
            provider_options,
            response_format,
        )
        try:
            result = client.chat_completion(
                [
                    ChatMessage(role="system", content="You are a concise news issue merge validator."),
                    ChatMessage(role="user", content=json.dumps(prompt, default=str, ensure_ascii=False)),
                ],
                max_tokens=int(attempt["max_tokens"]),
                temperature=0.0,
                response_format=response_format,
                provider_options=provider_options,
            )
            token_counts = _extract_token_counts(result.raw)
            finish_reason = _extract_finish_reason(result.raw)
            reasoning_tokens = _extract_reasoning_tokens(result.raw)
            content_is_empty = not bool((result.content or "").strip())
            logger.warning(
                "Issue detection LLM response: task_type=merge_validation left_issue_id=%s right_issue_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s prompt_tokens=%s completion_tokens=%s reasoning_tokens=%s finish_reason=%s content_empty=%s reasoning_only=%s error_kind=%s will_retry=%s next_retry_strategy=%s raw=%r",
                left["id"],
                right["id"],
                attempt_index,
                attempt["attempt_mode"],
                getattr(getattr(client, "config", None), "provider", None),
                getattr(getattr(client, "config", None), "model", None),
                attempt["max_tokens"],
                token_counts["input_token_count"],
                token_counts["output_token_count"],
                reasoning_tokens,
                finish_reason,
                content_is_empty,
                False,
                None,
                False,
                None,
                _truncate_raw_content(result.content),
            )
            if finish_reason == "length":
                raise LlmClientError(
                    "LLM merge validator returned length response.",
                    finish_reason=finish_reason,
                    content=result.content,
                    content_is_empty=content_is_empty,
                    reasoning_only=False,
                    token_counts=token_counts,
                )
            parsed = json.loads(result.content)
            break
        except (LlmClientError, json.JSONDecodeError, TypeError) as exc:
            error_kind = _merge_llm_error_kind(exc)
            should_retry = False
            next_retry_strategy: str | None = None
            if _should_use_issue_detection_budget_recovery(
                error_kind,
                attempt_mode=str(attempt["attempt_mode"]),
                recovery_used=recovery_used,
            ):
                recovery_used = True
                attempts = attempts[:attempt_index] + [
                    {
                        "attempt_mode": "budget_recovery",
                        "max_tokens": _issue_detection_llm_recovery_max_tokens(),
                    }
                ]
                should_retry = True
                next_retry_strategy = "larger_output_budget"
            elif (
                not normal_retry_used
                and str(attempt["attempt_mode"]) == "normal"
                and error_kind in {"provider_timeout", "provider_transient_error"}
            ):
                normal_retry_used = True
                attempts = attempts[:attempt_index] + [
                    {"attempt_mode": "normal", "max_tokens": _issue_detection_llm_normal_max_tokens()}
                ]
                should_retry = True
                next_retry_strategy = "normal_retry"
            logged_error_kind = _issue_detection_terminal_error_kind(
                error_kind,
                attempt_mode=str(attempt["attempt_mode"]),
            )
            token_counts = _llm_error_token_counts(exc)
            logger.warning(
                "Issue detection LLM attempt failed: task_type=merge_validation left_issue_id=%s right_issue_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s prompt_tokens=%s completion_tokens=%s finish_reason=%s content_empty=%s reasoning_only=%s error_kind=%s will_retry=%s next_retry_strategy=%s error=%s raw=%r",
                left["id"],
                right["id"],
                attempt_index,
                attempt["attempt_mode"],
                getattr(getattr(client, "config", None), "provider", None),
                getattr(getattr(client, "config", None), "model", None),
                attempt["max_tokens"],
                token_counts["input_token_count"],
                token_counts["output_token_count"],
                getattr(exc, "finish_reason", None),
                bool(getattr(exc, "content_is_empty", False)),
                bool(getattr(exc, "reasoning_only", False)),
                logged_error_kind,
                should_retry,
                next_retry_strategy,
                exc,
                _truncate_raw_content(getattr(exc, "content", None)),
                exc_info=not should_retry and logged_error_kind not in _KNOWN_LLM_ATTEMPT_ERROR_KINDS,
            )
            if not should_retry:
                return "MERGE_CANDIDATE"
            time.sleep(0.25 * (2 ** (attempt_index - 1)))
    if parsed is None:
        return "MERGE_CANDIDATE"
    relationship = str(parsed.get("relationship") or "").strip().upper()
    raw_decision = str(parsed.get("decision") or "").strip().upper()
    merge_relationships = {"SAME_ISSUE", "SAME_CASE_UPDATE"}
    do_not_merge_relationships = {"SAME_EVENT_SERIES", "RELATED_CONTEXT", "DIFFERENT_ISSUE", "UNKNOWN"}
    if relationship not in merge_relationships | do_not_merge_relationships:
        return "MERGE_CANDIDATE"
    if raw_decision == "MERGE" and relationship in merge_relationships:
        validated = "AUTO_MERGE"
    elif raw_decision == "DO_NOT_MERGE" and relationship in do_not_merge_relationships:
        validated = "DO_NOT_MERGE"
    else:
        return "MERGE_CANDIDATE"
    logger.warning(
        "Issue detection merge LLM decision: left_issue_id=%s right_issue_id=%s relationship=%s decision=%s confidence=%s",
        left["id"],
        right["id"],
        relationship,
        validated,
        parsed.get("confidence"),
    )
    return validated

def _merge_llm_issue_payload(issue: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": issue.get("issue_name"),
        "issue_scope": issue.get("issue_scope"),
        "canonical_event_summary": issue.get("canonical_event_summary"),
        "event_type": issue.get("event_type"),
        "main_entity": issue.get("main_entity"),
        "related_entities": issue.get("related_entities") or [],
        "location": issue.get("location"),
        "primary_location": issue.get("primary_location"),
        "locations": issue.get("locations") or [],
        "event_date": issue.get("event_date"),
        "event_start_date": issue.get("event_start_date"),
        "event_end_date": issue.get("event_end_date"),
    }

def _issue_merge_decision(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    if left.get("primary_topic") != right.get("primary_topic"):
        return _merge_decision_payload(left, right, decision="DO_NOT_MERGE", reason="topic_mismatch")
    left_facts = _issue_facts(left)
    right_facts = _issue_facts(right)
    subtopic_mismatch = not _subtopic_compatible(left.get("subtopic"), right.get("subtopic"))
    consistency = _check_event_consistency(left_facts, right_facts)
    conflict_reasons = list(consistency["reasons"])
    raw_shared_case_anchors = _shared_case_anchors(left_facts, right_facts)
    temporal_relation = _specific_event_temporal_relation(left, right)
    if temporal_relation != "NOT_APPLICABLE" and temporal_relation != "STRONG":
        raw_shared_case_anchors = [anchor for anchor in raw_shared_case_anchors if anchor != "event_date"]
        if temporal_relation == "SEPARATED":
            conflict_reasons.append("specific_event_temporal_mismatch")
    same_parent_event = _same_parent_event_compatible(
        left_facts,
        right_facts,
        raw_shared_case_anchors,
        conflict_reasons,
    )
    canonical_similarity = _cosine(
        list(left.get("canonical_embedding") or left["centroid_embedding"]),
        list(right.get("canonical_embedding") or right["centroid_embedding"]),
    )
    centroid_similarity = _cosine(list(left["centroid_embedding"]), list(right["centroid_embedding"]))
    if subtopic_mismatch:
        conflict_reasons.append("subtopic_mismatch_penalty")
    shared_case_anchors = _sanitize_shared_case_anchors(
        raw_shared_case_anchors,
        _compatibility_conflicts(
            conflict_reasons,
            parent_event_compatible=same_parent_event,
        ),
    )
    blocking_conflicts = _issue_merge_blocking_conflicts(
        left=left,
        right=right,
        shared_case_anchors=shared_case_anchors,
        conflict_reasons=conflict_reasons,
        canonical_similarity=canonical_similarity,
        centroid_similarity=centroid_similarity,
        parent_event_compatible=same_parent_event,
    )
    merge_score, score_components = _merge_score_components(
        left=left,
        right=right,
        left_facts=left_facts,
        right_facts=right_facts,
        canonical_similarity=canonical_similarity,
        centroid_similarity=centroid_similarity,
        shared_case_anchors=shared_case_anchors,
        conflict_reasons=conflict_reasons,
        parent_event_compatible=same_parent_event,
    )
    case_anchor_compatible = _case_anchor_compatible(
        shared_case_anchors,
        blocking_conflicts,
        allow_context_only=False,
        parent_event_compatible=same_parent_event,
    )
    auto_action_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=same_parent_event,
    )
    auto_requires_llm_validation = (
        _has_auto_action_conflict(auto_action_conflicts)
        or _is_event_series_specific_event_pair(left, right)
        or bool(_specific_event_merge_guard_reason(left, right))
    )
    if (
        consistency["status"] == "INCONSISTENT"
        or temporal_relation == "SEPARATED"
        or _has_hard_case_conflict(blocking_conflicts)
    ):
        decision = "DO_NOT_MERGE"
        reason = "hard_reject_different_case"
    elif (
        merge_score >= settings.issue_detection_existing_issue_threshold
        and canonical_similarity >= settings.issue_detection_member_borderline_threshold
        and centroid_similarity >= settings.issue_detection_member_borderline_threshold
        and case_anchor_compatible
    ):
        decision = "MERGE_CANDIDATE" if auto_requires_llm_validation else "AUTO_MERGE"
        reason = "merge_candidate_llm_validation" if decision == "MERGE_CANDIDATE" else "auto_merge_by_embedding_and_metadata"
    elif (
        merge_score >= settings.issue_detection_member_borderline_threshold
        and shared_case_anchors
        and case_anchor_compatible
        and not _has_hard_case_conflict(blocking_conflicts)
    ):
        decision = "MERGE_CANDIDATE"
        reason = "merge_candidate_llm_validation"
    else:
        decision = "DO_NOT_MERGE"
        reason = "insufficient_case_anchor" if not case_anchor_compatible else "below_merge_threshold"
    return {
        "decision": decision,
        "merge_score": float(merge_score),
        "canonical_similarity": float(canonical_similarity),
        "centroid_similarity": float(centroid_similarity),
        "shared_case_anchors": shared_case_anchors,
        "conflict_reasons": conflict_reasons,
        "case_anchor_compatible": case_anchor_compatible,
        "same_parent_event": same_parent_event,
        "score_components": score_components,
        "reason": reason,
    }

def _merge_decision_payload(left: dict[str, Any], right: dict[str, Any], *, decision: str, reason: str) -> dict[str, Any]:
    return {
        "decision": decision,
        "merge_score": 0.0,
        "canonical_similarity": 0.0,
        "centroid_similarity": 0.0,
        "shared_case_anchors": [],
        "conflict_reasons": [reason],
        "case_anchor_compatible": False,
        "same_parent_event": False,
        "score_components": {},
        "reason": reason,
    }

def _choose_merge_survivor(left: dict[str, Any], right: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    left_count = int(left.get("member_count") or left.get("content_count") or 0)
    right_count = int(right.get("member_count") or right.get("content_count") or 0)
    if left_count > right_count:
        return left, right
    if right_count > left_count:
        return right, left
    return (left, right) if int(left["id"]) < int(right["id"]) else (right, left)


__all__ = [name for name in globals() if not name.startswith("__")]
