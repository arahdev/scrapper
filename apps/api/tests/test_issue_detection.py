import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.features.issue_detection.schemas import IssueDetectionRunRequest
from app.features.issue_detection.service import (
    _centroid,
    _cohesion,
    _parse_issue_metadata,
    assign_existing_issues,
)
from app.repositories.issue_detection_repository import (
    PROCESSING_STALE_INTERVAL,
    claim_embedding_candidates,
)
from app.tasks.issue_detection import enqueue_issue_detection


class IssueDetectionMathTests(unittest.TestCase):
    def test_centroid_is_normalized(self) -> None:
        centroid = _centroid([[1.0, 0.0], [0.0, 1.0]])

        self.assertAlmostEqual(sum(value * value for value in centroid), 1.0)

    def test_cohesion_uses_cosine_similarity(self) -> None:
        self.assertAlmostEqual(_cohesion([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]]), 1 / 3)

    def test_parse_issue_metadata_accepts_json_fence(self) -> None:
        parsed = _parse_issue_metadata(
            """
            ```json
            {
              "issue_name": "Gangguan layanan publik",
              "issue_category": "PUBLIC_SERVICE",
              "summary": "Warga membahas gangguan layanan.",
              "is_valid_issue": true
            }
            ```
            """
        )

        self.assertTrue(parsed["is_valid_issue"])
        self.assertEqual(parsed["issue_category"], "PUBLIC_SERVICE")


class IssueDetectionRepositoryTests(unittest.TestCase):
    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_claim_embedding_candidates_only_uses_enriched_unassigned_content(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = [(101, "caption", "TECHNOLOGY_CYBER", "GENERAL")]

        candidates = claim_embedding_candidates(
            platform="instagram",
            limit=8,
            embedding_model="intfloat/multilingual-e5-small",
            embedding_version="issue-embedding-v1",
            assignment_version="issue-assignment-v1",
        )

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertIn("social_content_enrichments", normalized)
        self.assertIn("social_content_embeddings", normalized)
        self.assertIn("social_content_issue_assignments", normalized)
        self.assertIn("e.enrichment_status = 'done'", normalized)
        self.assertIn("e.should_enrich = true", normalized)
        self.assertIn("ass.issue_id is null", normalized)
        self.assertIn("for update of c skip locked", normalized)
        self.assertEqual(params[0], "intfloat/multilingual-e5-small")
        self.assertEqual(params[1], "issue-embedding-v1")
        self.assertEqual(params[2], "issue-assignment-v1")
        self.assertEqual(params[3], PROCESSING_STALE_INTERVAL)
        self.assertEqual(params[4], "instagram")
        self.assertEqual(params[5], 8)
        self.assertEqual(candidates[0]["id"], 101)
        connection.commit.assert_called_once()


class IssueDetectionServiceTests(unittest.TestCase):
    @patch("app.features.issue_detection.service.assign_content_to_issue")
    @patch(
        "app.features.issue_detection.service.list_active_issues",
        return_value=[{"id": 55, "centroid_embedding": [1.0, 0.0], "content_count": 3}],
    )
    @patch(
        "app.features.issue_detection.service.list_assignment_candidates",
        return_value=[
            {
                "id": 101,
                "embedding": [1.0, 0.0],
                "primary_topic": "TECHNOLOGY_CYBER",
                "subtopic": "GENERAL",
            }
        ],
    )
    @patch("app.features.issue_detection.service._best_issue_match", return_value={"issue_id": 55, "similarity": 1.0})
    def test_assign_existing_issues_assigns_above_threshold(self, _match, _candidates, _issues, assign_content) -> None:
        with patch("app.features.issue_detection.service.settings.issue_detection_assignment_threshold", 0.8), patch(
            "app.features.issue_detection.service.settings.issue_detection_centroid_update_threshold", 0.9
        ):
            result = assign_existing_issues(IssueDetectionRunRequest(batch_size=1))

        self.assertEqual(result.assigned, 1)
        assign_content.assert_called_once()
        self.assertEqual(assign_content.call_args.kwargs["issue_id"], 55)
        self.assertTrue(assign_content.call_args.kwargs["update_centroid"])


class IssueDetectionTaskTests(unittest.TestCase):
    @patch("app.tasks.issue_detection.run_issue_detection_step_task.delay")
    def test_enqueue_issue_detection_returns_task_id(self, delay) -> None:
        delay.return_value = SimpleNamespace(id="task-issue")

        task_id = enqueue_issue_detection(
            "generate_pending_embeddings",
            IssueDetectionRunRequest(platform="instagram", batch_size=8),
        )

        self.assertEqual(task_id, "task-issue")
        delay.assert_called_once_with(
            "generate_pending_embeddings",
            {
                "platform": "instagram",
                "batch_size": 8,
                "force_reprocess": False,
            },
        )


if __name__ == "__main__":
    unittest.main()
