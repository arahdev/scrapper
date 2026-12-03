import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")

from app.features.comment_enrichment.emotion import (
    EmotionResult,
    emotion_result_from_prediction,
)
from app.features.comment_enrichment.comment_filter import classify_comment, has_emoji
from app.features.comment_enrichment.onnx_text_classification import (
    ClassificationPrediction,
    _load_tokenizer,
    classify_logits,
    normalize_comment_text,
    validate_expected_labels,
)
from app.features.comment_enrichment.schemas import (
    CommentEnrichmentRunRequest,
    CommentEnrichmentSummary,
)
from app.features.comment_enrichment.sentiment import OnnxSentimentProvider, SentimentResult
from app.features.comment_enrichment.service import (
    default_comment_enrichment_steps,
    run_comment_enrichment,
)
from app.features.pipeline.schemas import PipelineStageProgress
from app.repositories.comment_enrichment_repository import (
    PROCESSING_STALE_INTERVAL,
    claim_comment_enrichment_candidates,
    mark_comment_steps_skipped,
)
from app.services.pipeline.helpers import stage6_progress


class CommentEnrichmentSchemaTests(unittest.TestCase):
    def test_run_request_deduplicates_steps(self) -> None:
        payload = CommentEnrichmentRunRequest(
            max_items=10,
            steps=["sentiment", "sentiment", "embedding"],
        )

        self.assertEqual(payload.steps, ["sentiment", "embedding"])

    def test_stage6_progress_is_supported_by_pipeline_schema(self) -> None:
        progress = PipelineStageProgress(
            job_6=stage6_progress(
                selected=300,
                processed=178,
                failed=3,
                progress_percentage=59.33,
                current_step="sentiment",
                run_mode="MANUAL",
            )
        )

        self.assertEqual(progress.job_6.processed, 178)
        self.assertEqual(progress.job_6.current_step, "sentiment")


class CommentEnrichmentProviderTests(unittest.TestCase):
    def test_comment_text_classifier_matches_enrichment_eligibility_examples(self) -> None:
        cases = {
            "pelayanannya bagus": "TEXT",
            "pelayanannya bagus 👍🔥": "TEXT_WITH_EMOJI",
            "😂😂🔥": "EMOJI_ONLY",
            "❤️": "EMOJI_ONLY",
            "👨‍👩‍👧‍👦": "EMOJI_ONLY",
            "👍🏽👍🏽": "EMOJI_ONLY",
            "!!!...": "INVALID",
            "   ": "INVALID",
            None: "INVALID",
            "": "INVALID",
            "100%": "TEXT",
            "123 👍": "TEXT_WITH_EMOJI",
        }

        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(classify_comment(value), expected)

    def test_emoji_detection_covers_common_unicode_sequences(self) -> None:
        for value in ["❤️", "👍🏽", "🇮🇩", "👨‍👩‍👧‍👦", "👩‍💻"]:
            with self.subTest(value=value):
                self.assertTrue(has_emoji(value))

    def test_sentiment_mapping_follows_local_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = _write_config(
                Path(tmp),
                {"0": "positive", "1": "neutral", "2": "negative"},
            )

            labels = validate_expected_labels(
                config_path,
                expected_labels={0: "POSITIVE", 1: "NEUTRAL", 2: "NEGATIVE"},
                model_kind="sentiment",
            )
            prediction = classify_logits([5.0, 1.0, 0.0], labels)

            self.assertEqual(prediction.label, "POSITIVE")
            self.assertGreater(prediction.score, 0.9)

    def test_emotion_mapping_and_neutral_threshold(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = _write_config(
                Path(tmp),
                {"0": "anger", "1": "fear", "2": "sadness", "3": "joy"},
            )

            labels = validate_expected_labels(
                config_path,
                expected_labels={0: "ANGER", 1: "FEAR", 2: "SADNESS", 3: "JOY"},
                model_kind="emotion",
            )
            prediction = classify_logits([0.2, 0.1, 0.0, 3.0], labels)

            self.assertEqual(prediction.label, "JOY")
            neutral = emotion_result_from_prediction(
                ClassificationPrediction(label="ANGER", score=0.43),
                model_name="test-emotion",
                neutral_threshold=0.60,
            )
            self.assertEqual(neutral.emotion, "NEUTRAL")
            self.assertEqual(neutral.emotion_score, 0.43)

    def test_light_normalization_keeps_punctuation_and_negation(self) -> None:
        text = normalize_comment_text("  tidak    sukaaaa!!!  :) ")

        self.assertEqual(text, "tidak sukaaa!!! :)")

    def test_emotion_tokenizer_uses_local_bert_vocab_with_slow_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tokenizer_dir = Path(tmp)
            (tokenizer_dir / "vocab.txt").write_text("[PAD]\n[UNK]\n[CLS]\n[SEP]\n[MASK]\nuji\n", encoding="utf-8")
            with patch("transformers.BertTokenizerFast.from_pretrained", side_effect=TypeError("spm failed")) as fast, patch(
                "transformers.BertTokenizer.from_pretrained",
                return_value="slow-bert-tokenizer",
            ) as slow:
                tokenizer = _load_tokenizer(tokenizer_dir, tokenizer_kind="bert", model_kind="emotion")

        self.assertEqual(tokenizer, "slow-bert-tokenizer")
        fast.assert_called_once_with(str(tokenizer_dir), local_files_only=True)
        slow.assert_called_once_with(str(tokenizer_dir), local_files_only=True)

    def test_missing_local_sentiment_model_fails_fast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = _write_config(
                Path(tmp),
                {"0": "positive", "1": "neutral", "2": "negative"},
            )

            with self.assertRaisesRegex(ValueError, "ONNX model tidak ditemukan"):
                OnnxSentimentProvider(
                    model_path=str(config_path.parent / "missing.onnx"),
                    tokenizer_name=str(config_path.parent),
                    model_name="test-sentiment",
                    max_length=128,
                )

    def test_default_steps_follow_feature_flags(self) -> None:
        with patch("app.features.comment_enrichment.service.settings.comment_enrich_sentiment_enabled", True), patch(
            "app.features.comment_enrichment.service.settings.comment_enrich_emotion_enabled", False
        ), patch("app.features.comment_enrichment.service.settings.comment_enrich_embedding_enabled", True):
            self.assertEqual(default_comment_enrichment_steps(), ["sentiment", "embedding"])


class CommentEnrichmentRepositoryTests(unittest.TestCase):
    @patch("app.repositories.comment_enrichment_repository.db_connection")
    def test_claim_candidates_prioritizes_newest_parent_content(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = []

        candidates = claim_comment_enrichment_candidates(
            platform="instagram",
            steps=["sentiment"],
            limit=30,
        )

        query, params = cursor.execute.call_args.args
        normalized = query.lower()
        self.assertEqual(candidates, [])
        self.assertIn("from social_comments c", normalized)
        self.assertIn("join social_contents content", normalized)
        self.assertIn("content.id = c.content_id", normalized)
        self.assertIn("content.platform = c.platform", normalized)
        self.assertIn(
            "order by coalesce(content.published_at, content.created_at) desc nulls last",
            normalized,
        )
        self.assertIn("content.id desc", normalized)
        self.assertIn("c.commented_at asc nulls last", normalized)
        self.assertIn("c.id asc", normalized)
        self.assertEqual(params, ("instagram", PROCESSING_STALE_INTERVAL, 30))

    @patch("app.repositories.comment_enrichment_repository.db_connection")
    def test_mark_comment_steps_skipped_uses_terminal_skipped_status(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        mark_comment_steps_skipped(
            comment_ids=[10, 11],
            steps=["sentiment", "embedding"],
            reason="Skipped comment enrichment: EMOJI_ONLY",
        )

        query, params = cursor.execute.call_args.args
        normalized = query.lower()
        self.assertIn("sentiment_status = 'skipped'", normalized)
        self.assertIn("embedding_status = 'skipped'", normalized)
        self.assertNotIn("emotion_status = 'skipped'", normalized)
        self.assertEqual(params[0], "Skipped comment enrichment: EMOJI_ONLY")
        self.assertEqual(params[1], "Skipped comment enrichment: EMOJI_ONLY")
        self.assertEqual(params[-1], [10, 11])


class CommentEnrichmentServiceLifecycleTests(unittest.TestCase):
    def test_non_processable_comments_are_skipped_before_provider_batches(self) -> None:
        class FakeSentimentProvider:
            model_name = "fake-sentiment"

            def predict(self, texts: list[str]) -> list[SentimentResult]:
                self.seen_texts = texts
                return [SentimentResult("POSITIVE", 0.91, self.model_name) for _ in texts]

            def close(self) -> None:
                return None

        provider = FakeSentimentProvider()
        mark_skipped = Mock()
        result = _run_service_with_candidates(
            [
                {"id": 1, "comment_text": "😂😂🔥", "plan_steps": ["sentiment"]},
                {"id": 2, "comment_text": "bagus 👍", "plan_steps": ["sentiment"]},
                {"id": 3, "comment_text": "!!!...", "plan_steps": ["sentiment"]},
            ],
            steps=["sentiment"],
            patches=[
                patch(
                    "app.features.comment_enrichment.service.build_sentiment_provider",
                    return_value=provider,
                ),
                patch("app.features.comment_enrichment.service.mark_comment_steps_skipped", mark_skipped),
            ],
        )

        self.assertEqual(result.selected, 1)
        self.assertEqual(result.failed, 0)
        self.assertEqual(provider.seen_texts, ["bagus 👍"])
        self.assertEqual(mark_skipped.call_count, 2)
        skipped_comment_ids = {
            call.kwargs["comment_ids"][0]
            for call in mark_skipped.call_args_list
        }
        self.assertEqual(skipped_comment_ids, {1, 3})

    def test_sentiment_provider_closes_before_emotion_loads(self) -> None:
        events: list[str] = []

        class FakeSentimentProvider:
            model_name = "fake-sentiment"

            def predict(self, texts: list[str]) -> list[SentimentResult]:
                events.append("sentiment_predict")
                return [SentimentResult("POSITIVE", 0.91, self.model_name) for _ in texts]

            def close(self) -> None:
                events.append("sentiment_close")

        class FakeEmotionProvider:
            model_name = "fake-emotion"

            def predict(self, texts: list[str]) -> list[EmotionResult]:
                events.append("emotion_predict")
                return [EmotionResult("JOY", 0.87, self.model_name) for _ in texts]

            def close(self) -> None:
                events.append("emotion_close")

        def build_emotion_provider() -> FakeEmotionProvider:
            events.append("emotion_load")
            self.assertIn("sentiment_close", events)
            return FakeEmotionProvider()

        result = _run_service_with_candidates(
            [{"id": 1, "comment_text": "bagus", "plan_steps": ["sentiment", "emotion"]}],
            steps=["sentiment", "emotion"],
            patches=[
                patch(
                    "app.features.comment_enrichment.service.build_sentiment_provider",
                    return_value=FakeSentimentProvider(),
                ),
                patch(
                    "app.features.comment_enrichment.service.build_emotion_provider",
                    side_effect=build_emotion_provider,
                ),
                patch("app.features.comment_enrichment.service.save_comment_emotion_results"),
            ],
        )

        self.assertEqual(result.failed, 0)
        self.assertEqual(events, ["sentiment_predict", "sentiment_close", "emotion_load", "emotion_predict", "emotion_close"])

    def test_selective_sentiment_run_does_not_load_emotion_or_embedding(self) -> None:
        class FakeSentimentProvider:
            model_name = "fake-sentiment"

            def predict(self, texts: list[str]) -> list[SentimentResult]:
                return [SentimentResult("NEUTRAL", 0.64, self.model_name) for _ in texts]

            def close(self) -> None:
                return None

        result = _run_service_with_candidates(
            [{"id": 1, "comment_text": "biasa saja", "plan_steps": ["sentiment"]}],
            steps=["sentiment"],
            patches=[
                patch(
                    "app.features.comment_enrichment.service.build_sentiment_provider",
                    return_value=FakeSentimentProvider(),
                ),
                patch(
                    "app.features.comment_enrichment.service.build_emotion_provider",
                    side_effect=AssertionError("emotion provider should not load"),
                ),
                patch(
                    "app.features.comment_enrichment.service.encode_comment_embeddings",
                    side_effect=AssertionError("embedding should not load"),
                ),
            ],
        )

        self.assertEqual(result.failed, 0)
        self.assertEqual([item.step for item in result.step_results], ["sentiment"])

    def test_missing_model_marks_step_failed_without_fallback(self) -> None:
        mark_failed = Mock()
        result = _run_service_with_candidates(
            [{"id": 1, "comment_text": "bagus", "plan_steps": ["sentiment"]}],
            steps=["sentiment"],
            patches=[
                patch(
                    "app.features.comment_enrichment.service.build_sentiment_provider",
                    side_effect=ValueError("missing local ONNX model"),
                ),
                patch("app.features.comment_enrichment.service.mark_comment_step_failed", mark_failed),
            ],
        )

        self.assertEqual(result.step_results[0].failed, 1)
        mark_failed.assert_called_once()


def _run_service_with_candidates(
    candidates: list[dict[str, object]],
    *,
    steps: list[str],
    patches: list[object],
):
    base_patches = [
        patch("app.features.comment_enrichment.service.claim_comment_enrichment_candidates", return_value=candidates),
        patch("app.features.comment_enrichment.service.count_comment_enrichment_candidates", return_value=0),
        patch("app.features.comment_enrichment.service.save_comment_sentiment_results"),
        patch("app.features.comment_enrichment.service._summary", return_value=CommentEnrichmentSummary()),
        patch("app.features.comment_enrichment.service._recent_items", return_value=[]),
    ]
    active_patches = [item.start() for item in [*base_patches, *patches]]
    try:
        return run_comment_enrichment(
            CommentEnrichmentRunRequest(max_items=10, steps=steps),
            run_mode="MANUAL",
        )
    finally:
        for item in reversed([*base_patches, *patches]):
            item.stop()
        active_patches.clear()


def _write_config(directory: Path, id2label: dict[str, str]) -> Path:
    path = directory / "config.json"
    path.write_text(json.dumps({"id2label": id2label}), encoding="utf-8")
    return path


if __name__ == "__main__":
    unittest.main()
