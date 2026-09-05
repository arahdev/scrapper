import unittest
from unittest.mock import patch

from app.services.post_scroll import run_post_scroll_loop


class PostScrollPayloadTests(unittest.TestCase):
    def test_raw_preview_is_capped_without_trimming_processing_rows(self) -> None:
        rows = [{"post_url": f"https://instagram.com/p/{index}"} for index in range(3)]

        with patch("app.services.post_scroll.settings.preview_row_limit", 2):
            result = run_post_scroll_loop(
                {
                    "processing_rows": rows,
                    "raw_rows": rows[:1],
                },
                {"max_scroll": 0},
            )

        self.assertEqual(result["processing_rows"], rows)
        self.assertEqual(result["raw_rows"], rows[:2])
        self.assertEqual(result["rows"], rows[:2])
        self.assertEqual(result["extracted_row_count"], 3)


if __name__ == "__main__":
    unittest.main()
