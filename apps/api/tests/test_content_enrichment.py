from types import SimpleNamespace
import unittest
from unittest.mock import patch

from app.clients.llm import LlmChatResult, LlmProviderConfig
from app.features.content_enrichment.schemas import ContentEnrichmentRunRequest
from app.features.content_enrichment.schemas import ContentEnrichmentSummary
from app.features.content_enrichment.service import (
    ContentEnrichmentError,
    PROMPT_PATH,
    _parse_llm_results,
    run_content_enrichment,
)


class ContentEnrichmentParserTests(unittest.TestCase):
    def test_prompt_path_uses_feature_prompt_file(self) -> None:
        self.assertEqual(PROMPT_PATH.name, "prompt.txt")
        self.assertEqual(PROMPT_PATH.parent.name, "content_enrichment")
        self.assertTrue(PROMPT_PATH.exists())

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


if __name__ == "__main__":
    unittest.main()
