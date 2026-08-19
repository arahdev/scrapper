import unittest
from unittest.mock import patch

from app.features.comment_enrichment.emotion import LexiconEmotionProvider
from app.features.comment_enrichment.schemas import CommentEnrichmentRunRequest
from app.features.comment_enrichment.sentiment import LexiconSentimentProvider
from app.features.comment_enrichment.service import default_comment_enrichment_steps
from app.features.pipeline.schemas import PipelineStageProgress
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
    def test_lexicon_sentiment_provider_labels_negative_text(self) -> None:
        provider = LexiconSentimentProvider(model_name="test-sentiment")

        result = provider.predict(["Pelayanan buruk dan sangat mengecewakan"])[0]

        self.assertEqual(result.sentiment, "NEGATIVE")
        self.assertGreater(result.sentiment_score, 0.5)
        self.assertEqual(result.sentiment_model, "test-sentiment")

    def test_lexicon_emotion_provider_labels_fear_text(self) -> None:
        provider = LexiconEmotionProvider(model_name="test-emotion")

        result = provider.predict(["Warga cemas dan takut melihat situasi ini"])[0]

        self.assertEqual(result.emotion, "FEAR")
        self.assertGreater(result.emotion_score, 0.5)
        self.assertEqual(result.emotion_model, "test-emotion")

    def test_default_steps_follow_feature_flags(self) -> None:
        with patch("app.features.comment_enrichment.service.settings.comment_enrich_sentiment_enabled", True), patch(
            "app.features.comment_enrichment.service.settings.comment_enrich_emotion_enabled", False
        ), patch("app.features.comment_enrichment.service.settings.comment_enrich_embedding_enabled", True):
            self.assertEqual(default_comment_enrichment_steps(), ["sentiment", "embedding"])


if __name__ == "__main__":
    unittest.main()
