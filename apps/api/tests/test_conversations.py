from __future__ import annotations

import os
import unittest
from datetime import date, datetime
from unittest.mock import patch

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.features.analytics.repository import build_filters
from app.features.conversations import repository, service
from app.features.conversations.polarization import calculate_polarization_score, polarization_level
from app.features.portal.schemas import PortalQuery


class ConversationPolarizationTests(unittest.TestCase):
    def test_minimum_sample_threshold_prevents_tiny_polarized_ranking(self) -> None:
        self.assertEqual(calculate_polarization_score(positive=3, negative=3, neutral=0), 0.0)
        self.assertIsNone(polarization_level(0.0))

    def test_balanced_non_neutral_audience_scores_high(self) -> None:
        score = calculate_polarization_score(positive=45, negative=45, neutral=10)

        self.assertGreater(score, 0.7)
        self.assertEqual(polarization_level(score), "HIGH")


class ConversationRepositoryContractTests(unittest.TestCase):
    @patch("app.features.conversations.repository.db_connection")
    def test_list_conversations_filters_eligible_content_before_pagination(self, db_connection) -> None:
        connection = db_connection.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (1,)
        cursor.fetchall.return_value = [
            (
                42,
                "kompascom",
                "instagram",
                datetime(2026, 8, 30, 12, 0),
                "Caption penting",
                "https://example.test/42",
                80,
                20,
                50,
                10,
                "ANGER",
                3,
            )
        ]
        filters = build_filters(date_from=date(2026, 8, 24), date_to=date(2026, 8, 30), platform="instagram")

        response = repository.list_conversations(filters, page=1, page_size=12, sort="most_discussed")

        count_sql = cursor.execute.call_args_list[0].args[0]
        list_sql = cursor.execute.call_args_list[1].args[0]
        self.assertIn("where analyzed_comments > 0", count_sql.lower())
        self.assertIn("where analyzed_comments > 0", list_sql.lower())
        final_where = list_sql.lower().rindex("where analyzed_comments > 0")
        final_order = list_sql.lower().rindex("order by")
        final_limit = list_sql.lower().rindex("limit")
        self.assertLess(final_where, final_order)
        self.assertLess(final_order, final_limit)
        self.assertNotIn("embedding", list_sql.lower())
        self.assertEqual(response["items"][0]["analyzed_comments"], 80)
        self.assertEqual(response["total_items"], 1)

    @patch("app.features.conversations.repository.db_connection")
    def test_cluster_count_uses_cached_cluster_runs(self, db_connection) -> None:
        connection = db_connection.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (0,)
        cursor.fetchall.return_value = []
        filters = build_filters(date_from=date(2026, 8, 24), date_to=date(2026, 8, 30), platform="instagram")

        repository.list_conversations(filters, page=1, page_size=12, sort="most_discussed")

        list_sql = cursor.execute.call_args_list[1].args[0].lower()
        self.assertIn("social_comment_cluster_runs", list_sql)
        self.assertIn("cluster_count", list_sql)
        self.assertNotIn("social_comment_cluster_points", list_sql)

    @patch("app.features.conversations.repository.db_connection")
    def test_sentiment_trend_returns_backend_share_percentages(self, db_connection) -> None:
        connection = db_connection.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [(date(2026, 8, 30), 20, 70, 10)]
        filters = build_filters(date_from=date(2026, 8, 24), date_to=date(2026, 8, 30), platform="instagram")

        response = repository.get_sentiment_trend(filters)

        self.assertEqual(response[0]["positive_percentage"], 20.0)
        self.assertEqual(response[0]["negative_percentage"], 70.0)
        self.assertEqual(response[0]["neutral_percentage"], 10.0)


class ConversationServiceContractTests(unittest.TestCase):
    @patch("app.features.conversations.service.repository.get_sentiment_trend")
    @patch("app.features.conversations.service.repository.get_emotion_distribution")
    @patch("app.features.conversations.service.repository.get_sentiment_distribution")
    @patch("app.features.conversations.service.repository.get_fastest_sentiment_shift")
    @patch("app.features.conversations.service.repository.get_highlight_conversation")
    @patch("app.features.conversations.service.repository.get_conversation_summary")
    @patch("app.features.conversations.service.repository.list_conversations")
    def test_service_masks_sources_and_attaches_polarization_without_embeddings(
        self,
        list_conversations_mock,
        get_summary_mock,
        get_highlight_mock,
        get_shift_mock,
        get_sentiment_mock,
        get_emotion_mock,
        get_trend_mock,
    ) -> None:
        item = {
            "content_id": 42,
            "source": "ridwan_hafidz12",
            "platform": "instagram",
            "published_at": datetime(2026, 8, 30, 12, 0),
            "text_preview": "Caption penting",
            "content_url": "https://example.test/42",
            "analyzed_comments": 100,
            "sentiment": {"positive": 45, "negative": 45, "neutral": 10},
            "sentiment_percentages": {"positive": 45.0, "negative": 45.0, "neutral": 10.0},
            "dominant_emotion": "ANGER",
            "cluster_count": 4,
        }
        list_conversations_mock.return_value = {
            "items": [item],
            "page": 1,
            "page_size": 12,
            "total_items": 1,
            "total_pages": 1,
        }
        get_summary_mock.return_value = {
            "comments_analyzed": 100,
            "contents_analyzed": 1,
            "negative_sentiment_percentage": 45.0,
            "dominant_emotion": "ANGER",
        }
        get_highlight_mock.return_value = item
        get_shift_mock.return_value = {"available": False, "reason": repository.NO_FASTEST_SHIFT_REASON}
        get_sentiment_mock.return_value = [{"label": "NEGATIVE", "count": 45, "percentage": 45.0}]
        get_emotion_mock.return_value = [{"label": "ANGER", "count": 60, "percentage": 60.0}]
        get_trend_mock.return_value = []

        response = service.list_conversations(
            PortalQuery(date_from=date(2026, 8, 24), date_to=date(2026, 8, 30), platform="instagram"),
            page=1,
            page_size=12,
            sort="most_discussed",
        )
        payload = response.model_dump()

        self.assertEqual(payload["items"][0]["source"], "rid***12")
        self.assertEqual(payload["items"][0]["polarization_level"], "HIGH")
        self.assertNotIn("embedding", str(payload).lower())


if __name__ == "__main__":
    unittest.main()
