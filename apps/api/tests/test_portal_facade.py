from __future__ import annotations

import os
import unittest
from datetime import UTC, date, datetime
from unittest.mock import patch

from fastapi import HTTPException

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.features.analytics import repository as analytics_repository
from app.features.comment_enrichment.schemas import CommentEnrichmentSummary
from app.features.portal import service
from app.features.portal.dependencies import require_portal_user
from app.features.portal.schemas import PortalQuery
from app.main import app


class PortalRouteContractTests(unittest.TestCase):
    def test_portal_routes_are_registered_and_secured(self) -> None:
        routes = {route.path: route for route in app.routes}
        expected_routes = {
            "/portal/overview",
            "/portal/topics",
            "/portal/topics/{topic}",
            "/portal/analytics/sources",
            "/portal/analytics/engagement",
            "/portal/analytics/{dimension}",
            "/portal/issues",
            "/portal/issues/{issue_id}",
            "/portal/issues/{issue_id}/contents",
            "/portal/issues/{issue_id}/growth",
            "/portal/issues/{issue_id}/conversation",
            "/portal/conversations",
            "/portal/contents",
            "/portal/contents/{content_id}",
            "/portal/contents/{content_id}/comments",
            "/portal/contents/{content_id}/comment-analysis",
            "/portal/contents/high-engagement",
            "/portal/comment-coverage",
            "/portal/geo/summary",
            "/portal/geo/regions",
            "/portal/geo/regions/{region_code}",
            "/portal/geo/regions/{region_code}/contents",
            "/portal/geo/regions/{region_code}/issues",
            "/portal/geo/points",
            "/portal/geo/growth",
        }

        self.assertTrue(expected_routes.issubset(routes))
        for path in expected_routes:
            dependant = getattr(routes[path], "dependant", None)
            dependency_calls = {dependency.call for dependency in getattr(dependant, "dependencies", [])}
            self.assertIn(require_portal_user, dependency_calls, path)


class PortalServiceContractTests(unittest.TestCase):
    @patch("app.features.portal.service.issue_service.list_issue_summaries")
    def test_issue_list_hides_admin_only_issue_fields(self, list_issue_summaries_mock) -> None:
        now = datetime(2026, 8, 25, 4, 0, tzinfo=UTC)
        list_issue_summaries_mock.return_value = [
            {
                "id": 10,
                "issue_name": "Banjir Jakarta",
                "issue_scope": "REGIONAL",
                "primary_topic": "Bencana",
                "status": "ACTIVE",
                "content_count": 7,
                "first_seen_at": now,
                "last_seen_at": now,
                "prompt_version": "admin-only",
            }
        ]

        response = service.list_issues(platform="instagram")
        payload = response.items[0].model_dump()

        self.assertNotIn("prompt_version", payload)
        self.assertIsNone(payload["warning_signal"])
        self.assertFalse(payload["growth"]["available"])

    @patch("app.features.portal.service.issue_service.count_issue_summaries")
    @patch("app.features.portal.service.issue_service.list_issue_summaries")
    def test_issue_list_passes_quick_filter_and_pagination_to_shared_service(
        self,
        list_issue_summaries_mock,
        count_issue_summaries_mock,
    ) -> None:
        list_issue_summaries_mock.return_value = []
        count_issue_summaries_mock.return_value = {"total_items": 42, "total_pages": 3}

        response = service.list_issues(
            query=PortalQuery(
                date_from=date(2026, 8, 20),
                date_to=date(2026, 8, 26),
                platform="instagram",
            ),
            page=2,
            page_size=20,
            rapid_growth=True,
        )

        list_issue_summaries_mock.assert_called_once_with(
            platform="instagram",
            assignment_version=service.settings.issue_detection_assignment_version,
            limit=100,
            page=2,
            page_size=20,
            sort="recommended",
            include_history=False,
            status=None,
            rapid_growth=True,
            date_from=date(2026, 8, 20),
            date_to=date(2026, 8, 26),
            primary_topic=None,
            search=None,
        )
        count_issue_summaries_mock.assert_called_once_with(
            platform="instagram",
            assignment_version=service.settings.issue_detection_assignment_version,
            page_size=20,
            include_history=False,
            status=None,
            rapid_growth=True,
            date_from=date(2026, 8, 20),
            date_to=date(2026, 8, 26),
            primary_topic=None,
            search=None,
        )
        self.assertEqual(response.page, 2)
        self.assertEqual(response.page_size, 20)
        self.assertEqual(response.total_items, 42)
        self.assertEqual(response.total_pages, 3)

    @patch("app.features.portal.service.comment_analytics_service.get_issue_comments")
    @patch("app.features.portal.service.issue_service.get_issue_detail_with_cluster_view")
    def test_issue_detail_hides_similarity_diagnostics(self, issue_detail_mock, get_issue_comments_mock) -> None:
        get_issue_comments_mock.return_value = type(
            "CommentSummary",
            (),
            {
                "available": False,
                "status": "unavailable",
                "reason": "No comments",
                "issue_id": 10,
                "total_comments": 0,
                "analyzed_comment_count": 0,
                "sentiment_distribution": {},
                "emotion_distribution": {},
                "representative_comments": [],
            },
        )()
        now = datetime(2026, 8, 25, 4, 0, tzinfo=UTC)
        issue_detail_mock.return_value = {
            "id": 10,
            "issue_name": "Banjir Jakarta",
            "issue_scope": "REGIONAL",
            "primary_topic": "Bencana",
            "status": "ACTIVE",
            "content_count": 1,
            "first_seen_at": now,
            "last_seen_at": now,
            "prompt_version": "admin-only",
            "contents": [
                {
                    "content_id": 22,
                    "content_url": "https://example.test/content/22",
                    "content_type": "photo",
                    "media_type": "image/jpeg",
                    "media_url": "https://example.test/media/22.jpg",
                    "issue_assignment_status": "ASSIGNED",
                    "similarity": 0.91,
                    "cluster_probability": 0.83,
                }
            ],
            "cluster_diagnostics": {"mean_similarity": 0.91},
        }

        response = service.get_issue(issue_id=10, platform="instagram")
        payload = response.model_dump()

        self.assertNotIn("prompt_version", payload)
        self.assertNotIn("cluster_diagnostics", payload)
        self.assertNotIn("similarity", payload["contents"][0])
        self.assertEqual(payload["contents"][0]["media_url"], "https://example.test/media/22.jpg")
        self.assertEqual(payload["contents"][0]["author_username"], "-")
        self.assertFalse(payload["conversation"]["available"])

    @patch("app.features.portal.service.content_management_service.list_social_contents")
    def test_content_list_passes_source_detail_filters_to_shared_service(self, list_social_contents_mock) -> None:
        list_social_contents_mock.return_value = type(
            "ContentList",
            (),
            {"items": [], "page": 1, "page_size": 6, "total_items": 0, "total_pages": 0},
        )()

        service.list_contents(
            platform="instagram",
            page=1,
            page_size=6,
            published_from=date(2026, 8, 22),
            published_to=date(2026, 8, 28),
            primary_topic="Bencana",
            main_entity="Merapi",
            location="Yogyakarta",
            author_username="@merapi_uncover",
        )

        filters = list_social_contents_mock.call_args.args[0]
        self.assertEqual(filters.platform, "instagram")
        self.assertEqual(filters.published_from, date(2026, 8, 22))
        self.assertEqual(filters.published_to, date(2026, 8, 28))
        self.assertEqual(filters.primary_topic, "Bencana")
        self.assertEqual(filters.main_entity, "Merapi")
        self.assertEqual(filters.location, "Yogyakarta")
        self.assertEqual(filters.author_username, "@merapi_uncover")

    @patch("app.features.shared.date_policy.datetime")
    @patch("app.features.portal.service.content_management_service.list_social_contents")
    def test_content_list_applies_default_date_policy(self, list_social_contents_mock, datetime_mock) -> None:
        datetime_mock.now.return_value = datetime(2026, 8, 30, 12, 0, tzinfo=UTC)
        list_social_contents_mock.return_value = type(
            "ContentList",
            (),
            {"items": [], "page": 1, "page_size": 20, "total_items": 0, "total_pages": 0},
        )()

        service.list_contents(platform="instagram")

        filters = list_social_contents_mock.call_args.args[0]
        self.assertEqual(filters.published_from, date(2026, 8, 24))
        self.assertEqual(filters.published_to, date(2026, 8, 30))

    @patch("app.features.portal.service.content_management_service.list_social_contents")
    def test_content_list_rejects_range_above_policy_maximum(self, list_social_contents_mock) -> None:
        with self.assertRaises(HTTPException) as context:
            service.list_contents(
                platform="instagram",
                published_from=date(2026, 6, 1),
                published_to=date(2026, 8, 30),
            )

        self.assertEqual(context.exception.status_code, 422)
        list_social_contents_mock.assert_not_called()

    @patch("app.features.portal.service.content_management_service.get_social_content_comment_analysis")
    def test_content_comment_analysis_reuses_shared_service(self, get_comment_analysis_mock) -> None:
        get_comment_analysis_mock.return_value = type(
            "CommentAnalysis",
            (),
            {
                "model_dump": lambda self: {
                    "total_comments": 1,
                    "analyzed_comments": 1,
                    "sentiment_distribution": [],
                    "emotion_distribution": [],
                    "dominant_emotion": "JOY",
                    "top_comments": [
                        {
                            "id": 1,
                            "username": "ridwan_hafidz12",
                            "comment_text": "Setuju",
                            "like_count": 5,
                            "sentiment": "POSITIVE",
                            "emotion": "JOY",
                        }
                    ],
                    "clusters": [
                        {
                            "comment_id": 1,
                            "username": "polaroid.bapra",
                            "comment": "Setuju juga",
                            "like_count": 2,
                            "sentiment": "POSITIVE",
                            "emotion": "JOY",
                            "cluster_label": 0,
                            "x": 0.1,
                            "y": 0.2,
                        }
                    ],
                    "cluster_summary": {
                        "cluster_count": 0,
                        "clustered_comments": 0,
                        "noise_comments": 0,
                        "unclustered_comments": 0,
                        "unclustered_percentage": 0.0,
                    },
                    "cluster_groups": [
                        {
                            "cluster_label": 0,
                            "name": "Supportive",
                            "comment_count": 1,
                            "percentage": 100.0,
                            "dominant_sentiment": "POSITIVE",
                            "dominant_emotion": "JOY",
                            "sentiment_distribution": {"POSITIVE": 1},
                            "emotion_distribution": {"JOY": 1},
                            "representative_comments": [
                                {
                                    "comment_id": 1,
                                    "username": "bayurizkifaoji.official",
                                    "comment": "Setuju",
                                    "like_count": 5,
                                    "sentiment": "POSITIVE",
                                    "emotion": "JOY",
                                    "similarity": 0.98,
                                }
                            ],
                        }
                    ],
                    "comment_embeddings_available": False,
                }
            },
        )()

        response = service.get_content_comment_analysis(content_id=42, platform="instagram")

        self.assertEqual(response.top_comments[0].username, "rid***12")
        self.assertEqual(response.clusters[0].username, "pol***ra")
        self.assertEqual(response.cluster_groups[0].representative_comments[0].username, "bay***al")
        filters = get_comment_analysis_mock.call_args.args[1]
        self.assertEqual(filters.platform, "instagram")

    @patch("app.features.portal.service.comment_analytics_service.get_content_comments")
    @patch("app.features.portal.service.content_management_service.list_social_content_comments")
    @patch("app.features.portal.service.get_content")
    def test_content_comments_uses_paginated_shared_comment_list(
        self,
        get_content_mock,
        list_comments_mock,
        get_comment_summary_mock,
    ) -> None:
        get_content_mock.return_value = object()
        list_comments_mock.return_value = type(
            "CommentList",
            (),
            {
                "items": [
                    type(
                        "Comment",
                        (),
                        {
                            "model_dump": lambda self: {
                                "id": 7,
                                "content_id": 42,
                                "username": "rid***12",
                                "comment_text": "Setuju",
                                "like_count": 3,
                                "commented_at": None,
                                "sentiment": "POSITIVE",
                                "emotion": "JOY",
                            }
                        },
                    )()
                ],
                "page": 2,
                "page_size": 10,
                "total_items": 21,
                "total_pages": 3,
            },
        )()
        get_comment_summary_mock.return_value = type(
            "CommentSummary",
            (),
            {
                "available": True,
                "status": "available",
                "reason": None,
                "content_id": 42,
                "total_comments": 100,
                "analyzed_comment_count": 80,
                "sentiment_distribution": {"POSITIVE": 60, "NEGATIVE": 20},
                "emotion_distribution": {"JOY": 55, "ANGER": 25},
            },
        )()

        response = service.get_content_comments(
            content_id=42,
            platform="instagram",
            page=2,
            page_size=10,
            cluster_label=3,
        )

        self.assertEqual(response.items[0].username, "rid***12")
        self.assertEqual(response.items[0].text, "Setuju")
        self.assertEqual(response.page, 2)
        self.assertEqual(response.total_items, 21)
        self.assertEqual(list_comments_mock.call_args.kwargs["cluster_label"], 3)

    @patch("app.features.portal.service.content_management_service.get_social_content_detail")
    def test_content_detail_does_not_apply_portal_list_date_policy(self, get_detail_mock) -> None:
        get_detail_mock.return_value = {
            "id": 42,
            "platform": "instagram",
            "author_username": "ridwan_hafidz12",
            "caption": "Lama tapi masih boleh diakses via detail",
            "published_at": datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
            "enrichment_status": "DONE",
            "content_url": "https://example.test/42",
        }

        response = service.get_content(content_id=42, platform="instagram")

        self.assertEqual(response.id, 42)
        args = get_detail_mock.call_args.args
        self.assertEqual(args[0], 42)
        self.assertEqual(args[1].platform, "instagram")
        self.assertIsNone(args[1].published_from)
        self.assertIsNone(args[1].published_to)

    @patch("app.features.shared.date_policy.datetime")
    @patch("app.features.portal.service.geo_analytics_service.get_fastest_growing_region")
    @patch("app.features.geo_intelligence.repository.get_summary")
    def test_geo_summary_applies_default_date_policy(
        self,
        get_summary_mock,
        fastest_growth_mock,
        datetime_mock,
    ) -> None:
        datetime_mock.now.return_value = datetime(2026, 8, 30, 12, 0, tzinfo=UTC)
        get_summary_mock.return_value = {
            "total_geocoded_content": 0,
            "matched": 0,
            "partial_match": 0,
            "ambiguous": 0,
            "region_count": 0,
            "issue_count": 0,
            "top_province": None,
            "top_regency": None,
        }
        fastest_growth_mock.return_value = None

        response = service.get_geo_summary(PortalQuery(platform="instagram"))

        filters = get_summary_mock.call_args.args[0]
        self.assertEqual(filters.start_date, date(2026, 8, 24))
        self.assertEqual(filters.end_date, date(2026, 8, 30))
        self.assertEqual(response.filters.start_date, date(2026, 8, 24))
        growth_filters = fastest_growth_mock.call_args.kwargs["filters"]
        self.assertEqual(growth_filters.start_date, date(2026, 8, 24))
        self.assertEqual(growth_filters.end_date, date(2026, 8, 30))

    @patch("app.features.portal.service.geo_service.get_summary")
    def test_geo_summary_rejects_range_above_policy_maximum(self, get_summary_mock) -> None:
        with self.assertRaises(HTTPException) as context:
            service.get_geo_summary(
                PortalQuery(
                    date_from=date(2026, 6, 1),
                    date_to=date(2026, 8, 30),
                    platform="instagram",
                )
            )

        self.assertEqual(context.exception.status_code, 422)
        get_summary_mock.assert_not_called()

    @patch("app.features.shared.date_policy.datetime")
    @patch("app.features.geo_intelligence.repository.list_points")
    def test_geo_points_apply_default_date_policy_and_existing_point_limit(
        self,
        list_points_mock,
        datetime_mock,
    ) -> None:
        datetime_mock.now.return_value = datetime(2026, 8, 30, 12, 0, tzinfo=UTC)
        list_points_mock.return_value = []

        response = service.list_geo_points(PortalQuery(platform="instagram"), limit=9999)

        filters = list_points_mock.call_args.args[0]
        self.assertEqual(filters.start_date, date(2026, 8, 24))
        self.assertEqual(filters.end_date, date(2026, 8, 30))
        self.assertEqual(list_points_mock.call_args.kwargs["limit"], 2000)
        self.assertEqual(response["limit"], 2000)

    @patch("app.features.shared.date_policy.datetime")
    @patch("app.features.portal.service.engagement_analytics_service.get_top_contents")
    def test_high_engagement_contents_apply_default_date_policy(
        self,
        get_top_contents_mock,
        datetime_mock,
    ) -> None:
        datetime_mock.now.return_value = datetime(2026, 8, 30, 12, 0, tzinfo=UTC)
        get_top_contents_mock.return_value = type("TopContents", (), {"available": True, "reason": None, "items": []})()

        service.get_high_engagement_contents(platform="instagram", page_size=8)

        filters = get_top_contents_mock.call_args.kwargs["filters"]
        self.assertEqual(filters.date_from, date(2026, 8, 24))
        self.assertEqual(filters.date_to, date(2026, 8, 30))
        self.assertEqual(get_top_contents_mock.call_args.kwargs["sort"], "engagement")

    @patch("app.features.portal.service.engagement_analytics_service.get_top_contents")
    def test_high_engagement_contents_reject_range_above_policy_maximum(self, get_top_contents_mock) -> None:
        with self.assertRaises(HTTPException) as context:
            service.get_high_engagement_contents(
                platform="instagram",
                published_from=date(2026, 6, 1),
                published_to=date(2026, 8, 30),
            )

        self.assertEqual(context.exception.status_code, 422)
        get_top_contents_mock.assert_not_called()

    @patch("app.features.shared.date_policy.datetime")
    @patch("app.features.portal.service.list_geo_regions")
    @patch("app.features.portal.service.get_geo_summary")
    @patch("app.features.portal.service.analytics_service.get_top_topics")
    @patch("app.features.portal.service.engagement_analytics_service.get_top_contents")
    @patch("app.features.portal.service.comment_enrichment_service.get_comment_enrichment_statistics")
    @patch("app.features.portal.service.issue_service.list_issue_summaries")
    @patch("app.features.portal.service.analytics_service.get_overview")
    def test_overview_uses_one_effective_date_range_for_subqueries(
        self,
        get_overview_mock,
        list_issue_summaries_mock,
        comment_stats_mock,
        get_top_contents_mock,
        get_top_topics_mock,
        get_geo_summary_mock,
        list_geo_regions_mock,
        datetime_mock,
    ) -> None:
        datetime_mock.now.return_value = datetime(2026, 8, 30, 12, 0, tzinfo=UTC)
        get_overview_mock.return_value = _analytics_overview_payload(
            date_from=date(2026, 8, 24),
            date_to=date(2026, 8, 30),
            platform="instagram",
        )
        list_issue_summaries_mock.return_value = []
        comment_stats_mock.return_value = type("CommentStats", (), {"summary": CommentEnrichmentSummary()})()
        get_top_contents_mock.return_value = type("TopContents", (), {"available": True, "reason": None, "items": []})()
        get_top_topics_mock.return_value = {"items": []}
        get_geo_summary_mock.return_value = service.PortalGeoSummary(
            filters={"start_date": date(2026, 8, 24), "end_date": date(2026, 8, 30), "platform": "instagram"},
            fastest_growing_region=service.PortalGrowthMetric(reason=service.NO_GEO_GROWTH_REASON),
        )
        list_geo_regions_mock.return_value = service.PortalGeoRegionsResponse(
            filters={"start_date": date(2026, 8, 24), "end_date": date(2026, 8, 30), "platform": "instagram"},
            level="province",
            items=[],
        )

        response = service.get_overview(PortalQuery(platform="instagram"))

        self.assertEqual(response.filters.date_from, date(2026, 8, 24))
        self.assertEqual(response.filters.date_to, date(2026, 8, 30))
        for call_args in list_issue_summaries_mock.call_args_list:
            self.assertEqual(call_args.kwargs["date_from"], date(2026, 8, 24))
            self.assertEqual(call_args.kwargs["date_to"], date(2026, 8, 30))
        geo_query = get_geo_summary_mock.call_args.args[0]
        regions_query = list_geo_regions_mock.call_args.args[0]
        self.assertEqual(geo_query.date_from, date(2026, 8, 24))
        self.assertEqual(geo_query.date_to, date(2026, 8, 30))
        self.assertEqual(regions_query.date_from, date(2026, 8, 24))
        self.assertEqual(regions_query.date_to, date(2026, 8, 30))


class PortalAnalyticsRepositoryContractTests(unittest.TestCase):
    @patch("app.features.analytics.repository.db_connection")
    def test_sources_are_ranked_by_platform_account_content_volume(self, db_connection) -> None:
        connection = db_connection.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [
            ("instagram", "makassar.info", 24, 18, 6400, 2),
            ("threads", "makassar.info", 9, 7, 1800, 2),
        ]
        filters = analytics_repository.build_filters(
            date_from=date(2026, 8, 22),
            date_to=date(2026, 8, 28),
        )

        response = analytics_repository.get_sources(filters, limit=5, offset=0)

        sql, params = cursor.execute.call_args.args
        self.assertIn("group by platform, account", sql)
        self.assertIn("order by content desc, engagement desc, account asc, platform asc", sql)
        self.assertEqual(params, [date(2026, 8, 22), date(2026, 8, 28), 5, 0])
        self.assertEqual(response["total"], 2)
        self.assertEqual(
            response["items"][0],
            {
                "account": "makassar.info",
                "platform": "instagram",
                "content": 24,
                "relevant": 18,
                "relevance_rate": 75.0,
                "engagement": 6400,
            },
        )

    @patch("app.features.analytics.repository.db_connection")
    def test_top_contents_support_engagement_and_comment_rankings(self, db_connection) -> None:
        connection = db_connection.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = []
        filters = analytics_repository.build_filters(
            date_from=date(2026, 8, 22),
            date_to=date(2026, 8, 28),
            platform="instagram",
            location="Yogyakarta",
        )

        analytics_repository.list_top_contents(
            filters=filters,
            assignment_version="default-v1",
            limit=3,
            sort="engagement",
        )
        engagement_sql, engagement_params = cursor.execute.call_args.args

        analytics_repository.list_top_contents(
            filters=filters,
            assignment_version="default-v1",
            limit=3,
            sort="comments",
        )
        comments_sql, comments_params = cursor.execute.call_args.args

        self.assertIn("f.likes", engagement_sql)
        self.assertIn("f.comments", engagement_sql)
        self.assertIn("f.shares", engagement_sql)
        self.assertIn("f.views", engagement_sql)
        self.assertIn("f.reposts", engagement_sql)
        self.assertIn("f.detail_status = 'DONE'", engagement_sql)
        self.assertIn("f.detail_status = 'DONE'", comments_sql)
        self.assertIn("order by engagement_score desc", engagement_sql)
        self.assertIn("order by f.comments desc", comments_sql)
        self.assertNotIn("comment_count >= 500", comments_sql)
        self.assertIn("e.location = %s", comments_sql)
        self.assertEqual(engagement_params, [date(2026, 8, 22), date(2026, 8, 28), "instagram", "Yogyakarta", "default-v1", 3])
        self.assertEqual(comments_params, [date(2026, 8, 22), date(2026, 8, 28), "instagram", "Yogyakarta", "default-v1", 3])

    @patch("app.features.analytics.repository.db_connection")
    def test_high_engagement_contents_use_done_detail_status_only(self, db_connection) -> None:
        connection = db_connection.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = []

        analytics_repository.list_high_engagement_contents(
            platform="instagram",
            assignment_version="default-v1",
            limit=8,
        )

        sql, params = cursor.execute.call_args.args
        self.assertIn("c.detail_status = 'DONE'", sql)
        self.assertEqual(params, ("default-v1", "instagram", 8))

    @patch("app.features.analytics.repository.db_connection")
    def test_topic_detail_subtopic_metrics_use_enrichment_subtopic(self, db_connection) -> None:
        connection = db_connection.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (0, 0)
        cursor.fetchall.return_value = []
        filters = analytics_repository.build_filters(
            date_from=date(2026, 8, 22),
            date_to=date(2026, 8, 28),
            platform="instagram",
        )

        analytics_repository.get_topic_detail(filters, topic="POLITICS_GOVERNMENT", subtopic_limit=8)

        subtopic_sql, subtopic_params = cursor.execute.call_args_list[1].args
        self.assertIn("sce.primary_topic", subtopic_sql)
        self.assertIn("sce.subtopic", subtopic_sql)
        self.assertIn("e.primary_topic", subtopic_sql)
        self.assertIn("e.subtopic", subtopic_sql)
        self.assertIn("nullif(trim(subtopic), '') as name", subtopic_sql)
        self.assertNotIn("c.subtopic", subtopic_sql)
        self.assertEqual(
            subtopic_params,
            [
                date(2026, 8, 22),
                date(2026, 8, 28),
                "instagram",
                "POLITICS_GOVERNMENT",
                date(2026, 8, 15),
                date(2026, 8, 21),
                "instagram",
                "POLITICS_GOVERNMENT",
                8,
            ],
        )


def _analytics_overview_payload(*, date_from: date, date_to: date, platform: str) -> dict:
    return {
        "filters": {"date_from": date_from, "date_to": date_to, "platform": platform},
        "options": {"platforms": [platform], "topics": [], "entities": [], "locations": []},
        "kpis": [],
        "content_volume": [],
        "topic_distribution": [],
        "topic_trend": [],
        "top_entities": [],
        "top_locations": [],
        "top_sources": [],
        "enrichment_coverage": {
            "relevant": 0,
            "skipped": 0,
            "pending": 0,
            "total": 0,
            "coverage_rate": 0.0,
        },
        "engagement_over_time": [],
    }


if __name__ == "__main__":
    unittest.main()
