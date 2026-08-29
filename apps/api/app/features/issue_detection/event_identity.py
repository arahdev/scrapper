# ruff: noqa: F403,F405
"""Canonical event and case identity rules shared by matching and merge flows."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def _fact_values(facts: dict[str, Any], primary_key: str, collection_key: str) -> list[str]:
    values: list[str] = []
    primary_value = _normalize_fact_text(facts.get(primary_key))
    if primary_value:
        values.append(primary_value)
    for item in facts.get(collection_key) or []:
        normalized = _normalize_fact_text(item)
        if normalized:
            values.append(normalized)
    return list(dict.fromkeys(values))

def _facts_overlap(left_values: list[str], right_values: list[str]) -> bool:
    return any(_facts_similar(left, right) for left in left_values for right in right_values)

def _related_entities_overlap(left_facts: dict[str, Any], right_facts: dict[str, Any]) -> bool:
    left_entities = _fact_values(left_facts, "main_entity", "related_entities")
    right_entities = _fact_values(right_facts, "main_entity", "related_entities")
    left_related = _fact_values(
        {"related_entities": left_facts.get("related_entities") or []},
        "missing",
        "related_entities",
    )
    right_related = _fact_values(
        {"related_entities": right_facts.get("related_entities") or []},
        "missing",
        "related_entities",
    )
    return _facts_overlap(left_related, right_entities) or _facts_overlap(left_entities, right_related)

def _event_token_overlap(left_tokens: set[str], right_tokens: set[str]) -> tuple[int, float]:
    if not left_tokens or not right_tokens:
        return 0, 0.0
    overlap_count = len(left_tokens & right_tokens)
    overlap_ratio = overlap_count / max(1, min(len(left_tokens), len(right_tokens)))
    return overlap_count, overlap_ratio

def _append_anchor(anchors: list[str], anchor: str) -> None:
    if anchor not in anchors:
        anchors.append(anchor)

def _identifying_details_overlap(left_facts: dict[str, Any], right_facts: dict[str, Any]) -> bool:
    left_details = set(left_facts.get("identifying_details") or [])
    right_details = set(right_facts.get("identifying_details") or [])
    return bool(left_details and right_details and left_details & right_details)

def _event_type_token_set(value: Any) -> set[str]:
    generic_tokens = {
        "dugaan",
        "kasus",
        "perkara",
        "terkait",
        "update",
        "perkembangan",
        "kejadian",
        "peristiwa",
        "insiden",
        "laporan",
        "akibat",
    }
    tokens = {token for token in _fact_tokens(value) if token not in generic_tokens}
    return tokens

def _event_type_anchor_present(left_facts: dict[str, Any], right_facts: dict[str, Any]) -> bool:
    left_type_tokens = _event_type_token_set(left_facts.get("event_type"))
    right_type_tokens = _event_type_token_set(right_facts.get("event_type"))
    left_tokens = set(left_facts.get("event_tokens") or [])
    right_tokens = set(right_facts.get("event_tokens") or [])
    if left_type_tokens and right_type_tokens and left_type_tokens & right_type_tokens:
        return True
    return bool(
        (left_type_tokens and right_tokens and left_type_tokens & right_tokens)
        or (right_type_tokens and left_tokens and right_type_tokens & left_tokens)
    )

def _shared_case_anchors(content_facts: dict[str, Any], issue_facts: dict[str, Any]) -> list[str]:
    anchors: list[str] = []
    content_entities = _fact_values(content_facts, "main_entity", "related_entities")
    issue_entities = _fact_values(issue_facts, "main_entity", "related_entities")
    if content_entities and issue_entities and _facts_overlap(content_entities, issue_entities):
        _append_anchor(anchors, "entity")
    content_locations = _fact_values(content_facts, "location", "locations")
    issue_locations = _fact_values(issue_facts, "location", "locations")
    if content_locations and issue_locations and _facts_overlap(content_locations, issue_locations):
        _append_anchor(anchors, "location")
    date_relation = _event_date_relation(content_facts.get("event_date"), issue_facts.get("event_date"))
    if date_relation == "UNKNOWN":
        date_relation = _event_date_range_relation(
            content_facts.get("event_date"),
            issue_facts.get("event_start_date"),
            issue_facts.get("event_end_date"),
        )
    if date_relation in {"CONSISTENT", "LOOSE"}:
        _append_anchor(anchors, "event_date")
    if _identifying_details_overlap(content_facts, issue_facts):
        _append_anchor(anchors, "identifying_detail")
    left_tokens = set(content_facts.get("event_tokens") or [])
    right_tokens = set(issue_facts.get("event_tokens") or [])
    overlap_count, overlap_ratio = _event_token_overlap(left_tokens, right_tokens)
    if overlap_count >= 2 or overlap_ratio >= 0.5:
        _append_anchor(anchors, "event_context")
    if _event_type_anchor_present(content_facts, issue_facts):
        _append_anchor(anchors, "event_type")
    return anchors

def _sanitize_shared_case_anchors(
    shared_case_anchors: list[str] | set[str],
    conflict_reasons: list[str] | set[str],
) -> list[str]:
    conflicts = set(conflict_reasons)
    sanitized: list[str] = []
    for anchor in shared_case_anchors:
        if conflicts & _CASE_ANCHOR_CONFLICTS.get(str(anchor), set()):
            continue
        if anchor not in sanitized:
            sanitized.append(str(anchor))
    return sanitized

def _compatibility_conflicts(
    conflict_reasons: list[str] | set[str],
    *,
    parent_event_compatible: bool,
) -> list[str]:
    if not parent_event_compatible:
        return list(conflict_reasons)
    return [
        str(reason)
        for reason in conflict_reasons
        if str(reason) not in _PARENT_EVENT_UPDATE_CONFLICTS
    ]

def _same_parent_event_compatible(
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    shared_case_anchors: list[str] | set[str],
    conflict_reasons: list[str] | set[str],
) -> bool:
    conflicts = set(conflict_reasons)
    if conflicts & {"location_mismatch", "event_date_far", "identifying_detail_mismatch"}:
        return False
    anchors = set(shared_case_anchors)
    event_type_compatible = "event_type" in anchors or _event_type_anchor_present(left_facts, right_facts)
    if not event_type_compatible:
        return False
    location_compatible = "location" in anchors
    date_compatible = "event_date" in anchors
    identifying_detail_compatible = "identifying_detail" in anchors
    entity_compatible = "entity" in anchors
    context_compatible = "event_context" in anchors
    if location_compatible and date_compatible and (identifying_detail_compatible or entity_compatible or context_compatible):
        return True
    if location_compatible and identifying_detail_compatible and not conflicts & {"event_date_far"}:
        return True
    if date_compatible and identifying_detail_compatible and (entity_compatible or context_compatible):
        return True
    return False

def _merge_score_components(
    *,
    left: dict[str, Any],
    right: dict[str, Any],
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    canonical_similarity: float,
    centroid_similarity: float,
    shared_case_anchors: list[str],
    conflict_reasons: list[str],
    parent_event_compatible: bool = False,
) -> tuple[float, dict[str, float]]:
    anchors = set(shared_case_anchors)
    conflicts = set(
        _compatibility_conflicts(
            conflict_reasons,
            parent_event_compatible=parent_event_compatible,
        )
    )
    components = {
        "semantic_similarity": (canonical_similarity * 0.40) + (centroid_similarity * 0.20),
        "canonical_similarity": canonical_similarity * 0.40,
        "centroid_similarity": centroid_similarity * 0.20,
        "entity": 0.24 if "entity" in anchors else 0.0,
        "related_entities": 0.04 if "entity" in anchors and _related_entities_overlap(left_facts, right_facts) else 0.0,
        "event_tokens": 0.12 if "event_context" in anchors else 0.0,
        "identifying_detail": 0.12 if "identifying_detail" in anchors else 0.0,
        "location": 0.10 if "location" in anchors else 0.0,
        "event_date": 0.06 if "event_date" in anchors else 0.0,
        "event_type": 0.04 if "event_type" in anchors else 0.0,
        "parent_event": 0.06 if parent_event_compatible else 0.0,
        "topic": 0.03 if left.get("primary_topic") == right.get("primary_topic") else 0.0,
        "subtopic": 0.03 if left.get("subtopic") and left.get("subtopic") == right.get("subtopic") else 0.0,
        "conflict_penalties": -sum(_MERGE_CONFLICT_PENALTIES.get(reason, 0.0) for reason in conflicts),
    }
    merge_score = sum(
        value
        for key, value in components.items()
        if key not in {"semantic_similarity", "canonical_similarity", "centroid_similarity"}
    )
    merge_score += components["semantic_similarity"]
    return max(0.0, min(1.0, merge_score)), components

def _issue_scope_pair(left: dict[str, Any], right: dict[str, Any]) -> set[str]:
    return {
        str(value or "").strip().upper()
        for value in (left.get("issue_scope"), right.get("issue_scope"))
        if str(value or "").strip()
    }

def _issue_merge_allows_case_update_conflicts(left: dict[str, Any], right: dict[str, Any]) -> bool:
    scopes = _issue_scope_pair(left, right)
    return bool(scopes) and scopes.issubset(_CASE_UPDATE_SCOPES)

def _is_event_series_specific_event_pair(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return _issue_scope_pair(left, right) == {"EVENT_SERIES", _SPECIFIC_EVENT_SCOPE}

def _has_strong_same_case_evidence(
    shared_case_anchors: list[str] | set[str],
    *,
    canonical_similarity: float,
    centroid_similarity: float,
) -> bool:
    anchors = set(shared_case_anchors)
    if max(canonical_similarity, centroid_similarity) < settings.issue_detection_member_borderline_threshold:
        return False
    return any(
        required.issubset(anchors)
        for required in (
            {"entity", "location", "event_context"},
            {"entity", "location", "event_type"},
            {"entity", "event_date", "event_context"},
            {"location", "event_date", "event_context"},
            {"location", "event_date", "event_type"},
        )
    )

def _issue_merge_blocking_conflicts(
    *,
    left: dict[str, Any],
    right: dict[str, Any],
    shared_case_anchors: list[str] | set[str],
    conflict_reasons: list[str] | set[str],
    canonical_similarity: float,
    centroid_similarity: float,
    parent_event_compatible: bool,
) -> list[str]:
    conflicts = set(
        _compatibility_conflicts(
            conflict_reasons,
            parent_event_compatible=parent_event_compatible,
        )
    )
    if (
        "identifying_detail_mismatch" in conflicts
        and _issue_merge_allows_case_update_conflicts(left, right)
        and _has_strong_same_case_evidence(
            shared_case_anchors,
            canonical_similarity=canonical_similarity,
            centroid_similarity=centroid_similarity,
        )
    ):
        conflicts.remove("identifying_detail_mismatch")
    return list(conflicts)


def _primary_event_action_text(issue: dict[str, Any]) -> str:
    event_type = _normalize_fact_text(issue.get("event_type"))
    if event_type:
        return event_type[:180]
    tokens = _event_context_tokens(issue.get("issue_name"), issue.get("canonical_event_summary"), limit=8)
    return " ".join(tokens)[:180]

def _primary_event_action_tokens(issue: dict[str, Any]) -> set[str]:
    event_type_tokens = _event_type_token_set(issue.get("event_type"))
    if event_type_tokens:
        return event_type_tokens
    return set(_event_context_tokens(issue.get("issue_name"), issue.get("canonical_event_summary"), limit=8))

def _has_auto_action_conflict(conflict_reasons: list[str] | set[str]) -> bool:
    return bool(set(conflict_reasons) & _AUTO_ACTION_CONFLICTS)

def _has_hard_case_conflict(conflict_reasons: list[str] | set[str]) -> bool:
    conflicts = set(conflict_reasons)
    return any(combination.issubset(conflicts) for combination in _HARD_CASE_CONFLICT_COMBINATIONS)

def _case_anchor_compatible(
    shared_case_anchors: list[str] | set[str],
    conflict_reasons: list[str] | set[str],
    *,
    allow_context_only: bool = False,
    parent_event_compatible: bool = False,
) -> bool:
    conflicts = set(conflict_reasons)
    if _has_hard_case_conflict(conflicts) and not parent_event_compatible:
        return False
    effective_conflicts = _compatibility_conflicts(
        conflicts,
        parent_event_compatible=parent_event_compatible,
    )
    anchors = set(_sanitize_shared_case_anchors(shared_case_anchors, effective_conflicts))
    if parent_event_compatible:
        return True
    structured_anchors = anchors & _STRUCTURED_CASE_ANCHORS
    context_anchors = anchors & _CONTEXT_CASE_ANCHORS
    if len(structured_anchors) >= 2:
        return True
    if structured_anchors and context_anchors:
        return True
    if (
        allow_context_only
        and "event_context" in anchors
        and "event_tokens_mismatch" not in conflicts
        and "location_mismatch" not in conflicts
        and "event_date_far" not in conflicts
    ):
        return True
    return False

def _subtopic_compatible(left: Any, right: Any) -> bool:
    if left in {None, ""} or right in {None, ""}:
        return True
    return str(left) == str(right)

def _should_compare_despite_subtopic_mismatch(
    *,
    left_subtopic: Any,
    right_subtopic: Any,
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    left_scope: Any,
    right_scope: Any,
) -> bool:
    if _subtopic_compatible(left_subtopic, right_subtopic):
        return True
    consistency = _check_event_consistency(left_facts, right_facts)
    raw_anchors = _shared_case_anchors(left_facts, right_facts)
    parent_event_compatible = _same_parent_event_compatible(
        left_facts,
        right_facts,
        raw_anchors,
        consistency["reasons"],
    )
    anchors = set(
        _sanitize_shared_case_anchors(
            raw_anchors,
            _compatibility_conflicts(
                consistency["reasons"],
                parent_event_compatible=parent_event_compatible,
            ),
        )
    )
    has_case_anchor = _case_anchor_compatible(
        anchors,
        list(consistency["reasons"]),
        allow_context_only=True,
        parent_event_compatible=parent_event_compatible,
    )
    is_ongoing_case = "ONGOING_CASE" in {str(left_scope or ""), str(right_scope or "")}
    return has_case_anchor and is_ongoing_case


def _extract_event_facts(
    *,
    caption: str,
    published_at: datetime | None = None,
    main_event: Any | None = None,
    main_entity: Any | None = None,
    location: Any | None = None,
    event_date: Any | None = None,
) -> dict[str, Any]:
    text = " ".join(
        part
        for part in [
            str(main_event or "").strip(),
            caption.strip(),
        ]
        if part
    )
    text = " ".join(text.split())
    normalized = text.casefold()
    return {
        "normalized_text": normalized,
        "location": _normalize_fact_text(location),
        "event_date": _normalize_event_date(event_date),
        "main_entity": _normalize_fact_text(main_entity),
        "event_tokens": _event_context_tokens(text),
        "event_type": "",
        "identifying_details": _extract_identifying_details(text),
    }

def _issue_facts(issue: dict[str, Any]) -> dict[str, Any]:
    summary = " ".join(
        str(part or "").strip()
        for part in [
            issue.get("issue_name"),
            issue.get("canonical_event_summary"),
        ]
        if str(part or "").strip()
    )
    location = _normalize_fact_text(issue.get("location"))
    primary_location = _normalize_fact_text(issue.get("primary_location")) or location
    main_entity = _normalize_fact_text(issue.get("main_entity"))
    event_date = _normalize_event_date(issue.get("event_date"))
    event_type = _normalize_fact_text(issue.get("event_type"))
    related_entities = [
        _normalize_fact_text(item)
        for item in (issue.get("related_entities") or [])
        if _normalize_fact_text(item)
    ]
    locations = [
        _normalize_fact_text(item)
        for item in (issue.get("locations") or [])
        if _normalize_fact_text(item)
    ]
    return {
        "normalized_text": summary.casefold(),
        "location": primary_location,
        "locations": locations,
        "event_date": event_date,
        "event_start_date": _normalize_event_date(issue.get("event_start_date")) or event_date,
        "event_end_date": _normalize_event_date(issue.get("event_end_date")) or event_date,
        "main_entity": main_entity,
        "related_entities": related_entities,
        "event_type": event_type,
        "event_tokens": _event_context_tokens(summary, event_type, main_entity, location),
        "identifying_details": _extract_identifying_details(
            summary,
            event_type,
            main_entity,
            location,
        ),
    }

def _check_event_consistency(content_facts: dict[str, Any], issue_facts: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    structured_conflicts = 0
    context_conflict = False
    matched = 0
    compared = 0
    structured_fields = (
        ("location", "locations", "location_mismatch"),
        ("main_entity", "related_entities", "main_entity_mismatch"),
    )
    for primary_key, collection_key, mismatch_reason in structured_fields:
        left_values = _fact_values(content_facts, primary_key, collection_key)
        right_values = _fact_values(issue_facts, primary_key, collection_key)
        if not left_values or not right_values:
            continue
        compared += 1
        if _facts_overlap(left_values, right_values):
            matched += 1
        else:
            structured_conflicts += 1
            reasons.append(mismatch_reason)
    left_details = set(content_facts.get("identifying_details") or [])
    right_details = set(issue_facts.get("identifying_details") or [])
    if left_details and right_details:
        compared += 1
        if left_details & right_details:
            matched += 1
        else:
            structured_conflicts += 1
            reasons.append("identifying_detail_mismatch")
    date_relation = _event_date_relation(content_facts.get("event_date"), issue_facts.get("event_date"))
    if date_relation != "UNKNOWN":
        compared += 1
        if date_relation == "CONSISTENT":
            matched += 1
        elif date_relation == "FAR":
            reasons.append("event_date_far")
    left_tokens = set(content_facts.get("event_tokens") or [])
    right_tokens = set(issue_facts.get("event_tokens") or [])
    if left_tokens and right_tokens:
        overlap_count, overlap = _event_token_overlap(left_tokens, right_tokens)
        compared += 1
        if overlap >= 0.5:
            matched += 1
        elif overlap < 0.2 and overlap_count < 2:
            context_conflict = True
            reasons.append("event_tokens_mismatch")
    event_type_tokens = set(_fact_tokens(issue_facts.get("event_type")))
    if event_type_tokens and left_tokens:
        compared += 1
        if event_type_tokens & left_tokens:
            matched += 1
    continuation_context = _has_continuation_context(
        str(content_facts.get("normalized_text") or ""),
        str(issue_facts.get("normalized_text") or ""),
    )
    if compared == 0:
        status = "UNKNOWN"
    elif structured_conflicts >= 2 and not continuation_context:
        status = "INCONSISTENT"
    elif (
        structured_conflicts >= 1
        and context_conflict
        and "event_date_far" in reasons
        and not continuation_context
    ):
        status = "INCONSISTENT"
    elif structured_conflicts == 0:
        status = "CONSISTENT" if matched > 0 else "UNKNOWN"
    elif reasons:
        status = "PARTIAL"
    else:
        status = "CONSISTENT"
    return {"status": status, "reasons": reasons}

def _normalize_fact_text(value: Any) -> str:
    raw = str(value or "").strip().casefold()
    if raw in {"", "none", "null", "-"}:
        return ""
    return " ".join(raw.split())

def _event_context_tokens(*values: Any, limit: int = 12) -> list[str]:
    ignored_tokens = {
        "atau",
        "dalam",
        "dan",
        "dari",
        "dengan",
        "ini",
        "itu",
        "karena",
        "oleh",
        "pada",
        "saat",
        "setelah",
        "the",
        "untuk",
        "yang",
    }
    tokens: list[str] = []
    for value in values:
        for token in _fact_tokens(value):
            if token in ignored_tokens or len(token) < 3:
                continue
            if token not in tokens:
                tokens.append(token)
            if len(tokens) >= limit:
                return tokens
    return tokens

def _extract_identifying_details(*values: Any) -> list[str]:
    raw_text = " ".join(str(value or "") for value in values if str(value or "").strip())
    if not raw_text:
        return []
    details: set[str] = set()
    for match in re.finditer(r"\bm\s*([0-9]+(?:[,.][0-9]+)?)\b", raw_text, flags=re.IGNORECASE):
        details.add(f"m{match.group(1).replace(',', '.')}")
    for match in re.finditer(
        r"\b(?:magnitudo|magnitude)\s*([0-9]+(?:[,.][0-9]+)?)\b",
        raw_text,
        flags=re.IGNORECASE,
    ):
        details.add(f"m{match.group(1).replace(',', '.')}")
    common_acronyms = {
        "bmkg",
        "bnpb",
        "dki",
        "diy",
        "kpk",
        "ntb",
        "ntt",
        "polri",
        "ri",
        "tni",
    }
    for acronym in re.findall(r"\b[A-Z][A-Z0-9]{1,}(?:-[A-Z0-9]+)?\b", raw_text):
        normalized = acronym.casefold()
        if normalized in common_acronyms or re.fullmatch(r"m\d+", normalized):
            continue
        details.add(normalized)
    return sorted(details)

def _fact_tokens(value: Any) -> list[str]:
    text = _normalize_fact_text(value)
    return [
        token
        for token in re.findall(r"[a-z0-9]+", text)
        if token not in {"dan", "atau", "the", "di", "ke", "dari", "kab", "kota", "provinsi"}
    ]

def _facts_similar(left: str, right: str) -> bool:
    left_tokens = set(_fact_tokens(left))
    right_tokens = set(_fact_tokens(right))
    if not left_tokens or not right_tokens:
        return False
    if left_tokens & right_tokens:
        return True
    left_compact = "".join(left_tokens)
    right_compact = "".join(right_tokens)
    return left_compact in right_compact or right_compact in left_compact


def _has_continuation_context(*texts: str) -> bool:
    continuation_terms = {
        "lanjutan",
        "update",
        "perkembangan",
        "evakuasi",
        "penyelidikan",
        "investigasi",
        "korban",
        "terbaru",
        "susulan",
        "penanganan",
    }
    tokens: set[str] = set()
    for text in texts:
        tokens.update(_fact_tokens(text))
    return bool(tokens & continuation_terms)


__all__ = [name for name in globals() if not name.startswith("__")]
