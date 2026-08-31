import unittest
from unittest.mock import MagicMock, patch

from app.features.content_management.comment_clustering import (
    CommentClusteringError,
    build_comment_cluster_result,
)
from app.features.content_management.repository import get_content_comment_analysis
from app.features.content_management.service import _comment_cluster_result_for_analysis


class FakeUMAP:
    instances = []

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.input_vectors = None
        FakeUMAP.instances.append(self)

    def fit_transform(self, vectors):
        self.input_vectors = vectors
        if self.kwargs["n_components"] == 2:
            return [(float(index), float(index % 2)) for index, _ in enumerate(vectors)]
        return [[float(index + component) for component in range(self.kwargs["n_components"])] for index, _ in enumerate(vectors)]


class FakeHDBSCAN:
    instances = []

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.input_vectors = None
        FakeHDBSCAN.instances.append(self)

    def fit_predict(self, vectors):
        self.input_vectors = vectors
        return [0, 0, 1, 1, -1][: len(vectors)]


def _candidate(comment_id: int, embedding) -> dict:
    return {
        "comment_id": comment_id,
        "username": f"user-{comment_id}",
        "comment": f"comment {comment_id}",
        "like_count": comment_id,
        "sentiment": "POSITIVE",
        "emotion": "JOY",
        "embedding": embedding,
    }


class ContentManagementCommentAnalysisRepositoryTests(unittest.TestCase):
    @patch("app.features.content_management.repository.db_connection")
    def test_get_content_comment_analysis_uses_aggregate_rows(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (10, 8, True)
        cursor.fetchall.side_effect = [
            [("POSITIVE", 4), ("NEGATIVE", 3), ("NEUTRAL", 1)],
            [("ANGER", 5), ("JOY", 2)],
            [(101, "nara", "Setuju", 9, "POSITIVE", "JOY")],
        ]

        result = get_content_comment_analysis(content_id=42, platform="instagram")

        self.assertEqual(cursor.execute.call_count, 4)
        self.assertEqual(result["total_comments"], 10)
        self.assertEqual(result["analyzed_comments"], 8)
        self.assertEqual(
            result["sentiment_distribution"],
            [
                {"label": "POSITIVE", "count": 4, "percentage": 50.0},
                {"label": "NEGATIVE", "count": 3, "percentage": 37.5},
                {"label": "NEUTRAL", "count": 1, "percentage": 12.5},
            ],
        )
        self.assertEqual(result["dominant_emotion"], "ANGER")
        self.assertEqual(result["top_comments"][0]["username"], "nara")
        self.assertEqual(result["clusters"], [])
        self.assertTrue(result["comment_embeddings_available"])


class ContentManagementCommentClusteringTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeUMAP.instances = []
        FakeHDBSCAN.instances = []

    def test_valid_embeddings_generate_labels_and_coordinates(self) -> None:
        result = build_comment_cluster_result(
            [_candidate(index, [float(index), 1.0, 0.25]) for index in range(1, 6)],
            umap_cls=FakeUMAP,
            hdbscan_cls=FakeHDBSCAN,
        )

        self.assertEqual(result["cluster_summary"]["cluster_count"], 2)
        self.assertEqual(result["cluster_summary"]["clustered_comments"], 4)
        self.assertEqual(result["cluster_summary"]["noise_comments"], 1)
        self.assertEqual(result["clusters"][0]["cluster_label"], 0)
        self.assertEqual(result["clusters"][-1]["cluster_label"], -1)
        self.assertIn("x", result["clusters"][0])
        self.assertIn("y", result["clusters"][0])
        self.assertNotIn("embedding", result["clusters"][0])
        self.assertEqual(FakeUMAP.instances[0].kwargs["n_components"], 3)
        self.assertEqual(FakeUMAP.instances[1].kwargs["n_components"], 2)
        self.assertEqual(len(FakeHDBSCAN.instances[0].input_vectors[0]), 3)

    def test_malformed_and_inconsistent_embeddings_are_skipped(self) -> None:
        candidates = [
            _candidate(1, [1.0, 0.0, 0.0]),
            _candidate(2, [0.9, 0.1, 0.0]),
            _candidate(3, [0.8, 0.2, 0.0]),
            _candidate(4, [0.7, 0.3, 0.0]),
            _candidate(5, [0.6, 0.4, 0.0]),
            _candidate(6, ["bad"]),
            _candidate(7, [1.0, 0.0]),
        ]

        result = build_comment_cluster_result(candidates, umap_cls=FakeUMAP, hdbscan_cls=FakeHDBSCAN)

        self.assertEqual(result["valid_embedding_count"], 5)
        self.assertEqual(result["embedding_dimension"], 3)
        self.assertEqual([point["comment_id"] for point in result["clusters"]], [1, 2, 3, 4, 5])

    def test_too_few_embeddings_returns_empty_clusters(self) -> None:
        result = build_comment_cluster_result(
            [_candidate(index, [float(index), 1.0]) for index in range(1, 5)],
            umap_cls=FakeUMAP,
            hdbscan_cls=FakeHDBSCAN,
        )

        self.assertEqual(result["clusters"], [])
        self.assertEqual(result["valid_embedding_count"], 4)
        self.assertEqual(FakeUMAP.instances, [])
        self.assertEqual(FakeHDBSCAN.instances, [])

    @patch("app.features.content_management.service.list_comment_clustering_candidates")
    @patch("app.features.content_management.service.save_comment_cluster_result")
    @patch("app.features.content_management.service.get_cached_comment_cluster_result")
    @patch("app.features.content_management.service.get_comment_clustering_source_snapshot")
    def test_cached_cluster_result_is_reused(
        self,
        get_snapshot,
        get_cached,
        save_result,
        list_candidates,
    ) -> None:
        get_snapshot.return_value = {
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
            "source_signature": "sig",
        }
        get_cached.return_value = {
            "clusters": [{"comment_id": 1, "cluster_label": -1, "x": 0.0, "y": 1.0}],
            "cluster_summary": {"cluster_count": 0, "clustered_comments": 0, "noise_comments": 1},
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
        }

        result = _comment_cluster_result_for_analysis(content_id=42, platform="instagram")

        self.assertEqual(result["clusters"][0]["comment_id"], 1)
        list_candidates.assert_not_called()
        save_result.assert_not_called()

    @patch("app.features.content_management.service.logger")
    @patch("app.features.content_management.service.build_comment_cluster_result", side_effect=CommentClusteringError("boom"))
    @patch("app.features.content_management.service.list_comment_clustering_candidates", return_value=[])
    @patch("app.features.content_management.service.get_cached_comment_cluster_result", return_value=None)
    @patch("app.features.content_management.service.get_comment_clustering_source_snapshot")
    def test_clustering_failure_returns_empty_result(
        self,
        get_snapshot,
        _get_cached,
        _list_candidates,
        _build_result,
        logger,
    ) -> None:
        get_snapshot.return_value = {
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
            "source_signature": "sig",
        }

        result = _comment_cluster_result_for_analysis(content_id=42, platform="instagram")

        self.assertEqual(result["clusters"], [])
        self.assertEqual(result["cluster_summary"]["cluster_count"], 0)
        self.assertEqual(result["valid_embedding_count"], 5)
        logger.exception.assert_called_once()


if __name__ == "__main__":
    unittest.main()
