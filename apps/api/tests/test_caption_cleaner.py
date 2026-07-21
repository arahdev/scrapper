import unittest

from app.services.content.caption_clean_backfill import _build_updates
from app.services.content.caption_cleaner import MAX_CHARACTERS, clean_caption


class CaptionCleanerTests(unittest.TestCase):
    def test_clean_caption_applies_pipeline_rules(self) -> None:
        caption_raw = (
            "Promo\u200b terbaru!!!\r\n"
            "Cek detailnya di https://example.com/product @brand #promo\n\n"
            "Link di bio\n\n"
            "Promo terbaru!!!\n"
            "Cek detailnya di https://example.com/product @brand #promo\n\n"
            "Insight kedua tentang produk.\n\n"
            "Insight ketiga tentang audiens.\n\n"
            "Insight keempat tidak ikut."
        )

        caption_cleaned = clean_caption(caption_raw)

        self.assertEqual(
            caption_cleaned,
            "Promo terbaru!!! Cek detailnya di brand\n"
            "Insight kedua tentang produk.\n"
            "Insight ketiga tentang audiens.",
        )
        self.assertNotIn("\n\n", caption_cleaned or "")
        self.assertNotIn("@brand", caption_cleaned or "")
        self.assertIn("brand", caption_cleaned or "")

    def test_clean_caption_returns_none_when_only_noise_remains(self) -> None:
        caption_cleaned = clean_caption("https://example.com #tag\n\nLink di bio")

        self.assertIsNone(caption_cleaned)

    def test_clean_caption_keeps_mention_text_without_at_mark(self) -> None:
        caption_cleaned = clean_caption("Kolaborasi bareng @brand.id dan @alice")

        self.assertEqual(caption_cleaned, "Kolaborasi bareng brand.id dan alice")

    def test_clean_caption_limits_to_max_characters_on_word_boundary(self) -> None:
        caption_cleaned = clean_caption("a" * (MAX_CHARACTERS + 10) + " selesai")

        self.assertIsNotNone(caption_cleaned)
        self.assertLessEqual(len(caption_cleaned or ""), MAX_CHARACTERS)


class CaptionCleanBackfillTests(unittest.TestCase):
    def test_build_updates_only_returns_changed_rows(self) -> None:
        updates = _build_updates(
            [
                (1, "Halo @user #tag https://example.com", "Halo"),
                (2, "Link di bio @user #tag", "Link di bio @user #tag"),
                (3, "Konten baru #tag", None),
            ]
        )

        self.assertEqual(
            updates,
            [
                (1, "Halo user", "Halo"),
                (2, "Link di bio user", "Link di bio @user #tag"),
                (3, "Konten baru", None),
            ],
        )


if __name__ == "__main__":
    unittest.main()
