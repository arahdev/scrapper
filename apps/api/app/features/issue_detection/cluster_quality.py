# ruff: noqa: F403,F405
"""Cluster math, similarity, representative selection, and quality metrics."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def _cluster_label_distribution(labels: Any) -> dict[int, int]:
    counts: dict[int, int] = {}
    for raw_label in labels:
        label = int(raw_label)
        counts[label] = counts.get(label, 0) + 1
    return counts

def _representative_members(members: list[dict[str, Any]], centroid: list[float]) -> list[dict[str, Any]]:
    if not members:
        return []
    informative = [
        item for item in members if _caption_information_score(str(item.get("caption_clean") or "")) > 0
    ] or list(members)
    ranked = sorted(
        informative,
        key=lambda item: (
            _cosine(item["embedding"], centroid),
            _caption_information_score(str(item.get("caption_clean") or "")),
        ),
        reverse=True,
    )
    medoid = ranked[0]
    selected = [medoid]
    while len(selected) < min(3, len(ranked)):
        best_item = None
        best_score = None
        for item in ranked:
            if item in selected:
                continue
            if any(
                _cosine(item["embedding"], other["embedding"]) >= settings.issue_detection_duplicate_similarity_threshold
                for other in selected
            ):
                continue
            diversity = min(1 - _cosine(item["embedding"], other["embedding"]) for other in selected)
            author_bonus = 0.05 if _author_is_new(item, selected) else 0.0
            score = diversity + author_bonus + (_caption_information_score(str(item.get("caption_clean") or "")) / 1000)
            if best_score is None or score > best_score:
                best_item = item
                best_score = score
        if best_item is None:
            break
        selected.append(best_item)
    return selected or ranked[:3]

def _author_is_new(item: dict[str, Any], selected: list[dict[str, Any]]) -> bool:
    author = str(item.get("author_username") or "").strip().lower()
    if not author:
        return False
    existing = {str(other.get("author_username") or "").strip().lower() for other in selected}
    return author not in existing

def _cluster_quality_metrics(vectors: list[list[float]]) -> dict[str, float]:
    similarities: list[float] = []
    for index, left in enumerate(vectors):
        for right in vectors[index + 1 :]:
            similarities.append(_cosine(left, right))
    if not similarities:
        return {
            "mean_pairwise_similarity": 1.0,
            "min_pairwise_similarity": 1.0,
            "p10_pairwise_similarity": 1.0,
            "cluster_diameter": 0.0,
        }
    ordered = sorted(similarities)
    p10_index = max(0, math.ceil(0.1 * len(ordered)) - 1)
    min_similarity = ordered[0]
    return {
        "mean_pairwise_similarity": sum(ordered) / len(ordered),
        "min_pairwise_similarity": min_similarity,
        "p10_pairwise_similarity": ordered[p10_index],
        "cluster_diameter": 1.0 - min_similarity,
    }

def _cohesion(vectors: list[list[float]]) -> float:
    if len(vectors) < 2:
        return 1.0
    total = 0.0
    pairs = 0
    for index, left in enumerate(vectors):
        for right in vectors[index + 1 :]:
            total += _cosine(left, right)
            pairs += 1
    return total / pairs if pairs else 0.0

def _duplicate_dominance(vectors: list[list[float]]) -> float:
    if not vectors:
        return 0.0
    visited: set[int] = set()
    largest = 1
    for index, vector in enumerate(vectors):
        if index in visited:
            continue
        group = {index}
        for other_index, other in enumerate(vectors):
            if other_index == index:
                continue
            if _cosine(vector, other) >= settings.issue_detection_duplicate_similarity_threshold:
                group.add(other_index)
        visited.update(group)
        largest = max(largest, len(group))
    return largest / len(vectors)

def _centroid(vectors: list[list[float]]) -> list[float]:
    if not vectors:
        return []
    dimensions = len(vectors[0])
    averaged = [sum(vector[index] for vector in vectors) / len(vectors) for index in range(dimensions)]
    return _normalize(averaged)

def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [float(value / norm) for value in vector]

def _cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return float(sum(a * b for a, b in zip(left, right, strict=True)))

def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 2) // 3)

def _caption_information_score(text: str) -> int:
    stripped = " ".join(text.split())
    if len(stripped) < 24:
        return 0
    unique_words = {word.lower() for word in stripped.split() if len(word) > 2}
    return len(unique_words)

def _limit_text_tokens(text: str, max_tokens: int) -> str:
    if _estimate_tokens(text) <= max_tokens:
        return text
    max_chars = max(1, max_tokens * 3)
    truncated = text[:max_chars].rstrip()
    newline_boundary = truncated.rfind("\n")
    if newline_boundary > max_chars // 2:
        return truncated[:newline_boundary].rstrip()
    word_boundary = truncated.rfind(" ")
    if word_boundary > max_chars // 2:
        return truncated[:word_boundary].rstrip()
    return truncated

def _dominant_subtopic(members: list[dict[str, Any]]) -> str | None:
    counts = _subtopic_distribution(members)
    if not counts:
        return None
    return max(counts.items(), key=lambda item: item[1])[0]

def _subtopic_distribution(members: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for member in members:
        subtopic = str(member.get("subtopic") or "UNKNOWN")
        counts[subtopic] = counts.get(subtopic, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))

def _subtopic_consistency_ratio(members: list[dict[str, Any]]) -> float:
    distribution = _subtopic_distribution(members)
    if not members or not distribution:
        return 0.0
    return max(distribution.values()) / len(members)

def _assignment_status_distribution(members: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for member in members:
        status = str(member.get("assignment_status") or "PENDING")
        counts[status] = counts.get(status, 0) + 1
    return dict(sorted(counts.items()))

def _ids_hash(members: list[dict[str, Any]]) -> str:
    value = sum(int(member["id"]) for member in members)
    return f"{value:x}"

def _cluster_member_fingerprint(members: list[dict[str, Any]]) -> str:
    raw = ",".join(str(int(member["id"])) for member in sorted(members, key=lambda item: int(item["id"])))
    return sha1(raw.encode("utf-8")).hexdigest()

def _safe_index_name(value: str) -> str:
    return "".join(char if char.isalnum() or char in ("-", "_") else "_" for char in value)[:80]

def _log_candidate_diagnostics(platform: str) -> None:
    try:
        diagnostics = get_issue_detection_candidate_diagnostics(
            platform=platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            assignment_window_days=settings.issue_detection_candidate_window_days,
            cluster_window_days=settings.issue_detection_cluster_window_days,
        )
    except Exception:
        logger.exception("Issue detection candidate diagnostics failed: platform=%s", platform)
        return
    logger.warning(
        "Issue detection candidate diagnostics: platform=%s counts=%s",
        platform,
        diagnostics,
    )


__all__ = [name for name in globals() if not name.startswith("__")]
