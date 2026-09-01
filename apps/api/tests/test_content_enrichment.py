import json
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from app.clients.llm import LlmChatResult, LlmProviderConfig, LlmClientError, LlmTimeoutError
from app.features.content_enrichment.schemas import ContentEnrichmentItem
from app.features.content_enrichment.schemas import ContentEnrichmentRunRequest
from app.features.content_enrichment.schemas import ContentEnrichmentSummary
from app.features.content_enrichment.router import run_content_enrichment as dispatch_content_enrichment
from app.features.content_enrichment.service import (
    ContentEnrichmentError,
    ContentEnrichmentJsonParseError,
    LLMOutputTruncatedError,
    PROMPT_PATH,
    _build_dynamic_batches,
    _build_llm_batch,
    _build_prompt_input,
    _content_enrichment_provider_options,
    _enqueue_geo_normalization_for_results,
    _estimate_item_token_counts,
    _fallback_event_date_from_published_at,
    _limit_text_tokens,
    normalize_main_event,
    _normalize_event_date,
    _parse_llm_results,
    _process_llm_batch,
    _request_and_parse_llm_batch,
    _requested_output_tokens,
    _truncate_log_text,
    run_content_enrichment,
    run_content_enrichment_full_batches,
)
from app.repositories.content_enrichment_repository import (
    PROCESSING_STALE_INTERVAL,
    claim_content_enrichment_candidates,
    count_pending_content_enrichment_candidates,
    get_content_enrichment_summary,
    list_content_enrichment_candidates,
    list_recent_content_enrichments,
    mark_content_enrichments_pending,
    save_content_enrichment_results,
)
from app.tasks.content_enrichment import enqueue_content_enrichment


class ContentEnrichmentParserTests(unittest.TestCase):
    def test_prompt_path_uses_feature_prompt_file(self) -> None:
        self.assertEqual(PROMPT_PATH.name, "prompt.txt")
        self.assertEqual(PROMPT_PATH.parent.name, "content_enrichment")
        self.assertTrue(PROMPT_PATH.exists())

    def test_configured_model_uses_content_enrichment_override(self) -> None:
        from app.features.content_enrichment.service import _configured_provider_and_model

        with patch("app.features.content_enrichment.service.settings.llm_model", "MiniMax-M2.7-highspeed"), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_llm_model", "qwen3.7-flash"
        ), patch("app.features.content_enrichment.service.settings.llm_api_key", "sk-test"), patch(
            "app.features.content_enrichment.service.settings.llm_base_url", "https://ai.sumopod.com/v1"
        ):
            self.assertEqual(_configured_provider_and_model(), ("sumopod", "qwen3.7-flash"))

    def test_qwen_flash_disables_thinking_when_configured(self) -> None:
        with patch("app.features.content_enrichment.service.settings.content_enrichment_reasoning_enabled", False), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_reasoning_disable_mode",
            "qwen_enable_thinking",
        ):
            self.assertEqual(_content_enrichment_provider_options(), {"extra_body": {"enable_thinking": False}})

    def test_reasoning_disabled_sends_disable_thinking_without_model_detection(self) -> None:
        with patch("app.features.content_enrichment.service.settings.content_enrichment_reasoning_enabled", False), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_reasoning_disable_mode",
            "qwen_enable_thinking",
        ):
            self.assertEqual(_content_enrichment_provider_options(), {"extra_body": {"enable_thinking": False}})

    def test_reasoning_disable_mode_none_does_not_send_disable_thinking(self) -> None:
        with patch("app.features.content_enrichment.service.settings.content_enrichment_reasoning_enabled", False), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_reasoning_disable_mode",
            "none",
        ):
            self.assertIsNone(_content_enrichment_provider_options())

    def test_reasoning_enabled_does_not_send_disable_thinking(self) -> None:
        with patch("app.features.content_enrichment.service.settings.content_enrichment_reasoning_enabled", True):
            self.assertIsNone(_content_enrichment_provider_options())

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
                  "subtopic": "ARTIFICIAL_INTELLIGENCE",
                  "main_entity": "OpenAI",
                  "location": null,
                  "event_date": null
                },
                {
                  "id": "102",
                  "should_enrich": false,
                  "skip_reason": "LOW_INFORMATION",
                  "primary_topic": null,
                  "subtopic": null,
                  "main_entity": null,
                  "location": null,
                  "event_date": null
                }
              ]
            }
            """,
            expected_ids=[101, 102],
        )

        self.assertEqual(results[0]["primary_topic"], "TECHNOLOGY_CYBER")
        self.assertEqual(results[0]["main_entity"], "OpenAI")
        self.assertIsNone(results[0]["main_event"])
        self.assertIsNone(results[0]["location_context"])
        self.assertEqual(results[1]["skip_reason"], "LOW_INFORMATION")
        self.assertIsNone(results[1]["location_context"])

    def test_parse_llm_results_accepts_optional_main_event(self) -> None:
        results = _parse_llm_results(
            """
            {
              "results": [
                {
                  "id": "101",
                  "should_enrich": true,
                  "skip_reason": null,
                  "primary_topic": "LAW_CRIME",
                  "subtopic": "GENERAL",
                  "main_entity": "Polisi",
                  "main_event": "penyelidikan kasus kebakaran",
                  "location": "Kediri",
                  "location_context": "Jawa Timur",
                  "event_date": "2026-07-16"
                }
              ]
            }
            """,
            expected_ids=[101],
        )

        self.assertEqual(results[0]["main_event"], "penyelidikan kasus kebakaran")
        self.assertEqual(results[0]["location_context"], "Jawa Timur")

    def test_parse_llm_results_rejects_location_context_for_skipped_content(self) -> None:
        with self.assertRaises(ContentEnrichmentError):
            _parse_llm_results(
                """
                {
                  "results": [
                    {
                      "id": "101",
                      "should_enrich": false,
                      "skip_reason": "LOW_INFORMATION",
                      "primary_topic": null,
                      "subtopic": null,
                      "main_entity": null,
                      "main_event": null,
                      "location": null,
                      "location_context": "Jakarta",
                      "event_date": null
                    }
                  ]
                }
                """,
                expected_ids=[101],
            )

    def test_normalize_main_event_is_defensive(self) -> None:
        self.assertEqual(normalize_main_event("  penyelidikan   kasus   kebakaran  "), "penyelidikan kasus kebakaran")
        self.assertIsNone(normalize_main_event(None))
        self.assertIsNone(normalize_main_event({"event": "kebakaran"}))
        self.assertEqual(normalize_main_event("x" * 200), "x" * 160)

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
                      "subtopic": "GENERAL",
                      "main_entity": "OpenAI",
                      "location": null,
                      "event_date": null
                    }
                  ]
                }
                """,
                expected_ids=[101],
            )

    def test_normalize_event_date_accepts_valid_full_date(self) -> None:
        self.assertEqual(_normalize_event_date("2025-12-31"), "2025-12-31")

    def test_normalize_event_date_converts_year_month_to_null(self) -> None:
        with self.assertLogs("app.features.content_enrichment.service", level="WARNING") as logs:
            self.assertIsNone(_normalize_event_date("2025-12"))

        self.assertIn("invalid_or_incomplete_format", "\n".join(logs.output))

    def test_normalize_event_date_converts_year_to_null(self) -> None:
        with self.assertLogs("app.features.content_enrichment.service", level="WARNING") as logs:
            self.assertIsNone(_normalize_event_date("2025"))

        self.assertIn("invalid_or_incomplete_format", "\n".join(logs.output))

    def test_normalize_event_date_converts_empty_string_to_null_without_warning(self) -> None:
        self.assertIsNone(_normalize_event_date(""))

    def test_normalize_event_date_converts_null_to_null_without_warning(self) -> None:
        self.assertIsNone(_normalize_event_date(None))

    def test_fallback_event_date_uses_published_at_date(self) -> None:
        self.assertEqual(
            _fallback_event_date_from_published_at("2026-08-07T03:41:00+00:00"),
            "2026-08-07",
        )

    def test_parse_llm_results_falls_back_to_published_at_when_event_date_empty(self) -> None:
        results = _parse_llm_results(
            """
            {
              "results": [
                {
                  "id": "101",
                  "should_enrich": true,
                  "skip_reason": null,
                  "primary_topic": "LAW_CRIME",
                  "subtopic": "GENERAL",
                  "main_entity": "Polres Metro Jakarta Selatan",
                  "main_event": "penyelidikan temuan senjata",
                  "location": "Kebayoran Lama, Jakarta Selatan",
                  "event_date": null
                }
              ]
            }
            """,
            expected_ids=[101],
            published_at_by_id={101: "2026-08-07T03:41:00+00:00"},
        )

        self.assertEqual(results[0]["event_date"], "2026-08-07")

    def test_parse_llm_results_does_not_fallback_for_skipped_content(self) -> None:
        results = _parse_llm_results(
            """
            {
              "results": [
                {
                  "id": "101",
                  "should_enrich": false,
                  "skip_reason": "LOW_INFORMATION",
                  "primary_topic": null,
                  "subtopic": null,
                  "main_entity": null,
                  "main_event": null,
                  "location": null,
                  "location_context": null,
                  "event_date": null
                }
              ]
            }
            """,
            expected_ids=[101],
            published_at_by_id={101: "2026-08-07T03:41:00+00:00"},
        )

        self.assertIsNone(results[0]["event_date"])
        self.assertIsNone(results[0]["location_context"])

    def test_parse_llm_results_keeps_other_fields_when_event_date_is_incomplete(self) -> None:
        with self.assertLogs("app.features.content_enrichment.service", level="WARNING"):
            results = _parse_llm_results(
                """
                {
                  "results": [
                    {
                      "id": "101",
                      "should_enrich": true,
                      "skip_reason": null,
                      "primary_topic": "TECHNOLOGY_CYBER",
                      "subtopic": "GENERAL",
                      "main_entity": "OpenAI",
                      "location": "Jakarta",
                      "event_date": "2025-12"
                    }
                  ]
                }
                """,
                expected_ids=[101],
            )

        self.assertEqual(results[0]["main_entity"], "OpenAI")
        self.assertEqual(results[0]["location"], "Jakarta")
        self.assertIsNone(results[0]["event_date"])

    def test_content_enrichment_item_accepts_old_rows_without_location_context(self) -> None:
        item = ContentEnrichmentItem(
            social_content_id=101,
            enrichment_status="DONE",
            should_enrich=True,
            primary_topic="TECHNOLOGY_CYBER",
            subtopic="GENERAL",
            main_entity="OpenAI",
            location="Jakarta",
        )

        self.assertIsNone(item.location_context)


class FakeLlmClient:
    def __init__(self) -> None:
        self.requests = []

    def chat_completion(self, messages, **kwargs):
        self.requests.append((messages, kwargs))
        return LlmChatResult(
            content=(
                '{"results": ['
                '{"id": "1", "should_enrich": true, "skip_reason": null, '
                '"primary_topic": "TECHNOLOGY_CYBER", "subtopic": "ARTIFICIAL_INTELLIGENCE", '
                '"main_entity": "OpenAI", "location": null, "event_date": null},'
                '{"id": "2", "should_enrich": false, "skip_reason": "LOW_INFORMATION", '
                '"primary_topic": null, "subtopic": null, "main_entity": null, "location": null, "event_date": null}'
                "]}"
            ),
            model="gpt-4o-mini",
            provider="sumopod",
            raw=SimpleNamespace(
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40)
            ),
        )


class SequencedLlmClient:
    def __init__(self, responses) -> None:
        self.responses = list(responses)
        self.requests = []

    def chat_completion(self, messages, **kwargs):
        self.requests.append((messages, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def llm_result(content: str, *, finish_reason: str = "stop", reasoning_content: str | None = None) -> LlmChatResult:
    return LlmChatResult(
        content=content,
        model="gpt-4o-mini",
        provider="sumopod",
        raw=SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason=finish_reason,
                    message=SimpleNamespace(content=content, reasoning_content=reasoning_content),
                )
            ],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40),
        ),
    )


def result_json(ids: list[int]) -> str:
    return json.dumps(
        {
            "results": [
                {
                    "id": str(content_id),
                    "should_enrich": True,
                    "skip_reason": None,
                    "primary_topic": "TECHNOLOGY_CYBER",
                    "subtopic": "GENERAL",
                    "main_entity": f"Entity {content_id}",
                    "location": None,
                    "event_date": None,
                }
                for content_id in ids
            ]
        }
    )


def request_content_ids(request) -> list[int]:
    messages, _kwargs = request
    payload = json.loads(messages[1].content)
    return [int(item["id"]) for item in payload["items"]]


class ContentEnrichmentServiceTests(unittest.TestCase):
    def test_dynamic_batches_split_by_estimated_input_tokens(self) -> None:
        candidates = [
            {"id": 1, "caption_clean": "a" * 90},
            {"id": 2, "caption_clean": "b" * 90},
        ]

        with patch("app.features.content_enrichment.service.settings.content_enrichment_max_items_per_batch", 20), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_max_input_tokens", 70
        ), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_token_safety_margin", 0
        ), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_max_text_tokens_per_item", 600
        ):
            batches = _build_dynamic_batches(candidates, system_prompt="Prompt")

        self.assertEqual([batch.content_ids for batch in batches], [[1], [2]])

    def test_long_caption_is_limited_only_for_llm_payload(self) -> None:
        text = "word " * 200
        limited = _limit_text_tokens(text, 10)

        self.assertLess(len(limited), len(text))
        self.assertEqual(text, "word " * 200)

    def test_requested_output_tokens_are_dynamic_and_capped(self) -> None:
        with patch("app.features.content_enrichment.service.settings.content_enrichment_output_base_tokens", 200), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_output_tokens_per_item", 80
        ), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_max_output_tokens", 300
        ):
            self.assertEqual(_requested_output_tokens(1), 280)
            self.assertEqual(_requested_output_tokens(5), 300)

    def test_requested_output_tokens_default_cap_matches_job_4_batch_size(self) -> None:
        with patch("app.features.content_enrichment.service.settings.content_enrichment_max_output_tokens", 10000):
            self.assertEqual(_requested_output_tokens(30), 10000)

    def test_batch_token_counts_are_estimated_per_item(self) -> None:
        batch = _build_llm_batch(
            [
                {"id": 1, "caption_clean": "short"},
                {"id": 2, "caption_clean": "long " * 100},
            ],
            system_prompt="Prompt",
        )
        parsed_results = [
            {
                "id": 1,
                "should_enrich": True,
                "skip_reason": None,
                "primary_topic": "TECHNOLOGY_CYBER",
                "subtopic": "GENERAL",
                "main_entity": "Entity 1",
                "location": None,
                "event_date": None,
            },
            {
                "id": 2,
                "should_enrich": True,
                "skip_reason": None,
                "primary_topic": "TECHNOLOGY_CYBER",
                "subtopic": "ARTIFICIAL_INTELLIGENCE",
                "main_entity": "Entity 2",
                "location": "Jakarta",
                "event_date": "2026-07-23",
            },
        ]

        token_counts = _estimate_item_token_counts(
            batch=batch,
            parsed_results=parsed_results,
            token_counts={"input_token_count": 100, "output_token_count": 50},
        )

        self.assertEqual(sum(token_counts["input_token_count"].values()), 100)
        self.assertEqual(sum(token_counts["output_token_count"].values()), 50)
        self.assertGreater(
            token_counts["input_token_count"][2],
            token_counts["input_token_count"][1],
        )

    def test_parse_llm_results_accepts_unordered_valid_json(self) -> None:
        parsed = _parse_llm_results(
            """
            {
              "results": [
                {"id": "2", "should_enrich": false, "skip_reason": "LOW_INFORMATION", "primary_topic": null, "subtopic": null, "main_entity": null, "location": null, "event_date": null},
                {"id": "1", "should_enrich": true, "skip_reason": null, "primary_topic": "TECHNOLOGY_CYBER", "subtopic": "GENERAL", "main_entity": "OpenAI", "location": null, "event_date": null}
              ]
            }
            """,
            expected_ids=[1, 2],
        )

        self.assertEqual([item["id"] for item in parsed], [1, 2])

    def test_parse_llm_results_marks_truncated_json(self) -> None:
        with self.assertRaises(ContentEnrichmentJsonParseError) as context:
            _parse_llm_results('{"results":[{"id":"1","should_enrich":true,"primary_topic":"TECH', expected_ids=[1])

        self.assertTrue(context.exception.is_truncated)

    def test_parse_llm_results_accepts_json_markdown_fence(self) -> None:
        parsed = _parse_llm_results(
            """
            ```json
            {
              "results": [
                {"id": "1", "should_enrich": true, "skip_reason": null, "primary_topic": "TECHNOLOGY_CYBER", "subtopic": "GENERAL", "main_entity": "OpenAI", "location": null, "event_date": null}
              ]
            }
            ```
            """,
            expected_ids=[1],
        )

        self.assertEqual(parsed[0]["primary_topic"], "TECHNOLOGY_CYBER")

    def test_finish_reason_length_is_checked_before_json_parsing(self) -> None:
        batch = _build_llm_batch([{"id": 1, "caption_clean": "AI"}], system_prompt="Prompt")
        client = SequencedLlmClient([llm_result("not json", finish_reason="length")])

        with self.assertRaises(LLMOutputTruncatedError):
            _request_and_parse_llm_batch(
                batch,
                client=client,
                system_prompt="Prompt",
                retry_attempt=0,
                split_depth=0,
            )

    def test_request_forwards_reasoning_disable_provider_options(self) -> None:
        batch = _build_llm_batch([{"id": 1, "caption_clean": "AI"}], system_prompt="Prompt")
        client = SequencedLlmClient([llm_result(result_json([1]))])

        with patch("app.features.content_enrichment.service.settings.content_enrichment_reasoning_enabled", False), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_reasoning_disable_mode",
            "qwen_enable_thinking",
        ):
            _request_and_parse_llm_batch(
                batch,
                client=client,
                system_prompt="Prompt",
                retry_attempt=0,
                split_depth=0,
            )

        _messages, kwargs = client.requests[0]
        self.assertEqual(kwargs["provider_options"], {"extra_body": {"enable_thinking": False}})

    def test_reasoning_content_after_disable_logs_warning(self) -> None:
        batch = _build_llm_batch([{"id": 1, "caption_clean": "AI"}], system_prompt="Prompt")
        client = SequencedLlmClient(
            [llm_result(result_json([1]), reasoning_content="still thinking")]
        )

        with patch("app.features.content_enrichment.service.settings.content_enrichment_reasoning_enabled", False), patch(
            "app.features.content_enrichment.service.settings.content_enrichment_reasoning_disable_mode",
            "qwen_enable_thinking",
        ), self.assertLogs("app.features.content_enrichment.service", level="WARNING") as logs:
            _request_and_parse_llm_batch(
                batch,
                client=client,
                system_prompt="Prompt",
                retry_attempt=0,
                split_depth=0,
            )

        self.assertIn("reasoning_disable_not_applied", "\n".join(logs.output))

    def test_prompt_input_includes_published_at_context(self) -> None:
        payload = json.loads(
            _build_prompt_input(
                [
                    {
                        "id": 1,
                        "caption_clean": "Kebakaran Kamis (16/7)",
                        "published_at": "2026-07-16T08:00:00+07:00",
                    }
                ]
            )
        )

        self.assertEqual(payload["items"][0]["published_at"], "2026-07-16T08:00:00+07:00")

    def test_prompt_input_includes_account_geo_context_only_when_available(self) -> None:
        payload = json.loads(
            _build_prompt_input(
                [
                    {
                        "id": 1,
                        "caption_clean": "Insiden di Kampung Tegal Lempuyangan",
                        "published_at": None,
                        "geo_context": {
                            "city": "Yogyakarta",
                            "province": "DI Yogyakarta",
                            "country": "Indonesia",
                        },
                    },
                    {
                        "id": 2,
                        "caption_clean": "Insiden di Jalan Sudirman",
                        "published_at": None,
                        "geo_context": None,
                    },
                ]
            )
        )

        self.assertEqual(payload["items"][0]["account_geo_context"], "Yogyakarta, DI Yogyakarta")
        self.assertNotIn("account_geo_context", payload["items"][1])

    @patch("app.features.content_enrichment.service.mark_content_enrichments_pending")
    @patch("app.features.content_enrichment.service.save_content_enrichment_results")
    def test_finish_reason_length_marks_batch_pending_without_retry(self, save_results, mark_pending) -> None:
        candidates = [
            {"id": 1, "caption_clean": "AI"},
            {"id": 2, "caption_clean": "Hai"},
        ]
        batch = _build_llm_batch(candidates, system_prompt="Prompt")
        client = SequencedLlmClient([llm_result("not json", finish_reason="length")])

        with patch("app.features.content_enrichment.service.settings.content_enrichment_max_retries", 1):
            result = _process_llm_batch(
                batch,
                client=client,
                system_prompt="Prompt",
                platform="instagram",
                provider="sumopod",
                model_name="gpt-4o-mini",
                prompt_version="content-enrichment-v4",
                batch_number=1,
                input_text_hashes={1: "hash-1", 2: "hash-2"},
            )

        self.assertEqual([request_content_ids(request) for request in client.requests], [[1, 2]])
        self.assertEqual(result.processed, 0)
        self.assertEqual(result.failed, 2)
        save_results.assert_not_called()
        mark_pending.assert_called_once()
        self.assertEqual(mark_pending.call_args.kwargs["content_ids"], [1, 2])

    @patch("app.features.content_enrichment.service.mark_content_enrichments_pending")
    @patch("app.features.content_enrichment.service.save_content_enrichment_results")
    def test_reasoning_only_response_marks_pending_without_parsing_reasoning(self, save_results, mark_pending) -> None:
        candidates = [
            {"id": 1, "caption_clean": "AI"},
            {"id": 2, "caption_clean": "Hai"},
        ]
        batch = _build_llm_batch(candidates, system_prompt="Prompt")
        client = SequencedLlmClient(
            [
                LlmClientError(
                    "LLM provider returned an empty response (finish_reason=stop, reasoning_only=True).",
                    finish_reason="stop",
                    content="\n",
                    content_is_empty=True,
                    reasoning_only=True,
                )
            ]
        )

        result = _process_llm_batch(
            batch,
            client=client,
            system_prompt="Prompt",
            platform="instagram",
            provider="sumopod",
            model_name="gpt-4o-mini",
            prompt_version="content-enrichment-v4",
            batch_number=1,
            input_text_hashes={1: "hash-1", 2: "hash-2"},
        )

        self.assertEqual([request_content_ids(request) for request in client.requests], [[1, 2]])
        self.assertEqual(result.processed, 0)
        self.assertEqual(result.failed, 2)
        save_results.assert_not_called()
        mark_pending.assert_called_once()
        self.assertEqual(mark_pending.call_args.kwargs["content_ids"], [1, 2])

    @patch("app.features.content_enrichment.service.time.sleep")
    @patch("app.features.content_enrichment.service.mark_content_enrichments_failed")
    @patch("app.features.content_enrichment.service.save_content_enrichment_results")
    def test_timeout_retry_succeeds_when_configured_without_splitting(self, save_results, mark_failed, sleep) -> None:
        candidates = [
            {"id": 1, "caption_clean": "AI"},
            {"id": 2, "caption_clean": "Keamanan siber"},
        ]
        batch = _build_llm_batch(candidates, system_prompt="Prompt")
        client = SequencedLlmClient(
            [
                LlmTimeoutError("timeout", timeout_seconds=180),
                llm_result(result_json([1, 2])),
            ]
        )

        with patch("app.features.content_enrichment.service.settings.content_enrichment_timeout_max_attempts", 2):
            result = _process_llm_batch(
                batch,
                client=client,
                system_prompt="Prompt",
                platform="instagram",
                provider="sumopod",
                model_name="gpt-4o-mini",
                prompt_version="content-enrichment-v4",
                batch_number=1,
                input_text_hashes={1: "hash-1", 2: "hash-2"},
            )

        self.assertEqual([request_content_ids(request) for request in client.requests], [[1, 2], [1, 2]])
        self.assertEqual(result.processed, 2)
        self.assertEqual(result.failed, 0)
        save_results.assert_called_once()
        mark_failed.assert_not_called()
        sleep.assert_called_once_with(1)

    @patch("app.features.content_enrichment.service.time.sleep")
    @patch("app.features.content_enrichment.service.mark_content_enrichments_failed")
    @patch("app.features.content_enrichment.service.save_content_enrichment_results")
    def test_timeout_default_marks_batch_failed_without_retry(self, save_results, mark_failed, sleep) -> None:
        candidates = [
            {"id": 1, "caption_clean": "AI"},
            {"id": 2, "caption_clean": "Keamanan siber"},
        ]
        batch = _build_llm_batch(candidates, system_prompt="Prompt")
        client = SequencedLlmClient(
            [
                LlmTimeoutError("timeout 1", timeout_seconds=180),
                LlmTimeoutError("timeout 2", timeout_seconds=180),
                LlmTimeoutError("timeout 3", timeout_seconds=180),
            ]
        )

        result = _process_llm_batch(
            batch,
            client=client,
            system_prompt="Prompt",
            platform="instagram",
            provider="sumopod",
            model_name="gpt-4o-mini",
            prompt_version="content-enrichment-v4",
            batch_number=1,
            input_text_hashes={1: "hash-1", 2: "hash-2"},
        )

        self.assertEqual([request_content_ids(request) for request in client.requests], [[1, 2]])
        self.assertEqual(result.processed, 0)
        self.assertEqual(result.failed, 2)
        save_results.assert_not_called()
        mark_failed.assert_called_once()
        self.assertEqual(mark_failed.call_args.kwargs["content_ids"], [1, 2])
        sleep.assert_not_called()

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
    @patch(
        "app.features.content_enrichment.service.claim_content_enrichment_candidates",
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
            read_timeout_seconds=180,
            max_retries=2,
            default_max_tokens=512,
            default_temperature=0.7,
        ),
    )
    def test_run_content_enrichment_processes_available_batch(
        self,
        _config,
        _candidates,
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
        save_results.assert_called_once()

    def test_geo_normalization_dispatch_uses_only_results_with_location(self) -> None:
        enqueue = MagicMock(return_value="geo-task-1")

        _enqueue_geo_normalization_for_results(
            [
                {"id": 101, "should_enrich": True, "location": "Jakarta"},
                {"id": 102, "should_enrich": True, "location": None},
                {"id": 103, "should_enrich": False, "location": "Bandung"},
            ],
            enqueue_func=enqueue,
        )

        enqueue.assert_called_once_with([101])

    def test_geo_normalization_dispatch_skips_records_without_location(self) -> None:
        enqueue = MagicMock()

        _enqueue_geo_normalization_for_results(
            [{"id": 101, "should_enrich": True, "location": None}],
            enqueue_func=enqueue,
        )

        enqueue.assert_not_called()

    def test_geo_normalization_dispatch_error_does_not_fail_job_4(self) -> None:
        def failing_enqueue(_content_ids: list[int]) -> str:
            raise RuntimeError("queue down")

        _enqueue_geo_normalization_for_results(
            [{"id": 101, "should_enrich": True, "location": "Jakarta"}],
            enqueue_func=failing_enqueue,
        )

    @patch("app.features.content_enrichment.service._run_content_enrichment_core")
    def test_manual_content_enrichment_keeps_requested_batch_count(self, run_core) -> None:
        run_content_enrichment(ContentEnrichmentRunRequest(batch_count=5, batch_size=30))

        self.assertEqual(run_core.call_args.kwargs["batch_count"], 5)
        self.assertEqual(run_core.call_args.kwargs["batch_size"], 30)
        self.assertFalse(run_core.call_args.kwargs.get("force_batch_size", False))

    @patch("app.features.content_enrichment.service._get_recent_items", return_value=[])
    @patch(
        "app.features.content_enrichment.service._get_summary",
        return_value=ContentEnrichmentSummary(
            eligible_content_count=17,
            pending_count=0,
            processing_count=0,
            done_count=0,
            skipped_count=0,
            failed_count=0,
        ),
    )
    @patch("app.features.content_enrichment.service._configured_provider_and_model", return_value=("sumopod", "gpt-4o-mini"))
    @patch("app.features.content_enrichment.service.count_pending_content_enrichment_candidates", return_value=17)
    @patch("app.features.content_enrichment.service._run_content_enrichment_core")
    def test_full_batch_enrichment_defers_less_than_batch(
        self,
        run_core,
        _count,
        _provider_model,
        _summary,
        _recent_items,
    ) -> None:
        result = run_content_enrichment_full_batches("instagram")

        run_core.assert_not_called()
        self.assertEqual(result.requested_batches, 0)
        self.assertEqual(result.processed, 0)
        self.assertEqual(result.candidates_found, 17)
        self.assertEqual(result.processable_candidates, 0)
        self.assertEqual(result.deferred_candidates, 17)

    @patch("app.features.content_enrichment.service.count_pending_content_enrichment_candidates")
    @patch("app.features.content_enrichment.service._run_content_enrichment_core")
    def test_full_batch_enrichment_uses_only_full_batches(self, run_core, count_candidates) -> None:
        for candidate_count, expected_batches, expected_deferred in [
            (30, 1, 0),
            (65, 2, 5),
            (217, 7, 7),
        ]:
            with self.subTest(candidate_count=candidate_count):
                count_candidates.return_value = candidate_count
                run_core.reset_mock()

                run_content_enrichment_full_batches("instagram")

                self.assertEqual(run_core.call_args.kwargs["batch_count"], expected_batches)
                self.assertEqual(run_core.call_args.kwargs["batch_size"], 30)
                self.assertEqual(run_core.call_args.kwargs["processable_candidates"], expected_batches * 30)
                self.assertEqual(run_core.call_args.kwargs["deferred_candidates"], expected_deferred)
                self.assertTrue(run_core.call_args.kwargs["force_batch_size"])

    @patch("app.features.content_enrichment.service.count_pending_content_enrichment_candidates", return_value=47)
    @patch("app.features.content_enrichment.service._run_content_enrichment_core")
    def test_full_batch_enrichment_counts_global_pending_candidates(self, run_core, count_candidates) -> None:
        run_content_enrichment_full_batches("instagram")

        count_candidates.assert_called_once_with(platform="instagram")
        self.assertEqual(run_core.call_args.kwargs["batch_count"], 1)
        self.assertEqual(run_core.call_args.kwargs["deferred_candidates"], 17)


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
                "prompt_version": "content-enrichment-v4",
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
    def test_summary_uses_latest_enrichment_per_content(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (10, 1, 2, 3, 4, 5)

        summary = get_content_enrichment_summary(
            platform="instagram",
            provider="sumopod",
            prompt_version="content-enrichment-v4",
            model_name="MiniMax-M2.7-highspeed",
        )

        query, params = cursor.execute.call_args.args
        self.assertIn("left join lateral", query.lower())
        self.assertNotIn("config_id", query.lower())
        self.assertEqual(params, ("instagram",))
        self.assertEqual(summary["done_count"], 3)

    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_recent_items_use_latest_enrichment_per_content(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = [
            (
                101,
                "DONE",
                True,
                None,
                "LAW_CRIME",
                "GENERAL",
                "Polisi",
                "penyelidikan kasus",
                "Kediri",
                "Jawa Timur",
                None,
                None,
                None,
                "caption",
            )
        ]

        items = list_recent_content_enrichments(
            platform="instagram",
            provider="sumopod",
            prompt_version="content-enrichment-v4",
            model_name="MiniMax-M2.7-highspeed",
            limit=10,
        )

        query, params = cursor.execute.call_args.args
        self.assertIn("join lateral", query.lower())
        self.assertNotIn("config_id", query.lower())
        self.assertIn("social_content_geo_normalizations", query.lower())
        self.assertEqual(params, ("instagram", 10))
        self.assertEqual(items[0]["main_event"], "penyelidikan kasus")
        self.assertEqual(items[0]["location_context"], "Jawa Timur")

    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_recent_items_include_geo_normalization_when_available(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = [
            (
                101,
                "DONE",
                True,
                None,
                "LAW_CRIME",
                "GENERAL",
                "Polisi",
                "penyelidikan kasus",
                "Monas",
                "Jakarta",
                None,
                None,
                None,
                "caption",
                "MATCHED",
                "Monas",
                "OSM_EXACT_WITH_ADMIN_CONTEXT",
                0.99,
                "POI",
                "OSM",
                "EXACT",
                "Indonesia",
                "Daerah Khusus Ibukota Jakarta",
                "Kota Administrasi Jakarta Pusat",
                None,
                None,
                -6.175,
                106.827,
                "geo-normalizer-v1",
                None,
            )
        ]

        items = list_recent_content_enrichments(
            platform="instagram",
            provider="sumopod",
            prompt_version="content-enrichment-v4",
            model_name="MiniMax-M2.7-highspeed",
            limit=10,
        )

        self.assertEqual(items[0]["geo_normalization"]["status"], "MATCHED")
        self.assertEqual(items[0]["geo_normalization"]["canonical_name"], "Monas")
        self.assertEqual(items[0]["geo_normalization"]["map_resolution"], "POI")
        self.assertEqual(items[0]["geo_normalization"]["latitude"], -6.175)

    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_list_candidates_retries_failed_and_stale_processing_rows(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (77,)
        cursor.fetchall.return_value = [(101, "caption", None)]

        candidates = list_content_enrichment_candidates(
            platform="instagram",
            provider="sumopod",
            prompt_version="content-enrichment-v4",
            model_name="MiniMax-M2.7-highspeed",
            limit=2,
        )

        query, params = cursor.execute.call_args_list[-1].args
        self.assertIn("left join social_content_enrichments", query.lower())
        self.assertNotIn("e.config_id = %s", query)
        self.assertIn("e.enrichment_status in ('PENDING', 'FAILED')", query)
        self.assertIn("e.enrichment_status = 'PROCESSING'", query)
        self.assertEqual(
            params,
            (
                "instagram",
                PROCESSING_STALE_INTERVAL,
                2,
            ),
        )
        self.assertEqual(candidates, [{"id": 101, "caption_clean": "caption", "published_at": None}])

    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_count_pending_candidates_uses_global_platform_scope(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (47,)

        count = count_pending_content_enrichment_candidates(platform="instagram")

        query, params = cursor.execute.call_args.args
        self.assertIn("from social_contents c", query.lower())
        self.assertNotIn("target_account_id", query.lower())
        self.assertEqual(params, ("instagram", PROCESSING_STALE_INTERVAL))
        self.assertEqual(count, 47)

    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_claim_candidates_prioritizes_recent_content_and_marks_processing(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (77,)
        cursor.fetchall.return_value = [(101, "caption", None)]

        candidates = claim_content_enrichment_candidates(
            platform="instagram",
            provider="sumopod",
            prompt_version="content-enrichment-v4",
            model_name="gpt-4o-mini",
            limit=30,
        )

        query, params = cursor.execute.call_args_list[1].args
        normalized = query.lower()
        self.assertIn("order by coalesce(c.published_at, c.created_at) desc, c.id desc", normalized)
        self.assertIn("for update of c skip locked", normalized)
        self.assertIn("not (c.id = any", normalized)
        self.assertIn("insert into social_content_enrichments", normalized)
        self.assertIn("on conflict (social_content_id) do update", normalized)
        self.assertEqual(params[0:4], ("instagram", [], PROCESSING_STALE_INTERVAL, 30))
        self.assertEqual(candidates, [{"id": 101, "caption_clean": "caption", "published_at": None}])
        connection.commit.assert_called_once()

    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_mark_content_enrichments_pending_sets_retryable_pending_status(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (77,)

        mark_content_enrichments_pending(
            content_ids=[101],
            provider="sumopod",
            model_name="qwen3.7-flash",
            prompt_version="content-enrichment-v4",
            error_message="temporary",
        )

        query, params = cursor.executemany.call_args.args
        normalized = query.lower()
        self.assertIn("'pending'", normalized)
        self.assertIn("on conflict (social_content_id) do update", normalized)
        self.assertEqual(params[0][0:3], (101, 77, "temporary"))
        connection.commit.assert_called_once()

    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_save_content_enrichment_results_uses_18_insert_parameters(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (77,)

        save_content_enrichment_results(
            results=[
                {
                    "id": 101,
                    "should_enrich": True,
                    "skip_reason": None,
                    "primary_topic": "TECHNOLOGY_CYBER",
                    "subtopic": "ARTIFICIAL_INTELLIGENCE",
                    "main_entity": "OpenAI",
                    "main_event": "peluncuran model AI",
                    "location": "San Francisco",
                    "location_context": "California",
                    "event_date": "2026-07-23",
                }
            ],
            provider="sumopod",
            model_name="gpt-4o-mini",
            prompt_version="content-enrichment-v4",
            input_text_hashes={101: "hash-101"},
            input_token_count=12,
            output_token_count=8,
        )

        sql, rows = cursor.executemany.call_args_list[0].args
        self.assertIn("on conflict (social_content_id) do update", sql.lower())
        self.assertEqual(sql.count("%s"), 18)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]), 18)
        self.assertEqual(rows[0][0], 101)
        self.assertEqual(rows[0][1], 77)
        self.assertEqual(rows[0][2], True)
        self.assertIsNone(rows[0][3])
        self.assertEqual(rows[0][4], "TECHNOLOGY_CYBER")
        self.assertEqual(rows[0][5], "ARTIFICIAL_INTELLIGENCE")
        self.assertEqual(rows[0][6], "OpenAI")
        self.assertEqual(rows[0][7], "peluncuran model AI")
        self.assertEqual(rows[0][8], "San Francisco")
        self.assertEqual(rows[0][9], "California")
        self.assertEqual(rows[0][10], "2026-07-23")
        self.assertEqual(rows[0][11], "DONE")
        self.assertEqual(rows[0][12], "hash-101")
        self.assertEqual(rows[0][13], 12)
        self.assertEqual(rows[0][14], 8)
        self.assertIsNotNone(rows[0][15])
        self.assertIsNotNone(rows[0][16])
        self.assertIsNotNone(rows[0][17])
        embedding_sql, embedding_rows = cursor.executemany.call_args_list[1].args
        self.assertIn("social_content_embeddings", embedding_sql)
        self.assertEqual(embedding_rows, [(101, "intfloat/multilingual-e5-small", "issue-embedding-v1")])
        assignment_sql, assignment_rows = cursor.executemany.call_args_list[2].args
        self.assertIn("social_content_issue_assignments", assignment_sql)
        self.assertEqual(assignment_rows, [(101, "issue-assignment-v1")])
        connection.commit.assert_called_once()

    @patch("app.repositories.content_enrichment_repository.db_connection")
    def test_save_content_enrichment_results_accepts_per_item_token_counts(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (77,)

        save_content_enrichment_results(
            results=[
                {
                    "id": 101,
                    "should_enrich": True,
                    "skip_reason": None,
                    "primary_topic": "TECHNOLOGY_CYBER",
                    "subtopic": "ARTIFICIAL_INTELLIGENCE",
                    "main_entity": "OpenAI",
                    "location": None,
                    "event_date": None,
                },
                {
                    "id": 102,
                    "should_enrich": False,
                    "skip_reason": "LOW_INFORMATION",
                    "primary_topic": None,
                    "subtopic": None,
                    "main_entity": None,
                    "location": None,
                    "event_date": None,
                },
            ],
            provider="sumopod",
            model_name="gpt-4o-mini",
            prompt_version="content-enrichment-v4",
            input_text_hashes={101: "hash-101", 102: "hash-102"},
            input_token_count={101: 7, 102: 5},
            output_token_count={101: 6, 102: 2},
        )

        _sql, rows = cursor.executemany.call_args_list[0].args
        self.assertIsNone(rows[0][9])
        self.assertEqual(rows[0][13], 7)
        self.assertEqual(rows[0][14], 6)
        self.assertIsNone(rows[1][9])
        self.assertEqual(rows[1][13], 5)
        self.assertEqual(rows[1][14], 2)


if __name__ == "__main__":
    unittest.main()
