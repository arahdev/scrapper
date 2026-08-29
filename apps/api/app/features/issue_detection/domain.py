# ruff: noqa: F403,F405
"""Core issue detection exceptions and domain data structures."""

from __future__ import annotations

from ._runtime import *

class IssueDetectionError(Exception):
    pass


@dataclass(frozen=True)
class IssueCluster:
    cluster_id: str
    primary_topic: str
    subtopic: str | None
    members: list[dict[str, Any]]
    centroid: list[float]
    cohesion: float
    mean_pairwise_similarity: float = 0.0
    min_pairwise_similarity: float = 0.0
    p10_pairwise_similarity: float = 0.0
    cluster_diameter: float = 0.0
    detected_subcluster_count: int = 1
    representative_content_ids: list[int] | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None
    subtopic_distribution: dict[str, int] | None = None
    subtopic_consistency_ratio: float = 1.0
    preview_status: str = "PREVIEW"
    source_type: str = "CLUSTER"


__all__ = [name for name in globals() if not name.startswith("__")]
