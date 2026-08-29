# ruff: noqa: F403,F405
"""Event-aware refinement that splits coarse clusters into coherent groups."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def _refine_candidate_clusters(clusters: list[IssueCluster]) -> list[IssueCluster]:
    if not clusters:
        return []
    refined: list[IssueCluster] = []
    unchanged = 0
    split = 0
    singleton_pending = 0
    groups_below_min_size = 0
    for cluster in clusters:
        groups = _refined_member_groups(cluster.members)
        eligible_groups = [
            group
            for group in groups
            if len(group) >= settings.issue_refinement_min_group_size
        ]
        singleton_pending += sum(1 for group in groups if len(group) == 1)
        groups_below_min_size += sum(1 for group in groups if 1 < len(group) < settings.issue_refinement_min_group_size)
        if len(eligible_groups) == 1 and len(eligible_groups[0]) == len(cluster.members):
            unchanged += 1
            refined.append(cluster)
            continue
        split += 1
        logger.warning(
            "Issue detection cluster refinement split: coarse_cluster_id=%s original_member_ids=%s refined_groups=%s min_group_size=%s",
            cluster.cluster_id,
            [int(item["id"]) for item in cluster.members],
            [[int(item["id"]) for item in group] for group in groups],
            settings.issue_refinement_min_group_size,
        )
        for index, group in enumerate(eligible_groups, start=1):
            refined.append(_refined_cluster_from_members(cluster, group, index=index, group_count=len(groups)))
    logger.warning(
        "Issue detection cluster refinement finished: coarse_clusters=%s coarse_members=%s clusters_unchanged=%s clusters_split=%s refined_clusters=%s refined_members=%s singleton_pending=%s groups_below_min_size=%s",
        len(clusters),
        sum(len(cluster.members) for cluster in clusters),
        unchanged,
        split,
        len(refined),
        sum(len(cluster.members) for cluster in refined),
        singleton_pending,
        groups_below_min_size,
    )
    return refined

def _refined_member_groups(members: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    if len(members) < settings.issue_refinement_min_group_size:
        return [members]
    try:
        vectors = _encode_texts(
            [_build_embedding_input(_refinement_event_representation(member)) for member in members]
        )
    except Exception:
        logger.exception(
            "Issue detection cluster refinement skipped: reason=event_representation_embedding_failed member_ids=%s",
            [int(item["id"]) for item in members],
        )
        return [members]
    token_profile = _refinement_token_profile(members)
    adjacency: dict[int, set[int]] = {index: set() for index in range(len(members))}
    pair_details: dict[tuple[int, int], dict[str, Any]] = {}
    for left_index, left in enumerate(members):
        for right_index in range(left_index + 1, len(members)):
            right = members[right_index]
            similarity = _cosine(vectors[left_index], vectors[right_index])
            anchors = _refinement_shared_anchors(left, right, token_profile=token_profile)
            supporting = _refinement_supporting_evidence(left, right)
            connected_reason = _refinement_connected_reason(similarity=similarity, anchors=anchors)
            pair_details[(left_index, right_index)] = {
                "member_a": int(left["id"]),
                "member_b": int(right["id"]),
                "similarity": round(similarity, 4),
                "shared_anchor": anchors,
                "supporting_evidence": supporting,
                "connected_reason": connected_reason,
            }
            if connected_reason is not None:
                adjacency[left_index].add(right_index)
                adjacency[right_index].add(left_index)
    groups: list[list[dict[str, Any]]] = []
    visited: set[int] = set()
    for index in range(len(members)):
        if index in visited:
            continue
        stack = [index]
        component: list[int] = []
        visited.add(index)
        while stack:
            current = stack.pop()
            component.append(current)
            for neighbor in sorted(adjacency[current]):
                if neighbor in visited:
                    continue
                visited.add(neighbor)
                stack.append(neighbor)
        groups.extend(
            [members[item_index] for item_index in group]
            for group in _purify_refinement_component(sorted(component), pair_details=pair_details, members=members)
        )
    logger.debug(
        "Issue detection cluster refinement graph: member_ids=%s pairwise_edges=%s initial_components=%s final_groups=%s",
        [int(item["id"]) for item in members],
        [detail for detail in pair_details.values() if detail["connected_reason"] is not None],
        _refinement_components_from_adjacency(adjacency),
        [[int(item["id"]) for item in group] for group in groups],
    )
    return groups

def _refinement_connected_reason(*, similarity: float, anchors: list[str]) -> str | None:
    if not _refinement_anchors_support_edge(anchors):
        return None
    if similarity >= settings.issue_refinement_similarity_high:
        return "high_similarity_with_strong_anchor"
    if similarity >= settings.issue_refinement_similarity_low:
        return "low_similarity_with_strong_anchor"
    return None

def _refinement_anchors_support_edge(anchors: list[str]) -> bool:
    anchor_set = set(anchors)
    return "event_context" in anchor_set or "location" in anchor_set

def _refinement_pair_detail(
    pair_details: dict[tuple[int, int], dict[str, Any]],
    left_index: int,
    right_index: int,
) -> dict[str, Any]:
    key = (left_index, right_index) if left_index < right_index else (right_index, left_index)
    return pair_details.get(key, {"similarity": 1.0, "shared_anchor": []})

def _purify_refinement_component(
    component: list[int],
    *,
    pair_details: dict[tuple[int, int], dict[str, Any]],
    members: list[dict[str, Any]],
) -> list[list[int]]:
    if len(component) <= 1:
        return [component]
    averages: dict[int, float] = {}
    for index in component:
        similarities = [
            float(_refinement_pair_detail(pair_details, index, other)["similarity"])
            for other in component
            if other != index
        ]
        averages[index] = sum(similarities) / len(similarities) if similarities else 1.0
    medoid = max(component, key=lambda index: (averages[index], -index))
    kept: list[int] = []
    removed: list[int] = []
    member_purity: list[dict[str, Any]] = []
    for index in component:
        if index == medoid:
            kept.append(index)
            member_purity.append(
                {
                    "content_id": int(members[index]["id"]),
                    "similarity_to_medoid": 1.0,
                    "strong_anchor": [],
                    "decision": "KEEP_MEDOID",
                }
            )
            continue
        detail = _refinement_pair_detail(pair_details, index, medoid)
        similarity = float(detail["similarity"])
        anchors = list(detail.get("shared_anchor") or [])
        keep = _refinement_anchors_support_edge(anchors) and (
            similarity >= settings.issue_refinement_similarity_high
            or similarity >= settings.issue_refinement_member_min_similarity
        )
        if keep:
            kept.append(index)
        else:
            removed.append(index)
        member_purity.append(
            {
                "content_id": int(members[index]["id"]),
                "similarity_to_medoid": round(similarity, 4),
                "strong_anchor": anchors,
                "decision": "KEEP" if keep else "REMOVE",
            }
        )
    logger.debug(
        "Issue detection cluster refinement purity: component=%s component_medoid=%s medoid_average_similarity=%.4f member_purity=%s",
        [int(members[index]["id"]) for index in component],
        int(members[medoid]["id"]),
        averages[medoid],
        member_purity,
    )
    if not removed:
        return [component]
    purified_groups = [sorted(kept)] if kept else []
    if len(removed) == len(component):
        return [[index] for index in sorted(removed)]
    for group in _refinement_components_from_indices(removed, pair_details=pair_details):
        purified_groups.extend(_purify_refinement_component(group, pair_details=pair_details, members=members))
    return purified_groups

def _refinement_components_from_indices(
    indices: list[int],
    *,
    pair_details: dict[tuple[int, int], dict[str, Any]],
) -> list[list[int]]:
    index_set = set(indices)
    adjacency = {index: set() for index in indices}
    for (left, right), detail in pair_details.items():
        if left not in index_set or right not in index_set:
            continue
        if detail.get("connected_reason") is None:
            continue
        adjacency[left].add(right)
        adjacency[right].add(left)
    return _refinement_components_from_adjacency(adjacency)

def _refinement_components_from_adjacency(adjacency: dict[int, set[int]]) -> list[list[int]]:
    groups: list[list[int]] = []
    visited: set[int] = set()
    for index in sorted(adjacency):
        if index in visited:
            continue
        stack = [index]
        group: list[int] = []
        visited.add(index)
        while stack:
            current = stack.pop()
            group.append(current)
            for neighbor in sorted(adjacency[current]):
                if neighbor in visited:
                    continue
                visited.add(neighbor)
                stack.append(neighbor)
        groups.append(sorted(group))
    return groups

def _refinement_event_representation(member: dict[str, Any]) -> str:
    parts = [
        f"event: {str(member.get('main_event') or '').strip()}",
        f"entity: {str(member.get('main_entity') or '').strip()}",
        f"location: {str(member.get('location') or '').strip()}",
        f"date: {_normalize_event_date(member.get('event_date')) or ''}",
    ]
    if not str(member.get("main_event") or "").strip():
        parts.append(f"text: {_limit_text_tokens(str(member.get('caption_clean') or ''), 80)}")
    return "\n".join(parts)

def _refinement_shared_anchors(
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    token_profile: dict[str, Any] | None = None,
) -> list[str]:
    anchors: list[str] = []
    if _event_context_similar(
        left.get("main_event"),
        right.get("main_event"),
        token_profile=token_profile,
    ) or _member_context_similar(left, right, token_profile=token_profile):
        anchors.append("event_context")
    left_location = _normalize_fact_text(left.get("location"))
    right_location = _normalize_fact_text(right.get("location"))
    if left_location and right_location and _specific_locations_similar(
        left_location,
        right_location,
        token_profile=token_profile,
    ):
        anchors.append("location")
    left_entity = _normalize_fact_text(left.get("main_entity"))
    right_entity = _normalize_fact_text(right.get("main_entity"))
    if left_entity and right_entity and _specific_facts_similar(
        left_entity,
        right_entity,
        token_profile=token_profile,
    ):
        anchors.append("entity")
    return anchors

def _member_context_similar(
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    left_tokens = _member_context_anchor_tokens(left, token_profile=token_profile)
    right_tokens = _member_context_anchor_tokens(right, token_profile=token_profile)
    shared_tokens = left_tokens & right_tokens
    if len(shared_tokens) >= 2:
        return True
    return bool(shared_tokens) and any(
        _is_identifier_context_token(token, token_profile=token_profile)
        for token in shared_tokens
    )

def _member_context_anchor_tokens(
    member: dict[str, Any],
    *,
    token_profile: dict[str, Any] | None = None,
) -> set[str]:
    context_tokens = set(_specific_anchor_tokens(member.get("main_event"), token_profile=token_profile))
    context_tokens.update(_raw_named_anchor_tokens(member.get("main_event")))
    context_tokens.update(_raw_named_anchor_tokens(member.get("caption_clean")))
    excluded_tokens = set(_fact_tokens(member.get("main_entity"))) | set(_fact_tokens(member.get("location")))
    acronym_tokens = set((token_profile or {}).get("acronym_tokens") or set())
    return {
        token
        for token in context_tokens
        if token in acronym_tokens or token not in excluded_tokens
    }

def _event_context_similar(
    left: Any,
    right: Any,
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    left_text = _normalize_fact_text(left)
    right_text = _normalize_fact_text(right)
    if not left_text or not right_text:
        return False
    left_tokens = set(_specific_anchor_tokens(left, token_profile=token_profile))
    right_tokens = set(_specific_anchor_tokens(right, token_profile=token_profile))
    if left_tokens and right_tokens:
        shared_tokens = left_tokens & right_tokens
        overlap = len(shared_tokens) / max(1, min(len(left_tokens), len(right_tokens)))
        if overlap >= 0.25 and _shared_context_tokens_sufficient(shared_tokens, token_profile=token_profile):
            return True
    shared_tokens = {
        token
        for token in set(_fact_tokens(left_text)) & set(_fact_tokens(right_text))
        if len(token) >= 4
    }
    return len(shared_tokens) >= 2 and any(
        _is_distinctive_event_token(token, token_profile=token_profile)
        for token in shared_tokens
    )

def _shared_context_tokens_sufficient(
    tokens: set[str],
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    if len(tokens) >= 2:
        return True
    return bool(tokens) and any(
        _is_identifier_context_token(token, token_profile=token_profile)
        for token in tokens
    )

def _is_distinctive_event_token(token: str, *, token_profile: dict[str, Any] | None = None) -> bool:
    acronym_tokens = set((token_profile or {}).get("acronym_tokens") or set())
    if token in acronym_tokens:
        return True
    if any(char.isdigit() for char in token) and not _is_plain_year_token(token):
        return True
    return len(token) >= 5

def _is_identifier_context_token(
    token: str,
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    acronym_tokens = set((token_profile or {}).get("acronym_tokens") or set())
    if token in acronym_tokens:
        return True
    return any(char.isdigit() for char in token) and not _is_plain_year_token(token)

def _is_plain_year_token(token: str) -> bool:
    return bool(re.fullmatch(r"(?:19|20)\d{2}", token))

def _refinement_supporting_evidence(left: dict[str, Any], right: dict[str, Any]) -> list[str]:
    evidence: list[str] = []
    if _event_date_relation(left.get("event_date"), right.get("event_date")) == "CONSISTENT":
        evidence.append("event_date")
    if _subtopic_compatible(left.get("subtopic"), right.get("subtopic")):
        evidence.append("subtopic")
    return evidence

def _specific_facts_similar(
    left: str,
    right: str,
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    left_tokens = set(_specific_anchor_tokens(left, token_profile=token_profile))
    right_tokens = set(_specific_anchor_tokens(right, token_profile=token_profile))
    if not left_tokens or not right_tokens:
        return False
    if left_tokens & right_tokens:
        return True
    left_compact = "".join(left_tokens)
    right_compact = "".join(right_tokens)
    return len(left_compact) >= 5 and len(right_compact) >= 5 and (
        left_compact in right_compact or right_compact in left_compact
    )

def _specific_locations_similar(
    left: str,
    right: str,
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    left_tokens = set(_specific_anchor_tokens(left, token_profile=token_profile))
    right_tokens = set(_specific_anchor_tokens(right, token_profile=token_profile))
    if not left_tokens or not right_tokens:
        return False
    shared_tokens = left_tokens & right_tokens
    if not shared_tokens:
        left_compact = "".join(left_tokens)
        right_compact = "".join(right_tokens)
        return len(left_compact) >= 5 and len(right_compact) >= 5 and (
            left_compact in right_compact or right_compact in left_compact
        )
    left_all_tokens = set(_fact_tokens(left))
    right_all_tokens = set(_fact_tokens(right))
    overlap = len(shared_tokens) / max(1, min(len(left_all_tokens), len(right_all_tokens)))
    if overlap < 0.8:
        return False
    if len(shared_tokens) >= 2:
        return True
    token = next(iter(shared_tokens))
    cluster_size = int((token_profile or {}).get("cluster_size") or 0)
    document_frequency = dict((token_profile or {}).get("document_frequency") or {})
    df = int(document_frequency.get(token) or 0)
    frequency_ratio = (df / cluster_size) if cluster_size > 0 else 0.0
    return cluster_size == 0 or frequency_ratio < 0.5

def _refinement_token_profile(members: list[dict[str, Any]]) -> dict[str, Any]:
    document_frequency: dict[str, int] = {}
    source_fields: dict[str, set[str]] = {}
    acronym_tokens: set[str] = set()
    for member in members:
        member_tokens: set[str] = set()
        for field in ("main_event", "main_entity", "location"):
            acronym_tokens.update(_raw_acronym_tokens(member.get(field)))
            for token in _fact_tokens(member.get(field)):
                member_tokens.add(token)
                source_fields.setdefault(token, set()).add(field)
        acronym_tokens.update(_raw_acronym_tokens(member.get("caption_clean")))
        for token in member_tokens:
            document_frequency[token] = document_frequency.get(token, 0) + 1
    return {
        "cluster_size": len(members),
        "document_frequency": document_frequency,
        "source_fields": source_fields,
        "acronym_tokens": acronym_tokens,
    }

def _specific_anchor_tokens(value: Any, *, token_profile: dict[str, Any] | None = None) -> list[str]:
    acronym_tokens = set((token_profile or {}).get("acronym_tokens") or _raw_acronym_tokens(value))
    return [
        token
        for token in _fact_tokens(value)
        if _is_specific_anchor_token(token, token_profile=token_profile, acronym_tokens=acronym_tokens)
    ]

def _is_specific_anchor_token(
    token: str,
    *,
    token_profile: dict[str, Any] | None = None,
    acronym_tokens: set[str] | None = None,
) -> bool:
    if token in (acronym_tokens or set()):
        return True
    if len(token) < 4:
        return False
    cluster_size = int((token_profile or {}).get("cluster_size") or 0)
    document_frequency = dict((token_profile or {}).get("document_frequency") or {})
    source_fields = dict((token_profile or {}).get("source_fields") or {})
    df = int(document_frequency.get(token) or 0)
    frequency_ratio = (df / cluster_size) if cluster_size > 0 else 0.0
    fields = set(source_fields.get(token) or [])
    appears_in_structured_field = bool(fields & {"main_entity", "location"})
    rare_in_cluster = cluster_size == 0 or df <= max(1, math.ceil(cluster_size * 0.5))
    very_common_in_cluster = cluster_size > 0 and frequency_ratio >= 0.75
    if very_common_in_cluster and not appears_in_structured_field:
        return False
    if any(char.isdigit() for char in token):
        return True
    if appears_in_structured_field and rare_in_cluster:
        return True
    if len(token) >= 7 and rare_in_cluster:
        return True
    return False

def _raw_named_anchor_tokens(value: Any) -> set[str]:
    if value is None:
        return set()
    raw = str(value)
    tokens = _raw_acronym_tokens(raw)
    for phrase in re.findall(r"\b(?:[A-Z][A-Za-z0-9]*(?:\s+|$)){2,}", raw):
        tokens.update(token for token in _fact_tokens(phrase) if len(token) >= 4)
    return tokens

def _raw_acronym_tokens(value: Any) -> set[str]:
    if value is None:
        return set()
    return {
        token.lower()
        for token in re.findall(r"\b[A-Z0-9]{2,}\b", str(value))
        if any(char.isalpha() for char in token)
    }

def _refined_cluster_from_members(
    cluster: IssueCluster,
    members: list[dict[str, Any]],
    *,
    index: int,
    group_count: int,
) -> IssueCluster:
    vectors = [member["embedding"] for member in members]
    metrics = _cluster_quality_metrics(vectors)
    centroid = _centroid(vectors)
    representatives = _representative_members(members, centroid)
    window_start = cluster.window_start or datetime.now(UTC)
    window_end = cluster.window_end or window_start
    label = int(sha1(f"{cluster.cluster_id}:{index}".encode("utf-8")).hexdigest()[:6], 16)
    return replace(
        cluster,
        cluster_id=_build_cluster_id(
            topic=cluster.primary_topic,
            subtopic=_dominant_subtopic(members),
            window_start=window_start,
            window_end=window_end,
            label=label,
            members=members,
        ),
        subtopic=_dominant_subtopic(members),
        members=members,
        centroid=centroid,
        cohesion=metrics["mean_pairwise_similarity"],
        mean_pairwise_similarity=metrics["mean_pairwise_similarity"],
        min_pairwise_similarity=metrics["min_pairwise_similarity"],
        p10_pairwise_similarity=metrics["p10_pairwise_similarity"],
        cluster_diameter=metrics["cluster_diameter"],
        detected_subcluster_count=max(cluster.detected_subcluster_count, group_count),
        representative_content_ids=[int(item["id"]) for item in representatives],
        subtopic_distribution=_subtopic_distribution(members),
        subtopic_consistency_ratio=_subtopic_consistency_ratio(members),
    )

def _refine_cluster_members_by_event_metadata(
    members: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    profile = _cluster_event_metadata_from_members(members)
    if not any(profile.values()):
        return members, []

    issue_facts = {
        "normalized_text": "",
        "location": _normalize_fact_text(profile.get("location")),
        "event_date": _normalize_event_date(profile.get("event_date")),
        "main_entity": _normalize_fact_text(profile.get("main_entity")),
        "event_type": "",
        "event_tokens": [],
    }
    valid: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for member in members:
        consistency = _check_event_consistency(
            _extract_event_facts(
                caption=str(member.get("caption_clean") or ""),
                published_at=member.get("published_at"),
                main_entity=member.get("main_entity"),
                location=member.get("location"),
                event_date=member.get("event_date"),
            ),
            issue_facts,
        )
        if consistency["status"] == "INCONSISTENT":
            item = dict(member)
            item["metadata_consistency_reasons"] = consistency["reasons"]
            excluded.append(item)
            continue
        valid.append(member)

    if len(valid) < settings.issue_detection_cluster_min_contents:
        return members, []
    return valid, excluded


__all__ = [name for name in globals() if not name.startswith("__")]
