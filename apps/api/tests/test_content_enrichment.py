from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from app.clients.llm import LlmChatResult, LlmProviderConfig
from app.features.content_enrichment.schemas import ContentEnrichmentRunRequest
from app.features.content_enrichment.schemas import ContentEnrichmentSummary
from app.features.content_enrichment.router import run_content_enrichment as dispatch_content_enrichment
from app.features.content_enrichment.service import (
    ContentEnrichmentError,
    PROMPT_PATH,
    _parse_llm_results,
    _truncate_log_text,
    run_content_enrichment,
)
from app.repositories.content_enrichment_repository import (
    PROCESSING_STALE_INTERVAL,
    list_content_enrichment_candidates,
    save_content_enrichment_results,
)
from app.tasks.content_enrichment import enqueue_content_enrichment


class ContentEnrichmentParserTests(unittest.TestCase):
    def test_prompt_path_uses_feature_prompt_file(self) -> None:
        self.assertEqual(PROMPT_PATH.name, "prompt.txt")
        self.assertEqual(PROMPT_PATH.parent.name, "content_enrichment")
        self.assertTrue(PROMPT_PATH.exists())

    def test_truncate_log_text_keeps_short_text(self) -> None:
        self.assertEqual(_truncate_log_text("abc", limit=10), "abc")

    def test_truncate_log_text_marks_long_text(self) -> None:
        self.assertEqual(_truncate_log_text("abcdefghijk", limit=5), "abcde...[truncated 6 chars]")

    def test_parse_llm_results_accepts_valid_prompt_output(self) -> None:
        results = _parse_llm_results(
            """
            {
              "results": [
                {
                  "id": "101",
                  "should_enrich": true,
                  "skip_reason": null,
                  "primary_topic": "TECHNOLOGY_CYBER",
                  "subtopic": "ARTIFICIAL_INTELLIGENCE"
                },
                {
                  "id": "102",
                  "should_enrich": false,
                  "skip_reason": "LOW_INFORMATION",
                  "primary_topic": null,
                  "subtopic": null
                }
              ]
            }
            """,
            expected_ids=[101, 102],
        )

        self.assertEqual(results[0]["primary_topic"], "TECHNOLOGY_CYBER")
        self.assertEqual(results[1]["skip_reason"], "LOW_INFORMATION")

    def test_parse_llm_results_rejects_reordered_ids(self) -> None:
        with self.assertRaises(ContentEnrichmentError):
            _parse_llm_results(
                """
                {
                  "results": [
                    {
                      "id": "102",
                      "should_enrich": true,
                      "skip_reason": null,
                      "primary_topic": "TECHNOLOGY_CYBER",
                      "subtopic": "GENERAL"
                    }
                  ]
                }
                """,
                expected_ids=[101],
            )


class FakeLlmClient:
    def __init__(self) -> None:
        self.requests = []

    def chat_completion(self, messages, **kwargs):
        self.requests.append((messages, kwargs))
        return LlmChatResult(
            content=(
                '{"results": ['
                '{"id": "1", "should_enrich": true, "skip_reason": null, '
                '"primary_topic": "TECHNOLOGY_CYBER", "subtopic": "ARTIFICIAL_INTELLIGENCE"},'
                '{"id": "2", "should_enrich": false, "skip_reason": "LOW_INFORMATION", '
                '"primary_topic": null, "subtopic": null}'
                "]}"
            ),
            model="gpt-4o-mini",
            provider="sumopod",
            raw=SimpleNamespace(
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40)
            ),
        )


class ContentEnrichmentServiceTests(unittest.TestCase):
    @patch("app.features.content_enrichment.service._load_prompt", return_value="Prompt")
    @patch("app.features.content_enrichment.service._get_recent_items", return_value=[])
    @patch(
        "app.features.content_enrichment.service._get_summary",
        return_value=ContentEnrichmentSummary(
            eligible_content_count=10,
            pending_count=0,
            processing_count=0,
            done_count=1,
            skipped_count=1,
            failed_count=0,
        ),
    )
    @patch("app.features.content_enrichment.service.save_content_enrichment_results")
    @patch("app.features.content_enrichment.service.mark_content_enrichments_processing")
    @patch(
        "app.features.content_enrichment.service.list_content_enrichment_candidates",
        side_effect=[
            [
                {"id": 1, "caption_clean": "Diskusi AI untuk layanan publik."},
                {"id": 2, "caption_clean": "Hai!"},
            ],
            [],
        ],
    )
    @patch(
        "app.features.content_enrichment.service.build_llm_provider_config",
        return_value=LlmProviderConfig(
            provider="sumopod",
            api_key="sk-test",
            base_url="https://ai.sumopod.com/v1",
            model="gpt-4o-mini",
            timeout_seconds=60,
            max_retries=2,
            default_max_tokens=512,
            default_temperature=0.7,
        ),
    )
    def test_run_content_enrichment_processes_available_batch(
        self,
        _config,
        _candidates,
        mark_processing,
        save_results,
        _summary,
        _recent_items,
        _prompt,
    ) -> None:
        result = run_content_enrichment(
            ContentEnrichmentRunRequest(batch_count=2, batch_size=2),
            llm_client=FakeLlmClient(),
        )

        self.assertEqual(result.batches_started, 1)
        self.assertEqual(result.processed, 2)
        self.assertEqual(result.enriched, 1)
        self.assertEqual(result.skipped, 1)
        mark_processing.assert_called_once()
        save_results.assert_called_once()


class ContentEnrichmentDispatchTests(unittest.TestCase):
    @patch("app.tasks.content_enrichment.run_content_enrichment_task.delay")
    def test_enqueue_content_enrichment_returns_task_id(self, delay) -> None:
        delay.return_value = SimpleNamespace(id="task-123")

        task_id = enqueue_content_enrichment(
            ContentEnrichmentRunRequest(platform="instagram", batch_count=2, batch_size=5)
        )

        self.assertEqual(task_id, "task-123")
        delay.assert_called_once_with(
            {
                "platform": "instagram",
                "batch_count": 2,
                "batch_size": 5,
            }
        )

    @patch("app.features.content_enrichment.router.enqueue_content_enrichment", return_value="task-123")
    @patch(
        "app.features.content_enrichment.router.get_content_enrichment_status_service",
        return_value=SimpleNamespace(
            model_dump=lambda: {
                "platform": "instagram",
                "provider": "sumopod",
                "model": "gpt-4o-mini",
                "prompt_version": "content-enrichment-v1",
                "summary": {
                    "eligible_content_count": 2,
                    "pending_count": 0,
                    "processing_count": 0,
                    "done_count": 0,
                    "skipped_count": 0,
                    "failed_count": 0,
                },
                "recent_items": [],
            }
        ),
    )
    def test_run_endpoint_enqueues_content_enrichment(self, status_service, enqueue) -> None:
        response = dispatch_content_enrichment(
            ContentEnrichmentRunRequest(platform="instagram", batch_count=1, batch_size=2)
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'"task_id":"task-123"', response.body)
        self.assertIn(b'"queued":true', response.body)
        enqueue.assert_called_once()
        status_service.assert_called_once_with("instagram")


class ContentEnrichmentRepositoryTests(unittest.TestCase):
    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_list_candidates_retries_failed_and_stale_processing_rows(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = [(101, "caption")]

        candidates = list_content_enrichment_candidates(
            platform="instagram",
            prompt_version="content-enrichment-v1",
            model_name="MiniMax-M2.7-highspeed",
            limit=2,
        )

        query, params = cursor.execute.call_args.args
        self.assertIn("left join social_content_enrichments", query.lower())
        self.assertIn("e.enrichment_status in ('PENDING', 'FAILED')", query)
        self.assertIn("e.enrichment_status = 'PROCESSING'", query)
        self.assertEqual(
            params,
            (
                "content-enrichment-v1",
                "MiniMax-M2.7-highspeed",
                "instagram",
                PROCESSING_STALE_INTERVAL,
                2,
            ),
        )
        self.assertEqual(candidates, [{"id": 101, "caption_clean": "caption"}])

    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_save_content_enrichment_results_uses_15_insert_parameters(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        save_content_enrichment_results(
            results=[
                {
                    "id": 101,
                    "should_enrich": True,
                    "skip_reason": None,
                    "primary_topic": "TECHNOLOGY_CYBER",
                    "subtopic": "ARTIFICIAL_INTELLIGENCE",
                }
            ],
            provider="sumopod",
            model_name="gpt-4o-mini",
            prompt_version="content-enrichment-v1",
            input_text_hashes={101: "hash-101"},
            input_token_count=12,
            output_token_count=8,
        )

        _sql, rows = cursor.executemany.call_args.args
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]), 15)
        self.assertEqual(rows[0][0], 101)
        self.assertEqual(rows[0][1], True)
        self.assertIsNone(rows[0][2])
        self.assertEqual(rows[0][3], "TECHNOLOGY_CYBER")
        self.assertEqual(rows[0][4], "ARTIFICIAL_INTELLIGENCE")
        self.assertEqual(rows[0][5], "DONE")
        self.assertEqual(rows[0][6], "sumopod")
        self.assertEqual(rows[0][7], "gpt-4o-mini")
        self.assertEqual(rows[0][8], "content-enrichment-v1")
        self.assertEqual(rows[0][9], "hash-101")
        self.assertEqual(rows[0][10], 12)
        self.assertEqual(rows[0][11], 8)
        self.assertIsNotNone(rows[0][12])
        self.assertIsNotNone(rows[0][13])
        self.assertIsNotNone(rows[0][14])
        connection.commit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
