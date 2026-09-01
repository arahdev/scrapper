from __future__ import annotations

import logging
import math
import time
import warnings
from collections import Counter
from typing import Any, Callable

logger = logging.getLogger(__name__)

COMMENT_CLUSTERING_VERSION = "comment-clustering-umap-hdbscan-v1"
MIN_VALID_COMMENT_EMBEDDINGS = 5
MAX_UMAP_COMPONENTS_FOR_CLUSTERING = 10


class CommentClusteringError(Exception):
    pass


def build_empty_comment_cluster_result() -> dict[str, Any]:
    return {
        "clusters": [],
        "cluster_summary": {
            "cluster_count": 0,
            "clustered_comments": 0,
            "noise_comments": 0,
            "unclustered_comments": 0,
            "unclustered_percentage": 0.0,
        },
        "cluster_groups": [],
        "valid_embedding_count": 0,
        "embedding_dimension": None,
    }


def build_comment_cluster_result(
    candidates: list[dict[str, Any]],
    *,
    umap_cls: Callable[..., Any] | None = None,
    hdbscan_cls: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    started_at = time.monotonic()
    valid_items, embedding_dimension = _valid_embedding_items(candidates)
    if len(valid_items) < MIN_VALID_COMMENT_EMBEDDINGS:
        result = build_empty_comment_cluster_result()
        result["valid_embedding_count"] = len(valid_items)
        result["embedding_dimension"] = embedding_dimension
        return result

    try:
        labels, coordinates = _cluster_vectors(
            [item["embedding"] for item in valid_items],
            umap_cls=umap_cls,
            hdbscan_cls=hdbscan_cls,
        )
    except Exception as exc:
        raise CommentClusteringError(str(exc)) from exc

    points = []
    labeled_items = []
    for item, label, coordinate in zip(valid_items, labels, coordinates, strict=True):
        labeled_item = dict(item)
        labeled_item["cluster_label"] = int(label)
        labeled_items.append(labeled_item)
        points.append(
            {
                "comment_id": int(item["comment_id"]),
                "username": item.get("username"),
                "comment": item.get("comment"),
                "like_count": item.get("like_count"),
                "sentiment": item.get("sentiment"),
                "emotion": item.get("emotion"),
                "cluster_label": int(label),
                "x": float(coordinate[0]),
                "y": float(coordinate[1]),
            }
        )

    clustered_comments = sum(1 for label in labels if int(label) != -1)
    noise_comments = len(labels) - clustered_comments
    cluster_count = len({int(label) for label in labels if int(label) != -1})
    unclustered_percentage = round((noise_comments / len(labels)) * 100, 2) if labels else 0.0
    logger.warning(
        "Comment clustering built: valid_embeddings=%s embedding_dimension=%s cluster_count=%s clustered_comments=%s noise_comments=%s duration_ms=%s",
        len(valid_items),
        embedding_dimension,
        cluster_count,
        clustered_comments,
        noise_comments,
        round((time.monotonic() - started_at) * 1000),
    )
    return {
        "clusters": points,
        "cluster_summary": {
            "cluster_count": cluster_count,
            "clustered_comments": clustered_comments,
            "noise_comments": noise_comments,
            "unclustered_comments": noise_comments,
            "unclustered_percentage": unclustered_percentage,
        },
        "cluster_groups": _cluster_groups(labeled_items, clustered_comments=clustered_comments),
        "valid_embedding_count": len(valid_items),
        "embedding_dimension": embedding_dimension,
    }


def _valid_embedding_items(candidates: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int | None]:
    parsed_items: list[dict[str, Any]] = []
    for candidate in candidates:
        vector = _parse_embedding(candidate.get("embedding"))
        if vector is None:
            continue
        parsed = dict(candidate)
        parsed["embedding"] = vector
        parsed_items.append(parsed)

    if not parsed_items:
        return [], None

    dimension_counts = Counter(len(item["embedding"]) for item in parsed_items)
    embedding_dimension = dimension_counts.most_common(1)[0][0]
    valid_items = [item for item in parsed_items if len(item["embedding"]) == embedding_dimension]
    for item in valid_items:
        item["embedding"] = _normalize_vector(item["embedding"])
    return valid_items, embedding_dimension


def _parse_embedding(value: Any) -> list[float] | None:
    if not isinstance(value, (list, tuple)):
        return None
    vector: list[float] = []
    for item in value:
        try:
            number = float(item)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(number):
            return None
        vector.append(number)
    return vector or None


def _normalize_vector(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= 0:
        return vector
    return [value / norm for value in vector]


def _cluster_vectors(
    vectors: list[list[float]],
    *,
    umap_cls: Callable[..., Any] | None = None,
    hdbscan_cls: Callable[..., Any] | None = None,
) -> tuple[list[int], list[tuple[float, float]]]:
    effective_umap_cls, effective_hdbscan_cls = _load_clustering_dependencies(
        umap_cls=umap_cls,
        hdbscan_cls=hdbscan_cls,
    )
    valid_count = len(vectors)
    embedding_dimension = len(vectors[0])
    n_neighbors = min(15, max(2, valid_count - 1))
    clustering_components = min(MAX_UMAP_COMPONENTS_FOR_CLUSTERING, embedding_dimension, max(2, valid_count - 2))
    min_cluster_size = min(valid_count, max(5, round(valid_count * 0.03)))
    min_samples = max(1, min(3, min_cluster_size // 2))

    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*n_jobs.*overridden.*", category=UserWarning)
        clustering_projection = effective_umap_cls(
            n_components=clustering_components,
            n_neighbors=n_neighbors,
            min_dist=0.0,
            metric="cosine",
            random_state=42,
        ).fit_transform(vectors)
        visualization_projection = effective_umap_cls(
            n_components=2,
            n_neighbors=n_neighbors,
            min_dist=0.08,
            metric="cosine",
            random_state=42,
        ).fit_transform(vectors)

    clusterer = effective_hdbscan_cls(
        min_cluster_size=min_cluster_size,
        min_samples=min_samples,
        metric="euclidean",
        prediction_data=False,
    )
    labels = clusterer.fit_predict(clustering_projection)
    return [int(label) for label in labels], [_coordinate_pair(coordinate) for coordinate in visualization_projection]


def _load_clustering_dependencies(
    *,
    umap_cls: Callable[..., Any] | None,
    hdbscan_cls: Callable[..., Any] | None,
) -> tuple[Callable[..., Any], Callable[..., Any]]:
    if umap_cls is None:
        try:
            from umap import UMAP
        except ImportError as exc:
            raise CommentClusteringError("umap-learn belum terpasang.") from exc
        umap_cls = UMAP
    if hdbscan_cls is None:
        try:
            from hdbscan import HDBSCAN
        except ImportError as exc:
            raise CommentClusteringError("hdbscan belum terpasang.") from exc
        hdbscan_cls = HDBSCAN
    return umap_cls, hdbscan_cls


def _coordinate_pair(value: Any) -> tuple[float, float]:
    return float(value[0]), float(value[1])


def _cluster_groups(items: list[dict[str, Any]], *, clustered_comments: int) -> list[dict[str, Any]]:
    groups = []
    labels = sorted({int(item["cluster_label"]) for item in items if int(item["cluster_label"]) != -1})
    for label in labels:
        members = [item for item in items if int(item["cluster_label"]) == label]
        sentiment_distribution = _distribution(members, "sentiment")
        emotion_distribution = _distribution(members, "emotion")
        groups.append(
            {
                "cluster_label": label,
                "name": f"Cluster {label + 1}",
                "comment_count": len(members),
                "percentage": round((len(members) / clustered_comments) * 100, 2) if clustered_comments else 0.0,
                "dominant_sentiment": _dominant_label(sentiment_distribution),
                "dominant_emotion": _dominant_label(emotion_distribution),
                "sentiment_distribution": sentiment_distribution,
                "emotion_distribution": emotion_distribution,
                "representative_comments": _representative_comments(members),
            }
        )
    return sorted(groups, key=lambda group: (-int(group["comment_count"]), int(group["cluster_label"])))


def _distribution(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    counts: Counter[str] = Counter(str(item[key]) for item in items if item.get(key))
    return dict(sorted(counts.items(), key=lambda entry: (-entry[1], entry[0])))


def _dominant_label(distribution: dict[str, int]) -> str | None:
    if not distribution:
        return None
    return next(iter(distribution.keys()))


def _representative_comments(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not items:
        return []
    centroid = _normalize_vector(
        [
            sum(float(item["embedding"][index]) for item in items) / len(items)
            for index in range(len(items[0]["embedding"]))
        ]
    )
    ranked = sorted(
        items,
        key=lambda item: (
            -_cosine_similarity(item["embedding"], centroid),
            int(item["comment_id"]),
        ),
    )
    return [
        {
            "comment_id": int(item["comment_id"]),
            "username": item.get("username"),
            "comment": item.get("comment"),
            "like_count": item.get("like_count"),
            "sentiment": item.get("sentiment"),
            "emotion": item.get("emotion"),
            "similarity": round(_cosine_similarity(item["embedding"], centroid), 6),
        }
        for item in ranked[:3]
    ]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))
