import unittest
from unittest.mock import MagicMock, patch

from app.features.content_management.repository import get_content_comment_analysis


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


if __name__ == "__main__":
    unittest.main()
