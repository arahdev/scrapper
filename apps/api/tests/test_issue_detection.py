import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.clients.llm import LlmChatResult, LlmClientError
from app.features.issue_detection.schemas import IssueDetectionRunRequest
from app.features.issue_detection.service import (
    IssueCluster,
    IssueDetectionError,
    _centroid,
    _cohesion,
    _generate_issue_metadata_with_retries,
    _parse_issue_metadata,
    assign_existing_issues,
    generate_issues,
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
              "issue_scope": "SPECIFIC",
              "is_valid_issue": true
            }
            ```
            """
        )

        self.assertTrue(parsed["is_valid_issue"])
        self.assertEqual(parsed["issue_scope"], "SPECIFIC")

    def test_parse_issue_metadata_rejects_none_output(self) -> None:
        with self.assertRaises(IssueDetectionError) as context:
            _parse_issue_metadata(None)

        self.assertIn("kosong", str(context.exception))

    def test_parse_issue_metadata_rejects_whitespace_output(self) -> None:
        with self.assertRaises(IssueDetectionError) as context:
            _parse_issue_metadata("   \n\t ")

        self.assertIn("kosong", str(context.exception))

    def test_parse_issue_metadata_rejects_invalid_json_with_raw_snippet(self) -> None:
        with self.assertRaises(IssueDetectionError) as context:
            _parse_issue_metadata("bukan json")

        self.assertIn("bukan JSON valid", str(context.exception))
        self.assertIn("bukan json", str(context.exception))

    def test_parse_issue_metadata_rejects_json_array(self) -> None:
        with self.assertRaises(IssueDetectionError) as context:
            _parse_issue_metadata('["not-object"]')

        self.assertIn("JSON object", str(context.exception))

    def test_parse_issue_metadata_accepts_valid_json(self) -> None:
        parsed = _parse_issue_metadata(
            '{"issue_name":"Gangguan layanan publik","issue_scope":"GENERAL","is_valid_issue":true}'
        )

        self.assertEqual(
            parsed,
            {
                "issue_name": "Gangguan layanan publik",
                "issue_scope": "GENERAL",
                "is_valid_issue": True,
            },
        )

    def test_parse_issue_metadata_accepts_invalid_issue_with_empty_scope(self) -> None:
        parsed = _parse_issue_metadata(
            '{"issue_name":"","issue_scope":"","is_valid_issue":false}'
        )

        self.assertEqual(
            parsed,
            {
                "issue_name": "",
                "issue_scope": "",
                "is_valid_issue": False,
            },
        )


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

    def test_generate_issue_metadata_retries_on_length_with_reasoning_only(self) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-1",
            primary_topic="TECHNOLOGY_CYBER",
            subtopic="GENERAL",
            members=[
                {"id": 1, "caption_clean": "A", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                {"id": 2, "caption_clean": "B", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                {"id": 3, "caption_clean": "C", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
            ],
            centroid=[1.0, 0.0],
            cohesion=0.9,
        )
        client = MagicMock()
        exc = LlmClientError(
            "empty",
            finish_reason="length",
            content="\n",
            content_is_empty=True,
            reasoning_only=True,
        )
        client.chat_completion.side_effect = [
            exc,
            LlmChatResult(
                content='{"issue_name":"Gangguan layanan publik","issue_scope":"GENERAL","is_valid_issue":true}',
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="stop")],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
                ),
            ),
        ]

        with patch("app.features.issue_detection.service.add_issue_detection_job_tokens"):
            result = _generate_issue_metadata_with_retries(cluster, client=client)

        self.assertIsNotNone(result)
        self.assertEqual(result["issue_scope"], "GENERAL")
        self.assertEqual(client.chat_completion.call_args_list[0].kwargs["max_tokens"], 512)
        self.assertEqual(client.chat_completion.call_args_list[1].kwargs["max_tokens"], 1024)

    def test_generate_issue_metadata_returns_none_after_empty_retry_exhausted(self) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-1",
            primary_topic="TECHNOLOGY_CYBER",
            subtopic="GENERAL",
            members=[
                {"id": 1, "caption_clean": "A", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                {"id": 2, "caption_clean": "B", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                {"id": 3, "caption_clean": "C", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
            ],
            centroid=[1.0, 0.0],
            cohesion=0.9,
        )
        client = MagicMock()
        client.chat_completion.side_effect = [
            LlmClientError("empty", finish_reason="length", content="\n", content_is_empty=True, reasoning_only=True),
            LlmClientError("still empty", finish_reason="length", content="\n", content_is_empty=True, reasoning_only=True),
        ]

        result = _generate_issue_metadata_with_retries(cluster, client=client)

        self.assertIsNone(result)
        self.assertEqual(client.chat_completion.call_count, 2)

    @patch("app.features.issue_detection.service.mark_cluster_failed")
    @patch("app.features.issue_detection.service.create_issue_and_assign_cluster", side_effect=[None, 77])
    @patch("app.features.issue_detection.service._generate_issue_metadata_with_retries")
    @patch(
        "app.features.issue_detection.service.list_pending_clusters",
        return_value=[
            {
                "cluster_id": "cluster-1",
                "primary_topic": "TECHNOLOGY_CYBER",
                "subtopic": "GENERAL",
                "members": [
                    {"id": 1, "caption_clean": "A", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                    {"id": 2, "caption_clean": "B", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                    {"id": 3, "caption_clean": "C", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                ],
            },
            {
                "cluster_id": "cluster-2",
                "primary_topic": "PUBLIC_SERVICE",
                "subtopic": "GENERAL",
                "members": [
                    {"id": 4, "caption_clean": "D", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                    {"id": 5, "caption_clean": "E", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                    {"id": 6, "caption_clean": "F", "embedding": [1.0, 0.0], "subtopic": "GENERAL"},
                ],
            },
        ],
    )
    @patch("app.features.issue_detection.service.build_llm_provider_config")
    @patch("app.features.issue_detection.service.LlmClient")
    def test_cluster_failure_does_not_stop_next_cluster(
        self,
        _llm_client,
        _config,
        _pending_clusters,
        generate_metadata,
        _create_issue,
        mark_cluster_failed,
    ) -> None:
        generate_metadata.side_effect = [
            None,
            {"issue_name": "Layanan publik terganggu", "issue_scope": "GENERAL", "is_valid_issue": True},
        ]

        result = generate_issues(IssueDetectionRunRequest(batch_size=10))

        self.assertEqual(result.issues_created, 1)
        self.assertEqual(result.failed, 3)
        mark_cluster_failed.assert_called_once()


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
