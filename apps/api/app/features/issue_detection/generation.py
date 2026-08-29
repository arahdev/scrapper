# ruff: noqa: F403,F405
"""Generate social issues from valid clusters while preserving Job 5 ordering."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def generate_issues(
    payload: IssueDetectionRunRequest,
    *,
    llm_client: LlmClient | None = None,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection issue generation started: platform=%s max_clusters=%s prompt_version=%s",
        payload.platform,
        settings.issue_detection_max_clusters_per_run,
        settings.issue_detection_prompt_version,
    )
    stored_clusters = list_pending_clusters(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=settings.issue_detection_max_clusters_per_run,
    )
    stored_cluster_candidates = [
        _cluster_from_stored(item)
        for item in stored_clusters
        if len(item["members"]) >= settings.issue_detection_cluster_min_contents
    ]
    clusters = _refine_candidate_clusters(stored_cluster_candidates)
    if _cluster_member_id_groups(clusters) != _cluster_member_id_groups(stored_cluster_candidates):
        logger.warning(
            "Issue detection stored pending clusters refined before generation: platform=%s stored_clusters=%s stored_members=%s refined_clusters=%s refined_members=%s",
            payload.platform,
            len(stored_cluster_candidates),
            sum(len(cluster.members) for cluster in stored_cluster_candidates),
            len(clusters),
            sum(len(cluster.members) for cluster in clusters),
        )
        _replace_pending_cluster_members(
            payload,
            clusters,
            content_ids=[
                int(member["id"])
                for cluster in stored_cluster_candidates
                for member in cluster.members
            ],
        )
    if not clusters:
        clusters = _cluster_pending(payload)
        _replace_pending_cluster_members(payload, clusters)

    if not payload.force_reprocess and len(clusters) < settings.issue_detection_max_clusters_per_run:
        clustered_content_ids = {
            int(member["id"])
            for cluster in clusters
            for member in cluster.members
        }
        clusters.extend(
            _micro_clusters_from_pending(
                payload,
                excluded_content_ids=clustered_content_ids,
                limit=settings.issue_detection_max_clusters_per_run - len(clusters),
            )
        )

    # Normal Job 5 uses create-first reconciliation; see docs/issue-detection/job5-issue-generation-reconciliation.md.
    preexisting_issue_ids = _capture_preexisting_issue_ids()
    if not clusters:
        logger.warning("Issue detection issue generation no clusters: platform=%s", payload.platform)
        preexisting_merged = detect_and_merge_existing_issues(
            llm_client=llm_client,
            eligible_issue_ids=preexisting_issue_ids,
        )
        return IssueDetectionRunResponse(step="generate_issues", issues_updated=preexisting_merged)

    new_issue_ids: list[int] = []
    result = _generate_issues_from_clusters(
        payload=payload,
        clusters=clusters,
        response_step="generate_issues",
        llm_client=llm_client,
        job_id=job_id,
        allow_existing_issue_reuse=False,
        created_issue_ids=new_issue_ids,
    )
    preexisting_merged = detect_and_merge_existing_issues(
        llm_client=llm_client,
        eligible_issue_ids=preexisting_issue_ids,
    )
    new_merged = _reconcile_new_issues_with_preexisting(
        new_issue_ids=new_issue_ids,
        preexisting_issue_ids=preexisting_issue_ids,
        llm_client=llm_client,
        job_id=job_id,
    )
    result.issues_updated = int(getattr(result, "issues_updated", 0)) + preexisting_merged + new_merged
    return result

def generate_cluster_preview_issues(
    payload: IssueClusterGenerateRequest,
    *,
    llm_client: LlmClient | None = None,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    run = (
        get_latest_cluster_preview_run(
            platform=payload.platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
        )
        if payload.cluster_run_id is None
        else get_cluster_preview_run(cluster_run_id=payload.cluster_run_id)
    )
    if run is None:
        raise IssueDetectionError("Cluster preview run belum tersedia.")
    generates_selected_clusters = bool(payload.cluster_ids)
    if str(run.get("status")) == "COMMITTED" and not payload.force_reprocess and not generates_selected_clusters:
        raise IssueDetectionError("Cluster preview run sudah di-commit. Gunakan force_reprocess=true untuk commit ulang.")
    cluster_run_id = run["id"]
    committable_statuses = ["PREVIEW"]
    if payload.force_reprocess:
        committable_statuses = ["PREVIEW", "GENERATED", "REJECTED", "FAILED"]
    snapshots = list_cluster_preview_snapshots(
        cluster_run_id=cluster_run_id,
        limit=settings.issue_detection_max_clusters_per_run,
        statuses=committable_statuses,
        cluster_ids=payload.cluster_ids,
    )
    if not snapshots:
        logger.warning(
            "Issue detection preview issue generation no committable clusters: platform=%s cluster_run_id=%s cluster_ids=%s statuses=%s",
            payload.platform,
            cluster_run_id,
            payload.cluster_ids,
            committable_statuses,
        )
        if str(run.get("status")) != "COMMITTED":
            remaining_preview_snapshots = list_cluster_preview_snapshots(
                cluster_run_id=cluster_run_id,
                limit=1,
                statuses=["PREVIEW"],
            )
            if not remaining_preview_snapshots:
                update_cluster_preview_run_status(cluster_run_id=cluster_run_id, status="COMMITTED")
        return IssueDetectionRunResponse(step="generate_cluster_preview_issues")
    clusters = [
        _cluster_from_stored(item)
        for item in snapshots
        if len(item["members"]) >= settings.issue_detection_cluster_min_contents
    ]
    result = _generate_issues_from_clusters(
        payload=payload,
        clusters=clusters,
        response_step="generate_cluster_preview_issues",
        llm_client=llm_client,
        job_id=job_id,
        cluster_run_id=cluster_run_id,
    )
    remaining_preview_snapshots = list_cluster_preview_snapshots(
        cluster_run_id=cluster_run_id,
        limit=1,
        statuses=["PREVIEW"],
    )
    run_committed = not remaining_preview_snapshots
    if run_committed:
        update_cluster_preview_run_status(cluster_run_id=cluster_run_id, status="COMMITTED")
    merged = detect_and_merge_existing_issues(llm_client=llm_client)
    result.issues_updated = int(getattr(result, "issues_updated", 0)) + merged
    logger.warning(
        "Issue detection preview issue generation finished: platform=%s cluster_run_id=%s force_reprocess=%s run_committed=%s clusters=%s assigned=%s created=%s merged=%s",
        payload.platform,
        cluster_run_id,
        payload.force_reprocess,
        run_committed,
        result.clusters,
        result.assigned,
        result.issues_created,
        merged,
    )
    return result

def _generate_issues_from_clusters(
    *,
    payload: IssueDetectionRunRequest,
    clusters: list[IssueCluster],
    response_step: str,
    llm_client: LlmClient | None,
    job_id: Any | None,
    cluster_run_id: Any | None = None,
    allow_existing_issue_reuse: bool = True,
    created_issue_ids: list[int] | None = None,
) -> IssueDetectionRunResponse:
    client = llm_client
    if client is None:
        client = LlmClient(_build_issue_detection_llm_config())
    created = 0
    assigned = 0
    low_confidence = 0
    pending = 0
    failed = 0
    rejected_clusters: list[dict[str, Any]] = []
    for cluster in clusters[: settings.issue_detection_max_clusters_per_run]:
        logger.warning(
            "Issue detection LLM cluster started: cluster_id=%s topic=%s subtopic=%s window=%s..%s members=%s cohesion=%s",
            cluster.cluster_id,
            cluster.primary_topic,
            cluster.subtopic,
            cluster.window_start.isoformat() if cluster.window_start else None,
            cluster.window_end.isoformat() if cluster.window_end else None,
            len(cluster.members),
            round(cluster.cohesion, 4),
        )
        failure_reasons: list[str] = []
        result = _generate_issue_metadata_with_retries(
            cluster,
            client=client,
            job_id=job_id,
            failure_reasons=failure_reasons,
        )
        content_ids = [int(item["id"]) for item in cluster.members]
        if result is None:
            failure_reason = failure_reasons[-1] if failure_reasons else "llm_generation_failed"
            logger.warning(
                "Issue detection LLM cluster failed after retries: cluster_id=%s members=%s failure_reason=%s",
                cluster.cluster_id,
                len(content_ids),
                failure_reason,
            )
            mark_cluster_failed(
                content_ids=content_ids,
                assignment_version=settings.issue_detection_assignment_version,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=None,
                final_issue_id=None,
                decision="REJECTED",
            )
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="FAILED",
                    rejection_reason=failure_reason[:500],
                )
            failed += len(content_ids)
            continue
        if not result["is_valid_issue"]:
            rejection_reason = str(result.get("reason") or "LLM menilai cluster bukan issue valid.").strip()[:500]
            logger.warning(
                "Issue detection LLM cluster low confidence: cluster_id=%s members=%s is_valid_issue=%s is_single_event=%s issue_scope=%s reason=%s",
                cluster.cluster_id,
                len(content_ids),
                result.get("is_valid_issue"),
                result.get("is_single_event"),
                result.get("issue_scope"),
                rejection_reason,
            )
            mark_cluster_low_confidence(
                content_ids=content_ids,
                assignment_version=settings.issue_detection_assignment_version,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=None,
                final_issue_id=None,
                decision="LOW_CONFIDENCE",
            )
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="REJECTED",
                    rejection_reason=rejection_reason,
                )
            rejected_clusters.append(
                {
                    "cluster_id": cluster.cluster_id,
                    "members": len(content_ids),
                    "reason": rejection_reason,
                }
            )
            low_confidence += len(content_ids)
            continue
        result = {**result, **_cluster_event_metadata(cluster)}
        issue_representation_embedding = _encode_texts(
            [_build_embedding_input(_canonical_issue_representation_text(result))]
        )[0]
        member_results = _score_cluster_members_against_issue(
            cluster,
            issue_representation_embedding,
            issue_metadata=result,
        )
        assigned_members = [item for item in member_results if item["assignment_status"] == "ASSIGNED"]
        existing_match = (
            _best_cluster_issue_match(
                cluster=cluster,
                issue_metadata=result,
                representation_embedding=issue_representation_embedding,
                platform=payload.platform,
                source_type=cluster.source_type,
            )
            if allow_existing_issue_reuse
            else None
        )
        existing_match_is_assignable = _is_existing_issue_match_assignable(existing_match)
        if existing_match is not None and existing_match_is_assignable:
            issue_id = int(existing_match["issue_id"])
            target_issue = dict(existing_match.get("target_issue") or {})
            target_embedding = list(
                target_issue.get("canonical_embedding")
                or target_issue.get("centroid_embedding")
                or issue_representation_embedding
            )
            member_results_for_existing_issue = _score_cluster_members_against_issue(
                cluster,
                target_embedding,
                issue_metadata=target_issue,
                similarity_source="EXISTING_ISSUE_CENTROID",
                assignment_reason_prefix="cluster_reused_existing_issue",
            )
            persisted = apply_issue_assignment_results(
                issue_id=issue_id,
                cluster_id=cluster.cluster_id,
                assignment_version=settings.issue_detection_assignment_version,
                results=member_results_for_existing_issue,
                force_reprocess=payload.force_reprocess,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=existing_match,
                final_issue_id=issue_id if persisted["assigned"] > 0 else None,
                decision="REUSE_EXISTING",
            )
            if bool(existing_match.get("reopen_candidate")) and persisted["assigned"] > 0:
                reopen_closed_issue(
                    issue_id=issue_id,
                    reason="reopen_closed_issue_by_strong_cluster_match",
                )
                logger.warning(
                    "Issue detection closed issue reopened: cluster_id=%s issue_id=%s merge_score=%.4f shared_case_anchors=%s conflict_reasons=%s reason=%s",
                    cluster.cluster_id,
                    issue_id,
                    float(existing_match.get("merge_score") or 0.0),
                    existing_match.get("shared_case_anchors"),
                    existing_match.get("event_consistency_reasons"),
                    "reopen_closed_issue_by_strong_cluster_match",
                )
            refresh_issue_metadata(
                issue_id=issue_id,
                assignment_version=settings.issue_detection_assignment_version,
            )
            assigned += persisted["assigned"]
            low_confidence += persisted["low_confidence"]
            pending += persisted["pending"]
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="GENERATED",
                    generated_issue_id=issue_id,
                )
            logger.warning(
                "Issue detection cluster assigned to existing issue: cluster_id=%s issue_id=%s similarity=%.4f shared_case_anchors=%s conflict_reasons=%s assigned=%s low_confidence=%s pending=%s reopen_candidate=%s",
                cluster.cluster_id,
                issue_id,
                existing_match["similarity"],
                existing_match["shared_case_anchors"],
                existing_match["event_consistency_reasons"],
                persisted["assigned"],
                persisted["low_confidence"],
                persisted["pending"],
                bool(existing_match.get("reopen_candidate")),
            )
            continue
        if existing_match is not None:
            logger.warning(
                "Issue detection cluster existing issue skipped after compatibility gate: cluster_id=%s issue_id=%s similarity=%.4f relation_type=%s case_anchor_compatible=%s shared_case_anchors=%s conflict_reasons=%s",
                cluster.cluster_id,
                existing_match["issue_id"],
                existing_match["similarity"],
                existing_match.get("relation_type"),
                existing_match.get("case_anchor_compatible"),
                existing_match.get("shared_case_anchors"),
                existing_match.get("event_consistency_reasons"),
            )
        if cluster.source_type == "MICRO_CLUSTER":
            persisted = apply_issue_assignment_results(
                issue_id=None,
                cluster_id=cluster.cluster_id,
                assignment_version=settings.issue_detection_assignment_version,
                results=_results_without_issue_assignment(
                    member_results,
                    reason_prefix="micro_cluster_no_same_event_reuse",
                ),
                force_reprocess=False,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=existing_match,
                final_issue_id=None,
                decision="LOW_CONFIDENCE",
            )
            low_confidence += persisted["low_confidence"]
            pending += persisted["pending"]
            continue
        if len(assigned_members) < settings.issue_detection_cluster_min_contents:
            rejection_reason = (
                f"Assigned members {len(assigned_members)} di bawah minimum "
                f"{settings.issue_detection_cluster_min_contents} setelah scoring representasi issue."
            )
            logger.warning(
                "Issue detection cluster rejected after issue representation scoring: cluster_id=%s assigned_members=%s min_contents=%s",
                cluster.cluster_id,
                len(assigned_members),
                settings.issue_detection_cluster_min_contents,
            )
            persisted = apply_issue_assignment_results(
                issue_id=None,
                cluster_id=cluster.cluster_id,
                assignment_version=settings.issue_detection_assignment_version,
                results=_results_without_issue_assignment(
                    member_results,
                    reason_prefix="cluster_rejected_before_issue_creation",
                ),
                force_reprocess=payload.force_reprocess,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=existing_match,
                final_issue_id=None,
                decision="LOW_CONFIDENCE",
            )
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="REJECTED",
                    rejection_reason=rejection_reason,
                )
            rejected_clusters.append(
                {
                    "cluster_id": cluster.cluster_id,
                    "members": len(content_ids),
                    "reason": rejection_reason,
                }
            )
            low_confidence += persisted["low_confidence"]
            pending += persisted["pending"]
            continue
        issue_id = create_issue(
            name=result["issue_name"],
            issue_scope=result["issue_scope"],
            primary_topic=cluster.primary_topic,
            subtopic=cluster.subtopic,
            centroid_embedding=issue_representation_embedding,
            canonical_embedding=issue_representation_embedding,
            prompt_version=settings.issue_detection_prompt_version,
            content_count=len(assigned_members),
            event_type=result.get("event_type"),
            main_entity=result.get("main_entity"),
            location=result.get("location"),
            event_date=result.get("event_date"),
            canonical_event_summary=result.get("canonical_event_summary"),
        )
        persisted = apply_issue_assignment_results(
            issue_id=issue_id,
            cluster_id=cluster.cluster_id,
            assignment_version=settings.issue_detection_assignment_version,
            results=member_results,
            force_reprocess=payload.force_reprocess,
        )
        if issue_id is not None:
            if created_issue_ids is not None:
                created_issue_ids.append(int(issue_id))
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=existing_match,
                final_issue_id=issue_id,
                decision="CREATE_NEW",
            )
            refresh_issue_metadata(
                issue_id=issue_id,
                assignment_version=settings.issue_detection_assignment_version,
                canonical_embedding=issue_representation_embedding,
            )
            created += 1
            assigned += persisted["assigned"]
            low_confidence += persisted["low_confidence"]
            pending += persisted["pending"]
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="GENERATED",
                    generated_issue_id=issue_id,
                )
            logger.warning(
                "Issue detection issue created: issue_id=%s cluster_id=%s assigned=%s low_confidence=%s pending=%s name=%s",
                issue_id,
                cluster.cluster_id,
                persisted["assigned"],
                persisted["low_confidence"],
                persisted["pending"],
                result["issue_name"],
            )

    logger.warning(
        "Issue detection issue generation finished: platform=%s clusters=%s issues_created=%s assigned=%s low_confidence=%s pending=%s failed=%s",
        payload.platform,
        len(clusters),
        created,
        assigned,
        low_confidence,
        pending,
        failed,
    )
    return IssueDetectionRunResponse(
        step=response_step,  # type: ignore[arg-type]
        processed=sum(len(cluster.members) for cluster in clusters),
        clusters=len(clusters),
        issues_created=created,
        assigned=assigned,
        pending=pending,
        low_confidence=low_confidence,
        failed=failed,
        rejected_clusters=rejected_clusters,
    )

def _record_cluster_assignment_decision_safely(
    *,
    cluster_run_id: Any | None,
    cluster: IssueCluster,
    candidate_match: dict[str, Any] | None,
    final_issue_id: int | None,
    decision: str,
) -> None:
    try:
        record_cluster_assignment_decision(
            cluster_run_id=cluster_run_id,
            cluster_id=cluster.cluster_id,
            cluster_source=cluster.source_type,
            candidate_issue_id=int(candidate_match["issue_id"]) if candidate_match else None,
            final_issue_id=final_issue_id,
            decision=decision,
            similarity=float(candidate_match["similarity"]) if candidate_match else None,
            canonical_similarity=float(candidate_match["canonical_similarity"]) if candidate_match else None,
            centroid_similarity=float(candidate_match["centroid_similarity"]) if candidate_match else None,
            event_consistency_status=str(candidate_match.get("event_consistency_status"))
            if candidate_match
            and candidate_match.get("event_consistency_status") is not None
            else None,
            event_consistency_reasons=list(candidate_match.get("event_consistency_reasons") or [])
            if candidate_match
            else [],
            shared_case_anchors=list(candidate_match.get("shared_case_anchors") or [])
            if candidate_match
            else [],
            assignment_version=settings.issue_detection_assignment_version,
        )
    except Exception:
        logger.exception(
            "Issue detection cluster assignment audit failed: cluster_id=%s decision=%s final_issue_id=%s",
            cluster.cluster_id,
            decision,
            final_issue_id,
        )

def _canonical_issue_representation_text(issue_metadata: dict[str, Any]) -> str:
    lines = [
        str(issue_metadata.get("issue_name") or "").strip(),
        str(issue_metadata.get("canonical_event_summary") or "").strip(),
    ]
    event_type = str(issue_metadata.get("event_type") or "").strip()
    main_entity = str(issue_metadata.get("main_entity") or "").strip()
    location = str(issue_metadata.get("location") or "").strip()
    event_date = str(issue_metadata.get("event_date") or "").strip()
    compact = ", ".join(value for value in [event_type, main_entity, location, event_date] if value)
    if compact:
        lines.append(compact)
    return "\n".join(line for line in lines if line)

def _representative_count(member_count: int) -> int:
    if member_count <= 5:
        return member_count
    if member_count <= 15:
        return min(5, member_count)
    return min(settings.issue_detection_representative_max, member_count)

def _select_issue_metadata_representatives(cluster: IssueCluster) -> list[dict[str, Any]]:
    target = _representative_count(len(cluster.members))
    if target <= 0:
        return []
    selected: list[dict[str, Any]] = []

    def add(member: dict[str, Any] | None) -> None:
        if member is None:
            return
        member_id = int(member["id"])
        if any(int(item["id"]) == member_id for item in selected):
            return
        selected.append(member)

    centroid_ranked = _representative_members(cluster.members, cluster.centroid)
    add(centroid_ranked[0] if centroid_ranked else None)
    informative = sorted(
        cluster.members,
        key=lambda item: _caption_information_score(str(item.get("caption_clean") or "")),
        reverse=True,
    )
    add(informative[0] if informative else None)

    for entity in _top_member_facts(cluster.members, "main_entity", limit=3):
        add(
            max(
                (member for member in cluster.members if _facts_similar(str(member.get("main_entity") or ""), entity)),
                key=lambda item: _caption_information_score(str(item.get("caption_clean") or "")),
                default=None,
            )
        )

    progression_member = max(
        (member for member in cluster.members if _has_continuation_context(str(member.get("caption_clean") or ""))),
        key=lambda item: _caption_information_score(str(item.get("caption_clean") or "")),
        default=None,
    )
    add(progression_member)

    boundary_member = min(
        cluster.members,
        key=lambda item: (
            float(item.get("cluster_probability") if item.get("cluster_probability") is not None else 1.0),
            _cosine(item["embedding"], cluster.centroid),
        ),
        default=None,
    )
    add(boundary_member)

    for member in centroid_ranked + informative:
        if len(selected) >= target:
            break
        add(member)
    return selected[:target]

def _build_issue_metadata_caption_payload(
    representatives: list[dict[str, Any]],
    *,
    token_budget: int,
) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    remaining_tokens = token_budget
    for item in representatives:
        if remaining_tokens <= 0:
            break
        max_tokens = max(1, min(remaining_tokens, settings.issue_detection_caption_max_chars // 3))
        caption = _caption_excerpt(
            str(item.get("caption_clean") or ""),
            max_chars=settings.issue_detection_caption_max_chars,
            max_tokens=max_tokens,
            anchors=[
                item.get("main_entity"),
                item.get("location"),
                _normalize_event_date(item.get("event_date")),
                item.get("primary_topic"),
                item.get("subtopic"),
            ],
        )
        if not caption:
            continue
        remaining_tokens -= _estimate_tokens(caption)
        payload.append(
            {
                "id": item["id"],
                "caption": caption,
                "main_entity": item.get("main_entity"),
                "location": item.get("location"),
                "event_date": _normalize_event_date(item.get("event_date")),
            }
        )
    return payload

def _build_cluster_profile(cluster: IssueCluster) -> dict[str, Any]:
    dates = [
        value
        for value in (_normalize_event_date(member.get("event_date")) for member in cluster.members)
        if value
    ]
    profile = {
        "topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "cluster_size": len(cluster.members),
        "main_entities": _top_member_facts(cluster.members, "main_entity", limit=10),
        "locations": _top_member_facts(cluster.members, "location", limit=5),
        "event_date_range": {
            "start": min(dates) if dates else None,
            "end": max(dates) if dates else None,
        },
    }
    while _estimate_tokens(json.dumps(profile, ensure_ascii=False)) > settings.issue_detection_cluster_profile_max_tokens:
        if len(profile["main_entities"]) > 1:
            profile["main_entities"] = profile["main_entities"][:-1]
            continue
        if len(profile["locations"]) > 1:
            profile["locations"] = profile["locations"][:-1]
            continue
        break
    return profile

def _caption_excerpt(text: str, *, max_chars: int, max_tokens: int, anchors: list[Any]) -> str:
    normalized = " ".join(text.split())
    if not normalized:
        return ""
    sentences = _split_sentences(normalized)
    anchor_tokens = set()
    for anchor in anchors:
        anchor_tokens.update(_fact_tokens(anchor))
    priority_terms = anchor_tokens | {
        "korban",
        "pelaku",
        "tersangka",
        "institusi",
        "polisi",
        "kpk",
        "kejaksaan",
        "bantahan",
        "konferensi",
        "penggeledahan",
        "penetapan",
        "penyelidikan",
        "evakuasi",
        "update",
        "perkembangan",
    }
    ranked = sorted(
        enumerate(sentences),
        key=lambda pair: (
            len(set(_fact_tokens(pair[1])) & priority_terms),
            _caption_information_score(pair[1]),
            -pair[0],
        ),
        reverse=True,
    )
    selected_indices: list[int] = []
    current = ""
    for index, sentence in ranked:
        candidate_indices = sorted([*selected_indices, index])
        candidate = " ".join(sentences[item] for item in candidate_indices)
        if len(candidate) > max_chars or _estimate_tokens(candidate) > max_tokens:
            continue
        selected_indices = candidate_indices
        current = candidate
    if not current:
        current = sentences[0][:max_chars].rsplit(" ", 1)[0].strip() or sentences[0][:max_chars].strip()
    return _limit_text_tokens(current[:max_chars].strip(), max_tokens)

def _split_sentences(text: str) -> list[str]:
    sentences = [item.strip() for item in re.split(r"(?<=[.!?])\s+", text) if item.strip()]
    return sentences or [text.strip()]

def _cluster_event_metadata(cluster: IssueCluster) -> dict[str, Any]:
    return _cluster_event_metadata_from_members(cluster.members)

def _cluster_event_metadata_from_members(members: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "main_entity": _dominant_member_fact(members, "main_entity"),
        "location": _dominant_member_fact(members, "location"),
        "event_date": _dominant_member_fact(members, "event_date", normalize_date=True),
    }

def _dominant_member_fact(members: list[dict[str, Any]], field: str, *, normalize_date: bool = False) -> str | None:
    counts: dict[str, dict[str, Any]] = {}
    for member in members:
        value = _normalize_event_date(member.get(field)) if normalize_date else _normalize_fact_text(member.get(field))
        if not value:
            continue
        label = value if normalize_date else str(member.get(field) or "").strip()
        if not label:
            label = value
        entry = counts.setdefault(value, {"label": label, "count": 0})
        entry["count"] += 1
    if not counts:
        return None
    winner = max(counts.values(), key=lambda item: int(item["count"]))
    return str(winner["label"])[:180]

def _top_member_facts(members: list[dict[str, Any]], field: str, *, limit: int) -> list[str]:
    counts: dict[str, dict[str, Any]] = {}
    for member in members:
        value = _normalize_event_date(member.get(field)) if field == "event_date" else _normalize_fact_text(member.get(field))
        if not value:
            continue
        label = value if field == "event_date" else str(member.get(field) or "").strip()
        entry = counts.setdefault(value, {"label": label, "count": 0})
        entry["count"] += 1
    ordered = sorted(counts.values(), key=lambda item: int(item["count"]), reverse=True)
    return [str(item["label"])[:180] for item in ordered[:limit]]


__all__ = [name for name in globals() if not name.startswith("__")]
