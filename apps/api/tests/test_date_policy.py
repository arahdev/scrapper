from __future__ import annotations

import unittest
from datetime import UTC, date, datetime

from fastapi import HTTPException

from app.features.shared.date_policy import resolve_effective_date_range


class EffectiveDateRangeTests(unittest.TestCase):
    def test_no_dates_uses_default_range_from_current_date(self) -> None:
        effective = resolve_effective_date_range(
            date_from=None,
            date_to=None,
            current_date=datetime(2026, 8, 30, 12, 0, tzinfo=UTC),
        )

        self.assertEqual(effective.date_from, date(2026, 8, 24))
        self.assertEqual(effective.date_to, date(2026, 8, 30))
        self.assertEqual(effective.range_days, 7)

    def test_valid_custom_range_is_accepted(self) -> None:
        effective = resolve_effective_date_range(
            date_from=date(2026, 8, 1),
            date_to=date(2026, 8, 30),
            current_date=date(2026, 8, 30),
        )

        self.assertEqual(effective.range_days, 30)

    def test_exactly_maximum_range_is_accepted(self) -> None:
        effective = resolve_effective_date_range(
            date_from=date(2026, 6, 2),
            date_to=date(2026, 8, 30),
            current_date=date(2026, 8, 30),
        )

        self.assertEqual(effective.range_days, 90)

    def test_range_above_maximum_is_rejected(self) -> None:
        with self.assertRaises(HTTPException) as context:
            resolve_effective_date_range(
                date_from=date(2026, 6, 1),
                date_to=date(2026, 8, 30),
                current_date=date(2026, 8, 30),
            )

        self.assertEqual(context.exception.status_code, 422)
        self.assertEqual(context.exception.detail, "Rentang tanggal maksimum 90 hari.")

    def test_date_from_after_date_to_is_rejected(self) -> None:
        with self.assertRaises(HTTPException) as context:
            resolve_effective_date_range(
                date_from=date(2026, 8, 31),
                date_to=date(2026, 8, 30),
                current_date=date(2026, 8, 30),
            )

        self.assertEqual(context.exception.status_code, 422)
        self.assertEqual(context.exception.detail, "date_from tidak boleh lebih besar dari date_to.")

    def test_only_date_from_uses_current_date_as_date_to(self) -> None:
        effective = resolve_effective_date_range(
            date_from=date(2026, 8, 20),
            date_to=None,
            current_date=date(2026, 8, 30),
        )

        self.assertEqual(effective.date_from, date(2026, 8, 20))
        self.assertEqual(effective.date_to, date(2026, 8, 30))
        self.assertEqual(effective.range_days, 11)

    def test_only_date_to_uses_default_range_ending_on_date_to(self) -> None:
        effective = resolve_effective_date_range(
            date_from=None,
            date_to=date(2026, 8, 30),
            current_date=date(2026, 9, 3),
        )

        self.assertEqual(effective.date_from, date(2026, 8, 24))
        self.assertEqual(effective.date_to, date(2026, 8, 30))
        self.assertEqual(effective.range_days, 7)


if __name__ == "__main__":
    unittest.main()
