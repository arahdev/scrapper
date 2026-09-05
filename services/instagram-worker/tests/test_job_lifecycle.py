from datetime import UTC, datetime
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from app.contracts import ScrapeJob
from app.routers.jobs import _prepare_result_payload, execute_job


class JobLifecycleTests(unittest.TestCase):
    def _job(self) -> ScrapeJob:
        return ScrapeJob(
            job_id=uuid4(),
            service="instagram",
            target_url="https://instagram.com/example",
            status="running",
            created_at=datetime.now(UTC),
            extraction_mode="caption",
            extraction_profile=None,
            execution_options=None,
        )

    def test_successful_job_closes_page_without_dropping_context(self) -> None:
        session = Mock()
        session.status.return_value = {
            "has_browser": True,
            "has_context": True,
            "has_page": True,
        }
        session.open.return_value = {
            "extraction_mode": "caption",
            "raw_rows": [{"post_url": "https://instagram.com/p/abc"}],
        }

        with patch("app.routers.jobs.SESSION", session), patch("app.routers.jobs.logger.warning") as log_warning:
            result = execute_job(self._job())

        self.assertEqual(result.status, "succeeded")
        session.open.assert_called_once()
        session.close_page.assert_called_once()
        self.assertEqual(log_warning.call_count, 3)

    def test_failed_job_still_closes_page(self) -> None:
        session = Mock()
        session.status.return_value = {
            "has_browser": True,
            "has_context": True,
            "has_page": True,
        }
        session.open.side_effect = RuntimeError("crawl failed")

        with patch("app.routers.jobs.SESSION", session), patch("app.routers.jobs.logger.warning") as log_warning:
            result = execute_job(self._job())

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error, "crawl failed")
        session.close_page.assert_called_once()
        self.assertEqual(log_warning.call_count, 3)

    def test_processing_rows_are_removed_from_default_response(self) -> None:
        payload = {
            "raw_rows": [{"id": 1}],
            "processing_rows": [{"id": 1}, {"id": 2}],
        }

        compact = _prepare_result_payload(payload, include_processing_rows=False)

        self.assertNotIn("processing_rows", compact)
        self.assertEqual(compact["raw_rows"], [{"id": 1}])
        self.assertIn("processing_rows", payload)


if __name__ == "__main__":
    unittest.main()
