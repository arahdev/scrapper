# ruff: noqa: F403,F405
"""Prepare cluster diagnostics and two-dimensional visualization payloads."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def _build_issue_cluster_view(contents: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not contents:
        return None
    embeddings = [list(map(float, item["embedding"])) for item in contents if item.get("embedding")]
    if not embeddings:
        return None
    projected_points, centroid = _project_embeddings_2d(embeddings)
    points = []
    for item, (x, y) in zip(contents, projected_points, strict=True):
        points.append(
            {
                "content_id": int(item["content_id"]),
                "x": float(x),
                "y": float(y),
                "issue_assignment_status": item["issue_assignment_status"],
                "similarity": item.get("similarity"),
                "similarity_source": item.get("similarity_source"),
                "event_consistency_status": item.get("event_consistency_status"),
                "cluster_probability": item.get("cluster_probability"),
                "cluster_outlier_score": item.get("cluster_outlier_score"),
                "author_username": item.get("author_username"),
                "caption": item.get("caption"),
            }
        )
    return {
        "method": "pca",
        "centroid_x": float(centroid[0]),
        "centroid_y": float(centroid[1]),
        "points": points,
    }

def _build_issue_cluster_diagnostics(contents: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not contents:
        return None
    similarities = [float(item["similarity"]) for item in contents if item.get("similarity") is not None]
    probabilities = [
        float(item["cluster_probability"])
        for item in contents
        if item.get("cluster_probability") is not None
    ]
    outliers = [
        float(item["cluster_outlier_score"])
        for item in contents
        if item.get("cluster_outlier_score") is not None
    ]
    consistency_counts: dict[str, int] = {}
    similarity_source_counts: dict[str, int] = {}
    status_counts = {"ASSIGNED": 0, "LOW_CONFIDENCE": 0, "PENDING": 0, "FAILED": 0}
    for item in contents:
        status = str(item.get("issue_assignment_status") or "PENDING")
        status_counts[status] = status_counts.get(status, 0) + 1
        consistency = str(item.get("event_consistency_status") or "UNKNOWN")
        consistency_counts[consistency] = consistency_counts.get(consistency, 0) + 1
        source = str(item.get("similarity_source") or "UNKNOWN")
        similarity_source_counts[source] = similarity_source_counts.get(source, 0) + 1
    ordered = sorted(similarities)
    p10_index = max(0, math.ceil(0.1 * len(ordered)) - 1) if ordered else 0
    return {
        "assigned_count": status_counts.get("ASSIGNED", 0),
        "low_confidence_count": status_counts.get("LOW_CONFIDENCE", 0),
        "pending_count": status_counts.get("PENDING", 0),
        "failed_count": status_counts.get("FAILED", 0),
        "mean_similarity": (sum(ordered) / len(ordered)) if ordered else None,
        "min_similarity": ordered[0] if ordered else None,
        "p10_similarity": ordered[p10_index] if ordered else None,
        "max_similarity": ordered[-1] if ordered else None,
        "mean_cluster_probability": (sum(probabilities) / len(probabilities)) if probabilities else None,
        "max_cluster_outlier_score": max(outliers) if outliers else None,
        "consistency_counts": consistency_counts,
        "similarity_source_counts": similarity_source_counts,
    }

def _build_pending_cluster_overall_view(contents: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not contents:
        return None
    embeddings = [list(map(float, item["embedding"])) for item in contents if item.get("embedding")]
    if not embeddings:
        return None
    projected_points, centroid = _project_embeddings_2d(embeddings)
    points = []
    for item, (x, y) in zip(contents, projected_points, strict=True):
        points.append(
            {
                "content_id": int(item["content_id"]),
                "x": float(x),
                "y": float(y),
                "issue_assignment_status": item.get("cluster_id") or item["issue_assignment_status"],
                "similarity": item.get("similarity"),
                "similarity_source": item.get("similarity_source"),
                "event_consistency_status": item.get("event_consistency_status"),
                "cluster_probability": item.get("cluster_probability"),
                "cluster_outlier_score": item.get("cluster_outlier_score"),
                "author_username": item.get("author_username"),
                "caption": item.get("caption"),
            }
        )
    return {
        "method": "pca",
        "centroid_x": float(centroid[0]),
        "centroid_y": float(centroid[1]),
        "points": points,
    }

def _mean_or_none(values: list[Any]) -> float | None:
    numeric = [float(value) for value in values if value is not None]
    if not numeric:
        return None
    return sum(numeric) / len(numeric)

def _max_or_none(values: list[Any]) -> float | None:
    numeric = [float(value) for value in values if value is not None]
    if not numeric:
        return None
    return max(numeric)

def _project_embeddings_2d(embeddings: list[list[float]]) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    if not embeddings:
        return [], (0.0, 0.0)
    try:
        import numpy as np
    except ImportError:
        return _project_embeddings_2d_fallback(embeddings)

    matrix = np.array(embeddings, dtype="float64")
    if matrix.shape[0] == 1:
        return [(0.0, 0.0)], (0.0, 0.0)
    centered = matrix - matrix.mean(axis=0, keepdims=True)
    _, _, vh = np.linalg.svd(centered, full_matrices=False)
    components = vh[:2]
    if components.shape[0] == 1:
        components = np.vstack([components, np.zeros_like(components[0])])
    projected = centered @ components.T
    points = [(float(row[0]), float(row[1])) for row in projected]
    centroid = projected.mean(axis=0)
    return points, (float(centroid[0]), float(centroid[1]))

def _project_embeddings_2d_fallback(embeddings: list[list[float]]) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    points = []
    for embedding in embeddings:
        x = float(embedding[0]) if len(embedding) >= 1 else 0.0
        y = float(embedding[1]) if len(embedding) >= 2 else 0.0
        points.append((x, y))
    centroid_x = sum(point[0] for point in points) / len(points)
    centroid_y = sum(point[1] for point in points) / len(points)
    return points, (centroid_x, centroid_y)


__all__ = [name for name in globals() if not name.startswith("__")]
