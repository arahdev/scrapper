import os
import json
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.clients.llm import LlmChatResult, LlmClientError, LlmTimeoutError
from app.config import Settings, settings
from app.features.issue_detection.schemas import IssueClusterGenerateRequest, IssueDetectionRunRequest, IssueDetectionRunResponse
from app.features.issue_detection.service import (
    IssueCluster,
    IssueDetectionError,
    _build_issue_detection_llm_config,
    _build_valid_cluster,
    _build_event_embedding_text,
    _build_cluster_windows,
    _check_event_consistency,
    _cluster_member_fingerprint,
    _cluster_contents_for_view,
    _cluster_window_days,
    _annotate_duplicate_preview_clusters,
    _coerce_datetime_utc,
    _centroid,
    _cluster_quality_metrics,
    _cohesion,
    _extract_event_facts,
    _group_cluster_candidates_by_window,
    _group_key,
    _generate_issue_metadata_with_retries,
    _generate_issues_from_clusters,
    _parse_issue_metadata,
    _validate_ambiguous_merge_with_llm,
    PROMPT_PATH,
    _refine_cluster_members_by_event_metadata,
    _refinement_shared_anchors,
    _refinement_token_profile,
    _representative_count,
    _select_issue_metadata_representatives,
    _best_cluster_issue_match,
    _issue_merge_decision,
    _issue_detection_provider_options,
    _issue_metadata_error_kind,
    _classify_issue_growth,
    _evaluate_issue_merge_pair,
    _merge_llm_issue_payload,
    _reconcile_new_issues_with_preexisting,
    _is_closed_issue_reopen_match,
    _is_existing_issue_match_assignable,
    _refine_candidate_clusters,
    _score_issue_summary,
    _score_cluster_members_against_issue,
    _score_issue_candidate,
    _split_cluster_with_agglomerative,
    _micro_clusters_from_pending,
    assign_existing_issues,
    cluster_pending_contents,
    detect_and_merge_existing_issues,
    generate_cluster_preview_issues,
    generate_issues,
    get_pending_cluster_preview,
    merge_issue_backfill,
    refresh_issue_metrics,
    run_cluster_preview_pipeline,
    run_issue_detection_pipeline,
)
from app.features.issue_detection.router import get_issue_detection_merge_history, run_issue_merge_backfill
from app.repositories.issue_detection_repository import (
    PROCESSING_STALE_INTERVAL,
    _refresh_issue_metadata_in_cursor,
    claim_embedding_candidates,
    clear_pending_cluster_members,
    delete_social_issue,
    has_do_not_merge_history,
    apply_issue_assignment_results,
    list_active_issues,
    list_cluster_candidates,
    list_issue_merge_history,
    list_issue_merge_backfill_candidates,
    list_merge_candidate_issues,
    list_recent_closed_issues,
    merge_issues,
    reopen_closed_issue,
)
from app.tasks.issue_detection import enqueue_issue_detection, enqueue_pipeline_issue_detection


VALID_ISSUE_METADATA_JSON = (
    '{"issue_name":"Gangguan layanan publik","issue_scope":"GENERAL","is_valid_issue":true,'
    '"is_single_event":true,"event_type":"service disruption","main_entity":"PLN",'
    '"location":"Jakarta","event_date":"2026-07-23",'
    '"canonical_event_summary":"Gangguan layanan PLN di Jakarta","reason":""}'
)


def _raja_juli_issue(issue_id: int = 100, *, centroid_embedding: list[float] | None = None) -> dict:
    return {
        "id": issue_id,
        "issue_name": "Dugaan suap pelepasan HPT dan amplop kepada Raja Juli Antoni",
        "issue_scope": "ONGOING_CASE",
        "primary_topic": "LAW_CRIME",
        "subtopic": "CORRUPTION",
        "event_type": "dugaan suap pelepasan kawasan hutan HPT",
        "main_entity": "Raja Juli Antoni",
        "related_entities": ["KPK", "Bupati Kuantan Singingi"],
        "location": "Kuantan Singingi",
        "primary_location": "Kuantan Singingi",
        "locations": ["Kuantan Singingi"],
        "event_date": "2026-08-13",
        "event_start_date": "2026-08-12",
        "event_end_date": "2026-08-14",
        "canonical_event_summary": (
            "Dugaan suap pelepasan kawasan hutan HPT dan amplop kepada Raja Juli Antoni "
            "di Kuantan Singingi."
        ),
        "content_count": 4,
        "member_count": 4,
        "canonical_embedding": [1.0, 0.0],
        "centroid_embedding": centroid_embedding or [1.0, 0.0],
    }


def _earthquake_issue(
    issue_id: int,
    *,
    issue_name: str,
    canonical_event_summary: str,
    main_entity: str = "BMKG",
    location: str = "NTT",
    event_date: str = "2026-08-15",
) -> dict:
    return {
        "id": issue_id,
        "issue_name": issue_name,
        "canonical_event_summary": canonical_event_summary,
        "issue_scope": "ONGOING_CASE",
        "primary_topic": "DISASTER",
        "subtopic": "EARTHQUAKE",
        "event_type": "gempa bumi",
        "main_entity": main_entity,
        "related_entities": [],
        "location": location,
        "primary_location": location,
        "locations": [location],
        "event_date": event_date,
        "event_start_date": event_date,
        "event_end_date": event_date,
        "canonical_embedding": [1.0, 0.0],
        "centroid_embedding": [1.0, 0.0],
        "content_count": 3,
        "member_count": 3,
    }


def _localized_disaster_issue(
    issue_id: int,
    *,
    issue_name: str,
    canonical_event_summary: str,
    event_type: str,
    location: str,
    event_date: str = "2026-08-15",
    embedding: list[float] | None = None,
) -> dict:
    vector = embedding or [1.0, 0.0]
    return {
        "id": issue_id,
        "issue_name": issue_name,
        "canonical_event_summary": canonical_event_summary,
        "issue_scope": "SPECIFIC_EVENT",
        "primary_topic": "ENVIRONMENT_DISASTER",
        "subtopic": "DISASTER_INCIDENT",
        "event_type": event_type,
        "main_entity": "",
        "related_entities": [],
        "location": location,
        "primary_location": location,
        "locations": [location],
        "event_date": event_date,
        "event_start_date": event_date,
        "event_end_date": event_date,
        "canonical_embedding": vector,
        "centroid_embedding": vector,
        "content_count": 3,
        "member_count": 3,
    }


def _paskibraka_issue(issue_id: int, *, embedding: list[float] | None = None) -> dict:
    vector = embedding or [1.0, 0.0]
    return {
        "id": issue_id,
        "issue_name": "Pengukuhan Paskibraka 2026 oleh Wapres Gibran",
        "canonical_event_summary": (
            "Wakil Presiden Gibran Rakabuming Raka mengukuhkan 76 anggota Paskibraka "
            "Tingkat Pusat 2026 di Istana Negara, Jakarta."
        ),
        "issue_scope": "SPECIFIC_EVENT",
        "primary_topic": "POLITICS_GOVERNMENT",
        "subtopic": "GOVERNMENT_ADMINISTRATION",
        "event_type": "pengukuhan Paskibraka",
        "main_entity": "Gibran Rakabuming Raka",
        "related_entities": ["Paskibraka"],
        "location": "Jakarta",
        "primary_location": "Jakarta",
        "locations": ["Jakarta", "Istana Negara"],
        "event_date": "2026-08-15",
        "event_start_date": "2026-08-15",
        "event_end_date": "2026-08-15",
        "canonical_embedding": vector,
        "centroid_embedding": vector,
        "content_count": 4,
        "member_count": 4,
    }


def _specific_event_issue(
    issue_id: int,
    *,
    issue_name: str,
    canonical_event_summary: str,
    event_type: str,
    main_entity: str,
    location: str = "Jakarta",
    event_date: str = "2026-08-15",
    subtopic: str = "GOVERNMENT_ADMINISTRATION",
    related_entities: list[str] | None = None,
) -> dict:
    return {
        "id": issue_id,
        "issue_name": issue_name,
        "canonical_event_summary": canonical_event_summary,
        "issue_scope": "SPECIFIC_EVENT",
        "primary_topic": "POLITICS_GOVERNMENT",
        "subtopic": subtopic,
        "event_type": event_type,
        "main_entity": main_entity,
        "related_entities": related_entities or [],
        "location": location,
        "primary_location": location,
        "locations": [location],
        "event_date": event_date,
        "event_start_date": event_date,
        "event_end_date": event_date,
        "canonical_embedding": [1.0, 0.0],
        "centroid_embedding": [1.0, 0.0],
        "content_count": 3,
        "member_count": 3,
    }


def _merge_decision_payload(decision: str = "AUTO_MERGE") -> dict:
    return {
        "decision": decision,
        "merge_score": 0.92,
        "canonical_similarity": 0.94,
        "centroid_similarity": 0.93,
        "shared_case_anchors": ["entity", "location", "event_context"],
        "conflict_reasons": [],
        "case_anchor_compatible": True,
        "same_parent_event": False,
        "score_components": {},
    }


def _candidate_facts(
    *,
    caption: str,
    main_event: str,
    main_entity: str,
    location: str,
    event_date: str = "2026-08-13",
) -> dict:
    return _extract_event_facts(
        caption=caption,
        main_event=main_event,
        main_entity=main_entity,
        location=location,
        event_date=event_date,
    )


class IssueDetectionMathTests(unittest.TestCase):
    def test_issue_growth_classification_keeps_momentum_separate_from_lifecycle(self) -> None:
        self.assertEqual(
            _classify_issue_growth(current_count=30, absolute_growth=20, growth_rate=1.0),
            "RAPID",
        )
        self.assertEqual(
            _classify_issue_growth(current_count=15, absolute_growth=3, growth_rate=0.4),
            "RISING",
        )
        self.assertEqual(
            _classify_issue_growth(current_count=8, absolute_growth=-1, growth_rate=-0.2),
            "STABLE",
        )
        self.assertEqual(
            _classify_issue_growth(current_count=3, absolute_growth=-4, growth_rate=-0.8),
            "DECLINING",
        )

    def test_issue_priority_score_is_bounded_and_explainable(self) -> None:
        now = datetime(2026, 8, 25, 4, 0, tzinfo=UTC)
        row = {
            "id": 10,
            "status": "ACTIVE",
            "content_count": 250,
            "last_seen_at": now,
        }
        scored = _score_issue_summary(
            row,
            metrics={
                "current_window_count": 40,
                "previous_window_count": 10,
                "current_window_engagement": 1_000_000,
                "latest_observed_at": now,
                "metrics_calculated_at": now,
            },
            now=now,
        )

        self.assertEqual(scored["growth_level"], "RAPID")
        self.assertEqual(scored["absolute_growth"], 30)
        self.assertGreaterEqual(scored["priority_score"], 0)
        self.assertLessEqual(scored["priority_score"], 100)
        self.assertLessEqual(scored["engagement_score"], 1)

    def test_refresh_issue_metrics_scores_and_persists_snapshot(self) -> None:
        class FakeLock:
            def acquire(self, blocking: bool = False) -> bool:
                return True

            def release(self) -> None:
                return None

        class FakeRedis:
            def lock(self, *args, **kwargs):
                return FakeLock()

        now = datetime.now(UTC)
        with patch("app.features.issue_detection.service._issue_metrics_redis", return_value=FakeRedis()), patch(
            "app.features.issue_detection.service.list_issue_metric_source_rows"
        ) as source_rows_mock, patch(
            "app.features.issue_detection.service.upsert_issue_metrics"
        ) as upsert_mock:
            source_rows_mock.return_value = [
                {
                    "id": 10,
                    "status": "ACTIVE",
                    "content_count": 40,
                    "last_seen_at": now,
                    "current_window_count": 30,
                    "previous_window_count": 10,
                    "current_window_engagement": 500,
                    "latest_observed_at": now,
                    "metrics_calculated_at": now,
                }
            ]

            result = refresh_issue_metrics(IssueDetectionRunRequest(platform="instagram"))

        self.assertEqual(result.step, "issue_metrics_refresh")
        self.assertEqual(result.processed_issues, 1)
        persisted = upsert_mock.call_args.kwargs["metrics"][0]
        self.assertEqual(persisted["issue_id"], 10)
        self.assertEqual(persisted["growth_level"], "RAPID")

    def test_issue_detection_model_uses_task_override(self) -> None:
        with patch("app.features.issue_detection.service.settings.llm_model", "gpt-4o-mini"), patch(
            "app.features.issue_detection.service.settings.issue_detection_llm_model", "MiniMax-M2.7-highspeed"
        ), patch("app.features.issue_detection.service.settings.llm_api_key", "sk-test"), patch(
            "app.features.issue_detection.service.settings.llm_base_url", "https://ai.sumopod.com/v1"
        ):
            config = _build_issue_detection_llm_config()

        self.assertEqual(config.provider, "sumopod")
        self.assertEqual(config.model, "MiniMax-M2.7-highspeed")

    def test_issue_detection_reasoning_disabled_forwards_provider_options(self) -> None:
        with patch("app.features.issue_detection.service.settings.issue_detection_reasoning_enabled", False), patch(
            "app.features.issue_detection.service.settings.issue_detection_reasoning_disable_mode",
            "qwen_enable_thinking",
        ):
            self.assertEqual(_issue_detection_provider_options(), {"extra_body": {"enable_thinking": False}})

    def test_issue_detection_reasoning_enabled_sends_no_provider_options(self) -> None:
        with patch("app.features.issue_detection.service.settings.issue_detection_reasoning_enabled", True):
            self.assertIsNone(_issue_detection_provider_options())

    def test_issue_metadata_request_forwards_reasoning_disable_options(self) -> None:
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
        client.chat_completion.return_value = LlmChatResult(
            content=VALID_ISSUE_METADATA_JSON,
            model="MiniMax-M2.7-highspeed",
            provider="sumopod",
            raw=SimpleNamespace(
                choices=[SimpleNamespace(finish_reason="stop")],
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
            ),
        )

        with patch("app.features.issue_detection.service.add_issue_detection_job_tokens"), patch(
            "app.features.issue_detection.service.settings.issue_detection_reasoning_enabled", False
        ), patch(
            "app.features.issue_detection.service.settings.issue_detection_reasoning_disable_mode",
            "qwen_enable_thinking",
        ):
            result = _generate_issue_metadata_with_retries(cluster, client=client)

        self.assertIsNotNone(result)
        self.assertEqual(client.chat_completion.call_count, 1)
        self.assertEqual(client.chat_completion.call_args.kwargs["max_tokens"], 1000)
        self.assertEqual(client.chat_completion.call_args.kwargs["response_format"], {"type": "json_object"})
        self.assertEqual(client.chat_completion.call_args.kwargs["provider_options"], {"extra_body": {"enable_thinking": False}})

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
              "issue_scope": "SPECIFIC_EVENT",
              "is_valid_issue": true,
              "is_single_event": true,
              "event_type": "service disruption",
              "main_entity": "PLN",
              "location": "Jakarta",
              "event_date": "2026-07-23",
              "canonical_event_summary": "Gangguan layanan PLN di Jakarta",
              "reason": ""
            }
            ```
            """
        )

        self.assertTrue(parsed["is_valid_issue"])
        self.assertEqual(parsed["issue_scope"], "SPECIFIC_EVENT")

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
            '{"issue_name":"Gangguan layanan publik","issue_scope":"GENERAL","is_valid_issue":true,"is_single_event":true,"event_type":"service disruption","main_entity":"PLN","location":"Jakarta","event_date":"2026-07-23","canonical_event_summary":"Gangguan layanan PLN di Jakarta","reason":""}'
        )

        self.assertEqual(parsed["issue_name"], "Gangguan layanan publik")
        self.assertEqual(parsed["issue_scope"], "GENERAL_ISSUE")
        self.assertEqual(parsed["canonical_event_summary"], "Gangguan layanan PLN di Jakarta")
        self.assertTrue(parsed["is_single_event"])

    def test_parse_issue_metadata_accepts_ongoing_case_without_single_event(self) -> None:
        parsed = _parse_issue_metadata(
            '{"issue_name":"Kasus dugaan korupsi proyek","issue_scope":"ONGOING_CASE","is_valid_issue":true,"is_single_event":false,"event_type":"penyelidikan kasus","canonical_event_summary":"Perkembangan kasus dugaan korupsi proyek mencakup penggeledahan, bantahan, dan penetapan tersangka.","reason":""}'
        )

        self.assertTrue(parsed["is_valid_issue"])
        self.assertFalse(parsed["is_single_event"])
        self.assertEqual(parsed["issue_scope"], "ONGOING_CASE")

    def test_parse_issue_metadata_accepts_invalid_issue_with_empty_scope(self) -> None:
        parsed = _parse_issue_metadata(
            '{"issue_name":"","issue_scope":"","is_valid_issue":false,"is_single_event":false,"event_type":"","main_entity":"","location":"","event_date":null,"canonical_event_summary":"","reason":"multi event"}'
        )

        self.assertEqual(parsed["issue_scope"], "")
        self.assertFalse(parsed["is_valid_issue"])

    def test_build_event_embedding_text_removes_boilerplate(self) -> None:
        cleaned = _build_event_embedding_text(
            "Banjir merendam Mampang pagi ini. WARNING: jangan lupa follow akun kami untuk update."
        )

        self.assertIn("Banjir merendam Mampang", cleaned)
        self.assertNotIn("follow akun", cleaned.lower())

    def test_check_event_consistency_treats_single_location_mismatch_as_partial(self) -> None:
        result = _check_event_consistency(
            {
                "location": "siak",
                "main_entity": "warga",
                "event_date": "2026-07-23",
                "event_tokens": ["banjir", "warga", "siak"],
            },
            {
                "location": "mampang",
                "main_entity": "warga",
                "event_date": "2026-07-23",
                "event_tokens": ["banjir", "warga", "mampang"],
            },
        )

        self.assertEqual(result["status"], "PARTIAL")

    def test_check_event_consistency_marks_empty_metadata_unknown(self) -> None:
        result = _check_event_consistency(
            _extract_event_facts(caption="Evakuasi korban masih berlangsung."),
            {
                "location": "",
                "main_entity": "",
                "event_date": None,
                "event_type": "",
                "event_tokens": [],
                "normalized_text": "",
            },
        )

        self.assertEqual(result["status"], "UNKNOWN")

    def test_check_event_consistency_allows_fuzzy_location_and_follow_up_date(self) -> None:
        result = _check_event_consistency(
            {
                "location": "jakarta selatan",
                "main_entity": "OpenAI Indonesia",
                "event_date": "2026-07-28",
                "event_tokens": ["evakuasi", "korban", "gangguan"],
                "normalized_text": "update evakuasi korban gangguan layanan",
            },
            {
                "location": "Jakarta",
                "main_entity": "OpenAI",
                "event_date": "2026-07-10",
                "event_type": "gangguan layanan",
                "event_tokens": ["gangguan", "layanan"],
                "normalized_text": "gangguan layanan openai di jakarta",
            },
        )

        self.assertEqual(result["status"], "CONSISTENT")

    def test_check_event_consistency_requires_combined_conflict_for_inconsistent(self) -> None:
        result = _check_event_consistency(
            {
                "location": "siak",
                "main_entity": "warga",
                "event_date": "2026-07-23",
                "event_tokens": ["banjir", "warga", "siak"],
                "normalized_text": "banjir warga siak",
            },
            {
                "location": "mampang",
                "main_entity": "pln",
                "event_date": "2026-04-01",
                "event_type": "kecelakaan",
                "event_tokens": ["kecelakaan", "mampang"],
                "normalized_text": "kecelakaan pln mampang",
            },
        )

        self.assertEqual(result["status"], "INCONSISTENT")

    def test_cluster_quality_metrics_include_p10(self) -> None:
        metrics = _cluster_quality_metrics([[1.0, 0.0], [0.98, 0.02], [0.95, 0.05]])

        self.assertIn("p10_pairwise_similarity", metrics)
        self.assertGreater(metrics["mean_pairwise_similarity"], 0.9)

    def test_build_cluster_windows_uses_non_overlapping_configured_window(self) -> None:
        now = __import__("datetime").datetime(2026, 7, 23, 0, 0, tzinfo=__import__("datetime").UTC)

        windows = _build_cluster_windows(
            now=now,
            range_days=14,
            window_days=7,
            step_days=7,
        )

        self.assertEqual(len(windows), 2)
        self.assertEqual((windows[1][0] - windows[0][0]).days, 7)

    def test_cluster_window_days_normal_mode_defaults_to_7(self) -> None:
        payload = IssueDetectionRunRequest(batch_size=10, backfill_mode=False)

        with patch("app.features.issue_detection.service.settings.issue_detection_cluster_window_days", 7):
            self.assertEqual(_cluster_window_days(payload), 7)

    def test_cluster_window_days_backfill_mode_defaults_to_30(self) -> None:
        payload = IssueDetectionRunRequest(batch_size=10, backfill_mode=True)

        with patch("app.features.issue_detection.service.settings.issue_detection_cluster_window_days", 7):
            self.assertEqual(_cluster_window_days(payload), 30)

    def test_cluster_window_days_environment_can_override_default(self) -> None:
        with patch.dict(os.environ, {"ISSUE_DETECTION_CLUSTER_WINDOW_DAYS": "14"}, clear=False):
            app_settings = Settings(_env_file=None)

        self.assertEqual(app_settings.issue_detection_cluster_window_days, 14)

    def test_group_candidates_separates_cross_date_windows(self) -> None:
        payload = IssueDetectionRunRequest(batch_size=10, backfill_mode=True)
        candidates = [
            {
                "id": 1,
                "embedding": [1.0, 0.0],
                "caption_clean": "Peristiwa lama",
                "primary_topic": "LAW_CRIME",
                "subtopic": "GENERAL",
                "seen_at": __import__("datetime").datetime(2026, 7, 10, tzinfo=__import__("datetime").UTC),
                "author_username": "a",
            },
            {
                "id": 2,
                "embedding": [1.0, 0.0],
                "caption_clean": "Peristiwa baru",
                "primary_topic": "LAW_CRIME",
                "subtopic": "GENERAL",
                "seen_at": __import__("datetime").datetime(2026, 7, 22, tzinfo=__import__("datetime").UTC),
                "author_username": "b",
            },
        ]

        with patch("app.features.issue_detection.service.settings.issue_detection_backfill_days", 20), patch(
            "app.features.issue_detection.service.settings.issue_detection_cluster_window_days", 7
        ):
            grouped = _group_cluster_candidates_by_window(candidates, payload=payload)

        windows_for_first = sum(1 for members in grouped.values() if any(item["id"] == 1 for item in members))
        windows_for_second = sum(1 for members in grouped.values() if any(item["id"] == 2 for item in members))
        self.assertGreaterEqual(windows_for_first, 1)
        self.assertGreaterEqual(windows_for_second, 1)

    def test_group_candidates_joins_same_topic_different_subtopics(self) -> None:
        dt_module = __import__("datetime")
        payload = IssueDetectionRunRequest(batch_size=10, backfill_mode=False)
        seen_at = dt_module.datetime.now(dt_module.UTC) - dt_module.timedelta(days=1)
        candidates = [
            {
                "id": 1,
                "embedding": [1.0, 0.0],
                "caption_clean": "Kasus utama",
                "primary_topic": "LAW_CRIME",
                "subtopic": "CORRUPTION",
                "seen_at": seen_at,
                "author_username": "a",
            },
            {
                "id": 2,
                "embedding": [1.0, 0.0],
                "caption_clean": "Update penyelidikan",
                "primary_topic": "LAW_CRIME",
                "subtopic": "INVESTIGATION",
                "seen_at": seen_at,
                "author_username": "b",
            },
        ]

        with patch("app.features.issue_detection.service.settings.issue_detection_cluster_window_days", 7):
            grouped = _group_cluster_candidates_by_window(candidates, payload=payload)

        self.assertEqual(len(grouped), 1)
        members = next(iter(grouped.values()))
        self.assertEqual({item["subtopic"] for item in members}, {"CORRUPTION", "INVESTIGATION"})

    def test_group_candidates_keeps_different_topics_separate(self) -> None:
        dt_module = __import__("datetime")
        payload = IssueDetectionRunRequest(batch_size=10, backfill_mode=False)
        seen_at = dt_module.datetime.now(dt_module.UTC) - dt_module.timedelta(days=1)
        candidates = [
            {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "A", "primary_topic": "LAW_CRIME", "subtopic": "GENERAL", "seen_at": seen_at},
            {"id": 2, "embedding": [1.0, 0.0], "caption_clean": "B", "primary_topic": "DISASTER", "subtopic": "GENERAL", "seen_at": seen_at},
        ]

        with patch("app.features.issue_detection.service.settings.issue_detection_cluster_window_days", 7):
            grouped = _group_cluster_candidates_by_window(candidates, payload=payload)

        self.assertEqual(len(grouped), 2)
        self.assertEqual({key.split("|")[0] for key in grouped}, {"LAW_CRIME", "DISASTER"})

    def test_group_key_does_not_include_subtopic(self) -> None:
        dt_module = __import__("datetime")
        start = dt_module.datetime(2026, 7, 1, tzinfo=dt_module.UTC)
        end = dt_module.datetime(2026, 7, 8, tzinfo=dt_module.UTC)

        key = _group_key("LAW_CRIME", start, end)

        self.assertEqual(len(key.split("|")), 3)
        self.assertNotIn("CORRUPTION", key)

    def test_cluster_keeps_member_subtopics_and_sets_dominant_subtopic(self) -> None:
        dt_module = __import__("datetime")
        members = [
            {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "A", "subtopic": "CORRUPTION"},
            {"id": 2, "embedding": [1.0, 0.0], "caption_clean": "B", "subtopic": "CORRUPTION"},
            {"id": 3, "embedding": [1.0, 0.0], "caption_clean": "C", "subtopic": "INVESTIGATION"},
        ]

        with patch("app.features.issue_detection.service.settings.issue_detection_duplicate_dominance_threshold", 1.1):
            cluster = _build_valid_cluster(
                "LAW_CRIME",
                None,
                0,
                members,
                subcluster_index=1,
                detected_subcluster_count=1,
                window_start=dt_module.datetime(2026, 7, 1, tzinfo=dt_module.UTC),
                window_end=dt_module.datetime(2026, 7, 8, tzinfo=dt_module.UTC),
            )

        self.assertIsNotNone(cluster)
        assert cluster is not None
        self.assertEqual(cluster.subtopic, "CORRUPTION")
        self.assertEqual(cluster.subtopic_distribution, {"CORRUPTION": 2, "INVESTIGATION": 1})
        self.assertEqual([member["subtopic"] for member in cluster.members], ["CORRUPTION", "CORRUPTION", "INVESTIGATION"])

    def test_cluster_contents_for_view_preserves_low_confidence_status(self) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-1",
            primary_topic="LAW_CRIME",
            subtopic="GENERAL",
            members=[
                {
                    "id": 1,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "A",
                    "assignment_status": "LOW_CONFIDENCE",
                }
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )

        contents = _cluster_contents_for_view(cluster)

        self.assertEqual(contents[0]["issue_assignment_status"], "LOW_CONFIDENCE")

    @patch("app.features.issue_detection.service.list_active_issues")
    def test_febrie_ongoing_case_compares_existing_issue_across_subtopic(self, list_active_issues) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-febrie",
            primary_topic="LAW_CRIME",
            subtopic="CORRUPTION",
            members=[
                {
                    "id": 1,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Kasus korupsi eks Jampidsus Febrie Adriansson terus disidik Polri.",
                    "main_entity": "Febrie Adriansson",
                }
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        list_active_issues.return_value = [
            {
                "id": 77,
                "centroid_embedding": [1.0, 0.0],
                "canonical_embedding": [1.0, 0.0],
                "content_count": 3,
                "member_count": 3,
                "issue_name": "Penyidikan Febrie Adriansson oleh Polri",
                "issue_scope": "ONGOING_CASE",
                "primary_topic": "LAW_CRIME",
                "subtopic": "INVESTIGATION",
                "event_type": "penyidikan korupsi",
                "main_entity": "Febrie Adriansson",
                "related_entities": ["Polri", "Kejagung"],
                "location": None,
                "primary_location": None,
                "locations": [],
                "event_date": None,
                "event_start_date": None,
                "event_end_date": None,
                "canonical_event_summary": "Penyidikan kasus korupsi yang melibatkan Febrie Adriansson oleh Polri.",
            }
        ]

        match = _best_cluster_issue_match(
            cluster=cluster,
            issue_metadata={
                "issue_name": "Kasus Korupsi Eks Jampidsus Febrie Adriansson",
                "issue_scope": "ONGOING_CASE",
                "event_type": "kasus korupsi",
                "main_entity": "Febrie Adriansson",
                "canonical_event_summary": "Kasus korupsi eks Jampidsus Febrie Adriansson dalam penyidikan Polri.",
            },
            representation_embedding=[1.0, 0.0],
        )

        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual(match["issue_id"], 77)
        self.assertIn("entity", match["shared_case_anchors"])

    @patch("app.features.issue_detection.service.list_recent_closed_issues")
    @patch("app.features.issue_detection.service.list_active_issues")
    def test_cluster_match_does_not_check_closed_when_normal_candidate_is_valid(
        self,
        list_active_issues,
        list_recent_closed,
    ) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-raja-juli",
            primary_topic="LAW_CRIME",
            subtopic="CORRUPTION",
            members=[
                {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "Amplop HPT Kuantan Singingi Raja Juli."},
                {"id": 2, "embedding": [1.0, 0.0], "caption_clean": "KPK telusuri HPT Kuantan Singingi."},
                {"id": 3, "embedding": [1.0, 0.0], "caption_clean": "Kasus HPT Raja Juli berlanjut."},
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        list_active_issues.return_value = [_raja_juli_issue(issue_id=88)]

        match = _best_cluster_issue_match(
            cluster=cluster,
            issue_metadata={
                "issue_name": "Dugaan suap HPT Raja Juli Antoni",
                "issue_scope": "ONGOING_CASE",
                "event_type": "dugaan suap pelepasan kawasan hutan HPT",
                "main_entity": "Raja Juli Antoni",
                "location": "Kuantan Singingi",
                "event_date": "2026-08-13",
                "canonical_event_summary": "Dugaan suap pelepasan kawasan hutan HPT di Kuantan Singingi.",
            },
            representation_embedding=[1.0, 0.0],
        )

        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual(match["issue_id"], 88)
        self.assertFalse(match.get("reopen_candidate", False))
        list_recent_closed.assert_not_called()

    @patch("app.features.issue_detection.service.list_recent_closed_issues", return_value=[])
    @patch("app.features.issue_detection.service.list_active_issues")
    def test_cluster_match_rejects_related_hut_ri_context_for_existing_paskibraka(
        self,
        list_active_issues,
        _list_recent_closed,
    ) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-hut-ri",
            primary_topic="POLITICS_GOVERNMENT",
            subtopic="GOVERNMENT_ADMINISTRATION",
            members=[
                {
                    "id": 1,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Agenda pejabat di Jakarta untuk Upacara HUT RI ke-81.",
                    "main_entity": "Gibran Rakabuming Raka",
                    "location": "Jakarta",
                    "event_date": "2026-08-17",
                },
                {
                    "id": 2,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Rangkaian kegiatan pejabat dalam peringatan HUT RI ke-81.",
                    "main_entity": "Gibran Rakabuming Raka",
                    "location": "Jakarta",
                    "event_date": "2026-08-17",
                },
                {
                    "id": 3,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Upacara kemerdekaan RI di Istana pada 17 Agustus 2026.",
                    "main_entity": "Gibran Rakabuming Raka",
                    "location": "Jakarta",
                    "event_date": "2026-08-17",
                },
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        list_active_issues.return_value = [_paskibraka_issue(issue_id=501)]

        match = _best_cluster_issue_match(
            cluster=cluster,
            issue_metadata={
                "issue_name": "Upacara HUT RI ke-81 dan kegiatan pejabat",
                "issue_scope": "EVENT_SERIES",
                "event_type": "upacara HUT RI",
                "main_entity": "Gibran Rakabuming Raka",
                "location": "Jakarta",
                "event_date": "2026-08-17",
                "canonical_event_summary": (
                    "Rangkaian kegiatan pejabat negara dalam peringatan dan upacara HUT RI ke-81 "
                    "di Jakarta."
                ),
            },
            representation_embedding=[1.0, 0.0],
        )

        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual(match["issue_id"], 501)
        self.assertIn(match["issue_level_decision"], {"RELATED_CONTEXT", "DIFFERENT_ISSUE"})
        self.assertFalse(_is_existing_issue_match_assignable(match))

    @patch("app.features.issue_detection.service.list_recent_closed_issues", return_value=[])
    @patch("app.features.issue_detection.service.list_active_issues")
    def test_cluster_match_reuses_same_parent_earthquake_update(
        self,
        list_active_issues,
        list_recent_closed,
    ) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-gempa-ntt",
            primary_topic="DISASTER",
            subtopic="EARTHQUAKE",
            members=[
                {
                    "id": 1,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Kerusakan rumah warga akibat gempa M 7,7 di NTT.",
                    "main_entity": "BNPB",
                    "location": "NTT",
                    "event_date": "2026-08-15",
                },
                {
                    "id": 2,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Evakuasi warga setelah gempa magnitudo 7,7 mengguncang NTT.",
                    "main_entity": "BNPB",
                    "location": "NTT",
                    "event_date": "2026-08-15",
                },
                {
                    "id": 3,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Update dampak gempa M7,7 NTT.",
                    "main_entity": "BMKG",
                    "location": "NTT",
                    "event_date": "2026-08-15",
                },
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        list_active_issues.return_value = [
            _earthquake_issue(
                issue_id=601,
                issue_name="Gempa M 7,7 NTT dan peringatan tsunami BMKG",
                canonical_event_summary="BMKG menerbitkan peringatan tsunami setelah gempa M 7,7 di NTT.",
            )
        ]

        match = _best_cluster_issue_match(
            cluster=cluster,
            issue_metadata={
                "issue_name": "Dampak gempa M 7,7 NTT",
                "issue_scope": "ONGOING_CASE",
                "event_type": "gempa bumi",
                "main_entity": "BNPB",
                "location": "NTT",
                "event_date": "2026-08-15",
                "canonical_event_summary": "Kerusakan dan evakuasi warga setelah gempa M 7,7 di NTT.",
            },
            representation_embedding=[1.0, 0.0],
        )

        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual(match["issue_id"], 601)
        self.assertIn(match["issue_level_decision"], {"SAME_ISSUE", "SAME_CASE_UPDATE"})
        self.assertTrue(_is_existing_issue_match_assignable(match))
        list_recent_closed.assert_not_called()

    @patch("app.features.issue_detection.service.list_recent_closed_issues", return_value=[])
    @patch("app.features.issue_detection.service.list_active_issues")
    def test_cluster_match_rejects_unrelated_localized_disaster_even_when_embedding_is_high(
        self,
        list_active_issues,
        _list_recent_closed,
    ) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-banjir-nepal",
            primary_topic="ENVIRONMENT_DISASTER",
            subtopic="DISASTER_INCIDENT",
            members=[
                {
                    "id": 1,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Banjir besar melanda Nepal dan memicu evakuasi warga.",
                    "location": "Nepal",
                    "event_date": "2026-08-15",
                },
                {
                    "id": 2,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Korban banjir Nepal bertambah setelah hujan deras.",
                    "location": "Nepal",
                    "event_date": "2026-08-15",
                },
                {
                    "id": 3,
                    "embedding": [1.0, 0.0],
                    "caption_clean": "Tim penyelamat mengevakuasi korban banjir Nepal.",
                    "location": "Nepal",
                    "event_date": "2026-08-15",
                },
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        list_active_issues.return_value = [
            _localized_disaster_issue(
                700,
                issue_name="Kebakaran Pasar X Jakarta",
                canonical_event_summary="Kebakaran melanda Pasar X di Jakarta.",
                event_type="kebakaran",
                location="Jakarta",
            )
        ]

        match = _best_cluster_issue_match(
            cluster=cluster,
            issue_metadata={
                "issue_name": "Banjir Nepal",
                "issue_scope": "SPECIFIC_EVENT",
                "event_type": "banjir",
                "main_entity": "",
                "location": "Nepal",
                "event_date": "2026-08-15",
                "canonical_event_summary": "Banjir besar melanda Nepal dan memicu evakuasi warga.",
            },
            representation_embedding=[1.0, 0.0],
        )

        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual(match["issue_id"], 700)
        self.assertEqual(match["issue_level_decision"], "DIFFERENT_ISSUE")
        self.assertTrue(match["localized_location_conflict"])
        self.assertFalse(_is_existing_issue_match_assignable(match))

    @patch("app.features.issue_detection.service.list_recent_closed_issues")
    @patch("app.features.issue_detection.service.list_active_issues", return_value=[])
    def test_recent_closed_issue_can_be_reopened_for_same_case(self, _list_active_issues, list_recent_closed) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-raja-juli",
            primary_topic="LAW_CRIME",
            subtopic="CORRUPTION",
            members=[
                {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "Amplop HPT Kuantan Singingi Raja Juli."},
                {"id": 2, "embedding": [1.0, 0.0], "caption_clean": "KPK telusuri HPT Kuantan Singingi."},
                {"id": 3, "embedding": [1.0, 0.0], "caption_clean": "Kasus HPT Raja Juli berlanjut."},
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        list_recent_closed.return_value = [_raja_juli_issue(issue_id=99)]

        match = _best_cluster_issue_match(
            cluster=cluster,
            issue_metadata={
                "issue_name": "Dugaan suap HPT Raja Juli Antoni",
                "issue_scope": "ONGOING_CASE",
                "event_type": "dugaan suap pelepasan kawasan hutan HPT",
                "main_entity": "Raja Juli Antoni",
                "location": "Kuantan Singingi",
                "event_date": "2026-08-13",
                "canonical_event_summary": (
                    "Dugaan suap pelepasan kawasan hutan HPT dan amplop kepada Raja Juli Antoni "
                    "di Kuantan Singingi."
                ),
            },
            representation_embedding=[1.0, 0.0],
        )

        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual(match["issue_id"], 99)
        self.assertTrue(match["reopen_candidate"])
        self.assertTrue(_is_closed_issue_reopen_match(match))
        self.assertTrue(_is_existing_issue_match_assignable(match))
        self.assertGreaterEqual(match["merge_score"], settings.issue_detection_existing_issue_threshold + 0.05)
        self.assertEqual(list_recent_closed.call_args.kwargs["window_days"], 14)

    @patch("app.features.issue_detection.service.list_recent_closed_issues")
    @patch("app.features.issue_detection.service.list_active_issues", return_value=[])
    def test_closed_issue_with_hard_conflict_is_not_reopened(self, _list_active_issues, list_recent_closed) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-yaqut",
            primary_topic="LAW_CRIME",
            subtopic="CORRUPTION",
            members=[
                {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "Korupsi kuota haji Kemenag Yaqut."},
                {"id": 2, "embedding": [1.0, 0.0], "caption_clean": "Sidang dakwaan kuota haji di Jakarta."},
                {"id": 3, "embedding": [1.0, 0.0], "caption_clean": "Kasus kuota haji Yaqut berlanjut."},
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        list_recent_closed.return_value = [_raja_juli_issue(issue_id=99)]

        match = _best_cluster_issue_match(
            cluster=cluster,
            issue_metadata={
                "issue_name": "Dugaan korupsi kuota haji Kementerian Agama",
                "issue_scope": "ONGOING_CASE",
                "event_type": "dugaan korupsi kuota haji",
                "main_entity": "Yaqut Cholil Qoumas",
                "location": "Jakarta",
                "event_date": "2026-08-13",
                "canonical_event_summary": "Sidang dakwaan korupsi kuota haji di Kementerian Agama.",
            },
            representation_embedding=[1.0, 0.0],
        )

        self.assertIsNotNone(match)
        assert match is not None
        self.assertTrue(match["reopen_candidate"])
        self.assertFalse(_is_closed_issue_reopen_match(match))
        self.assertFalse(_is_existing_issue_match_assignable(match))
        self.assertTrue(
            {"main_entity_mismatch", "location_mismatch", "event_tokens_mismatch"}
            & set(match["event_consistency_reasons"])
        )

    def test_febrie_ongoing_case_merge_allows_subtopic_mismatch_with_case_anchor(self) -> None:
        left = {
            "id": 1,
            "centroid_embedding": [1.0, 0.0],
            "canonical_embedding": [1.0, 0.0],
            "issue_scope": "ONGOING_CASE",
            "primary_topic": "LAW_CRIME",
            "subtopic": "CORRUPTION",
            "main_entity": "Febrie Adriansson",
            "canonical_event_summary": "Kasus korupsi eks Jampidsus Febrie Adriansson.",
            "content_count": 3,
        }
        right = {
            "id": 2,
            "centroid_embedding": [1.0, 0.0],
            "canonical_embedding": [1.0, 0.0],
            "issue_scope": "ONGOING_CASE",
            "primary_topic": "LAW_CRIME",
            "subtopic": "INVESTIGATION",
            "main_entity": "Febrie Adriansson",
            "canonical_event_summary": "Penyidikan Febrie Adriansson oleh Polri terkait kasus korupsi.",
            "content_count": 3,
        }

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "AUTO_MERGE")
        self.assertIn("entity", decision["shared_case_anchors"])
        self.assertIn("subtopic_mismatch_penalty", decision["conflict_reasons"])

    def test_existing_assignment_rejects_unrelated_cases_despite_high_similarity(self) -> None:
        cases = [
            (
                "Yaqut",
                _candidate_facts(
                    caption="Sidang dakwaan korupsi kuota haji di Kementerian Agama.",
                    main_event="sidang dakwaan korupsi kuota haji",
                    main_entity="Yaqut Cholil Qoumas",
                    location="Jakarta",
                ),
            ),
            (
                "Bank BJB",
                _candidate_facts(
                    caption="Bank BJB korupsi pengadaan iklan dan penahanan tersangka.",
                    main_event="korupsi pengadaan iklan Bank BJB",
                    main_entity="Bank BJB",
                    location="Bandung",
                ),
            ),
            (
                "Satpol PP Aceh",
                _candidate_facts(
                    caption="Petugas Satpol PP Aceh Utara diduga mengambil rokok pedagang saat razia.",
                    main_event="dugaan pengambilan rokok pedagang saat razia",
                    main_entity="Satpol PP Aceh Utara",
                    location="Aceh Utara",
                ),
            ),
        ]

        for label, facts in cases:
            with self.subTest(label=label):
                match = _score_issue_candidate(
                    query_embedding=[1.0, 0.0],
                    query_facts=facts,
                    issue=_raja_juli_issue(),
                )

                self.assertEqual(match["relation_type"], "LOW_CONFIDENCE")
                self.assertFalse(match["case_anchor_compatible"])
                self.assertFalse(_is_existing_issue_match_assignable(match))
                self.assertIn("event_tokens_mismatch", match["event_consistency_reasons"])

    def test_existing_assignment_allows_different_actor_with_same_case_anchor(self) -> None:
        match = _score_issue_candidate(
            query_embedding=[1.0, 0.0],
            query_facts=_candidate_facts(
                caption="KPK menelusuri amplop HPT dan kebocoran pemantauan di Kuantan Singingi.",
                main_event="kebocoran pemantauan KPK terkait amplop HPT Kuantan Singingi",
                main_entity="KPK",
                location="Kuantan Singingi",
            ),
            issue=_raja_juli_issue(),
        )

        self.assertEqual(match["relation_type"], "RELATED_UPDATE")
        self.assertTrue(match["case_anchor_compatible"])
        self.assertTrue(_is_existing_issue_match_assignable(match))
        self.assertNotIn("main_entity_mismatch", match["event_consistency_reasons"])
        self.assertNotIn("event_tokens_mismatch", match["event_consistency_reasons"])

    def test_existing_assignment_assigns_same_parent_earthquake_update(self) -> None:
        issue = _earthquake_issue(
            301,
            issue_name="Gempa M7,7 guncang NTT dengan peringatan tsunami",
            canonical_event_summary="Peringatan tsunami dan arahan menjauhi pantai diumumkan.",
            main_entity="BMKG",
        )
        match = _score_issue_candidate(
            query_embedding=[1.0, 0.0],
            query_facts=_candidate_facts(
                caption="Gempa M 7,7 di NTT menyebabkan kerusakan dan evakuasi",
                main_event="kerusakan rumah evakuasi warga bantuan logistik darurat",
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            issue=issue,
        )

        self.assertTrue(match["same_parent_event"])
        self.assertTrue(match["case_anchor_compatible"])
        self.assertEqual(match["relation_type"], "RELATED_UPDATE")
        self.assertTrue(_is_existing_issue_match_assignable(match))
        self.assertIn("event_tokens_mismatch", match["event_consistency_reasons"])

    def test_issue_merge_rejects_rancabungur_and_diskominfo_kukar_case(self) -> None:
        left = {
            "id": 40,
            "issue_name": "Tolak pasang bendera Merah Putih oleh tukang cukur Rancabungur",
            "canonical_event_summary": "Tukang cukur di Rancabungur menolak pemasangan bendera Merah Putih.",
            "issue_scope": "SPECIFIC_EVENT",
            "primary_topic": "LAW_CRIME",
            "subtopic": "PUBLIC_ORDER",
            "event_type": "penolakan pemasangan bendera",
            "main_entity": "tukang cukur Rancabungur",
            "related_entities": [],
            "location": "Rancabungur",
            "primary_location": "Rancabungur",
            "locations": ["Rancabungur"],
            "event_date": None,
            "event_start_date": None,
            "event_end_date": None,
            "canonical_embedding": [1.0, 0.0],
            "centroid_embedding": [1.0, 0.0],
            "content_count": 3,
            "member_count": 3,
        }
        right = {
            "id": 56,
            "issue_name": "Pegawai Diskominfo Kukar bakar ruang rapat karena perundungan",
            "canonical_event_summary": "Pegawai Diskominfo Kukar membakar ruang rapat karena perundungan.",
            "issue_scope": "SPECIFIC_EVENT",
            "primary_topic": "LAW_CRIME",
            "subtopic": "PUBLIC_ORDER",
            "event_type": "pembakaran ruang rapat",
            "main_entity": "pegawai Diskominfo Kukar",
            "related_entities": [],
            "location": "Kutai Kartanegara",
            "primary_location": "Kutai Kartanegara",
            "locations": ["Kutai Kartanegara", "Kukar"],
            "event_date": None,
            "event_start_date": None,
            "event_end_date": None,
            "canonical_embedding": [1.0, 0.0],
            "centroid_embedding": [1.0, 0.0],
            "content_count": 3,
            "member_count": 3,
        }

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "DO_NOT_MERGE")
        self.assertLess(decision["merge_score"], settings.issue_detection_member_borderline_threshold)
        self.assertNotIn("entity", decision["shared_case_anchors"])
        self.assertNotIn("location", decision["shared_case_anchors"])
        self.assertNotIn("event_context", decision["shared_case_anchors"])
        self.assertIn("main_entity_mismatch", decision["conflict_reasons"])
        self.assertIn("location_mismatch", decision["conflict_reasons"])
        self.assertIn("event_tokens_mismatch", decision["conflict_reasons"])

    def test_issue_merge_merges_same_parent_earthquake_updates(self) -> None:
        left = _earthquake_issue(
            301,
            issue_name="Gempa M7,7 guncang NTT dengan peringatan tsunami",
            canonical_event_summary="Peringatan tsunami dan arahan menjauhi pantai diumumkan.",
            main_entity="BMKG",
        )
        right = _earthquake_issue(
            302,
            issue_name="Gempa M 7,7 di NTT menyebabkan kerusakan dan evakuasi",
            canonical_event_summary="Kerusakan rumah, evakuasi warga, bantuan logistik darurat berlangsung.",
            main_entity="BNPB",
        )

        decision = _issue_merge_decision(left, right)

        self.assertTrue(decision["same_parent_event"])
        self.assertTrue(decision["case_anchor_compatible"])
        self.assertEqual(decision["decision"], "AUTO_MERGE")
        self.assertIn("identifying_detail", decision["shared_case_anchors"])
        self.assertIn("main_entity_mismatch", decision["conflict_reasons"])

    def test_issue_merge_allows_ongoing_case_subtopic_mismatch_with_strong_earthquake_anchors(self) -> None:
        left = {
            **_earthquake_issue(
                34,
                issue_name="Gempa NTT dan penanganan darurat bencana",
                canonical_event_summary=(
                    "BNPB menangani dampak gempa magnitudo 7,7 di NTT melalui bantuan darurat."
                ),
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "EARTHQUAKE_TSUNAMI",
            "event_type": "gempa bumi",
        }
        right = {
            **_earthquake_issue(
                101,
                issue_name="Gempa magnitudo 7,7 di NTT dan penanganannya",
                canonical_event_summary=(
                    "Penanganan darurat BNPB untuk gempa M7,7 di NTT mencakup evakuasi dan bantuan."
                ),
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "DISASTER_RESPONSE",
            "event_type": "penanganan darurat bencana",
        }

        decision = _issue_merge_decision(left, right)

        self.assertIn(decision["decision"], {"AUTO_MERGE", "MERGE_CANDIDATE"})
        self.assertGreater(decision["merge_score"], 0.0)
        self.assertTrue(decision["case_anchor_compatible"])
        self.assertIn("entity", decision["shared_case_anchors"])
        self.assertIn("location", decision["shared_case_anchors"])
        self.assertIn("event_date", decision["shared_case_anchors"])
        self.assertIn("identifying_detail", decision["shared_case_anchors"])
        self.assertIn("subtopic_mismatch_penalty", decision["conflict_reasons"])
        self.assertNotIn("subtopic_mismatch_without_case_anchor", decision["conflict_reasons"])

    def test_issue_merge_identifying_detail_mismatch_ongoing_case_reaches_llm_candidate(self) -> None:
        left = {
            **_earthquake_issue(
                34,
                issue_name="Gempa M7,7 NTT dan pembukaan POSKO-A",
                canonical_event_summary="BNPB membuka POSKO-A untuk penanganan gempa M7,7 di NTT.",
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "EARTHQUAKE_TSUNAMI",
            "event_type": "gempa bumi",
        }
        right = {
            **_earthquake_issue(
                101,
                issue_name="Penanganan darurat gempa NTT di POSKO-B",
                canonical_event_summary="BNPB melakukan evakuasi dan bantuan darurat gempa NTT melalui POSKO-B.",
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "DISASTER_RESPONSE",
            "event_type": "penanganan gempa bumi",
        }

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "MERGE_CANDIDATE")
        self.assertEqual(decision["reason"], "merge_candidate_llm_validation")
        self.assertTrue(decision["case_anchor_compatible"])
        self.assertIn("identifying_detail_mismatch", decision["conflict_reasons"])
        self.assertIn("subtopic_mismatch_penalty", decision["conflict_reasons"])
        self.assertGreater(decision["merge_score"], 0.0)

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service.record_issue_merge_decision")
    @patch("app.features.issue_detection.service._validate_ambiguous_merge_with_llm", return_value="AUTO_MERGE")
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    def test_issue_merge_ongoing_case_identifying_detail_mismatch_can_merge_after_llm(
        self,
        _history,
        validator,
        record_decision,
        merge_issues_mock,
    ) -> None:
        left = {
            **_earthquake_issue(
                34,
                issue_name="Gempa M7,7 NTT dan pembukaan POSKO-A",
                canonical_event_summary="BNPB membuka POSKO-A untuk penanganan gempa M7,7 di NTT.",
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "EARTHQUAKE_TSUNAMI",
            "event_type": "gempa bumi",
        }
        right = {
            **_earthquake_issue(
                101,
                issue_name="Penanganan darurat gempa NTT di POSKO-B",
                canonical_event_summary="BNPB melakukan evakuasi dan bantuan darurat gempa NTT melalui POSKO-B.",
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "DISASTER_RESPONSE",
            "event_type": "penanganan gempa bumi",
        }

        outcome = _evaluate_issue_merge_pair(
            left,
            right,
            llm_client=None,
            auto_merge_reason="auto_merge_by_embedding_and_metadata",
            llm_auto_merge_reason="llm_validated_ambiguous_merge",
            record_final_do_not_merge=True,
            do_not_merge_reason="hard_reject_different_case",
        )

        self.assertEqual(outcome["action"], "AUTO_MERGE")
        validator.assert_called_once()
        merge_issues_mock.assert_called_once()
        record_decision.assert_not_called()

    def test_issue_merge_same_event_same_entity_location_date_reaches_merge_path(self) -> None:
        left = _earthquake_issue(
            401,
            issue_name="Gempa M7,7 NTT",
            canonical_event_summary="BNPB melaporkan gempa M7,7 di NTT dan kebutuhan bantuan.",
            main_entity="BNPB",
            location="NTT",
            event_date="2026-08-15",
        )
        right = _earthquake_issue(
            402,
            issue_name="Gempa magnitudo 7,7 NTT",
            canonical_event_summary="BNPB memperbarui penanganan gempa magnitudo 7,7 di NTT.",
            main_entity="BNPB",
            location="NTT",
            event_date="2026-08-15",
        )

        decision = _issue_merge_decision(left, right)

        self.assertIn(decision["decision"], {"AUTO_MERGE", "MERGE_CANDIDATE"})
        self.assertGreaterEqual(decision["merge_score"], settings.issue_detection_member_borderline_threshold)
        self.assertTrue(decision["case_anchor_compatible"])

    def test_issue_merge_same_specific_event_can_merge(self) -> None:
        left = _paskibraka_issue(801)
        right = _specific_event_issue(
            802,
            issue_name="Gibran mengukuhkan 76 anggota Paskibraka Tingkat Pusat 2026",
            canonical_event_summary=(
                "Wapres Gibran mengukuhkan 76 anggota Paskibraka Tingkat Pusat 2026 "
                "di Istana Negara, Jakarta."
            ),
            event_type="pengukuhan Paskibraka",
            main_entity="Gibran Rakabuming Raka",
            location="Jakarta",
            event_date="2026-08-15",
            related_entities=["Paskibraka"],
        )

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "AUTO_MERGE")
        self.assertTrue(decision["case_anchor_compatible"])
        self.assertNotIn("specific_event_primary_action_mismatch", decision["conflict_reasons"])

    def test_issue_merge_event_series_specific_event_pair_requires_llm_validation(self) -> None:
        left = {
            **_specific_event_issue(
                811,
                issue_name="Rangkaian HUT RI 2026 di Jakarta",
                canonical_event_summary="Rangkaian HUT RI 2026 di Jakarta mencakup kegiatan kenegaraan dan seremoni.",
                event_type="rangkaian HUT RI",
                main_entity="Pemerintah RI",
                location="Jakarta",
                event_date="2026-08-17",
                related_entities=["Paskibraka"],
            ),
            "issue_scope": "EVENT_SERIES",
            "content_count": 6,
            "member_count": 6,
        }
        right = _specific_event_issue(
            812,
            issue_name="Upacara HUT RI 2026 di Jakarta",
            canonical_event_summary="Upacara HUT RI 2026 di Jakarta menjadi bagian dari rangkaian kenegaraan.",
            event_type="upacara HUT RI",
            main_entity="Pemerintah RI",
            location="Jakarta",
            event_date="2026-08-17",
            related_entities=["Paskibraka"],
        )

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "MERGE_CANDIDATE")
        self.assertEqual(decision["reason"], "merge_candidate_llm_validation")

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service.record_issue_merge_decision")
    @patch("app.features.issue_detection.service._validate_ambiguous_merge_with_llm", return_value="AUTO_MERGE")
    @patch(
        "app.features.issue_detection.service._issue_merge_decision",
        return_value={
            "decision": "MERGE_CANDIDATE",
            "merge_score": 0.84,
            "canonical_similarity": 0.91,
            "centroid_similarity": 0.90,
            "shared_case_anchors": ["entity", "location", "event_date", "event_context"],
            "conflict_reasons": ["event_tokens_mismatch"],
            "case_anchor_compatible": True,
            "same_parent_event": False,
            "score_components": {},
            "reason": "merge_candidate_llm_validation",
        },
    )
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    def test_issue_merge_specific_event_llm_merge_is_overridden_when_primary_action_differs(
        self,
        _history,
        _merge_decision,
        validator,
        record_decision,
        merge_issues_mock,
    ) -> None:
        left = _paskibraka_issue(901)
        right = _specific_event_issue(
            902,
            issue_name="Kirab Bendera Pusaka HUT 81 RI 2026",
            canonical_event_summary=(
                "Kirab Bendera Pusaka dalam rangka HUT ke-81 RI digelar di Jakarta "
                "dengan peserta Paskibraka dan pejabat negara."
            ),
            event_type="kirab bendera pusaka",
            main_entity="Gibran Rakabuming Raka",
            location="Jakarta",
            event_date="2026-08-16",
            related_entities=["Paskibraka", "Bendera Pusaka"],
        )

        outcome = _evaluate_issue_merge_pair(
            left,
            right,
            llm_client=None,
            auto_merge_reason="auto_merge_by_embedding_and_metadata",
            llm_auto_merge_reason="llm_validated_ambiguous_merge",
            record_final_do_not_merge=True,
            do_not_merge_reason="hard_reject_different_case",
        )

        self.assertEqual(outcome["action"], "DO_NOT_MERGE")
        validator.assert_called_once()
        merge_issues_mock.assert_not_called()
        record_decision.assert_called_once()
        self.assertEqual(record_decision.call_args.kwargs["decision"], "DO_NOT_MERGE")
        self.assertEqual(record_decision.call_args.kwargs["reason"], "specific_event_primary_action_mismatch")

    def test_issue_merge_rejects_same_broader_context_but_different_specific_events(self) -> None:
        left = _specific_event_issue(
            911,
            issue_name="Sidang Tahunan MPR 2026",
            canonical_event_summary="Sidang Tahunan MPR membahas agenda kenegaraan di Jakarta.",
            event_type="sidang tahunan MPR",
            main_entity="MPR",
            location="Jakarta",
            event_date="2026-08-16",
        )
        right = _specific_event_issue(
            912,
            issue_name="Upacara HUT RI 2026",
            canonical_event_summary="Upacara HUT RI digelar di Jakarta sebagai agenda kenegaraan.",
            event_type="upacara HUT RI",
            main_entity="Pemerintah RI",
            location="Jakarta",
            event_date="2026-08-17",
        )

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "DO_NOT_MERGE")
        self.assertTrue(
            {"main_entity_mismatch", "event_tokens_mismatch", "identifying_detail_mismatch"}
            & set(decision["conflict_reasons"])
        )

    def test_issue_merge_rejects_clearly_separated_dated_specific_events(self) -> None:
        left = _specific_event_issue(
            931,
            issue_name="Sidang Tahunan MPR 2026 pidato kenegaraan Prabowo",
            canonical_event_summary="Sidang Tahunan MPR dan pidato kenegaraan Prabowo di Kompleks Parlemen.",
            event_type="sidang tahunan MPR",
            main_entity="Prabowo",
            location="Jakarta",
            event_date="2026-08-14",
            related_entities=["MPR", "DPR"],
        )
        right = _specific_event_issue(
            932,
            issue_name="Demonstrasi di Gedung DPR Jakarta",
            canonical_event_summary="Massa aksi menggelar demonstrasi di Gedung DPR Jakarta.",
            event_type="demonstrasi DPR",
            main_entity="massa aksi",
            location="Jakarta",
            event_date="2026-08-27",
            related_entities=["DPR", "Satpol PP"],
        )

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "DO_NOT_MERGE")
        self.assertIn("specific_event_temporal_mismatch", decision["conflict_reasons"])
        self.assertNotIn("event_date", decision["shared_case_anchors"])

    def test_issue_merge_allows_same_specific_event_with_different_angle_same_date(self) -> None:
        left = _specific_event_issue(
            941,
            issue_name="Sidang Tahunan MPR 2026 pidato kenegaraan Prabowo",
            canonical_event_summary="Prabowo menyampaikan pidato kenegaraan dalam Sidang Tahunan MPR.",
            event_type="Sidang Tahunan MPR",
            main_entity="Prabowo",
            location="Kompleks Parlemen Senayan Jakarta",
            event_date="2026-08-14",
            related_entities=["MPR", "DPR"],
        )
        right = _specific_event_issue(
            942,
            issue_name="Jokowi memberi jempol setelah pidato Prabowo",
            canonical_event_summary="Jokowi memberi jempol setelah pidato Prabowo dalam Sidang Tahunan MPR.",
            event_type="Sidang Tahunan MPR",
            main_entity="Jokowi",
            location="Kompleks Parlemen Senayan Jakarta",
            event_date="2026-08-14",
            related_entities=["Prabowo", "MPR"],
        )

        decision = _issue_merge_decision(left, right)

        self.assertIn(decision["decision"], {"AUTO_MERGE", "MERGE_CANDIDATE"})
        self.assertIn("event_date", decision["shared_case_anchors"])
        self.assertNotIn("specific_event_temporal_mismatch", decision["conflict_reasons"])

    def test_issue_merge_allows_specific_event_range_overlap(self) -> None:
        left = {
            **_specific_event_issue(
                951,
                issue_name="Muktamar organisasi nasional 2026",
                canonical_event_summary="Muktamar berlangsung pada 27-28 Agustus 2026.",
                event_type="muktamar",
                main_entity="organisasi nasional",
                location="Jakarta",
                event_date="2026-08-27",
            ),
            "event_start_date": "2026-08-27",
            "event_end_date": "2026-08-28",
        }
        right = _specific_event_issue(
            952,
            issue_name="Update Muktamar organisasi nasional",
            canonical_event_summary="Update Muktamar pada hari kedua di Jakarta.",
            event_type="muktamar",
            main_entity="organisasi nasional",
            location="Jakarta",
            event_date="2026-08-28",
        )

        decision = _issue_merge_decision(left, right)

        self.assertNotIn("specific_event_temporal_mismatch", decision["conflict_reasons"])
        self.assertIn(decision["decision"], {"AUTO_MERGE", "MERGE_CANDIDATE"})

    def test_merge_llm_payload_contains_only_factual_issue_metadata(self) -> None:
        payload = _merge_llm_issue_payload(_paskibraka_issue(921))

        self.assertEqual(payload["name"], "Pengukuhan Paskibraka 2026 oleh Wapres Gibran")
        self.assertEqual(payload["issue_scope"], "SPECIFIC_EVENT")
        self.assertEqual(payload["event_type"], "pengukuhan Paskibraka")
        self.assertEqual(payload["main_entity"], "Gibran Rakabuming Raka")
        self.assertIn("canonical_event_summary", payload)
        self.assertIn("related_entities", payload)
        self.assertIn("location", payload)
        self.assertIn("locations", payload)
        self.assertIn("event_start_date", payload)
        self.assertIn("event_end_date", payload)
        self.assertNotIn("merge_score", payload)
        self.assertNotIn("canonical_similarity", payload)
        self.assertNotIn("centroid_similarity", payload)
        self.assertNotIn("shared_case_anchors", payload)
        self.assertNotIn("conflict_reasons", payload)
        self.assertNotIn("primary_event_action_tokens", payload)
        self.assertNotIn("topic", payload)
        self.assertNotIn("subtopic", payload)
        self.assertNotIn("member_count", payload)

    def test_issue_merge_rejects_same_broad_location_but_different_fire_events(self) -> None:
        left = {
            "id": 501,
            "issue_name": "Kebakaran permukiman Kandea Makassar",
            "canonical_event_summary": "Kebakaran melanda permukiman Kandea di Makassar pada awal Agustus.",
            "issue_scope": "SPECIFIC_EVENT",
            "primary_topic": "LAW_CRIME",
            "subtopic": "FIRE_INCIDENT",
            "event_type": "kebakaran permukiman",
            "main_entity": "permukiman Kandea",
            "related_entities": [],
            "location": "Makassar",
            "primary_location": "Makassar",
            "locations": ["Kandea", "Makassar"],
            "event_date": "2026-08-01",
            "event_start_date": "2026-08-01",
            "event_end_date": "2026-08-01",
            "canonical_embedding": [1.0, 0.0],
            "centroid_embedding": [1.0, 0.0],
            "content_count": 3,
            "member_count": 3,
        }
        right = {
            "id": 502,
            "issue_name": "Kebakaran Tallasa City Makassar pada kejadian berbeda",
            "canonical_event_summary": "Kebakaran terjadi di Tallasa City Makassar pada kejadian berbeda pada Oktober.",
            "issue_scope": "EVENT_SERIES",
            "primary_topic": "LAW_CRIME",
            "subtopic": "FIRE_INCIDENT",
            "event_type": "serangkaian kebakaran",
            "main_entity": "Tallasa City",
            "related_entities": [],
            "location": "Makassar",
            "primary_location": "Makassar",
            "locations": ["Tallasa City", "Makassar"],
            "event_date": "2026-10-10",
            "event_start_date": "2026-10-10",
            "event_end_date": "2026-10-10",
            "canonical_embedding": [1.0, 0.0],
            "centroid_embedding": [1.0, 0.0],
            "content_count": 3,
            "member_count": 3,
        }

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "DO_NOT_MERGE")
        self.assertIn("event_date_far", decision["conflict_reasons"])

    def test_issue_merge_rejects_burning_room_and_owl_cases(self) -> None:
        left = {
            "id": 601,
            "issue_name": "Pegawai Diskominfo Kukar membakar ruang rapat",
            "canonical_event_summary": "Pegawai Diskominfo Kukar membakar ruang rapat setelah konflik di kantor.",
            "issue_scope": "SPECIFIC_EVENT",
            "primary_topic": "LAW_CRIME",
            "subtopic": "VIOLENT_CRIME",
            "event_type": "pembakaran ruang rapat",
            "main_entity": "Pegawai Diskominfo Kukar",
            "related_entities": ["Diskominfo Kukar"],
            "location": "Kutai Kartanegara",
            "primary_location": "Kutai Kartanegara",
            "locations": ["Kukar"],
            "event_date": "2026-08-12",
            "event_start_date": "2026-08-12",
            "event_end_date": "2026-08-12",
            "canonical_embedding": [1.0, 0.0],
            "centroid_embedding": [1.0, 0.0],
            "content_count": 3,
            "member_count": 3,
        }
        right = {
            "id": 602,
            "issue_name": "Tiga pria membakar burung hantu di Manggarai Barat",
            "canonical_event_summary": "Tiga pria membakar burung hantu di Manggarai Barat dan memicu kecaman.",
            "issue_scope": "SPECIFIC_EVENT",
            "primary_topic": "LAW_CRIME",
            "subtopic": "VIOLENT_CRIME",
            "event_type": "pembakaran satwa",
            "main_entity": "tiga pria",
            "related_entities": [],
            "location": "Manggarai Barat",
            "primary_location": "Manggarai Barat",
            "locations": ["Manggarai Barat"],
            "event_date": "2026-08-12",
            "event_start_date": "2026-08-12",
            "event_end_date": "2026-08-12",
            "canonical_embedding": [1.0, 0.0],
            "centroid_embedding": [1.0, 0.0],
            "content_count": 3,
            "member_count": 3,
        }

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "DO_NOT_MERGE")
        self.assertEqual(decision["reason"], "hard_reject_different_case")
        self.assertIn("main_entity_mismatch", decision["conflict_reasons"])
        self.assertIn("location_mismatch", decision["conflict_reasons"])

    def test_issue_merge_can_reject_subtopic_mismatch_without_other_case_evidence(self) -> None:
        left = {
            "id": 701,
            "issue_name": "Pembahasan APBN 2027",
            "canonical_event_summary": "Pemerintah membahas defisit dan utang APBN 2027.",
            "issue_scope": "ONGOING_CASE",
            "primary_topic": "POLITICS_GOVERNMEN",
            "subtopic": "PUBLIC_POLICY",
            "event_type": "pembahasan APBN",
            "main_entity": None,
            "related_entities": [],
            "location": None,
            "primary_location": None,
            "locations": [],
            "event_date": None,
            "event_start_date": None,
            "event_end_date": None,
            "canonical_embedding": [1.0, 0.0],
            "centroid_embedding": [1.0, 0.0],
            "content_count": 3,
            "member_count": 3,
        }
        right = {
            "id": 702,
            "issue_name": "Hoaks pemilu di media sosial",
            "canonical_event_summary": "Misinformasi pemilu menyebar di media sosial.",
            "issue_scope": "ONGOING_CASE",
            "primary_topic": "POLITICS_GOVERNMEN",
            "subtopic": "GOVERNMENT_ADMINIS",
            "event_type": "misinformasi pemilu",
            "main_entity": None,
            "related_entities": [],
            "location": None,
            "primary_location": None,
            "locations": [],
            "event_date": None,
            "event_start_date": None,
            "event_end_date": None,
            "canonical_embedding": [1.0, 0.0],
            "centroid_embedding": [1.0, 0.0],
            "content_count": 3,
            "member_count": 3,
        }

        decision = _issue_merge_decision(left, right)

        self.assertEqual(decision["decision"], "DO_NOT_MERGE")
        self.assertEqual(decision["reason"], "insufficient_case_anchor")
        self.assertIn("subtopic_mismatch_penalty", decision["conflict_reasons"])

    def test_issue_merge_rejects_different_earthquake_parent_event(self) -> None:
        left = _earthquake_issue(
            301,
            issue_name="Gempa M7,7 NTT",
            canonical_event_summary="Gempa M7,7 mengguncang NTT.",
            main_entity="BMKG",
            location="NTT",
            event_date="2026-08-15",
        )
        right = _earthquake_issue(
            302,
            issue_name="Gempa M5,2 Sulawesi pada kejadian berbeda",
            canonical_event_summary="Gempa M5,2 terjadi di Sulawesi pada kejadian berbeda.",
            main_entity="BMKG",
            location="Sulawesi",
            event_date="2026-08-15",
        )

        decision = _issue_merge_decision(left, right)

        self.assertFalse(decision["same_parent_event"])
        self.assertFalse(decision["case_anchor_compatible"])
        self.assertEqual(decision["decision"], "DO_NOT_MERGE")
        self.assertIn("location_mismatch", decision["conflict_reasons"])
        self.assertIn("identifying_detail_mismatch", decision["conflict_reasons"])

    def test_issue_merge_rejects_raja_juli_and_yaqut_despite_high_similarity(self) -> None:
        right = {
            "id": 202,
            "issue_name": "Dugaan korupsi kuota haji Yaqut Cholil Qoumas",
            "canonical_event_summary": "Dugaan korupsi kuota haji yang melibatkan Yaqut Cholil Qoumas.",
            "issue_scope": "ONGOING_CASE",
            "primary_topic": "LAW_CRIME",
            "subtopic": "CORRUPTION",
            "event_type": "dugaan korupsi kuota haji",
            "main_entity": "Yaqut Cholil Qoumas",
            "related_entities": ["Kementerian Agama"],
            "location": "Jakarta",
            "primary_location": "Jakarta",
            "locations": ["Jakarta"],
            "event_date": "2026-08-13",
            "event_start_date": "2026-08-13",
            "event_end_date": "2026-08-13",
            "canonical_embedding": [1.0, 0.0],
            "centroid_embedding": [1.0, 0.0],
            "content_count": 3,
            "member_count": 3,
        }

        decision = _issue_merge_decision(_raja_juli_issue(), right)

        self.assertEqual(decision["decision"], "DO_NOT_MERGE")
        self.assertNotIn("entity", decision["shared_case_anchors"])
        self.assertNotIn("location", decision["shared_case_anchors"])
        self.assertIn("main_entity_mismatch", decision["conflict_reasons"])
        self.assertIn("location_mismatch", decision["conflict_reasons"])

    def test_issue_merge_allows_different_main_actor_with_same_case_anchors(self) -> None:
        right = {
            **_raja_juli_issue(issue_id=2),
            "issue_name": "Suhardiman Amby diperiksa terkait amplop pelepasan HPT",
            "canonical_event_summary": (
                "Suhardiman Amby dimintai keterangan terkait amplop untuk pelepasan HPT "
                "di Kuantan Singingi."
            ),
            "main_entity": "Suhardiman Amby",
            "related_entities": ["Raja Juli Antoni", "KPK", "HPT", "Kuantan Singingi"],
        }

        decision = _issue_merge_decision(_raja_juli_issue(issue_id=1), right)

        self.assertNotEqual(decision["decision"], "DO_NOT_MERGE")
        self.assertTrue(decision["case_anchor_compatible"])
        self.assertIn("entity", decision["shared_case_anchors"])
        self.assertIn("location", decision["shared_case_anchors"])
        self.assertNotIn("main_entity_mismatch", decision["conflict_reasons"])

    def test_issue_merge_rejects_unrelated_cases_despite_high_similarity(self) -> None:
        cases = [
            {
                "id": 201,
                "issue_name": "Sidang korupsi kuota haji Yaqut Cholil Qoumas",
                "canonical_event_summary": "Sidang dakwaan korupsi kuota haji di Kementerian Agama.",
                "event_type": "sidang dakwaan korupsi kuota haji",
                "main_entity": "Yaqut Cholil Qoumas",
                "location": "Jakarta",
            },
            {
                "id": 202,
                "issue_name": "Korupsi pengadaan iklan Bank BJB",
                "canonical_event_summary": "Korupsi pengadaan iklan Bank BJB dan penahanan tersangka di Bandung.",
                "event_type": "korupsi pengadaan iklan",
                "main_entity": "Bank BJB",
                "location": "Bandung",
            },
            {
                "id": 203,
                "issue_name": "Dugaan Satpol PP Aceh Utara mengambil rokok pedagang",
                "canonical_event_summary": "Dugaan petugas Satpol PP Aceh Utara mengambil rokok pedagang saat razia.",
                "event_type": "dugaan pengambilan rokok pedagang",
                "main_entity": "Satpol PP Aceh Utara",
                "location": "Aceh Utara",
            },
        ]

        for case in cases:
            with self.subTest(issue_name=case["issue_name"]):
                right = {
                    **case,
                    "issue_scope": "ONGOING_CASE",
                    "primary_topic": "LAW_CRIME",
                    "subtopic": "CORRUPTION",
                    "canonical_embedding": [1.0, 0.0],
                    "centroid_embedding": [1.0, 0.0],
                    "event_date": "2026-08-13",
                    "event_start_date": "2026-08-13",
                    "event_end_date": "2026-08-13",
                    "related_entities": [],
                    "locations": [case["location"]],
                    "content_count": 3,
                    "member_count": 3,
                }

                decision = _issue_merge_decision(_raja_juli_issue(), right)

                self.assertEqual(decision["decision"], "DO_NOT_MERGE")
                self.assertFalse(decision["case_anchor_compatible"])
                self.assertTrue(
                    {"main_entity_mismatch", "location_mismatch", "event_tokens_mismatch"}
                    & set(decision["conflict_reasons"])
                )
                if "main_entity_mismatch" in decision["conflict_reasons"]:
                    self.assertNotIn("entity", decision["shared_case_anchors"])
                if "location_mismatch" in decision["conflict_reasons"]:
                    self.assertNotIn("location", decision["shared_case_anchors"])

    def test_issue_merge_does_not_auto_merge_from_centroid_only(self) -> None:
        left = _raja_juli_issue(issue_id=1, centroid_embedding=[1.0, 0.0])
        right = {
            **_raja_juli_issue(issue_id=2, centroid_embedding=[1.0, 0.0]),
            "issue_name": "Dugaan suap HPT Kuantan Singingi lanjutan",
            "canonical_event_summary": "Update dugaan suap HPT Kuantan Singingi yang masih ditelusuri.",
            "canonical_embedding": [0.0, 1.0],
        }

        decision = _issue_merge_decision(left, right)

        self.assertNotEqual(decision["decision"], "AUTO_MERGE")
        self.assertEqual(decision["centroid_similarity"], 1.0)
        self.assertLess(decision["canonical_similarity"], settings.issue_detection_member_borderline_threshold)

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service._issue_merge_decision")
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=True)
    @patch("app.features.issue_detection.service.list_merge_candidate_issues")
    def test_detect_and_merge_existing_issues_skips_do_not_merge_history(
        self,
        list_candidates,
        history,
        merge_decision,
        merge_issues_mock,
    ) -> None:
        list_candidates.return_value = [_raja_juli_issue(issue_id=1), _raja_juli_issue(issue_id=2)]

        merged = detect_and_merge_existing_issues()

        self.assertEqual(merged, 0)
        history.assert_called_once_with(left_issue_id=1, right_issue_id=2)
        merge_decision.assert_not_called()
        merge_issues_mock.assert_not_called()

    @patch("app.features.issue_detection.service.record_issue_merge_decision")
    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service._validate_ambiguous_merge_with_llm", return_value="MERGE_CANDIDATE")
    @patch(
        "app.features.issue_detection.service._issue_merge_decision",
        return_value={
            "decision": "MERGE_CANDIDATE",
            "merge_score": 0.8,
            "canonical_similarity": 0.9,
            "centroid_similarity": 0.9,
            "shared_case_anchors": ["entity", "event_context"],
            "conflict_reasons": [],
            "case_anchor_compatible": True,
            "score_components": {},
        },
    )
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    @patch("app.features.issue_detection.service.list_merge_candidate_issues")
    def test_detect_and_merge_existing_issues_does_not_execute_unvalidated_candidate(
        self,
        list_candidates,
        _history,
        _merge_decision,
        _validator,
        merge_issues_mock,
        record_decision,
    ) -> None:
        list_candidates.return_value = [_raja_juli_issue(issue_id=1), _raja_juli_issue(issue_id=2)]

        merged = detect_and_merge_existing_issues()

        self.assertEqual(merged, 0)
        merge_issues_mock.assert_not_called()
        record_decision.assert_called_once()
        self.assertEqual(record_decision.call_args.kwargs["decision"], "MERGE_CANDIDATE")

    def test_detect_and_merge_existing_issues_uses_merge_window(self) -> None:
        with patch(
            "app.features.issue_detection.service.list_merge_candidate_issues",
            return_value=[],
        ) as candidates:
            merged = detect_and_merge_existing_issues()

        self.assertEqual(merged, 0)
        self.assertEqual(candidates.call_args.kwargs["window_days"], 90)

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service._validate_ambiguous_merge_with_llm")
    @patch("app.features.issue_detection.service._issue_merge_decision", return_value=_merge_decision_payload("AUTO_MERGE"))
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    @patch("app.features.issue_detection.service.list_issues_by_ids")
    def test_reconcile_new_issues_with_preexisting_never_compares_new_to_new(
        self,
        list_issues,
        _history,
        _merge_decision,
        validator,
        merge_issues_mock,
    ) -> None:
        preexisting = {**_raja_juli_issue(issue_id=100), "status": "ACTIVE", "member_count": 10}
        new_a = {**_raja_juli_issue(issue_id=210), "status": "ACTIVE", "member_count": 2}
        new_b = {**_raja_juli_issue(issue_id=211), "status": "ACTIVE", "member_count": 2}
        list_issues.side_effect = [
            [preexisting, new_a, new_b],
            [preexisting],
            [preexisting],
        ]

        merged = _reconcile_new_issues_with_preexisting(
            new_issue_ids=[210, 211],
            preexisting_issue_ids={100},
            llm_client=None,
            job_id="job-1",
        )

        self.assertEqual(merged, 2)
        called_pairs = [
            (call.args[0]["id"], call.args[1]["id"])
            for call in _merge_decision.call_args_list
        ]
        self.assertEqual(called_pairs, [(210, 100), (211, 100)])
        self.assertEqual(merge_issues_mock.call_count, 2)
        self.assertTrue(
            all(call.kwargs["survivor_issue_id"] == 100 for call in merge_issues_mock.call_args_list)
        )
        self.assertEqual(
            [call.kwargs["source_issue_id"] for call in merge_issues_mock.call_args_list],
            [210, 211],
        )
        validator.assert_not_called()

    @patch("app.features.issue_detection.service.list_merge_candidate_issues")
    def test_detect_and_merge_existing_issues_filters_to_preexisting_snapshot(self, list_candidates) -> None:
        list_candidates.return_value = [
            _raja_juli_issue(issue_id=100),
            _raja_juli_issue(issue_id=210),
            _raja_juli_issue(issue_id=211),
        ]

        with patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False) as history:
            merged = detect_and_merge_existing_issues(eligible_issue_ids={100})

        self.assertEqual(merged, 0)
        history.assert_not_called()

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service.record_issue_merge_decision")
    @patch("app.features.issue_detection.service._issue_merge_decision", return_value=_merge_decision_payload("AUTO_MERGE"))
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    @patch("app.features.issue_detection.service._issue_merge_backfill_candidate_pairs")
    @patch("app.features.issue_detection.service.list_issue_merge_backfill_candidates")
    def test_merge_issue_backfill_auto_merges_active_duplicates(
        self,
        list_candidates,
        pair_candidates,
        _history,
        _merge_decision,
        record_decision,
        merge_issues_mock,
    ) -> None:
        left = {**_raja_juli_issue(issue_id=1), "status": "ACTIVE"}
        right = {**_raja_juli_issue(issue_id=2), "status": "ACTIVE"}
        list_candidates.return_value = [left, right]
        pair_candidates.return_value = [(left, right)]

        result = merge_issue_backfill(IssueDetectionRunRequest(platform="instagram"))

        self.assertEqual(result.processed_issues, 2)
        self.assertEqual(result.candidate_pairs, 1)
        self.assertEqual(result.auto_merged, 1)
        self.assertEqual(result.do_not_merge, 0)
        merge_issues_mock.assert_called_once()
        record_decision.assert_not_called()

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service.record_issue_merge_decision")
    @patch("app.features.issue_detection.service._issue_merge_decision", return_value=_merge_decision_payload("DO_NOT_MERGE"))
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    @patch("app.features.issue_detection.service._issue_merge_backfill_candidate_pairs")
    @patch("app.features.issue_detection.service.list_issue_merge_backfill_candidates")
    def test_merge_issue_backfill_records_do_not_merge_for_similar_different_issues(
        self,
        list_candidates,
        pair_candidates,
        _history,
        _merge_decision,
        record_decision,
        merge_issues_mock,
    ) -> None:
        left = {**_raja_juli_issue(issue_id=1), "status": "ACTIVE"}
        right = {
            **_raja_juli_issue(issue_id=2),
            "status": "ACTIVE",
            "issue_name": "Dugaan korupsi kuota haji",
            "main_entity": "Yaqut Cholil Qoumas",
            "location": "Jakarta",
        }
        list_candidates.return_value = [left, right]
        pair_candidates.return_value = [(left, right)]

        result = merge_issue_backfill(IssueDetectionRunRequest(platform="instagram"))

        self.assertEqual(result.auto_merged, 0)
        self.assertEqual(result.do_not_merge, 1)
        merge_issues_mock.assert_not_called()
        record_decision.assert_called_once()
        self.assertEqual(record_decision.call_args.kwargs["decision"], "DO_NOT_MERGE")
        self.assertEqual(record_decision.call_args.kwargs["reason"], "hard_reject_different_case")

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service._issue_merge_decision", return_value=_merge_decision_payload("AUTO_MERGE"))
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    @patch("app.features.issue_detection.service._issue_merge_backfill_candidate_pairs")
    @patch("app.features.issue_detection.service.list_issue_merge_backfill_candidates")
    def test_merge_issue_backfill_processes_active_and_cooling_down_duplicates(
        self,
        list_candidates,
        pair_candidates,
        _history,
        _merge_decision,
        merge_issues_mock,
    ) -> None:
        left = {**_raja_juli_issue(issue_id=1), "status": "ACTIVE"}
        right = {**_raja_juli_issue(issue_id=2), "status": "COOLING_DOWN"}
        list_candidates.return_value = [left, right]
        pair_candidates.return_value = [(left, right)]

        result = merge_issue_backfill(IssueDetectionRunRequest(platform="instagram"))

        self.assertEqual(result.auto_merged, 1)
        merge_issues_mock.assert_called_once()

    @patch("app.features.issue_detection.service._issue_merge_backfill_candidate_pairs", return_value=[])
    @patch("app.features.issue_detection.service.list_issue_merge_backfill_candidates")
    def test_merge_issue_backfill_excludes_deleted_and_merged_candidates(
        self,
        list_candidates,
        pair_candidates,
    ) -> None:
        active = {**_raja_juli_issue(issue_id=1), "status": "ACTIVE"}
        deleted = {**_raja_juli_issue(issue_id=2), "status": "DELETED"}
        merged = {**_raja_juli_issue(issue_id=3), "status": "MERGED"}
        list_candidates.return_value = [active, deleted, merged]

        result = merge_issue_backfill(IssueDetectionRunRequest(platform="instagram"))

        self.assertEqual(result.processed_issues, 1)
        pair_candidates.assert_called_once()
        self.assertEqual([issue["id"] for issue in pair_candidates.call_args.args[0]], [1])

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service._issue_merge_decision", return_value=_merge_decision_payload("AUTO_MERGE"))
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    @patch("app.features.issue_detection.service._issue_merge_backfill_candidate_pairs")
    @patch("app.features.issue_detection.service.list_issue_merge_backfill_candidates")
    def test_merge_issue_backfill_deduplicates_reverse_pairs_in_same_run(
        self,
        list_candidates,
        pair_candidates,
        _history,
        merge_decision,
        merge_issues_mock,
    ) -> None:
        left = {**_raja_juli_issue(issue_id=1), "status": "ACTIVE"}
        right = {**_raja_juli_issue(issue_id=2), "status": "ACTIVE"}
        list_candidates.return_value = [left, right]
        pair_candidates.return_value = [(left, right), (right, left)]

        result = merge_issue_backfill(IssueDetectionRunRequest(platform="instagram"))

        self.assertEqual(result.candidate_pairs, 1)
        self.assertEqual(result.auto_merged, 1)
        merge_decision.assert_called_once()
        merge_issues_mock.assert_called_once()

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service._issue_merge_decision", return_value=_merge_decision_payload("AUTO_MERGE"))
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    @patch("app.features.issue_detection.service._issue_merge_backfill_candidate_pairs")
    @patch("app.features.issue_detection.service.list_issue_merge_backfill_candidates")
    def test_merge_issue_backfill_does_not_make_survivor_source_in_same_run(
        self,
        list_candidates,
        pair_candidates,
        _history,
        _merge_decision,
        merge_issues_mock,
    ) -> None:
        issue_a = {**_raja_juli_issue(issue_id=1), "status": "ACTIVE", "member_count": 4}
        issue_b = {**_raja_juli_issue(issue_id=2), "status": "ACTIVE", "member_count": 1}
        issue_c = {**_raja_juli_issue(issue_id=3), "status": "ACTIVE", "member_count": 8}
        list_candidates.return_value = [issue_a, issue_b, issue_c]
        pair_candidates.return_value = [(issue_a, issue_b), (issue_c, issue_a)]

        result = merge_issue_backfill(IssueDetectionRunRequest(platform="instagram"))

        self.assertEqual(result.auto_merged, 1)
        merge_issues_mock.assert_called_once()
        self.assertEqual(merge_issues_mock.call_args.kwargs["survivor_issue_id"], 1)
        self.assertEqual(merge_issues_mock.call_args.kwargs["source_issue_id"], 2)

    @patch("app.features.issue_detection.service.merge_issues")
    @patch("app.features.issue_detection.service.has_do_not_merge_history", return_value=False)
    @patch("app.features.issue_detection.service._issue_merge_backfill_candidate_pairs")
    @patch("app.features.issue_detection.service.list_issue_merge_backfill_candidates")
    @patch("app.features.issue_detection.service.list_merge_candidate_issues")
    def test_incremental_merge_and_backfill_use_same_issue_pair_decision_logic(
        self,
        list_incremental_candidates,
        list_backfill_candidates,
        pair_candidates,
        _history,
        merge_issues_mock,
    ) -> None:
        left = {
            **_earthquake_issue(
                34,
                issue_name="Gempa NTT dan penanganan darurat bencana",
                canonical_event_summary="BNPB menangani gempa M7,7 di NTT dan menyalurkan bantuan darurat.",
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "EARTHQUAKE_TSUNAMI",
            "event_type": "gempa bumi",
            "member_count": 4,
        }
        right = {
            **_earthquake_issue(
                101,
                issue_name="Gempa magnitudo 7,7 di NTT dan penanganannya",
                canonical_event_summary="Penanganan darurat BNPB untuk gempa magnitudo 7,7 di NTT terus berjalan.",
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "DISASTER_RESPONSE",
            "event_type": "penanganan darurat bencana",
            "member_count": 3,
        }
        list_incremental_candidates.return_value = [left, right]
        list_backfill_candidates.return_value = [left, right]
        pair_candidates.return_value = [(left, right)]

        incremental_merged = detect_and_merge_existing_issues()
        backfill_result = merge_issue_backfill(IssueDetectionRunRequest(platform="instagram"))

        self.assertEqual(incremental_merged, 1)
        self.assertEqual(backfill_result.auto_merged, 1)
        self.assertEqual(merge_issues_mock.call_count, 2)
        for call in merge_issues_mock.call_args_list:
            self.assertEqual(call.kwargs["survivor_issue_id"], 34)
            self.assertEqual(call.kwargs["source_issue_id"], 101)

    def test_coerce_datetime_utc_accepts_naive_and_aware(self) -> None:
        dt_module = __import__("datetime")
        naive = dt_module.datetime(2026, 7, 23, 10, 0, 0)
        aware = dt_module.datetime(2026, 7, 23, 10, 0, 0, tzinfo=dt_module.UTC)

        normalized_naive = _coerce_datetime_utc(naive)
        normalized_aware = _coerce_datetime_utc(aware)

        self.assertIsNotNone(normalized_naive)
        self.assertIsNotNone(normalized_aware)
        self.assertEqual(normalized_naive.tzinfo, dt_module.UTC)
        self.assertEqual(normalized_aware.tzinfo, dt_module.UTC)

    def test_score_cluster_members_only_assigns_relevant_members(self) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-1",
            primary_topic="LAW_CRIME",
            subtopic="GENERAL",
            members=[
                {"id": 1, "embedding": [1.0, 0.0], "cluster_probability": 0.9, "cluster_outlier_score": 0.1, "caption_clean": "Banjir Mampang 23 Juli 2026", "published_at": None},
                {"id": 2, "embedding": [0.8, 0.2], "cluster_probability": 0.8, "cluster_outlier_score": 0.2, "caption_clean": "Banjir Mampang 23 Juli 2026 meluas", "published_at": None},
                {"id": 3, "embedding": [0.1, 0.9], "cluster_probability": 0.7, "cluster_outlier_score": 0.4, "caption_clean": "Kecelakaan Siak 23 Juli 2026", "published_at": None},
            ],
            centroid=[1.0, 0.0],
            cohesion=0.8,
        )

        with patch("app.features.issue_detection.service.settings.issue_detection_new_issue_member_threshold", 0.82), patch(
            "app.features.issue_detection.service.settings.issue_detection_member_borderline_threshold", 0.6
        ):
            results = _score_cluster_members_against_issue(
                cluster,
                [1.0, 0.0],
                issue_metadata={
                    "issue_name": "Banjir Mampang",
                    "issue_scope": "SPECIFIC",
                    "is_valid_issue": True,
                    "is_single_event": True,
                    "event_type": "banjir",
                    "main_entity": "Mampang",
                    "location": "Mampang",
                    "event_date": "2026-07-23",
                    "canonical_event_summary": "Banjir Mampang pada 23 Juli 2026",
                },
            )

        self.assertEqual(results[0]["assignment_status"], "ASSIGNED")
        self.assertEqual(results[1]["assignment_status"], "LOW_CONFIDENCE")
        self.assertEqual(results[2]["assignment_status"], "PENDING")
        self.assertEqual(results[2]["event_consistency_status"], "PARTIAL")

    def test_score_cluster_members_assigns_unknown_consistency_when_similarity_passes_assignment_threshold(self) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-unknown",
            primary_topic="TECHNOLOGY",
            subtopic="GENERAL",
            members=[
                {
                    "id": 1,
                    "embedding": [1.0, 0.0],
                    "cluster_probability": 0.9,
                    "cluster_outlier_score": 0.1,
                    "caption_clean": "",
                    "published_at": None,
                    "main_entity": None,
                    "location": None,
                    "event_date": None,
                },
            ],
            centroid=[1.0, 0.0],
            cohesion=0.9,
        )

        with patch("app.features.issue_detection.service.settings.issue_detection_assignment_threshold", 0.82):
            results = _score_cluster_members_against_issue(
                cluster,
                [1.0, 0.0],
                issue_metadata={
                    "issue_name": "Pembaruan produk OpenAI",
                    "issue_scope": "SPECIFIC",
                    "is_valid_issue": True,
                    "is_single_event": True,
                    "event_type": "rilis produk",
                    "main_entity": None,
                    "location": None,
                    "event_date": None,
                    "canonical_event_summary": "OpenAI merilis pembaruan produk.",
                },
            )

        self.assertEqual(results[0]["event_consistency_status"], "UNKNOWN")
        self.assertEqual(results[0]["assignment_status"], "ASSIGNED")

    def test_score_cluster_members_assigns_related_update_with_shared_anchor(self) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-related",
            primary_topic="LAW_CRIME",
            subtopic="GENERAL",
            members=[
                {
                    "id": 1,
                    "embedding": [0.75, 0.25],
                    "cluster_probability": 0.9,
                    "cluster_outlier_score": 0.1,
                    "caption_clean": "Update penyelidikan kasus OpenAI di Jakarta.",
                    "published_at": None,
                    "main_entity": "OpenAI",
                    "location": "Jakarta",
                    "event_date": "2026-07-30",
                },
            ],
            centroid=[1.0, 0.0],
            cohesion=0.9,
        )

        with patch("app.features.issue_detection.service.settings.issue_detection_assignment_threshold", 0.82), patch(
            "app.features.issue_detection.service.settings.issue_detection_member_borderline_threshold", 0.72
        ):
            results = _score_cluster_members_against_issue(
                cluster,
                [1.0, 0.0],
                issue_metadata={
                    "issue_name": "Kasus OpenAI Jakarta",
                    "issue_scope": "ONGOING_CASE",
                    "is_valid_issue": True,
                    "is_single_event": False,
                    "event_type": "penyelidikan kasus",
                    "main_entity": "OpenAI",
                    "location": "Jakarta",
                    "event_date": "2026-07-23",
                    "canonical_event_summary": "Perkembangan penyelidikan kasus OpenAI di Jakarta.",
                },
            )

        self.assertEqual(results[0]["relation_type"], "RELATED_UPDATE")
        self.assertEqual(results[0]["assignment_status"], "ASSIGNED")

    def test_split_cluster_with_agglomerative_separates_bimodal_members(self) -> None:
        members = [
            {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "Banjir Siak", "author_username": "a"},
            {"id": 2, "embedding": [0.99, 0.01], "caption_clean": "Banjir Siak meluas", "author_username": "b"},
            {"id": 3, "embedding": [0.0, 1.0], "caption_clean": "Kecelakaan Mampang", "author_username": "c"},
            {"id": 4, "embedding": [0.01, 0.99], "caption_clean": "Kecelakaan Mampang terbaru", "author_username": "d"},
        ]

        with patch("app.features.issue_detection.service.settings.issue_detection_subcluster_distance_threshold", 0.05), patch(
            "app.features.issue_detection.service.settings.issue_detection_subcluster_min_contents", 2
        ):
            subclusters = _split_cluster_with_agglomerative(
                topic="LAW_CRIME",
                subtopic="GENERAL",
                label=0,
                members=members,
                window_start=__import__("datetime").datetime(2026, 7, 20, tzinfo=__import__("datetime").UTC),
                window_end=__import__("datetime").datetime(2026, 7, 24, tzinfo=__import__("datetime").UTC),
            )

        self.assertEqual(sorted(len(group) for group in subclusters), [2, 2])

    def test_refine_cluster_members_by_event_metadata_excludes_strong_conflict_only(self) -> None:
        members = [
            {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "OpenAI update layanan", "main_entity": "OpenAI", "location": "Jakarta", "event_date": "2026-07-23"},
            {"id": 2, "embedding": [0.99, 0.01], "caption_clean": "Update layanan OpenAI", "main_entity": "OpenAI", "location": "Jakarta Selatan", "event_date": "2026-07-24"},
            {"id": 3, "embedding": [0.98, 0.02], "caption_clean": "Perkembangan layanan", "main_entity": "OpenAI", "location": "Jakarta", "event_date": None},
            {"id": 4, "embedding": [0.97, 0.03], "caption_clean": "Info tambahan", "main_entity": None, "location": None, "event_date": None},
            {"id": 5, "embedding": [0.96, 0.04], "caption_clean": "Gangguan PLN Siak", "main_entity": "PLN", "location": "Siak", "event_date": "2026-07-23"},
        ]

        refined, excluded = _refine_cluster_members_by_event_metadata(members)

        self.assertEqual([item["id"] for item in refined], [1, 2, 3, 4])
        self.assertEqual([item["id"] for item in excluded], [5])

    def test_refine_cluster_members_by_event_metadata_keeps_embedding_cluster_when_refinement_too_small(self) -> None:
        members = [
            {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "OpenAI update layanan", "main_entity": "OpenAI", "location": "Jakarta", "event_date": "2026-07-23"},
            {"id": 2, "embedding": [0.99, 0.01], "caption_clean": "Gangguan PLN Siak", "main_entity": "PLN", "location": "Siak", "event_date": "2026-07-23"},
            {"id": 3, "embedding": [0.98, 0.02], "caption_clean": "Gangguan PLN Siak", "main_entity": "PLN", "location": "Siak", "event_date": "2026-07-23"},
        ]

        with patch("app.features.issue_detection.service.settings.issue_detection_cluster_min_contents", 3):
            refined, excluded = _refine_cluster_members_by_event_metadata(members)

        self.assertEqual([item["id"] for item in refined], [1, 2, 3])
        self.assertEqual(excluded, [])

    def test_representative_count_is_dynamic(self) -> None:
        self.assertEqual(_representative_count(5), 5)
        self.assertEqual(_representative_count(6), 5)
        self.assertEqual(_representative_count(15), 5)
        self.assertEqual(_representative_count(16), 7)

    def test_select_issue_metadata_representatives_uses_more_than_three_for_medium_cluster(self) -> None:
        members = [
            {"id": index, "embedding": [1.0, index / 100], "caption_clean": f"Caption informatif {index} tentang update kasus OpenAI di Jakarta.", "main_entity": "OpenAI", "location": "Jakarta", "event_date": "2026-07-23"}
            for index in range(1, 7)
        ]
        cluster = IssueCluster(
            cluster_id="cluster-representatives",
            primary_topic="TECHNOLOGY",
            subtopic="GENERAL",
            members=members,
            centroid=[1.0, 0.0],
            cohesion=0.9,
        )

        selected = _select_issue_metadata_representatives(cluster)

        self.assertEqual(len(selected), 5)

    def test_refine_candidate_clusters_splits_unrelated_legal_cases_to_pending_singletons(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "pembocoran operasi KPK terkait Raja Juli", "KPK", "Jakarta", "2026-08-09"),
                self._refinement_member(2, "korupsi kuota haji", "Yaqut", "Jakarta", "2026-08-09"),
                self._refinement_member(3, "korupsi proyek Tanjung Perak", "Pelindo", "Surabaya", "2026-08-09"),
                self._refinement_member(4, "putusan MK penghinaan presiden", "Mahkamah Konstitusi", "Jakarta", "2026-08-09"),
            ]
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service.settings.issue_refinement_similarity_high", 0.88
        ), patch("app.features.issue_detection.service.settings.issue_refinement_similarity_low", 0.72), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0], [0.0, -1.0]],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(refined, [])

    def test_refine_candidate_clusters_keeps_same_ongoing_case_with_connectivity(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "challenge Quran berhadiah miras", "The Sounds Project", "Jakarta", "2026-08-09"),
                self._refinement_member(2, "polisi mencari pelaku challenge Quran", "Polisi", "Jakarta", "2026-08-10"),
                self._refinement_member(3, "polisi menangkap pelaku challenge Quran", "Polres", "Jakarta", "2026-08-11"),
                self._refinement_member(4, "perkembangan penyelidikan challenge Quran", "Penyelenggara", "Jakarta", "2026-08-12"),
            ]
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service.settings.issue_refinement_similarity_high", 0.95
        ), patch("app.features.issue_detection.service.settings.issue_refinement_similarity_low", 0.70), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[
                [1.0, 0.0, 0.0],
                [0.8, 0.6, 0.0],
                [0.28, 0.96, 0.0],
                [0.55, 0.835, 0.0],
            ],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(len(refined), 1)
        self.assertEqual([item["id"] for item in refined[0].members], [1, 2, 3, 4])

    def test_refine_candidate_clusters_removes_false_bridge_by_medoid_purity(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "kasus alpha operasi hukum", "KPK", "Jakarta", "2026-08-09"),
                self._refinement_member(2, "kasus alpha penyelidikan", "KPK", "Jakarta", "2026-08-10"),
                self._refinement_member(3, "kasus alpha penindakan", "KPK", "Jakarta", "2026-08-11"),
                self._refinement_member(4, "agenda konservasi hutan", "Taman Nasional", "Aceh", "2026-08-11"),
            ]
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service.settings.issue_refinement_similarity_high", 0.90
        ), patch("app.features.issue_detection.service.settings.issue_refinement_similarity_low", 0.70), patch(
            "app.features.issue_detection.service.settings.issue_refinement_member_min_similarity", 0.70
        ), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[
                [1.0, 0.0],
                [0.8, 0.6],
                [0.28, 0.96],
                [-0.352, 0.936],
            ],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(len(refined), 1)
        self.assertEqual([item["id"] for item in refined[0].members], [1, 2, 3])

    def test_refine_candidate_clusters_removes_biodiversity_false_bridge_from_karhutla(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "sekolah diliburkan akibat dampak karhutla", "Istana", "Jakarta", "2026-08-09", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
                self._refinement_member(2, "Hari Konservasi Alam Nasional menampilkan satwa liar", "Taman Nasional Gunung Leuser", "Taman Nasional Gunung Leuser", "2026-08-09", topic="ENVIRONMENT_DISASTER", subtopic="CONSERVATION"),
                self._refinement_member(3, "pemadaman karhutla di berbagai wilayah", "Manggala Agni", "Kalimantan", "2026-08-09", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
                self._refinement_member(4, "relawan kecewa saat kebakaran hutan di TNGGP", "Relawan", "Taman Nasional Gunung Gede Pangrango", "2026-08-09", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
            ],
            topic="ENVIRONMENT_DISASTER",
            subtopic="FIRE_DISASTER",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service.settings.issue_refinement_similarity_high", 0.90
        ), patch("app.features.issue_detection.service.settings.issue_refinement_similarity_low", 0.70), patch(
            "app.features.issue_detection.service.settings.issue_refinement_member_min_similarity", 0.70
        ), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[
                [1.0, 0.0],
                [-0.05, 0.9987],
                [0.8, 0.6],
                [0.55, 0.835],
            ],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(refined, [])

    def test_refinement_anchor_specificity_keeps_short_acronym_anchor(self) -> None:
        members = [
            self._refinement_member(1, "operasi tangkap tangan KPK", "KPK", "Jakarta", "2026-08-09"),
            self._refinement_member(2, "penyidikan lanjutan KPK", "KPK", "Jakarta", "2026-08-10"),
        ]

        anchors = _refinement_shared_anchors(
            members[0],
            members[1],
            token_profile=_refinement_token_profile(members),
        )

        self.assertIn("entity", anchors)

    def test_refinement_anchor_specificity_demotes_cluster_common_event_token(self) -> None:
        members = [
            self._refinement_member(1, "kebakaran hutan di lereng gunung", "Pemadam", "Bogor", "2026-08-09"),
            self._refinement_member(2, "konservasi hutan bersama komunitas", "Komunitas", "Bandung", "2026-08-09"),
            self._refinement_member(3, "edukasi hutan untuk sekolah", "Sekolah", "Depok", "2026-08-09"),
        ]

        anchors = _refinement_shared_anchors(
            members[0],
            members[1],
            token_profile=_refinement_token_profile(members),
        )

        self.assertNotIn("event_context", anchors)

    def test_refine_candidate_clusters_does_not_group_by_topic_only(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "kebakaran gudang", "Pemadam", "Jakarta", "2026-08-09"),
                self._refinement_member(2, "banjir permukiman", "BPBD", "Bekasi", "2026-08-09"),
                self._refinement_member(3, "gempa wilayah timur", "BMKG", "Maluku", "2026-08-09"),
            ],
            topic="ENVIRONMENT_DISASTER",
            subtopic="NATURAL_DISASTER",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service.settings.issue_refinement_similarity_high", 0.88
        ), patch("app.features.issue_detection.service.settings.issue_refinement_similarity_low", 0.72), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(refined, [])

    def test_refine_candidate_clusters_keeps_same_case_with_different_entity(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "penyelidikan challenge Quran berhadiah miras", "Polisi", "Jakarta", "2026-08-09"),
                self._refinement_member(2, "penyelidikan challenge Quran berhadiah miras", "Penyelenggara", "Jakarta", "2026-08-09"),
                self._refinement_member(3, "penyelidikan challenge Quran berhadiah miras", "Pelaku", "Jakarta", "2026-08-09"),
            ]
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service.settings.issue_refinement_similarity_high", 0.88
        ), patch("app.features.issue_detection.service.settings.issue_refinement_similarity_low", 0.72), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0], [0.75, 0.6614], [0.76, 0.6499]],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(len(refined), 1)
        self.assertEqual([item["id"] for item in refined[0].members], [1, 2, 3])

    def test_refine_candidate_clusters_splits_imogiri_and_makassar_fire_even_with_high_similarity(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "kebakaran toko di Jalan Imogiri Timur", "Toko Dua Putra", "Jalan Imogiri Timur", "2026-08-13", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
                self._refinement_member(2, "kebakaran di Jalan Imogiri Timur", "", "Jalan Imogiri Timur", "2026-08-13", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
                self._refinement_member(3, "kebakaran di Citra Sudiang", "Kebakaran", "Makassar", "2026-08-13", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
                self._refinement_member(4, "Kebakaran di Citra Sudiang", "", "Makassar", "2026-08-13", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
                self._refinement_member(5, "Kebakaran toko", "Toko Dua Putra", "Jalan Imogiri Timur", "2026-08-13", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
            ],
            topic="ENVIRONMENT_DISASTER",
            subtopic="FIRE_DISASTER",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(5)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(len(refined), 1)
        self.assertEqual([item["id"] for item in refined[0].members], [1, 2, 5])

    def test_refine_candidate_clusters_rejects_karhutla_biodiversity_small_split(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "pemberian izin meliburkan sekolah akibat karhutla", "Istana Kepresidenan", "", "2026-08-12", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
                self._refinement_member(2, "persiapan Hari Konservasi Alam Nasional", "Taman Nasional Gunung Leuser", "Taman Nasional Gunung Leuser", "2026-08-12", topic="ENVIRONMENT_DISASTER", subtopic="BIODIVERSITY"),
                self._refinement_member(3, "pemadaman karhutla di Kalimantan", "Manggala Agni", "Kalimantan", "2026-08-12", topic="ENVIRONMENT_DISASTER", subtopic="FIRE_DISASTER"),
            ],
            topic="ENVIRONMENT_DISASTER",
            subtopic="FIRE_DISASTER",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(3)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(refined, [])

    def test_refine_candidate_clusters_removes_etf_emas_from_msci_review(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "review indeks Agustus 2026", "MSCI", "Indonesia", "2026-08-12", caption_clean="MSCI August 2026 Index Review dan rebalancing MSCI untuk bursa Indonesia.", topic="BUSINESS_ECONOMY", subtopic="CAPITAL_MARKET"),
                self._refinement_member(2, "Penegasan status Emerging Markets Indonesia", "MSCI", "", "2026-08-13", caption_clean="MSCI memastikan Indonesia tetap dalam kelompok Emerging Markets pada Annual Country Review 2026.", topic="BUSINESS_ECONOMY", subtopic="CAPITAL_MARKET"),
                self._refinement_member(3, "Perubahan konstituen indeks saham", "MSCI", "", "2026-08-13", caption_clean="MSCI Global Standard Indexes mengubah konstituen CPIN dan GOTO pada August Review.", topic="BUSINESS_ECONOMY", subtopic="CAPITAL_MARKET"),
                self._refinement_member(4, "Penggantian konstituen indeks", "MSCI", "", "2026-08-12", caption_clean="MSCI mengeluarkan GOTO dan CPIN dari MSCI Global Standard Index hasil August Review.", topic="BUSINESS_ECONOMY", subtopic="CAPITAL_MARKET"),
                self._refinement_member(5, "penguatan IHSG setelah MSCI pertahankan klasifikasi Emerging Markets", "IHSG", "", "2026-08-13", caption_clean="IHSG menguat setelah MSCI pertahankan pasar modal Indonesia sebagai Emerging Markets.", topic="BUSINESS_ECONOMY", subtopic="CAPITAL_MARKET"),
                self._refinement_member(6, "peluncuran di Bursa Efek Indonesia", "ETF Emas", "Indonesia", "2026-08-10", caption_clean="ETF Emas resmi diluncurkan di Bursa Efek Indonesia bersama Pegadaian dan EGR.", topic="BUSINESS_ECONOMY", subtopic="INVESTMENT"),
            ],
            topic="BUSINESS_ECONOMY",
            subtopic="CAPITAL_MARKET",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(6)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(len(refined), 1)
        self.assertEqual([item["id"] for item in refined[0].members], [1, 2, 3, 4, 5])

    def test_refine_candidate_clusters_rejects_unrelated_finance_policy_items(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "klarifikasi pajak kontrakan", "Purbaya Yudhi Sadewa", "Indonesia", "2026-08-12", caption_clean="Purbaya Yudhi Sadewa memastikan tidak ada kebijakan khusus mengejar pajak kontrakan.", topic="BUSINESS_ECONOMY", subtopic="TAXATION"),
                self._refinement_member(2, "pembagian dividen Danantara", "Purbaya Yudhi Sadewa", "Indonesia", "2026-08-12", caption_clean="Purbaya bicara dividen Danantara sebagian masuk APBN untuk mengurangi utang pemerintah.", topic="BUSINESS_ECONOMY", subtopic="FINTECH_PAYMENT"),
                self._refinement_member(3, "minat menjadi pemegang saham BEI", "Danantara Indonesia", "Jakarta", "2026-08-12", caption_clean="Danantara melalui DIM berminat menjadi pemegang saham Bursa Efek Indonesia.", topic="BUSINESS_ECONOMY", subtopic="CAPITAL_MARKET"),
            ],
            topic="BUSINESS_ECONOMY",
            subtopic="CAPITAL_MARKET",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(3)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(refined, [])

    def test_refine_candidate_clusters_keeps_lrt_and_removes_transport_laut(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "rencana perluasan LRT Jakarta", "Pramono Anung", "Jakarta", "2026-08-13", caption_clean="Rute LRT Jakarta Velodrome-Manggarai dan Manggarai-Dukuh Atas akan diperluas.", topic="PUBLIC_SERVICE", subtopic="INFRASTRUCTURE_PROJECT"),
                self._refinement_member(2, "pembangunan LRT Kelapa Gading-Manggarai", "Pramono Anung", "Jakarta", "2026-08-13", caption_clean="Pembangunan LRT Jakarta rute Kelapa Gading-Manggarai mencapai 97,99 persen.", topic="PUBLIC_SERVICE", subtopic="INFRASTRUCTURE_PROJECT"),
                self._refinement_member(3, "preview stasiun sebelum diresmikan", "Stasiun LRT Manggarai", "Manggarai, Jakarta", "2026-08-13", caption_clean="Stasiun LRT Manggarai segera diresmikan dan terkait perluasan rute LRT Jakarta.", topic="PUBLIC_SERVICE", subtopic="PUBLIC_TRANSPORT"),
                self._refinement_member(4, "pengalihan transportasi laut ke TransJakarta", "Gubernur Pramono Anung", "Kepulauan Seribu, Jakarta", "2026-08-13", caption_clean="Transportasi laut Kepulauan Seribu dialihkan kepada PT Transportasi Jakarta mulai 2027.", topic="PUBLIC_SERVICE", subtopic="PUBLIC_TRANSPORT"),
            ],
            topic="PUBLIC_SERVICE",
            subtopic="PUBLIC_TRANSPORT",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(4)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(len(refined), 1)
        self.assertEqual([item["id"] for item in refined[0].members], [1, 2, 3])

    def test_refine_candidate_clusters_rejects_mixed_transport_incidents(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "tabrakan moge dan fazzio", "", "Ring road selatan, Singosaren", "2026-08-12", caption_clean="Kecelakaan moge dan fazzio di Jalan ring road selatan Singosaren.", topic="PUBLIC_SERVICE", subtopic="TRAFFIC"),
                self._refinement_member(2, "anak SD tidur berdiri di KRL", "", "KRL Tanah Abang-Rangkasbitung", "2026-08-12", caption_clean="Anak SD tidur sambil berdiri di KRL Tanah Abang Rangkasbitung.", topic="PUBLIC_SERVICE", subtopic="PUBLIC_TRANSPORT"),
                self._refinement_member(3, "penumpang Transjakarta berjalan kaki akibat bus mogok", "", "Koridor 13 Jakarta", "2026-08-12", caption_clean="Penumpang Transjakarta berjalan kaki karena bus mogok di koridor 13.", topic="PUBLIC_SERVICE", subtopic="PUBLIC_TRANSPORT"),
                self._refinement_member(4, "fenomena phantom traffic", "", "", "2026-08-12", caption_clean="Fenomena phantom traffic membuat kemacetan tanpa penyebab jelas.", topic="PUBLIC_SERVICE", subtopic="TRAFFIC"),
                self._refinement_member(5, "Kecelakaan Toyota Innova dan mobil bak", "", "Jalan Solo, Yogyakarta", "2026-08-13", caption_clean="Kecelakaan melibatkan Toyota Innova dan mobil bak pickup di Jalan Solo.", topic="PUBLIC_SERVICE", subtopic="TRAFFIC"),
                self._refinement_member(6, "Kecelakaan adu banteng truk dan minibus", "", "Jalan Bogem", "2026-08-13", caption_clean="Kecelakaan adu banteng truk dan minibus di Jalan Bogem.", topic="PUBLIC_SERVICE", subtopic="TRAFFIC"),
                self._refinement_member(7, "insiden tabrakan pickup dan Innova", "", "", "2026-08-13", caption_clean="Insiden mobil pick up dan inova dengan sepeda motor.", topic="PUBLIC_SERVICE", subtopic="TRAFFIC"),
                self._refinement_member(8, "kecelakaan lalu lintas", "", "Pasar Ngijon, Moyudan, Sleman", "2026-08-13", caption_clean="Kecelakaan sepeda motor di timur Pasar Ngijon Moyudan Sleman.", topic="PUBLIC_SERVICE", subtopic="TRAFFIC"),
            ],
            topic="PUBLIC_SERVICE",
            subtopic="TRAFFIC",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(8)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(refined, [])

    def test_refine_candidate_clusters_removes_yaqut_from_raja_juli_case(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "pembocoran informasi pemantauan KPK", "Kepolisian", "", "2026-08-12", caption_clean="Polisi diduga membocorkan pemantauan KPK terhadap amplop Bupati Kuantan Singingi kepada Raja Juli Antoni.", topic="LAW_CRIME", subtopic="CORRUPTION"),
                self._refinement_member(2, "bantahan terima uang dalam kasus korupsi kuota haji", "Yaqut Cholil Qoumas", "", "2026-08-12", caption_clean="Yaqut membantah menerima uang dalam dugaan korupsi pengelolaan kuota haji.", topic="LAW_CRIME", subtopic="CORRUPTION"),
                self._refinement_member(3, "penelusuran uang SGD dalam amplop", "KPK", "Kuansing", "2026-08-13", caption_clean="KPK menelusuri uang SGD dalam amplop Bupati Kuansing terkait Menteri Kehutanan Raja Juli Antoni.", topic="LAW_CRIME", subtopic="CORRUPTION"),
                self._refinement_member(4, "dugaan suap pelepasan hutan", "Raja Juli Antoni", "Kuantan Singingi", "2026-08-13", caption_clean="Motif pemberian amplop untuk Raja Juli Antoni diduga terkait pelepasan kawasan hutan dan penyelidikan KPK.", topic="LAW_CRIME", subtopic="CORRUPTION"),
                self._refinement_member(5, "dugaan amplop berwarna", "Raja Juli Antoni", "Jakarta", "2026-08-13", caption_clean="Misteri amplop untuk Raja Juli Antoni dari Bupati Kuantan Singingi menjadi materi penyelidikan KPK.", topic="LAW_CRIME", subtopic="CORRUPTION"),
            ],
            topic="LAW_CRIME",
            subtopic="CORRUPTION",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(5)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(len(refined), 1)
        self.assertEqual([item["id"] for item in refined[0].members], [1, 3, 4, 5])

    def test_refine_candidate_clusters_keeps_bnn_bos_gendut_case(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "penangkapan buronan narkoba", "BNN", "Kampung Bahari", "2026-08-13", caption_clean="BNN menangkap MR alias Bos Gendut buronan narkoba di Kampung Bahari.", topic="LAW_CRIME", subtopic="DRUG_CRIME"),
                self._refinement_member(2, "penggerebekan Bos Gendut", "BNN", "Kampung Bahari, Jakarta Utara", "2026-08-13", caption_clean="BNN menggerebek gembong narkoba MR alias Bos Gendut di Kampung Bahari.", topic="LAW_CRIME", subtopic="DRUG_CRIME"),
                self._refinement_member(3, "penangkapan Bos Gendut", "BNN", "Mangga Besar, Jakarta Barat", "2026-08-12", caption_clean="BNN menangkap MR gembong narkoba Bos Gendut dan melakukan pengembangan Kampung Bahari.", topic="LAW_CRIME", subtopic="DRUG_CRIME"),
            ],
            topic="LAW_CRIME",
            subtopic="DRUG_CRIME",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(3)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(len(refined), 1)
        self.assertEqual([item["id"] for item in refined[0].members], [1, 2, 3])

    def test_refine_candidate_clusters_rejects_sutrimo_and_tio_small_split(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "ekshumasi jenazah forensik", "Sutrimo", "Desa Wlahar, Kecamatan Wangon, Kabupaten Banyumas", "2026-08-12", caption_clean="Ekshumasi makam jenazah Sutrimo untuk pembuktian medis dugaan pembunuhan berencana.", topic="LAW_CRIME", subtopic="VIOLENT_CRIME"),
                self._refinement_member(2, "kematian orang terkait perkara hukum", "Febrie Adriansson, Sutrimo", "", "2026-08-12", caption_clean="Keluarga Febrie menyampaikan duka atas meninggalnya Sutrimo dan berharap ekshumasi mengungkap penyebab kematian.", topic="LAW_CRIME", subtopic="LEGAL_REGULATION"),
                self._refinement_member(3, "kasus dugaan permintaan aborsi", "Tio Ferdian Rahmana", "Wonogiri", "2026-08-13", caption_clean="Tio Ferdian Rahmana menyebut kasus dugaan permintaan aborsi berakhir damai.", topic="LAW_CRIME", subtopic="GENERAL"),
            ],
            topic="LAW_CRIME",
            subtopic="LEGAL_REGULATION",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(3)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(refined, [])

    def test_refine_candidate_clusters_rejects_hut_ri_sidang_mpr_mix_below_min_size(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "tidak hadir upacara HUT RI", "SBY", "Jakarta", "2026-08-17", caption_clean="SBY tidak menghadiri upacara HUT RI di Istana karena pemeriksaan kesehatan.", topic="POLITICS_GOVERNMENT", subtopic="POLITICAL_FIGURE"),
                self._refinement_member(2, "penyesuaian pemutaran lagu Sidang Tahunan MPR 2026", "Sekretariat Jenderal MPR-DPR-DPD RI", "Kompleks Parlemen Senayan, Jakarta", "2026-08-12", caption_clean="Sekretariat Jenderal MPR-DPR-DPD menyesuaikan pemutaran lagu Sidang Tahunan MPR 2026.", topic="POLITICS_GOVERNMENT", subtopic="GOVERNMENT_ADMINISTRATION"),
                self._refinement_member(3, "penambahan kapasitas undangan upacara HUT ke-81 RI", "Istana Kepresidenan", "Jakarta", "2026-08-17", caption_clean="Istana menambah kapasitas undangan upacara HUT ke-81 RI pada 17 Agustus 2026.", topic="POLITICS_GOVERNMENT", subtopic="GOVERNMENT_ADMINISTRATION"),
            ],
            topic="POLITICS_GOVERNMENT",
            subtopic="GOVERNMENT_ADMINISTRATION",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(3)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(refined, [])

    def test_refine_candidate_clusters_rejects_mixed_prabowo_public_service_items(self) -> None:
        cluster = self._refinement_cluster(
            [
                self._refinement_member(1, "analisis pidato presiden", "", "", "2026-08-12", caption_clean="Pidato seorang presiden mencerminkan sikap resmi pemerintah.", topic="PUBLIC_SERVICE", subtopic="POLITICAL_FIGURE"),
                self._refinement_member(2, "peresmian jembatan dan sumber air bersih TNI-Polri", "Prabowo Subianto", "Jakarta", "2026-08-13", caption_clean="Prabowo meresmikan jembatan dan sumber air bersih yang dibangun TNI dan Polri.", topic="PUBLIC_SERVICE", subtopic="PUBLIC_SERVICE"),
                self._refinement_member(3, "peresmian jembatan dan sumber air bersih TNI-Polri", "Prabowo Subianto", "Lebak, Banten", "2026-08-13", caption_clean="Presiden Prabowo meresmikan jembatan TNI Polri dan sumber air bersih di Lebak.", topic="PUBLIC_SERVICE", subtopic="PUBLIC_SERVICE"),
                self._refinement_member(4, "insentif konversi kendaraan listrik", "BPI Danantara", "Bekasi, Jawa Barat", "2026-08-13", caption_clean="Prabowo melalui BPI Danantara menyiapkan insentif konversi kendaraan bermotor bensin ke listrik.", topic="PUBLIC_SERVICE", subtopic="PUBLIC_POLICY"),
                self._refinement_member(5, "rencana Perpres ekosistem transportasi digital", "Kementerian UMKM", "", "2026-08-13", caption_clean="Kementerian UMKM membahas Perpres ekosistem transportasi digital dan status ojol.", topic="PUBLIC_SERVICE", subtopic="REGULATION"),
                self._refinement_member(6, "penerapan skema insentif motor listrik", "Presiden Prabowo Subianto", "Cikarang, Bekasi", "2026-08-13", caption_clean="Presiden Prabowo menyiapkan skema insentif motor listrik dan tukar tambah motor bensin.", topic="PUBLIC_SERVICE", subtopic="PUBLIC_POLICY"),
            ],
            topic="PUBLIC_SERVICE",
            subtopic="PUBLIC_SERVICE",
        )

        with patch("app.features.issue_detection.service.settings.issue_refinement_min_group_size", 3), patch(
            "app.features.issue_detection.service._encode_texts",
            return_value=[[1.0, 0.0] for _ in range(6)],
        ):
            refined = _refine_candidate_clusters([cluster])

        self.assertEqual(refined, [])

    def _refinement_member(
        self,
        content_id: int,
        main_event: str,
        main_entity: str,
        location: str,
        event_date: str,
        *,
        topic: str = "LAW_CRIME",
        subtopic: str = "CORRUPTION",
        caption_clean: str | None = None,
    ) -> dict[str, object]:
        return {
            "id": content_id,
            "caption_clean": caption_clean or main_event,
            "embedding": [1.0, 0.0],
            "primary_topic": topic,
            "subtopic": subtopic,
            "main_event": main_event,
            "main_entity": main_entity,
            "location": location,
            "event_date": event_date,
        }

    def _refinement_cluster(
        self,
        members: list[dict[str, object]],
        *,
        topic: str = "LAW_CRIME",
        subtopic: str = "CORRUPTION",
    ) -> IssueCluster:
        dt = __import__("datetime")
        return IssueCluster(
            cluster_id=f"coarse-{topic}",
            primary_topic=topic,
            subtopic=subtopic,
            members=members,
            centroid=[1.0, 0.0],
            cohesion=0.9,
            window_start=dt.datetime(2026, 8, 9, tzinfo=dt.UTC),
            window_end=dt.datetime(2026, 8, 16, tzinfo=dt.UTC),
        )


class IssueDetectionRepositoryTests(unittest.TestCase):
    def test_refresh_issue_metadata_uses_assignment_diagnostics_for_trusted_centroid(self) -> None:
        cursor = MagicMock()
        cursor.fetchall.return_value = [
            (
                datetime(2026, 8, 28, 10, 0, tzinfo=UTC),
                datetime(2026, 8, 28, 9, 0, tzinfo=UTC),
                [1.0, 0.0],
                "PLN",
                "Jakarta",
                None,
                0.91,
                "CONSISTENT",
                "CORE_EVENT",
            ),
            (
                datetime(2026, 8, 28, 11, 0, tzinfo=UTC),
                datetime(2026, 8, 28, 10, 30, tzinfo=UTC),
                [0.0, 1.0],
                "PLN",
                "Jakarta",
                None,
                None,
                "UNKNOWN",
                "CORE_EVENT",
            ),
            (
                datetime(2026, 8, 28, 12, 0, tzinfo=UTC),
                datetime(2026, 8, 28, 11, 30, tzinfo=UTC),
                [0.0, 9.0],
                "PLN",
                "Jakarta",
                None,
                0.40,
                "CONSISTENT",
                "CORE_EVENT",
            ),
            (
                datetime(2026, 8, 28, 13, 0, tzinfo=UTC),
                datetime(2026, 8, 28, 12, 30, tzinfo=UTC),
                [9.0, 0.0],
                "PLN",
                "Jakarta",
                None,
                0.99,
                "CONSISTENT",
                "RELATED_UPDATE",
            ),
        ]

        with patch("app.repositories.issue_detection_repository.settings.issue_detection_assignment_threshold", 0.80):
            _refresh_issue_metadata_in_cursor(
                cursor,
                issue_id=42,
                assignment_version="issue-assignment-v1",
                canonical_embedding=None,
            )

        select_query, select_params = cursor.execute.call_args_list[0].args
        normalized_select = " ".join(select_query.lower().split())
        self.assertIn("ass.similarity", normalized_select)
        self.assertIn("ass.event_consistency_status", normalized_select)
        self.assertIn("ass.relation_type", normalized_select)
        self.assertEqual(
            select_params,
            (
                settings.issue_detection_embedding_model,
                settings.issue_detection_embedding_version,
                42,
                "issue-assignment-v1",
            ),
        )

        update_query, update_params = cursor.execute.call_args_list[1].args
        normalized_update = " ".join(update_query.lower().split())
        self.assertIn("centroid_embedding = %s", normalized_update)
        self.assertEqual(update_params[0], 4)
        self.assertEqual(update_params[1], 4)
        self.assertEqual(update_params[-2], [0.5, 0.5])
        self.assertEqual(update_params[-1], 42)

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_has_do_not_merge_history_uses_unordered_issue_pair(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (True,)

        result = has_do_not_merge_history(left_issue_id=10, right_issue_id=20)

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertTrue(result)
        self.assertIn("decision = 'do_not_merge'", normalized)
        self.assertIn("least(survivor_issue_id, source_issue_id) = least(%s, %s)", normalized)
        self.assertIn("greatest(survivor_issue_id, source_issue_id) = greatest(%s, %s)", normalized)
        self.assertEqual(params, (10, 20, 10, 20))

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_list_active_issues_includes_cooling_down_candidates(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = []

        issues = list_active_issues(primary_topic="LAW_CRIME", window_days=7)

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertEqual(issues, [])
        self.assertIn("status in ('active', 'cooling_down')", normalized)
        self.assertNotIn("'closed'", normalized)
        self.assertIn("primary_topic = %s", normalized)
        self.assertNotIn("%s is not null", normalized)
        self.assertEqual(params, ("7 days", "LAW_CRIME"))

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_list_active_issues_omits_nullable_topic_placeholder_for_cross_topic_lookup(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = []

        issues = list_active_issues(
            primary_topic=None,
            window_days=7,
            platform="instagram",
            assignment_version="issue-assignment-v1",
            limit=800,
        )

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertEqual(issues, [])
        self.assertNotIn("primary_topic = %s", normalized)
        self.assertNotIn("%s is not null", normalized)
        self.assertIn("ass.assignment_version = %s", normalized)
        self.assertIn("c.platform = %s", normalized)
        self.assertIn("limit %s", normalized)
        self.assertEqual(params, ("7 days", "issue-assignment-v1", "instagram", 800))

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_list_active_issues_keeps_params_aligned_when_all_filters_have_values(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = []

        issues = list_active_issues(
            primary_topic="LAW_CRIME",
            window_days=7,
            platform="instagram",
            assignment_version="issue-assignment-v1",
            limit=50,
        )

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertEqual(issues, [])
        self.assertIn("primary_topic = %s", normalized)
        self.assertIn("ass.assignment_version = %s", normalized)
        self.assertIn("c.platform = %s", normalized)
        self.assertIn("limit %s", normalized)
        self.assertEqual(params, ("7 days", "LAW_CRIME", "issue-assignment-v1", "instagram", 50))

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_apply_issue_assignment_results_guards_existing_assignment_without_force(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        cursor.rowcount = 0
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        result = apply_issue_assignment_results(
            issue_id=20,
            cluster_id="cluster-new",
            assignment_version="issue-assignment-v1",
            results=[
                {
                    "id": 101,
                    "assignment_status": "ASSIGNED",
                    "similarity": 0.99,
                    "similarity_source": "EXISTING_ISSUE_CENTROID",
                    "event_consistency_status": "CONSISTENT",
                    "event_consistency_reasons": [],
                    "relation_type": "CORE_EVENT",
                    "shared_case_anchors": ["location", "event_type"],
                    "assignment_reason": "cluster_reused_existing_issue",
                    "cluster_probability": None,
                    "cluster_outlier_score": None,
                }
            ],
            force_reprocess=False,
        )

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertEqual(result, {"assigned": 0, "low_confidence": 0, "pending": 0})
        self.assertIn("or issue_id is null", normalized)
        self.assertIn("or issue_id = %s", normalized)
        self.assertIn("or assignment_status <> 'assigned'", normalized)
        self.assertEqual(params[-2:], (False, 20))
        connection.commit.assert_called_once()

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_list_merge_candidate_issues_excludes_closed_from_normal_candidates(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = []

        issues = list_merge_candidate_issues(window_days=90, limit=20)

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertEqual(issues, [])
        self.assertIn("status in ('active', 'cooling_down')", normalized)
        self.assertNotIn("'closed'", normalized)
        self.assertEqual(params, ("90 days", 20))

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_list_issue_merge_backfill_candidates_filters_status_platform_and_closed_window(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = []

        issues = list_issue_merge_backfill_candidates(
            platform="instagram",
            assignment_version="issue-assignment-v1",
            lookback_days=14,
            include_recent_closed=True,
            limit=10,
        )

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertEqual(issues, [])
        self.assertIn("si.status in ('active', 'cooling_down')", normalized)
        self.assertIn("si.status = 'closed'", normalized)
        self.assertIn("c.platform = %s", normalized)
        self.assertIn("ass.assignment_version = %s", normalized)
        self.assertNotIn("'merged'", normalized)
        self.assertNotIn("'deleted'", normalized)
        self.assertEqual(params, ("14 days", True, "14 days", "instagram", "issue-assignment-v1", 10))

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_list_issue_merge_history_filters_platform_and_maps_rows(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = [
            (
                99,
                1,
                "Pengukuhan Paskibraka 2026 oleh Wapres Gibran",
                "ACTIVE",
                2,
                "Paskibraka dikukuhkan Gibran",
                "MERGED",
                "AUTO_MERGE",
                0.91,
                ["entity", "event_context"],
                [],
                "auto_merge_by_embedding_and_metadata",
                "2026-08-18T10:00:00+07:00",
            )
        ]

        rows = list_issue_merge_history(
            platform="instagram",
            assignment_version="issue-assignment-v1",
            limit=20,
        )

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertIn("from social_issue_merge_history h", normalized)
        self.assertIn("ass.issue_id = h.survivor_issue_id", normalized)
        self.assertIn("c.platform = %s", normalized)
        self.assertEqual(params, ("issue-assignment-v1", "instagram", 20))
        self.assertEqual(rows[0]["id"], 99)
        self.assertEqual(rows[0]["decision"], "AUTO_MERGE")
        self.assertEqual(rows[0]["source_issue_status"], "MERGED")
        self.assertEqual(rows[0]["shared_case_anchors"], ["entity", "event_context"])

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_merge_issues_records_social_issue_merge_history(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = []

        merge_issues(
            survivor_issue_id=1,
            source_issue_id=2,
            assignment_version="issue-assignment-v1",
            merge_score=0.91,
            shared_case_anchors=["entity"],
            conflict_reasons=[],
            reason="auto_merge_by_embedding_and_metadata",
        )

        executed_queries = [" ".join(call.args[0].lower().split()) for call in cursor.execute.call_args_list]
        self.assertTrue(any("insert into social_issue_merge_history" in query for query in executed_queries))
        self.assertTrue(any("decision, merge_score" in query for query in executed_queries))
        connection.commit.assert_called_once()

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_list_recent_closed_issues_uses_reopen_window(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = []

        issues = list_recent_closed_issues(primary_topic="LAW_CRIME", window_days=14)

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertEqual(issues, [])
        self.assertIn("status = 'closed'", normalized)
        self.assertIn("last_seen_at >= now() - %s::interval", normalized)
        self.assertEqual(params, ("LAW_CRIME", "14 days"))

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_reopen_closed_issue_only_reopens_closed_status(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        reopen_closed_issue(issue_id=42, reason="reopen_closed_issue_by_strong_cluster_match")

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertIn("set status = 'active'", normalized)
        self.assertIn("where id = %s and status = 'closed'", normalized)
        self.assertEqual(params, (42,))
        connection.commit.assert_called_once()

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
        self.assertIn("order by coalesce(c.published_at, c.created_at) desc, c.id desc", normalized)
        self.assertIn("for update of c skip locked", normalized)
        self.assertEqual(params[0], "intfloat/multilingual-e5-small")
        self.assertEqual(params[1], "issue-embedding-v1")
        self.assertEqual(params[2], "issue-assignment-v1")
        self.assertEqual(params[3], PROCESSING_STALE_INTERVAL)
        self.assertEqual(params[4], "instagram")
        self.assertEqual(params[5], 8)
        self.assertEqual(candidates[0]["id"], 101)
        connection.commit.assert_called_once()

    @patch("app.repositories.issue_detection_repository._ensure_pending_assignments_for_completed_embeddings")
    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_list_cluster_candidates_includes_retryable_low_confidence(self, db_connection, ensure_pending) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = [
            (101, [1.0, 0.0], "caption", "LAW_CRIME", "GENERAL", None, None, None, None, None, "user", "LOW_CONFIDENCE", 2)
        ]

        with patch("app.repositories.issue_detection_repository.settings.issue_detection_low_confidence_cluster_retry_limit", 3):
            candidates = list_cluster_candidates(
                platform="instagram",
                embedding_model="intfloat/multilingual-e5-small",
                embedding_version="issue-embedding-v1",
                assignment_version="issue-assignment-v1",
                backfill_days=7,
            )

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertIn("ass.assignment_status = 'pending'", normalized)
        self.assertIn("ass.assignment_status = 'low_confidence'", normalized)
        self.assertIn("ass.cluster_retry_count < %s", normalized)
        self.assertEqual(params[0], "issue-assignment-v1")
        self.assertEqual(params[1], "instagram")
        self.assertEqual(params[2], "intfloat/multilingual-e5-small")
        self.assertEqual(params[3], "issue-embedding-v1")
        self.assertEqual(params[4], 3)
        self.assertEqual(params[5], "7 days")
        self.assertEqual(candidates[0]["assignment_status"], "LOW_CONFIDENCE")
        self.assertEqual(candidates[0]["cluster_retry_count"], 2)
        ensure_pending.assert_called_once()

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_clear_pending_cluster_members_resets_only_unassigned_retryable_clusters(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        cursor.rowcount = 4
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        cleared = clear_pending_cluster_members(
            platform="instagram",
            embedding_model="intfloat/multilingual-e5-small",
            embedding_version="issue-embedding-v1",
            assignment_version="issue-assignment-v1",
            content_ids=[101, 102],
        )

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertIn("set cluster_id = null", normalized)
        self.assertIn("cluster_probability = null", normalized)
        self.assertIn("cluster_outlier_score = null", normalized)
        self.assertIn("ass.issue_id is null", normalized)
        self.assertIn("ass.cluster_id is not null", normalized)
        self.assertIn("ass.assignment_status = 'pending'", normalized)
        self.assertIn("ass.assignment_status = 'low_confidence'", normalized)
        self.assertIn("ass.social_content_id = any(%s)", normalized)
        self.assertEqual(params[0], "instagram")
        self.assertEqual(params[1], "intfloat/multilingual-e5-small")
        self.assertEqual(params[2], "issue-embedding-v1")
        self.assertEqual(params[3], "issue-assignment-v1")
        self.assertEqual(params[5], [101, 102])
        self.assertEqual(cleared, 4)
        connection.commit.assert_called_once()

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_clear_pending_cluster_members_can_scope_reset_by_window(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        cursor.rowcount = 2
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        cleared = clear_pending_cluster_members(
            platform="instagram",
            embedding_model="intfloat/multilingual-e5-small",
            embedding_version="issue-embedding-v1",
            assignment_version="issue-assignment-v1",
            backfill_days=7,
        )

        query, params = cursor.execute.call_args.args
        normalized = " ".join(query.lower().split())
        self.assertIn("coalesce(c.published_at, c.created_at) >= now() - %s::interval", normalized)
        self.assertEqual(params[5], "7 days")
        self.assertEqual(cleared, 2)
        connection.commit.assert_called_once()

    @patch("app.repositories.issue_detection_repository.db_connection")
    def test_delete_social_issue_soft_deletes_issue_and_releases_assignments(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (42,)
        cursor.rowcount = 5

        result = delete_social_issue(
            issue_id=42,
            platform="instagram",
            assignment_version="issue-assignment-v1",
        )

        executed_queries = [" ".join(call.args[0].lower().split()) for call in cursor.execute.call_args_list]
        self.assertIn("si.status <> 'deleted'", executed_queries[0])
        self.assertIn("set assignment_status = 'pending'", executed_queries[1])
        self.assertIn("issue_id = null", executed_queries[1])
        self.assertIn("set status = 'deleted'", executed_queries[2])
        self.assertEqual(result["status"], "DELETED")
        self.assertEqual(result["released_content_count"], 5)
        connection.commit.assert_called_once()


class IssueDetectionServiceTests(unittest.TestCase):
    @patch("app.features.issue_detection.service.create_issue")
    @patch("app.features.issue_detection.service.reopen_closed_issue")
    @patch("app.features.issue_detection.service.refresh_issue_metadata")
    @patch("app.features.issue_detection.service.apply_issue_assignment_results", return_value={"assigned": 3, "low_confidence": 0, "pending": 0})
    @patch("app.features.issue_detection.service.list_recent_closed_issues")
    @patch("app.features.issue_detection.service.list_active_issues", return_value=[])
    @patch("app.features.issue_detection.service._encode_texts", return_value=[[1.0, 0.0]])
    @patch("app.features.issue_detection.service._generate_issue_metadata_with_retries")
    def test_generate_cluster_reopens_recent_closed_issue(
        self,
        generate_metadata,
        _encode,
        _active_issues,
        recent_closed_issues,
        apply_results,
        refresh_metadata,
        reopen_issue,
        create_issue_mock,
    ) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-raja-juli",
            primary_topic="LAW_CRIME",
            subtopic="CORRUPTION",
            members=[
                {
                    "id": 1,
                    "caption_clean": "Amplop HPT Kuantan Singingi Raja Juli.",
                    "embedding": [1.0, 0.0],
                    "subtopic": "CORRUPTION",
                    "main_entity": "Raja Juli Antoni",
                    "location": "Kuantan Singingi",
                    "event_date": "2026-08-13",
                },
                {
                    "id": 2,
                    "caption_clean": "KPK telusuri HPT Kuantan Singingi.",
                    "embedding": [1.0, 0.0],
                    "subtopic": "CORRUPTION",
                    "main_entity": "Raja Juli Antoni",
                    "location": "Kuantan Singingi",
                    "event_date": "2026-08-13",
                },
                {
                    "id": 3,
                    "caption_clean": "Kasus HPT Raja Juli berlanjut.",
                    "embedding": [1.0, 0.0],
                    "subtopic": "CORRUPTION",
                    "main_entity": "Raja Juli Antoni",
                    "location": "Kuantan Singingi",
                    "event_date": "2026-08-13",
                },
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        generate_metadata.return_value = {
            "issue_name": "Dugaan suap HPT Raja Juli Antoni",
            "issue_scope": "ONGOING_CASE",
            "is_valid_issue": True,
            "is_single_event": True,
            "event_type": "dugaan suap pelepasan kawasan hutan HPT",
            "main_entity": "Raja Juli Antoni",
            "location": "Kuantan Singingi",
            "event_date": "2026-08-13",
            "canonical_event_summary": (
                "Dugaan suap pelepasan kawasan hutan HPT dan amplop kepada Raja Juli Antoni "
                "di Kuantan Singingi."
            ),
        }
        recent_closed_issues.return_value = [_raja_juli_issue(issue_id=99)]

        result = _generate_issues_from_clusters(
            payload=IssueDetectionRunRequest(batch_size=10),
            clusters=[cluster],
            response_step="generate_issues",
            llm_client=MagicMock(),
            job_id=None,
        )

        self.assertEqual(result.issues_created, 0)
        self.assertEqual(result.assigned, 3)
        create_issue_mock.assert_not_called()
        self.assertEqual(apply_results.call_args.kwargs["issue_id"], 99)
        reopen_issue.assert_called_once_with(
            issue_id=99,
            reason="reopen_closed_issue_by_strong_cluster_match",
        )
        refresh_metadata.assert_called_once_with(
            issue_id=99,
            assignment_version=settings.issue_detection_assignment_version,
        )

    @patch("app.features.issue_detection.service.create_issue", return_value=123)
    @patch("app.features.issue_detection.service.refresh_issue_metadata")
    @patch(
        "app.features.issue_detection.service.apply_issue_assignment_results",
        return_value={"assigned": 3, "low_confidence": 0, "pending": 0},
    )
    @patch("app.features.issue_detection.service.list_recent_closed_issues", return_value=[])
    @patch("app.features.issue_detection.service.list_active_issues")
    @patch("app.features.issue_detection.service._encode_texts", return_value=[[1.0, 0.0]])
    @patch("app.features.issue_detection.service._generate_issue_metadata_with_retries")
    def test_generate_cluster_creates_new_issue_when_existing_match_is_only_related_context(
        self,
        generate_metadata,
        _encode,
        list_active_issues,
        _recent_closed_issues,
        apply_results,
        refresh_metadata,
        create_issue_mock,
    ) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-hut-ri",
            primary_topic="POLITICS_GOVERNMENT",
            subtopic="GOVERNMENT_ADMINISTRATION",
            members=[
                {
                    "id": 1,
                    "caption_clean": "Gibran menghadiri rangkaian Upacara HUT RI ke-81 di Jakarta.",
                    "embedding": [1.0, 0.0],
                    "main_entity": "Gibran Rakabuming Raka",
                    "location": "Jakarta",
                    "event_date": "2026-08-17",
                },
                {
                    "id": 2,
                    "caption_clean": "Kegiatan pejabat negara dalam peringatan HUT RI ke-81 di Istana.",
                    "embedding": [1.0, 0.0],
                    "main_entity": "Gibran Rakabuming Raka",
                    "location": "Jakarta",
                    "event_date": "2026-08-17",
                },
                {
                    "id": 3,
                    "caption_clean": "Agenda upacara kemerdekaan RI berlangsung di Jakarta.",
                    "embedding": [1.0, 0.0],
                    "main_entity": "Gibran Rakabuming Raka",
                    "location": "Jakarta",
                    "event_date": "2026-08-17",
                },
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        generate_metadata.return_value = {
            "issue_name": "Upacara HUT RI ke-81 dan kegiatan pejabat",
            "issue_scope": "EVENT_SERIES",
            "is_valid_issue": True,
            "is_single_event": False,
            "event_type": "upacara HUT RI",
            "main_entity": "Gibran Rakabuming Raka",
            "location": "Jakarta",
            "event_date": "2026-08-17",
            "canonical_event_summary": "Rangkaian kegiatan pejabat dalam peringatan HUT RI ke-81 di Jakarta.",
        }
        list_active_issues.return_value = [_paskibraka_issue(issue_id=501)]

        result = _generate_issues_from_clusters(
            payload=IssueDetectionRunRequest(batch_size=10),
            clusters=[cluster],
            response_step="generate_issues",
            llm_client=MagicMock(),
            job_id=None,
        )

        self.assertEqual(result.issues_created, 1)
        create_issue_mock.assert_called_once()
        self.assertEqual(apply_results.call_args.kwargs["issue_id"], 123)
        refresh_metadata.assert_called_once_with(
            issue_id=123,
            assignment_version=settings.issue_detection_assignment_version,
            canonical_embedding=[1.0, 0.0],
        )

    @patch("app.features.issue_detection.service.create_issue")
    @patch("app.features.issue_detection.service.reopen_closed_issue")
    @patch("app.features.issue_detection.service.refresh_issue_metadata")
    @patch("app.features.issue_detection.service.apply_issue_assignment_results")
    @patch("app.features.issue_detection.service.list_recent_closed_issues", return_value=[])
    @patch("app.features.issue_detection.service.list_active_issues")
    @patch("app.features.issue_detection.service._encode_texts", return_value=[[1.0, 0.0]])
    @patch("app.features.issue_detection.service._generate_issue_metadata_with_retries")
    def test_generate_cluster_reuses_existing_issue_but_rescores_members_against_target_issue(
        self,
        generate_metadata,
        _encode,
        list_active_issues,
        list_recent_closed,
        apply_results,
        refresh_metadata,
        reopen_issue,
        create_issue_mock,
    ) -> None:
        def persist_results(**kwargs):
            results = kwargs["results"]
            return {
                "assigned": sum(1 for item in results if item["assignment_status"] == "ASSIGNED"),
                "low_confidence": sum(1 for item in results if item["assignment_status"] == "LOW_CONFIDENCE"),
                "pending": sum(1 for item in results if item["assignment_status"] == "PENDING"),
            }

        apply_results.side_effect = persist_results
        cluster = IssueCluster(
            cluster_id="cluster-gempa-ntt",
            primary_topic="DISASTER",
            subtopic="EARTHQUAKE",
            members=[
                {
                    "id": 1,
                    "caption_clean": "BMKG memperbarui informasi gempa M 7,7 di NTT.",
                    "embedding": [1.0, 0.0],
                    "main_entity": "BMKG",
                    "location": "NTT",
                    "event_date": "2026-08-15",
                },
                {
                    "id": 2,
                    "caption_clean": "BNPB mengevakuasi warga setelah gempa magnitudo 7,7 di NTT.",
                    "embedding": [1.0, 0.0],
                    "main_entity": "BNPB",
                    "location": "NTT",
                    "event_date": "2026-08-15",
                },
                {
                    "id": 3,
                    "caption_clean": "Pejabat menghadiri upacara HUT RI ke-81 di Jakarta.",
                    "embedding": [1.0, 0.0],
                    "main_entity": "Gibran Rakabuming Raka",
                    "location": "Jakarta",
                    "event_date": "2026-08-17",
                },
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        generate_metadata.return_value = {
            "issue_name": "Dampak gempa M 7,7 NTT",
            "issue_scope": "ONGOING_CASE",
            "is_valid_issue": True,
            "is_single_event": False,
            "event_type": "gempa bumi",
            "main_entity": "BNPB",
            "location": "NTT",
            "event_date": "2026-08-15",
            "canonical_event_summary": "Kerusakan dan evakuasi warga setelah gempa M 7,7 di NTT.",
        }
        list_active_issues.return_value = [
            _earthquake_issue(
                issue_id=601,
                issue_name="Gempa M 7,7 NTT dan peringatan tsunami BMKG",
                canonical_event_summary="BMKG menerbitkan peringatan tsunami setelah gempa M 7,7 di NTT.",
            )
        ]

        result = _generate_issues_from_clusters(
            payload=IssueDetectionRunRequest(batch_size=10),
            clusters=[cluster],
            response_step="generate_issues",
            llm_client=MagicMock(),
            job_id=None,
        )

        self.assertEqual(result.issues_created, 0)
        self.assertEqual(result.assigned, 2)
        create_issue_mock.assert_not_called()
        reopen_issue.assert_not_called()
        list_recent_closed.assert_not_called()
        self.assertEqual(apply_results.call_args.kwargs["issue_id"], 601)
        persisted_results = apply_results.call_args.kwargs["results"]
        self.assertEqual([item["assignment_status"] for item in persisted_results], ["ASSIGNED", "ASSIGNED", "LOW_CONFIDENCE"])
        self.assertTrue(all(item["similarity_source"] == "EXISTING_ISSUE_CENTROID" for item in persisted_results))
        self.assertTrue(
            all(item["assignment_reason"].startswith("cluster_reused_existing_issue:") for item in persisted_results)
        )
        refresh_metadata.assert_called_once_with(
            issue_id=601,
            assignment_version=settings.issue_detection_assignment_version,
        )

    @patch("app.features.issue_detection.service.create_issue", return_value=777)
    @patch("app.features.issue_detection.service.refresh_issue_metadata")
    @patch(
        "app.features.issue_detection.service.apply_issue_assignment_results",
        return_value={"assigned": 3, "low_confidence": 0, "pending": 0},
    )
    @patch("app.features.issue_detection.service.list_recent_closed_issues", return_value=[])
    @patch("app.features.issue_detection.service.list_active_issues")
    @patch("app.features.issue_detection.service._encode_texts", return_value=[[1.0, 0.0]])
    @patch("app.features.issue_detection.service._generate_issue_metadata_with_retries")
    def test_generate_cluster_create_first_mode_does_not_reuse_existing_issue(
        self,
        generate_metadata,
        _encode,
        list_active_issues,
        list_recent_closed,
        apply_results,
        refresh_metadata,
        create_issue_mock,
    ) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-gempa-ntt",
            primary_topic="DISASTER",
            subtopic="EARTHQUAKE",
            members=[
                {
                    "id": 1,
                    "caption_clean": "BMKG memperbarui informasi gempa M 7,7 di NTT.",
                    "embedding": [1.0, 0.0],
                    "main_entity": "BMKG",
                    "location": "NTT",
                    "event_date": "2026-08-15",
                },
                {
                    "id": 2,
                    "caption_clean": "BNPB mengevakuasi warga setelah gempa magnitudo 7,7 di NTT.",
                    "embedding": [1.0, 0.0],
                    "main_entity": "BNPB",
                    "location": "NTT",
                    "event_date": "2026-08-15",
                },
                {
                    "id": 3,
                    "caption_clean": "Update gempa M7,7 NTT.",
                    "embedding": [1.0, 0.0],
                    "main_entity": "BMKG",
                    "location": "NTT",
                    "event_date": "2026-08-15",
                },
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        generate_metadata.return_value = {
            "issue_name": "Dampak gempa M 7,7 NTT",
            "issue_scope": "ONGOING_CASE",
            "is_valid_issue": True,
            "is_single_event": False,
            "event_type": "gempa bumi",
            "main_entity": "BNPB",
            "location": "NTT",
            "event_date": "2026-08-15",
            "canonical_event_summary": "Kerusakan dan evakuasi warga setelah gempa M 7,7 di NTT.",
        }
        list_active_issues.return_value = [
            _earthquake_issue(
                issue_id=601,
                issue_name="Gempa M 7,7 NTT dan peringatan tsunami BMKG",
                canonical_event_summary="BMKG menerbitkan peringatan tsunami setelah gempa M 7,7 di NTT.",
            )
        ]
        created_issue_ids: list[int] = []

        result = _generate_issues_from_clusters(
            payload=IssueDetectionRunRequest(batch_size=10),
            clusters=[cluster],
            response_step="generate_issues",
            llm_client=MagicMock(),
            job_id=None,
            allow_existing_issue_reuse=False,
            created_issue_ids=created_issue_ids,
        )

        self.assertEqual(result.issues_created, 1)
        self.assertEqual(created_issue_ids, [777])
        create_issue_mock.assert_called_once()
        self.assertEqual(apply_results.call_args.kwargs["issue_id"], 777)
        list_active_issues.assert_not_called()
        list_recent_closed.assert_not_called()
        refresh_metadata.assert_called_once_with(
            issue_id=777,
            assignment_version=settings.issue_detection_assignment_version,
            canonical_embedding=[1.0, 0.0],
        )

    @patch("app.features.issue_detection.service.record_cluster_assignment_decision")
    @patch("app.features.issue_detection.service.create_issue")
    @patch("app.features.issue_detection.service.reopen_closed_issue")
    @patch("app.features.issue_detection.service.refresh_issue_metadata")
    @patch(
        "app.features.issue_detection.service.apply_issue_assignment_results",
        return_value={"assigned": 1, "low_confidence": 0, "pending": 0},
    )
    @patch("app.features.issue_detection.service.list_recent_closed_issues", return_value=[])
    @patch("app.features.issue_detection.service.list_active_issues")
    @patch("app.features.issue_detection.service._encode_texts", return_value=[[1.0, 0.0]])
    @patch("app.features.issue_detection.service._generate_issue_metadata_with_retries")
    def test_micro_cluster_reuses_existing_issue_only_with_strong_same_event_anchor(
        self,
        generate_metadata,
        _encode,
        list_active_issues,
        list_recent_closed,
        apply_results,
        refresh_metadata,
        reopen_issue,
        create_issue_mock,
        record_decision,
    ) -> None:
        cluster = IssueCluster(
            cluster_id="micro-kebakaran-pasar-x",
            primary_topic="ENVIRONMENT_DISASTER",
            subtopic="FIRE_DISASTER",
            members=[
                {
                    "id": 201,
                    "caption_clean": "Update kebakaran Pasar X Jakarta, petugas masih melakukan pendinginan.",
                    "embedding": [1.0, 0.0],
                    "location": "Jakarta",
                    "event_date": "2026-08-15",
                }
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
            source_type="MICRO_CLUSTER",
        )
        generate_metadata.return_value = {
            "issue_name": "Update kebakaran Pasar X Jakarta",
            "issue_scope": "SPECIFIC_EVENT",
            "is_valid_issue": True,
            "is_single_event": True,
            "event_type": "kebakaran",
            "main_entity": "",
            "location": "Jakarta",
            "event_date": "2026-08-15",
            "canonical_event_summary": "Update kebakaran Pasar X di Jakarta.",
        }
        list_active_issues.return_value = [
            _localized_disaster_issue(
                10,
                issue_name="Kebakaran Pasar X Jakarta",
                canonical_event_summary="Kebakaran melanda Pasar X di Jakarta.",
                event_type="kebakaran",
                location="Jakarta",
            )
        ]

        result = _generate_issues_from_clusters(
            payload=IssueDetectionRunRequest(batch_size=10),
            clusters=[cluster],
            response_step="generate_issues",
            llm_client=MagicMock(),
            job_id=None,
        )

        self.assertEqual(result.issues_created, 0)
        self.assertEqual(result.assigned, 1)
        self.assertEqual(apply_results.call_args.kwargs["issue_id"], 10)
        self.assertEqual(apply_results.call_args.kwargs["force_reprocess"], False)
        create_issue_mock.assert_not_called()
        reopen_issue.assert_not_called()
        list_recent_closed.assert_not_called()
        refresh_metadata.assert_called_once_with(
            issue_id=10,
            assignment_version=settings.issue_detection_assignment_version,
        )
        record_decision.assert_called_once()
        self.assertEqual(record_decision.call_args.kwargs["decision"], "REUSE_EXISTING")
        self.assertEqual(record_decision.call_args.kwargs["cluster_source"], "MICRO_CLUSTER")

    @patch("app.features.issue_detection.service.record_cluster_assignment_decision")
    @patch("app.features.issue_detection.service.create_issue")
    @patch("app.features.issue_detection.service.refresh_issue_metadata")
    @patch(
        "app.features.issue_detection.service.apply_issue_assignment_results",
        return_value={"assigned": 0, "low_confidence": 1, "pending": 0},
    )
    @patch("app.features.issue_detection.service.list_recent_closed_issues", return_value=[])
    @patch("app.features.issue_detection.service.list_active_issues")
    @patch("app.features.issue_detection.service._encode_texts", return_value=[[1.0, 0.0]])
    @patch("app.features.issue_detection.service._generate_issue_metadata_with_retries")
    def test_micro_cluster_unrelated_singleton_stays_low_confidence_without_new_issue(
        self,
        generate_metadata,
        _encode,
        list_active_issues,
        _recent_closed,
        apply_results,
        refresh_metadata,
        create_issue_mock,
        record_decision,
    ) -> None:
        cluster = IssueCluster(
            cluster_id="micro-banjir-nepal",
            primary_topic="ENVIRONMENT_DISASTER",
            subtopic="DISASTER_INCIDENT",
            members=[
                {
                    "id": 301,
                    "caption_clean": "Banjir besar melanda Nepal dan memicu evakuasi warga.",
                    "embedding": [1.0, 0.0],
                    "location": "Nepal",
                    "event_date": "2026-08-15",
                }
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
            source_type="MICRO_CLUSTER",
        )
        generate_metadata.return_value = {
            "issue_name": "Banjir Nepal",
            "issue_scope": "SPECIFIC_EVENT",
            "is_valid_issue": True,
            "is_single_event": True,
            "event_type": "banjir",
            "main_entity": "",
            "location": "Nepal",
            "event_date": "2026-08-15",
            "canonical_event_summary": "Banjir besar melanda Nepal dan memicu evakuasi warga.",
        }
        list_active_issues.return_value = [
            _localized_disaster_issue(
                10,
                issue_name="Kebakaran Pasar X Jakarta",
                canonical_event_summary="Kebakaran melanda Pasar X di Jakarta.",
                event_type="kebakaran",
                location="Jakarta",
            )
        ]

        result = _generate_issues_from_clusters(
            payload=IssueDetectionRunRequest(batch_size=10),
            clusters=[cluster],
            response_step="generate_issues",
            llm_client=MagicMock(),
            job_id=None,
        )

        self.assertEqual(result.issues_created, 0)
        self.assertEqual(result.assigned, 0)
        self.assertEqual(result.low_confidence, 1)
        create_issue_mock.assert_not_called()
        refresh_metadata.assert_not_called()
        self.assertEqual(apply_results.call_args.kwargs["issue_id"], None)
        persisted_results = apply_results.call_args.kwargs["results"]
        self.assertEqual(persisted_results[0]["assignment_status"], "LOW_CONFIDENCE")
        self.assertTrue(persisted_results[0]["assignment_reason"].startswith("micro_cluster_no_same_event_reuse:"))
        record_decision.assert_called_once()
        self.assertEqual(record_decision.call_args.kwargs["decision"], "LOW_CONFIDENCE")

    def test_micro_clusters_from_pending_builds_provisional_groups_under_min_cluster_size(self) -> None:
        candidates = [
            {
                "id": 401,
                "embedding": [1.0, 0.0],
                "caption_clean": "Update kebakaran Pasar X Jakarta.",
                "primary_topic": "ENVIRONMENT_DISASTER",
                "subtopic": "FIRE_DISASTER",
                "published_at": datetime(2026, 8, 15, tzinfo=UTC),
            },
            {
                "id": 402,
                "embedding": [1.0, 0.0],
                "caption_clean": "Petugas padamkan kebakaran Pasar X Jakarta.",
                "primary_topic": "ENVIRONMENT_DISASTER",
                "subtopic": "FIRE_DISASTER",
                "published_at": datetime(2026, 8, 15, tzinfo=UTC),
            },
        ]

        with patch(
            "app.features.issue_detection.service.list_cluster_candidates",
            return_value=candidates,
        ):
            micro_clusters = _micro_clusters_from_pending(
                IssueDetectionRunRequest(batch_size=10),
                excluded_content_ids=set(),
                limit=5,
            )

        self.assertEqual(len(micro_clusters), 1)
        self.assertEqual(micro_clusters[0].source_type, "MICRO_CLUSTER")
        self.assertEqual([item["id"] for item in micro_clusters[0].members], [401, 402])

    def test_annotate_duplicate_preview_clusters_keeps_identical_member_fingerprint(self) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-1",
            primary_topic="LAW_CRIME",
            subtopic="GENERAL",
            members=[
                {"id": 3, "embedding": [1.0, 0.0]},
                {"id": 1, "embedding": [1.0, 0.0]},
                {"id": 2, "embedding": [1.0, 0.0]},
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        payload = IssueDetectionRunRequest(batch_size=10, backfill_mode=False)
        fingerprint = _cluster_member_fingerprint(cluster.members)

        with patch(
            "app.features.issue_detection.service.list_cluster_member_fingerprint_statuses",
            return_value={fingerprint: "PREVIEW"},
        ):
            annotated = _annotate_duplicate_preview_clusters([cluster], payload)

        self.assertEqual(len(annotated), 1)
        self.assertEqual(annotated[0].cluster_id, "cluster-1")
        self.assertEqual(annotated[0].preview_status, "PREVIEW")

    def test_annotate_duplicate_preview_clusters_allows_force_reprocess(self) -> None:
        cluster = IssueCluster(
            cluster_id="cluster-1",
            primary_topic="LAW_CRIME",
            subtopic="GENERAL",
            members=[{"id": 1, "embedding": [1.0, 0.0]}],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        payload = IssueDetectionRunRequest(batch_size=10, backfill_mode=False, force_reprocess=True)

        with patch("app.features.issue_detection.service.list_cluster_member_fingerprint_statuses") as fingerprints:
            annotated = _annotate_duplicate_preview_clusters([cluster], payload)

        self.assertEqual(annotated, [cluster])
        fingerprints.assert_not_called()

    def test_generate_cluster_preview_issues_rejects_committed_run_without_force(self) -> None:
        cluster_run_id = uuid4()
        payload = IssueClusterGenerateRequest(cluster_run_id=cluster_run_id)

        with patch(
            "app.features.issue_detection.service.get_cluster_preview_run",
            return_value={"id": cluster_run_id, "status": "COMMITTED"},
        ):
            with self.assertRaises(IssueDetectionError):
                generate_cluster_preview_issues(payload, llm_client=MagicMock())

    def test_generate_cluster_preview_issues_allows_selected_preview_cluster_from_committed_run(self) -> None:
        cluster_run_id = uuid4()
        payload = IssueClusterGenerateRequest(cluster_run_id=cluster_run_id, cluster_ids=["cluster-2"])
        snapshot = {
            "cluster_id": "cluster-2",
            "primary_topic": "LAW_CRIME",
            "subtopic": "GENERAL",
            "members": [
                {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "caption 1"},
                {"id": 2, "embedding": [1.0, 0.0], "caption_clean": "caption 2"},
                {"id": 3, "embedding": [1.0, 0.0], "caption_clean": "caption 3"},
            ],
            "mean_pairwise_similarity": 1.0,
            "min_pairwise_similarity": 1.0,
            "p10_pairwise_similarity": 1.0,
            "cluster_diameter": 0.0,
            "detected_subcluster_count": 1,
        }

        with patch(
            "app.features.issue_detection.service.get_cluster_preview_run",
            return_value={"id": cluster_run_id, "status": "COMMITTED"},
        ), patch(
            "app.features.issue_detection.service.list_cluster_preview_snapshots",
            side_effect=[[snapshot], []],
        ) as snapshots, patch(
            "app.features.issue_detection.service._generate_issues_from_clusters",
            return_value=SimpleNamespace(
                step="generate_cluster_preview_issues",
                clusters=1,
                assigned=1,
                issues_created=1,
            ),
        ) as generate, patch(
            "app.features.issue_detection.service.update_cluster_preview_run_status"
        ) as update_status, patch(
            "app.features.issue_detection.service.detect_and_merge_existing_issues",
            return_value=1,
        ) as merge:
            result = generate_cluster_preview_issues(payload, llm_client=MagicMock())

        self.assertEqual(result.step, "generate_cluster_preview_issues")
        self.assertEqual(result.issues_updated, 1)
        self.assertEqual(snapshots.call_args_list[0].kwargs["cluster_ids"], ["cluster-2"])
        self.assertEqual(snapshots.call_args_list[0].kwargs["statuses"], ["PREVIEW"])
        generate.assert_called_once()
        merge.assert_called_once()
        update_status.assert_called_once_with(cluster_run_id=cluster_run_id, status="COMMITTED")

    def test_generate_cluster_preview_issues_keeps_run_open_when_preview_clusters_remain(self) -> None:
        cluster_run_id = uuid4()
        payload = IssueClusterGenerateRequest(cluster_run_id=cluster_run_id, cluster_ids=["cluster-1"])
        selected_snapshot = {
            "cluster_id": "cluster-1",
            "primary_topic": "LAW_CRIME",
            "subtopic": "GENERAL",
            "members": [
                {"id": 1, "embedding": [1.0, 0.0], "caption_clean": "caption 1"},
                {"id": 2, "embedding": [1.0, 0.0], "caption_clean": "caption 2"},
                {"id": 3, "embedding": [1.0, 0.0], "caption_clean": "caption 3"},
            ],
            "mean_pairwise_similarity": 1.0,
            "min_pairwise_similarity": 1.0,
            "p10_pairwise_similarity": 1.0,
            "cluster_diameter": 0.0,
            "detected_subcluster_count": 1,
        }
        remaining_snapshot = {**selected_snapshot, "cluster_id": "cluster-2"}

        with patch(
            "app.features.issue_detection.service.get_cluster_preview_run",
            return_value={"id": cluster_run_id, "status": "READY"},
        ), patch(
            "app.features.issue_detection.service.list_cluster_preview_snapshots",
            side_effect=[[selected_snapshot], [remaining_snapshot]],
        ), patch(
            "app.features.issue_detection.service._generate_issues_from_clusters",
            return_value=SimpleNamespace(
                step="generate_cluster_preview_issues",
                clusters=1,
                assigned=1,
                issues_created=1,
            ),
        ), patch(
            "app.features.issue_detection.service.update_cluster_preview_run_status"
        ) as update_status, patch(
            "app.features.issue_detection.service.detect_and_merge_existing_issues",
            return_value=0,
        ) as merge:
            generate_cluster_preview_issues(payload, llm_client=MagicMock())

        merge.assert_called_once()
        update_status.assert_not_called()

    def test_generate_cluster_preview_issues_skips_llm_when_no_committable_clusters(self) -> None:
        cluster_run_id = uuid4()
        payload = IssueClusterGenerateRequest(cluster_run_id=cluster_run_id)

        with patch(
            "app.features.issue_detection.service.get_cluster_preview_run",
            return_value={"id": cluster_run_id, "status": "READY"},
        ), patch(
            "app.features.issue_detection.service.list_cluster_preview_snapshots",
            return_value=[],
        ) as snapshots, patch(
            "app.features.issue_detection.service._generate_issues_from_clusters"
        ) as generate, patch(
            "app.features.issue_detection.service.update_cluster_preview_run_status"
        ) as update_status, patch(
            "app.features.issue_detection.service.detect_and_merge_existing_issues"
        ) as merge:
            result = generate_cluster_preview_issues(payload, llm_client=MagicMock())

        self.assertEqual(result.step, "generate_cluster_preview_issues")
        self.assertEqual(result.clusters, 0)
        self.assertEqual(snapshots.call_count, 2)
        self.assertEqual(snapshots.call_args_list[0].kwargs["statuses"], ["PREVIEW"])
        self.assertEqual(snapshots.call_args_list[1].kwargs["statuses"], ["PREVIEW"])
        generate.assert_not_called()
        merge.assert_not_called()
        update_status.assert_called_once_with(cluster_run_id=cluster_run_id, status="COMMITTED")

    def test_run_issue_detection_pipeline_preserves_rejected_cluster_reasons(self) -> None:
        rejected_clusters = [
            {
                "cluster_id": "LAW_CRIME-GENERAL-abc123",
                "members": 3,
                "reason": "Cluster berisi beberapa kejadian yang tidak konsisten.",
            }
        ]

        with patch(
            "app.features.issue_detection.service.generate_pending_embeddings",
            return_value=IssueDetectionRunResponse(step="generate_pending_embeddings", processed=2),
        ), patch(
            "app.features.issue_detection.service.assign_existing_issues",
            return_value=IssueDetectionRunResponse(step="assign_existing_issues", processed=1, assigned=1),
        ) as assign_existing, patch(
            "app.features.issue_detection.service.cluster_pending_contents",
            return_value=IssueDetectionRunResponse(step="cluster_pending_contents", processed=3, clusters=1),
        ), patch(
            "app.features.issue_detection.service.generate_issues",
            return_value=IssueDetectionRunResponse(
                step="generate_issues",
                processed=3,
                clusters=1,
                low_confidence=3,
                rejected_clusters=rejected_clusters,
            ),
        ), patch(
            "app.features.issue_detection.service.detect_and_merge_existing_issues",
            return_value=0,
        ), patch(
            "app.features.issue_detection.service.update_issue_lifecycle",
            return_value=IssueDetectionRunResponse(step="update_issue_lifecycle"),
        ):
            result = run_issue_detection_pipeline(IssueDetectionRunRequest(batch_size=10))

        self.assertEqual(result.step, "run_issue_detection_pipeline")
        self.assertEqual(result.processed, 5)
        self.assertEqual(result.assigned, 0)
        self.assertEqual(result.rejected_clusters[0].cluster_id, "LAW_CRIME-GENERAL-abc123")
        self.assertEqual(result.rejected_clusters[0].reason, "Cluster berisi beberapa kejadian yang tidak konsisten.")
        assign_existing.assert_not_called()

    def test_pending_cluster_preview_includes_duplicate_diagnostic_statuses(self) -> None:
        cluster_run_id = uuid4()

        with patch(
            "app.features.issue_detection.service.get_latest_cluster_preview_run",
            return_value={
                "id": cluster_run_id,
                "created_at": None,
                "range_start": None,
                "range_end": None,
                "backfill_mode": False,
            },
        ), patch(
            "app.features.issue_detection.service.list_cluster_preview_snapshots",
            return_value=[],
        ) as snapshots:
            preview = get_pending_cluster_preview(platform="instagram", limit=10)

        self.assertEqual(preview["cluster_run_id"], cluster_run_id)
        self.assertEqual(
            snapshots.call_args.kwargs["statuses"],
            ["PREVIEW", "ALREADY_PREVIEWED", "PREVIOUSLY_REJECTED", "ALREADY_PROCESSED"],
        )

    def test_run_cluster_preview_pipeline_reuses_identical_preview_run(self) -> None:
        cluster_run_id = uuid4()
        cluster = IssueCluster(
            cluster_id="cluster-1",
            primary_topic="ENTERTAINMENT_LIFEART_CULTURE",
            subtopic="ART_CULTURE",
            members=[
                {"id": 1, "embedding": [1.0, 0.0]},
                {"id": 2, "embedding": [1.0, 0.0]},
                {"id": 3, "embedding": [1.0, 0.0]},
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        payload = IssueDetectionRunRequest(batch_size=10)

        with patch(
            "app.features.issue_detection.service.generate_pending_embeddings",
            return_value=SimpleNamespace(processed=0, failed=0),
        ), patch(
            "app.features.issue_detection.service._cluster_pending",
            return_value=[cluster],
        ), patch(
            "app.features.issue_detection.service.find_reusable_cluster_preview_run",
            return_value=cluster_run_id,
        ) as reusable, patch(
            "app.features.issue_detection.service.create_cluster_preview_run"
        ) as create:
            result = run_cluster_preview_pipeline(payload)

        self.assertEqual(result.clusters, 1)
        reusable.assert_called_once()
        create.assert_not_called()

    def test_run_cluster_preview_pipeline_persists_refined_cluster_members(self) -> None:
        cluster_run_id = uuid4()
        refined_cluster = IssueCluster(
            cluster_id="refined-imogiri",
            primary_topic="ENVIRONMENT_DISASTER",
            subtopic="FIRE_DISASTER",
            members=[
                {"id": 1, "embedding": [1.0, 0.0]},
                {"id": 2, "embedding": [1.0, 0.0]},
                {"id": 3, "embedding": [1.0, 0.0]},
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )
        payload = IssueDetectionRunRequest(batch_size=10, force_reprocess=True)

        with patch(
            "app.features.issue_detection.service.generate_pending_embeddings",
            return_value=SimpleNamespace(processed=0, failed=0),
        ), patch(
            "app.features.issue_detection.service._cluster_pending",
            return_value=[refined_cluster],
        ), patch(
            "app.features.issue_detection.service.create_cluster_preview_run",
            return_value=cluster_run_id,
        ) as create:
            result = run_cluster_preview_pipeline(payload)

        self.assertEqual(result.clusters, 1)
        persisted_clusters = create.call_args.kwargs["clusters"]
        self.assertEqual(len(persisted_clusters), 1)
        self.assertEqual(
            [member["id"] for member in persisted_clusters[0]["members"]],
            [1, 2, 3],
        )

    def test_cluster_pending_contents_replaces_stale_cluster_members_before_marking(self) -> None:
        cluster = IssueCluster(
            cluster_id="refined-cluster-1",
            primary_topic="ENVIRONMENT_DISASTER",
            subtopic="FIRE_DISASTER",
            members=[
                {"id": 1, "embedding": [1.0, 0.0]},
                {"id": 2, "embedding": [1.0, 0.0]},
                {"id": 3, "embedding": [1.0, 0.0]},
            ],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )

        with patch(
            "app.features.issue_detection.service._cluster_pending",
            return_value=[cluster],
        ), patch(
            "app.features.issue_detection.service.clear_pending_cluster_members"
        ) as clear, patch(
            "app.features.issue_detection.service.mark_cluster_members"
        ) as mark:
            result = cluster_pending_contents(IssueDetectionRunRequest(batch_size=10))

        self.assertEqual(result.clusters, 1)
        clear.assert_called_once_with(
            platform="instagram",
            embedding_model="intfloat/multilingual-e5-small",
            embedding_version="issue-embedding-v1",
            assignment_version="issue-assignment-v1",
            backfill_days=7,
            content_ids=None,
        )
        mark.assert_called_once_with(
            cluster_id="refined-cluster-1",
            members=cluster.members,
            assignment_version="issue-assignment-v1",
        )

    def test_generate_issues_refines_stored_pending_clusters_before_llm(self) -> None:
        stored = {
            "cluster_id": "coarse-cluster",
            "primary_topic": "ENVIRONMENT_DISASTER",
            "subtopic": "FIRE_DISASTER",
            "members": [
                {"id": 1, "caption_clean": "Imogiri 1", "embedding": [1.0, 0.0], "subtopic": "FIRE_DISASTER"},
                {"id": 2, "caption_clean": "Imogiri 2", "embedding": [1.0, 0.0], "subtopic": "FIRE_DISASTER"},
                {"id": 3, "caption_clean": "Imogiri 3", "embedding": [1.0, 0.0], "subtopic": "FIRE_DISASTER"},
                {"id": 4, "caption_clean": "Makassar 1", "embedding": [0.0, 1.0], "subtopic": "FIRE_DISASTER"},
                {"id": 5, "caption_clean": "Makassar 2", "embedding": [0.0, 1.0], "subtopic": "FIRE_DISASTER"},
            ],
        }
        refined = IssueCluster(
            cluster_id="refined-imogiri",
            primary_topic="ENVIRONMENT_DISASTER",
            subtopic="FIRE_DISASTER",
            members=stored["members"][:3],
            centroid=[1.0, 0.0],
            cohesion=1.0,
        )

        with patch(
            "app.features.issue_detection.service.list_pending_clusters",
            return_value=[stored],
        ), patch(
            "app.features.issue_detection.service._refine_candidate_clusters",
            return_value=[refined],
        ) as refine, patch(
            "app.features.issue_detection.service._micro_clusters_from_pending",
            return_value=[],
        ), patch(
            "app.features.issue_detection.service._replace_pending_cluster_members"
        ) as replace, patch(
            "app.features.issue_detection.service._generate_issues_from_clusters",
            return_value=SimpleNamespace(step="generate_issues", clusters=1),
        ) as generate, patch(
            "app.features.issue_detection.service._capture_preexisting_issue_ids",
            return_value=set(),
        ), patch(
            "app.features.issue_detection.service.detect_and_merge_existing_issues",
            return_value=0,
        ), patch(
            "app.features.issue_detection.service._reconcile_new_issues_with_preexisting",
            return_value=0,
        ):
            result = generate_issues(IssueDetectionRunRequest(batch_size=10), llm_client=MagicMock())

        self.assertEqual(result.clusters, 1)
        refine.assert_called_once()
        replace.assert_called_once_with(
            IssueDetectionRunRequest(batch_size=10),
            [refined],
            content_ids=[1, 2, 3, 4, 5],
        )
        generate.assert_called_once()
        self.assertEqual(generate.call_args.kwargs["clusters"], [refined])
        self.assertFalse(generate.call_args.kwargs["allow_existing_issue_reuse"])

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
    @patch(
        "app.features.issue_detection.service._best_issue_match",
        return_value={
            "issue_id": 55,
            "similarity": 1.0,
            "relation_type": "CORE_EVENT",
            "case_anchor_compatible": True,
            "shared_case_anchors": ["entity", "event_context"],
            "event_consistency_reasons": [],
        },
    )
    def test_assign_existing_issues_assigns_above_threshold(self, _match, _candidates, _issues, assign_content) -> None:
        with patch("app.features.issue_detection.service.settings.issue_detection_existing_issue_threshold", 0.8), patch(
            "app.features.issue_detection.service.settings.issue_detection_centroid_update_threshold", 0.9
        ):
            result = assign_existing_issues(IssueDetectionRunRequest(batch_size=1))

        self.assertEqual(result.assigned, 1)
        assign_content.assert_called_once()
        self.assertEqual(assign_content.call_args.kwargs["issue_id"], 55)
        self.assertTrue(assign_content.call_args.kwargs["update_centroid"])

    @patch("app.features.issue_detection.service.time.sleep")
    def test_generate_issue_metadata_recovers_after_reasoning_only_length(self, _sleep) -> None:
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
            token_counts={"input_token_count": 1458, "output_token_count": 1000},
        )
        client.chat_completion.side_effect = [
            exc,
            LlmChatResult(
                content=VALID_ISSUE_METADATA_JSON,
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="stop")],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40),
                ),
            ),
        ]

        with patch("app.features.issue_detection.service.add_issue_detection_job_tokens"), patch(
            "app.features.issue_detection.service.settings.issue_detection_llm_max_output_tokens",
            1000,
        ), patch(
            "app.features.issue_detection.service.settings.issue_detection_llm_recovery_max_output_tokens",
            1800,
        ):
            result = _generate_issue_metadata_with_retries(cluster, client=client)

        self.assertIsNotNone(result)
        self.assertEqual(_issue_metadata_error_kind(exc), "reasoning_budget_exhausted")
        self.assertEqual(result["canonical_event_summary"], "Gangguan layanan PLN di Jakarta")
        self.assertEqual(client.chat_completion.call_count, 2)
        self.assertEqual(client.chat_completion.call_args_list[0].kwargs["max_tokens"], 1000)
        self.assertEqual(client.chat_completion.call_args_list[1].kwargs["max_tokens"], 1800)
        self.assertGreater(
            client.chat_completion.call_args_list[1].kwargs["max_tokens"],
            client.chat_completion.call_args_list[0].kwargs["max_tokens"],
        )
        self.assertEqual(client.chat_completion.call_args_list[0].kwargs["response_format"], {"type": "json_object"})
        self.assertEqual(client.chat_completion.call_args_list[1].kwargs["response_format"], {"type": "json_object"})

    @patch("app.features.issue_detection.service.time.sleep")
    def test_generate_issue_metadata_returns_none_after_reasoning_recovery_exhausted(self, _sleep) -> None:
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
            LlmClientError(
                "empty",
                finish_reason="length",
                content="\n",
                content_is_empty=True,
                reasoning_only=True,
                token_counts={"input_token_count": 1458, "output_token_count": 1000},
            ),
            LlmClientError(
                "still empty",
                finish_reason="length",
                content="\n",
                content_is_empty=True,
                reasoning_only=True,
                token_counts={"input_token_count": 1458, "output_token_count": 1800},
            ),
        ]
        failure_reasons: list[str] = []

        with patch("app.features.issue_detection.service.settings.issue_detection_llm_max_output_tokens", 1000), patch(
            "app.features.issue_detection.service.settings.issue_detection_llm_recovery_max_output_tokens",
            1800,
        ):
            result = _generate_issue_metadata_with_retries(
                cluster,
                client=client,
                failure_reasons=failure_reasons,
            )

        self.assertIsNone(result)
        self.assertEqual(client.chat_completion.call_count, 2)
        self.assertEqual(client.chat_completion.call_args_list[0].kwargs["max_tokens"], 1000)
        self.assertEqual(client.chat_completion.call_args_list[1].kwargs["max_tokens"], 1800)
        self.assertEqual(failure_reasons, ["reasoning_budget_exhausted_after_recovery"])

    def test_parse_issue_metadata_rejects_truncated_json(self) -> None:
        with self.assertRaises(IssueDetectionError) as context:
            _parse_issue_metadata('{"issue_name":"Gangguan layanan","reason":"terpotong')

        self.assertIn("bukan JSON valid", str(context.exception))

    @patch("app.features.issue_detection.service.time.sleep")
    def test_generate_issue_metadata_retry_succeeds_after_truncated_json(self, _sleep) -> None:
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
            LlmChatResult(
                content='{"issue_name":"Gangguan layanan publik","issue_scope":"GENERAL","is_valid_issue":true,"is_single_event":true,"event_type":"service disruption","main_entity":"PLN","location":"Jakarta","event_date":"2026-07-23","canonical_event_summary":"Gangguan layanan',
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="length")],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=512),
                ),
            ),
            LlmChatResult(
                content=VALID_ISSUE_METADATA_JSON,
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="stop")],
                    usage=SimpleNamespace(prompt_tokens=80, completion_tokens=40),
                ),
            ),
        ]

        with patch("app.features.issue_detection.service.add_issue_detection_job_tokens"):
            result = _generate_issue_metadata_with_retries(cluster, client=client)

        self.assertIsNotNone(result)
        self.assertEqual(result["canonical_event_summary"], "Gangguan layanan PLN di Jakarta")
        self.assertEqual(client.chat_completion.call_count, 2)
        self.assertEqual(client.chat_completion.call_args_list[0].kwargs["max_tokens"], 1000)
        self.assertEqual(client.chat_completion.call_args_list[0].kwargs["response_format"], {"type": "json_object"})
        self.assertEqual(client.chat_completion.call_args_list[1].kwargs["max_tokens"], 1000)

    @patch("app.features.issue_detection.service.time.sleep")
    def test_generate_issue_metadata_retry_exhausted_has_clear_error_logging_state(self, _sleep) -> None:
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
        broken = '{"issue_name":"Gangguan layanan publik","reason":"terpotong'
        client.chat_completion.side_effect = [
            LlmChatResult(
                content=broken,
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="length")],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=512),
                ),
            ),
            LlmChatResult(
                content=broken,
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="length")],
                    usage=SimpleNamespace(prompt_tokens=80, completion_tokens=512),
                ),
            ),
            LlmChatResult(
                content=broken,
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="stop")],
                    usage=SimpleNamespace(prompt_tokens=60, completion_tokens=40),
                ),
            ),
        ]

        with patch("app.features.issue_detection.service.add_issue_detection_job_tokens"), patch(
            "app.features.issue_detection.service.logger"
        ) as logger:
            result = _generate_issue_metadata_with_retries(cluster, client=client)

        self.assertIsNone(result)
        self.assertEqual(client.chat_completion.call_count, 3)
        self.assertEqual(
            [call.kwargs["max_tokens"] for call in client.chat_completion.call_args_list],
            [1000, 1000, 1000],
        )
        self.assertTrue(any("error_kind=" in str(call) for call in logger.warning.call_args_list))
        self.assertTrue(any("raw=" in str(call) for call in logger.warning.call_args_list))

    @patch("app.features.issue_detection.service.time.sleep")
    def test_generate_issue_metadata_retries_network_error_with_normal_budget(self, _sleep) -> None:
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
            LlmTimeoutError("LLM provider timed out", timeout_seconds=180),
            LlmChatResult(
                content=VALID_ISSUE_METADATA_JSON,
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="stop")],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40),
                ),
            ),
        ]

        with patch("app.features.issue_detection.service.add_issue_detection_job_tokens"):
            result = _generate_issue_metadata_with_retries(cluster, client=client)

        self.assertIsNotNone(result)
        self.assertEqual(
            [call.kwargs["max_tokens"] for call in client.chat_completion.call_args_list],
            [1000, 1000],
        )
        second_system_prompt = client.chat_completion.call_args_list[1].args[0][0].content
        self.assertNotIn("Balas ulang", second_system_prompt)

    @patch("app.features.issue_detection.service.time.sleep")
    def test_generate_issue_metadata_invalid_json_uses_json_retry_not_budget_recovery(self, _sleep) -> None:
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
            LlmChatResult(
                content="bukan json",
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="stop")],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
                ),
            ),
            LlmChatResult(
                content=VALID_ISSUE_METADATA_JSON,
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="stop")],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40),
                ),
            ),
        ]

        with patch("app.features.issue_detection.service.add_issue_detection_job_tokens"):
            result = _generate_issue_metadata_with_retries(cluster, client=client)

        self.assertIsNotNone(result)
        self.assertEqual(
            [call.kwargs["max_tokens"] for call in client.chat_completion.call_args_list],
            [1000, 1000],
        )
        second_system_prompt = client.chat_completion.call_args_list[1].args[0][0].content
        self.assertIn("Balas ulang", second_system_prompt)

    @patch("app.features.issue_detection.service.time.sleep")
    def test_merge_validator_uses_budget_recovery_after_reasoning_exhausted(self, _sleep) -> None:
        client = MagicMock()
        client.config = SimpleNamespace(provider="sumopod", model="MiniMax-M2.7-highspeed")
        client.chat_completion.side_effect = [
            LlmClientError(
                "empty",
                finish_reason="length",
                content="",
                content_is_empty=True,
                reasoning_only=True,
                token_counts={"input_token_count": 800, "output_token_count": 1000},
            ),
            LlmChatResult(
                content='{"relationship":"SAME_CASE_UPDATE","decision":"MERGE","confidence":0.97}',
                model="MiniMax-M2.7-highspeed",
                provider="sumopod",
                raw=SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="stop")],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
                ),
            ),
        ]
        left = {
            "id": 1,
            "issue_name": "Kasus korupsi A",
            "primary_topic": "LAW_CRIME",
            "subtopic": "CORRUPTION",
            "centroid_embedding": [1.0, 0.0],
            "canonical_embedding": [1.0, 0.0],
        }
        right = {
            "id": 2,
            "issue_name": "Update kasus korupsi A",
            "primary_topic": "LAW_CRIME",
            "subtopic": "CORRUPTION",
            "centroid_embedding": [1.0, 0.0],
            "canonical_embedding": [1.0, 0.0],
        }
        decision = {
            "merge_score": 0.8,
            "canonical_similarity": 0.8,
            "centroid_similarity": 0.8,
            "shared_case_anchors": ["entity"],
            "conflict_reasons": [],
        }

        with patch("app.features.issue_detection.service.settings.issue_detection_llm_max_output_tokens", 1000), patch(
            "app.features.issue_detection.service.settings.issue_detection_llm_recovery_max_output_tokens",
            1800,
        ):
            result = _validate_ambiguous_merge_with_llm(
                left=left,
                right=right,
                decision=decision,
                llm_client=client,
            )

        self.assertEqual(result, "AUTO_MERGE")
        self.assertEqual(
            [call.kwargs["max_tokens"] for call in client.chat_completion.call_args_list],
            [1000, 1800],
        )

    def test_merge_validator_uses_factual_payload_without_scores_for_same_earthquake_case(self) -> None:
        client = MagicMock()
        client.config = SimpleNamespace(provider="sumopod", model="MiniMax-M2.7-highspeed")
        client.chat_completion.return_value = LlmChatResult(
            content='{"relationship":"SAME_CASE_UPDATE","decision":"MERGE","confidence":0.97}',
            model="MiniMax-M2.7-highspeed",
            provider="sumopod",
            raw=SimpleNamespace(
                choices=[SimpleNamespace(finish_reason="stop")],
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
            ),
        )
        left = {
            **_earthquake_issue(
                34,
                issue_name="Gempa M7,7 NTT",
                canonical_event_summary="Gempa M7,7 mengguncang NTT dan memicu penanganan darurat.",
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "EARTHQUAKE_TSUNAMI",
        }
        right = {
            **_earthquake_issue(
                101,
                issue_name="Penanganan darurat gempa M7,7 NTT",
                canonical_event_summary="BNPB melakukan evakuasi dan bantuan untuk gempa M7,7 di NTT.",
                main_entity="BNPB",
                location="NTT",
                event_date="2026-08-15",
            ),
            "primary_topic": "ENVIRONMENT_DISAST",
            "subtopic": "DISASTER_RESPONSE",
            "event_type": "penanganan gempa bumi",
        }

        result = _validate_ambiguous_merge_with_llm(
            left=left,
            right=right,
            decision=_merge_decision_payload("MERGE_CANDIDATE"),
            llm_client=client,
        )

        self.assertEqual(result, "AUTO_MERGE")
        user_prompt = json.loads(client.chat_completion.call_args.args[0][1].content)
        self.assertNotIn("scores", user_prompt)
        self.assertNotIn("merge_score", json.dumps(user_prompt))
        self.assertNotIn("canonical_similarity", json.dumps(user_prompt))
        self.assertNotIn("centroid_similarity", json.dumps(user_prompt))
        self.assertNotIn("shared_case_anchors", json.dumps(user_prompt))
        self.assertNotIn("conflict_reasons", json.dumps(user_prompt))
        self.assertEqual(
            set(user_prompt["left_issue"].keys()),
            {
                "name",
                "issue_scope",
                "canonical_event_summary",
                "event_type",
                "main_entity",
                "related_entities",
                "location",
                "primary_location",
                "locations",
                "event_date",
                "event_start_date",
                "event_end_date",
            },
        )

    def test_merge_validator_rejects_paskibraka_pengukuhan_vs_kirab_series(self) -> None:
        client = MagicMock()
        client.config = SimpleNamespace(provider="sumopod", model="MiniMax-M2.7-highspeed")
        client.chat_completion.return_value = LlmChatResult(
            content='{"relationship":"SAME_EVENT_SERIES","decision":"DO_NOT_MERGE","confidence":0.98}',
            model="MiniMax-M2.7-highspeed",
            provider="sumopod",
            raw=SimpleNamespace(
                choices=[SimpleNamespace(finish_reason="stop")],
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
            ),
        )
        right = _specific_event_issue(
            902,
            issue_name="Kirab Bendera Pusaka HUT 81 RI 2026",
            canonical_event_summary="Kirab Bendera Pusaka HUT ke-81 RI digelar di Jakarta.",
            event_type="kirab bendera pusaka",
            main_entity="Gibran Rakabuming Raka",
            location="Jakarta",
            event_date="2026-08-16",
            related_entities=["Paskibraka", "Bendera Pusaka"],
        )

        result = _validate_ambiguous_merge_with_llm(
            left=_paskibraka_issue(901),
            right=right,
            decision=_merge_decision_payload("MERGE_CANDIDATE"),
            llm_client=client,
        )

        self.assertEqual(result, "DO_NOT_MERGE")

    def test_merge_validator_merges_same_specific_event(self) -> None:
        client = MagicMock()
        client.config = SimpleNamespace(provider="sumopod", model="MiniMax-M2.7-highspeed")
        client.chat_completion.return_value = LlmChatResult(
            content='{"relationship":"SAME_ISSUE","decision":"MERGE","confidence":0.96}',
            model="MiniMax-M2.7-highspeed",
            provider="sumopod",
            raw=SimpleNamespace(
                choices=[SimpleNamespace(finish_reason="stop")],
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
            ),
        )
        right = _specific_event_issue(
            903,
            issue_name="Gibran mengukuhkan 76 anggota Paskibraka 2026",
            canonical_event_summary="Wapres Gibran mengukuhkan 76 anggota Paskibraka di Istana Negara.",
            event_type="pengukuhan Paskibraka",
            main_entity="Gibran Rakabuming Raka",
            location="Jakarta",
            event_date="2026-08-15",
            related_entities=["Paskibraka"],
        )

        result = _validate_ambiguous_merge_with_llm(
            left=_paskibraka_issue(901),
            right=right,
            decision=_merge_decision_payload("MERGE_CANDIDATE"),
            llm_client=client,
        )

        self.assertEqual(result, "AUTO_MERGE")

    def test_merge_validator_inconsistent_relationship_and_decision_is_not_auto_merge(self) -> None:
        client = MagicMock()
        client.config = SimpleNamespace(provider="sumopod", model="MiniMax-M2.7-highspeed")
        client.chat_completion.return_value = LlmChatResult(
            content='{"relationship":"SAME_EVENT_SERIES","decision":"MERGE","confidence":0.96}',
            model="MiniMax-M2.7-highspeed",
            provider="sumopod",
            raw=SimpleNamespace(
                choices=[SimpleNamespace(finish_reason="stop")],
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
            ),
        )

        result = _validate_ambiguous_merge_with_llm(
            left=_paskibraka_issue(901),
            right=_paskibraka_issue(902),
            decision=_merge_decision_payload("MERGE_CANDIDATE"),
            llm_client=client,
        )

        self.assertEqual(result, "MERGE_CANDIDATE")

    def test_issue_generation_prompt_is_single_pass_without_chain_of_thought(self) -> None:
        prompt = PROMPT_PATH.read_text(encoding="utf-8")

        self.assertIn("Ambil keputusan satu kali", prompt)
        self.assertIn("Jangan melakukan self-review", prompt)
        self.assertIn("mengulang analisis", prompt)
        self.assertIn("mempertimbangkan ulang keputusan", prompt)
        self.assertIn("Balas hanya satu JSON object final", prompt)
        self.assertNotIn("think step by step", prompt.lower())
        self.assertNotIn("reason step by step", prompt.lower())

    @patch("app.features.issue_detection.service.mark_cluster_failed")
    @patch("app.features.issue_detection.service.apply_issue_assignment_results", return_value={"assigned": 3, "low_confidence": 0, "pending": 0})
    @patch("app.features.issue_detection.service.refresh_issue_metadata")
    @patch("app.features.issue_detection.service.create_issue", side_effect=[77])
    @patch("app.features.issue_detection.service.list_recent_closed_issues", return_value=[])
    @patch("app.features.issue_detection.service.list_active_issues", return_value=[])
    @patch("app.features.issue_detection.service._encode_texts", return_value=[[1.0, 0.0]])
    @patch("app.features.issue_detection.service._generate_issue_metadata_with_retries")
    @patch("app.features.issue_detection.service._refine_candidate_clusters", side_effect=lambda clusters: clusters)
    @patch("app.features.issue_detection.service._micro_clusters_from_pending", return_value=[])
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
    @patch("app.features.issue_detection.service._build_issue_detection_llm_config")
    @patch("app.features.issue_detection.service.LlmClient")
    def test_cluster_failure_does_not_stop_next_cluster(
        self,
        _llm_client,
        _config,
        _pending_clusters,
        _micro_clusters,
        _refine_clusters,
        generate_metadata,
        _encode,
        _active_issues,
        _recent_closed_issues,
        _create_issue,
        _refresh_issue_metadata,
        _apply_results,
        mark_cluster_failed,
    ) -> None:
        generate_metadata.side_effect = [
            None,
            {
                "issue_name": "Layanan publik terganggu",
                "issue_scope": "GENERAL",
                "is_valid_issue": True,
                "is_single_event": True,
                "event_type": "service disruption",
                "main_entity": "Dinas",
                "location": "Jakarta",
                "event_date": "2026-07-23",
                "canonical_event_summary": "Gangguan layanan publik di Jakarta",
            },
        ]

        with patch("app.features.issue_detection.service._capture_preexisting_issue_ids", return_value=set()), patch(
            "app.features.issue_detection.service.detect_and_merge_existing_issues",
            return_value=0,
        ), patch(
            "app.features.issue_detection.service._reconcile_new_issues_with_preexisting",
            return_value=0,
        ):
            result = generate_issues(IssueDetectionRunRequest(batch_size=10))

        self.assertEqual(result.issues_created, 1)
        self.assertEqual(result.failed, 3)
        mark_cluster_failed.assert_called_once()


class IssueDetectionFrontendStaticTests(unittest.TestCase):
    def test_issue_detection_page_has_merge_backfill_button_trigger_and_summary(self) -> None:
        repo_root = Path(__file__).resolve().parents[3]
        page = (
            repo_root
            / "apps"
            / "web"
            / "src"
            / "features"
            / "issue-detection"
            / "pages"
            / "IssueDetectionPage.tsx"
        ).read_text(encoding="utf-8")
        api = (
            repo_root
            / "apps"
            / "web"
            / "src"
            / "lib"
            / "api"
            / "issue-detection.ts"
        ).read_text(encoding="utf-8")

        self.assertIn("Run Merge Issue Backfill?", page)
        self.assertIn("Run Backfill", page)
        self.assertIn("Merge Issue Backfill", page)
        self.assertIn("runIssueMergeBackfill", page)
        self.assertIn("getIssueMergeHistory", page)
        self.assertIn("merge-history", page)
        self.assertIn("Refresh History", page)
        self.assertIn("processed_issues", page)
        self.assertIn("candidate_pairs", page)
        self.assertIn("auto_merged", page)
        self.assertIn("do_not_merge", page)
        self.assertIn("/issue-detection/merge-backfill", api)
        self.assertIn("/issue-detection/merge-history", api)


class IssueDetectionTaskTests(unittest.TestCase):
    @patch(
        "app.features.issue_detection.router.list_issue_merge_history",
        return_value=[
            {
                "id": 1,
                "survivor_issue_id": 10,
                "survivor_issue_name": "Issue survivor",
                "survivor_issue_status": "ACTIVE",
                "source_issue_id": 11,
                "source_issue_name": "Issue source",
                "source_issue_status": "MERGED",
                "decision": "AUTO_MERGE",
                "merge_score": 0.92,
                "shared_case_anchors": ["entity"],
                "conflict_reasons": [],
                "reason": "auto_merge_by_embedding_and_metadata",
                "created_at": "2026-08-18T10:00:00+07:00",
            }
        ],
    )
    def test_get_issue_detection_merge_history_endpoint_returns_audit_rows(self, list_history) -> None:
        response = get_issue_detection_merge_history(platform="instagram", limit=25)
        body = json.loads(response.body)

        list_history.assert_called_once()
        self.assertEqual(list_history.call_args.kwargs["platform"], "instagram")
        self.assertEqual(list_history.call_args.kwargs["limit"], 25)
        self.assertEqual(body["data"]["items"][0]["decision"], "AUTO_MERGE")
        self.assertEqual(body["data"]["items"][0]["source_issue_id"], 11)

    @patch("app.features.issue_detection.router.enqueue_issue_detection", return_value="task-backfill")
    def test_run_issue_merge_backfill_endpoint_dispatches_tracked_job(self, enqueue) -> None:
        response = run_issue_merge_backfill(IssueDetectionRunRequest(platform="instagram", batch_size=25))
        body = json.loads(response.body)

        enqueue.assert_called_once()
        self.assertEqual(enqueue.call_args.args[0], "merge_issue_backfill")
        self.assertEqual(body["data"]["task_id"], "task-backfill")
        self.assertEqual(body["data"]["step"], "merge_issue_backfill")
        self.assertEqual(body["data"]["requested_batch_size"], 25)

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
                "backfill_mode": False,
            },
        )

    @patch("app.tasks.issue_detection.run_pipeline_issue_detection_task.delay")
    def test_enqueue_pipeline_issue_detection_returns_task_id(self, delay) -> None:
        delay.return_value = SimpleNamespace(id="task-pipeline-issue")

        task_id = enqueue_pipeline_issue_detection(
            platform="instagram",
            cycle_id="cycle-123",
            job_id="job-123",
        )

        self.assertEqual(task_id, "task-pipeline-issue")
        delay.assert_called_once_with("instagram", "cycle-123", "job-123")


if __name__ == "__main__":
    unittest.main()
