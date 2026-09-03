import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from fastapi.responses import Response

from app.features.content_management import media_proxy
from app.features.content_management.comment_clustering import (
    CommentClusteringError,
    build_comment_cluster_result,
)
from app.features.content_management.media_proxy import MediaProxyError, fetch_remote_content_media
from app.features.content_management.comment_word_cloud import build_comment_word_cloud, build_comment_word_cloud_svg
from app.features.content_management.router import proxy_content_media, public_router
from app.features.content_management.repository import (
    get_cached_comment_cluster_result,
    get_content_comment_analysis,
    get_content_comment_word_cloud,
    get_social_content_media_url as get_social_content_media_url_from_repository,
    list_comment_clustering_candidates,
)
from app.features.content_management.schemas import SocialContentManagementFilters
from app.features.content_management.service import (
    _comment_cluster_result_for_analysis,
    get_social_content_detail,
    get_social_content_comment_analysis,
    list_social_content_comments,
    list_social_contents,
)
from app.features.shared.privacy import mask_username, mask_username_fields


class FakeUMAP:
    instances = []

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.input_vectors = None
        FakeUMAP.instances.append(self)

    def fit_transform(self, vectors):
        self.input_vectors = vectors
        if self.kwargs["n_components"] == 2:
            return [(float(index), float(index % 2)) for index, _ in enumerate(vectors)]
        return [[float(index + component) for component in range(self.kwargs["n_components"])] for index, _ in enumerate(vectors)]


class FakeHDBSCAN:
    instances = []
    labels = [0, 0, 1, 1, -1]

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.input_vectors = None
        FakeHDBSCAN.instances.append(self)

    def fit_predict(self, vectors):
        self.input_vectors = vectors
        return self.labels[: len(vectors)]


class FakeWordCloud:
    instances = []

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.frequencies = {}
        FakeWordCloud.instances.append(self)

    def generate_from_frequencies(self, frequencies):
        self.frequencies = frequencies
        return self

    def to_svg(self, *, embed_font: bool = False):
        return f'<svg width="{self.kwargs["width"]}" height="{self.kwargs["height"]}"><text>hutan</text></svg>'


class FakeRemoteResponse:
    def __init__(
        self,
        *,
        body: bytes = b"ok",
        content_type: str = "image/jpeg",
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._body = body
        self._offset = 0
        self.status = status
        self.headers = {"Content-Type": content_type, **(headers or {})}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        if self._offset >= len(self._body):
            return b""
        if size is None or size < 0:
            size = len(self._body) - self._offset
        chunk = self._body[self._offset : self._offset + size]
        self._offset += len(chunk)
        return chunk


def _candidate(comment_id: int, embedding) -> dict:
    return {
        "comment_id": comment_id,
        "username": f"user-{comment_id}",
        "comment": f"comment {comment_id}",
        "like_count": comment_id,
        "sentiment": "POSITIVE",
        "emotion": "JOY",
        "embedding": embedding,
    }


class ContentManagementMediaProxyTests(unittest.TestCase):
    @patch("app.features.content_management.repository.db_connection")
    def test_media_url_lookup_trims_database_value(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = ("  https://cdn.example.test/media.jpg  ",)

        result = get_social_content_media_url_from_repository(content_id=42, platform="instagram")

        self.assertEqual(result, "https://cdn.example.test/media.jpg")

    def test_media_route_uses_content_id_lookup(self) -> None:
        with (
            patch(
                "app.features.content_management.router.get_social_content_media_url",
                return_value="social_contents/instagram/1/abc.jpg",
            ) as get_media_url,
            patch(
                "app.features.content_management.router.fetch_content_media",
                return_value=Response(content=b"image", media_type="image/jpeg"),
            ) as fetch_media,
        ):
            response = proxy_content_media(42, platform="instagram")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.body, b"image")
        self.assertEqual(get_media_url.call_args.args[0], 42)
        self.assertEqual(get_media_url.call_args.args[1].platform, "instagram")
        fetch_media.assert_called_once_with("social_contents/instagram/1/abc.jpg")

    def test_legacy_media_query_url_route_is_removed(self) -> None:
        get_paths = {
            getattr(route, "path", "")
            for route in public_router.routes
            if "GET" in getattr(route, "methods", set())
        }

        self.assertNotIn("/public/content-management/media", get_paths)
        self.assertIn("/public/content-management/media/{content_id}", get_paths)

    def test_rejects_localhost_after_dns_resolution(self) -> None:
        with patch(
            "app.features.content_management.media_proxy.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("127.0.0.1", 80))],
        ):
            with self.assertRaises(MediaProxyError) as context:
                fetch_remote_content_media("http://localhost/media.jpg")

        self.assertEqual(context.exception.status_code, 400)

    def test_rejects_private_ip_literal(self) -> None:
        with self.assertRaises(MediaProxyError) as context:
            fetch_remote_content_media("http://10.1.2.3/media.jpg")

        self.assertEqual(context.exception.status_code, 400)

    def test_rejects_metadata_ip_literal(self) -> None:
        with self.assertRaises(MediaProxyError) as context:
            fetch_remote_content_media("http://169.254.169.254/latest/meta-data")

        self.assertEqual(context.exception.status_code, 400)

    def test_rejects_dns_resolution_to_private_ip(self) -> None:
        with patch(
            "app.features.content_management.media_proxy.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("192.168.1.50", 80))],
        ):
            with self.assertRaises(MediaProxyError) as context:
                fetch_remote_content_media("http://cdn.example.test/media.jpg")

        self.assertEqual(context.exception.status_code, 400)

    def test_revalidates_redirect_target_and_rejects_private_ip(self) -> None:
        with (
            patch(
                "app.features.content_management.media_proxy.socket.getaddrinfo",
                return_value=[(2, 1, 6, "", ("93.184.216.34", 80))],
            ),
            patch(
                "app.features.content_management.media_proxy._open_url",
                return_value=FakeRemoteResponse(
                    status=302,
                    headers={"Location": "http://192.168.1.25/private.jpg"},
                ),
            ) as open_url,
        ):
            with self.assertRaises(MediaProxyError) as context:
                fetch_remote_content_media("http://cdn.example.test/media.jpg")

        self.assertEqual(context.exception.status_code, 400)
        self.assertEqual(open_url.call_count, 1)

    def test_rejects_unsupported_content_type(self) -> None:
        with (
            patch(
                "app.features.content_management.media_proxy.socket.getaddrinfo",
                return_value=[(2, 1, 6, "", ("93.184.216.34", 80))],
            ),
            patch(
                "app.features.content_management.media_proxy._open_url",
                return_value=FakeRemoteResponse(content_type="application/json"),
            ),
        ):
            with self.assertRaises(MediaProxyError) as context:
                fetch_remote_content_media("http://cdn.example.test/media.json")

        self.assertEqual(context.exception.status_code, 415)

    def test_rejects_media_larger_than_limit(self) -> None:
        with (
            patch.object(media_proxy.settings, "media_proxy_max_bytes", 3),
            patch(
                "app.features.content_management.media_proxy.socket.getaddrinfo",
                return_value=[(2, 1, 6, "", ("93.184.216.34", 80))],
            ),
            patch(
                "app.features.content_management.media_proxy._open_url",
                return_value=FakeRemoteResponse(
                    body=b"abcd",
                    headers={"Content-Length": "4"},
                ),
            ),
        ):
            with self.assertRaises(MediaProxyError) as context:
                fetch_remote_content_media("http://cdn.example.test/media.jpg")

        self.assertEqual(context.exception.status_code, 413)


class ContentManagementUsernamePrivacyTests(unittest.TestCase):
    def test_mask_username_handles_expected_shapes(self) -> None:
        self.assertEqual(mask_username("ridwan_hafidz12"), "rid***12")
        self.assertEqual(mask_username("bayurizkifaoji.official"), "bay***al")
        self.assertEqual(mask_username("lordwhitemanegara"), "lor***ra")
        self.assertEqual(mask_username("abcdef"), "abc***ef")
        self.assertEqual(mask_username("a"), "a***")
        self.assertEqual(mask_username("ab"), "a***")
        self.assertEqual(mask_username("abc"), "a***c")
        self.assertEqual(mask_username(None), "-")
        self.assertEqual(mask_username(""), "-")
        self.assertEqual(mask_username("   "), "-")
        self.assertEqual(mask_username("polaroid.bapra"), "pol***ra")
        self.assertEqual(mask_username("ab_cd.12!"), "ab_***2!")

    def test_mask_username_keeps_masked_values_stable(self) -> None:
        self.assertEqual(mask_username("rid***12"), "rid***12")
        self.assertEqual(mask_username("a***"), "a***")
        self.assertEqual(mask_username("abc***secret"), "abc***et")

    def test_mask_username_fields_masks_nested_payloads(self) -> None:
        result = mask_username_fields(
            {
                "username": "ridwan_hafidz12",
                "caption": "tetap utuh",
                "items": [{"author_username": "polaroid.bapra"}],
            }
        )

        self.assertEqual(result["username"], "rid***12")
        self.assertEqual(result["caption"], "tetap utuh")
        self.assertEqual(result["items"][0]["author_username"], "pol***ra")

    @patch("app.features.content_management.service.list_classified_social_contents")
    def test_content_list_response_masks_author_username(self, list_contents) -> None:
        list_contents.return_value = {
            "items": [
                {
                    "id": 42,
                    "platform": "instagram",
                    "author_username": "ridwan_hafidz12",
                    "enrichment_status": "DONE",
                }
            ],
            "page": 1,
            "page_size": 20,
            "total_items": 1,
            "total_pages": 1,
        }

        result = list_social_contents(
            SocialContentManagementFilters(platform="instagram"),
            page=1,
            page_size=20,
        )

        self.assertEqual(result.items[0].author_username, "rid***12")

    @patch("app.features.content_management.service.get_classified_social_content_detail")
    def test_content_detail_response_masks_author_username(self, get_detail) -> None:
        get_detail.return_value = {
            "id": 42,
            "platform": "instagram",
            "author_username": "polaroid.bapra",
            "enrichment_status": "DONE",
            "content_url": "https://example.test/post/42",
            "raw_data": {
                "username": "ridwan_hafidz12",
                "nested": {"author_username": "lordwhitemanegara"},
            },
        }

        result = get_social_content_detail(
            42,
            SocialContentManagementFilters(platform="instagram"),
        )

        self.assertEqual(result.author_username, "pol***ra")
        self.assertEqual(result.raw_data["username"], "rid***12")
        self.assertEqual(result.raw_data["nested"]["author_username"], "lor***ra")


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
            [
                ("Hutan sawit sawit rusak banget!!!",),
                ("Mereka bisa apa? hutan harus dijaga, bukan sawit.",),
            ],
        ]

        result = get_content_comment_analysis(content_id=42, platform="instagram")

        self.assertEqual(cursor.execute.call_count, 5)
        word_cloud_sql, word_cloud_params = cursor.execute.call_args_list[-1].args
        self.assertIn("limit %s", word_cloud_sql)
        self.assertEqual(word_cloud_params, (42, "instagram", 1000))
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
        self.assertEqual(
            result["word_cloud"],
            [
                {"word": "sawit", "count": 3},
                {"word": "hutan", "count": 2},
                {"word": "bukan", "count": 1},
                {"word": "dijaga", "count": 1},
                {"word": "rusak", "count": 1},
            ],
        )
        self.assertEqual(result["clusters"], [])
        self.assertTrue(result["comment_embeddings_available"])

    @patch("app.features.content_management.repository.db_connection")
    def test_get_content_comment_word_cloud_limits_source_rows(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = [("Hutan sawit",)]

        result = get_content_comment_word_cloud(
            content_id=42,
            platform="instagram",
            limit=10,
            source_limit=123,
        )

        sql, params = cursor.execute.call_args.args
        self.assertIn("limit %s", sql)
        self.assertEqual(params, (42, "instagram", 123))
        self.assertEqual(result, [{"word": "hutan", "count": 1}, {"word": "sawit", "count": 1}])

    @patch("app.features.content_management.repository.db_connection")
    def test_list_comment_clustering_candidates_limits_source_rows(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = []

        result = list_comment_clustering_candidates(content_id=42, platform="instagram", limit=321)

        sql, params = cursor.execute.call_args.args
        self.assertIn("limit %s", sql)
        self.assertEqual(params, (42, "instagram", 321))
        self.assertEqual(result, [])

    @patch("app.features.content_management.repository.db_connection")
    def test_get_cached_comment_cluster_result_limits_cached_points(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (9, 1, 2, 0, 2, 3, [])
        cursor.fetchall.return_value = []

        result = get_cached_comment_cluster_result(
            content_id=42,
            platform="instagram",
            clustering_version="comment-clustering-v1",
            source_signature="sig",
            point_limit=456,
        )

        point_sql, point_params = cursor.execute.call_args_list[-1].args
        self.assertIn("limit %s", point_sql)
        self.assertEqual(point_params, (9, 456))
        self.assertEqual(result["clusters"], [])

    def test_build_comment_word_cloud_removes_social_noise_and_limits_results(self) -> None:
        result = build_comment_word_cloud(
            [
                "Mereka bisa apa? Hutan hutan sawit banget bgt gak kalo nih!",
                "https://example.test @akun #Sawit harus dijaga, bukan dirusak 😭🔥",
                "kalian banyak tidak hanya ngomong, hutan butuh aksi min info sdh emang dulu",
            ],
            limit=4,
        )

        self.assertEqual(
            result,
            [
                {"word": "hutan", "count": 3},
                {"word": "sawit", "count": 2},
                {"word": "aksi", "count": 1},
                {"word": "bukan", "count": 1},
            ],
        )

    def test_build_comment_word_cloud_svg_uses_frequency_input(self) -> None:
        svg = build_comment_word_cloud_svg(
            [
                {"word": "hutan", "count": 5},
                {"word": "sawit", "count": 3},
                {"word": "aksi", "count": 1},
            ],
            wordcloud_cls=FakeWordCloud,
        )

        self.assertIsNotNone(svg)
        self.assertIn("<svg", svg or "")
        self.assertIn('width="760"', svg or "")
        self.assertIn("hutan", svg or "")
        self.assertEqual(FakeWordCloud.instances[-1].frequencies, {"hutan": 5, "sawit": 3, "aksi": 1})
        self.assertIsNone(FakeWordCloud.instances[-1].kwargs["background_color"])
        self.assertEqual(FakeWordCloud.instances[-1].kwargs["max_words"], 36)
        self.assertGreaterEqual(FakeWordCloud.instances[-1].kwargs["prefer_horizontal"], 0.95)

    def test_build_comment_word_cloud_svg_returns_empty_for_no_frequency(self) -> None:
        self.assertIsNone(build_comment_word_cloud_svg([], wordcloud_cls=FakeWordCloud))


class ContentManagementCommentClusteringTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeUMAP.instances = []
        FakeHDBSCAN.instances = []
        FakeHDBSCAN.labels = [0, 0, 1, 1, -1]

    def test_valid_embeddings_generate_labels_and_coordinates(self) -> None:
        result = build_comment_cluster_result(
            [_candidate(index, [float(index), 1.0, 0.25]) for index in range(1, 6)],
            umap_cls=FakeUMAP,
            hdbscan_cls=FakeHDBSCAN,
        )

        self.assertEqual(result["cluster_summary"]["cluster_count"], 2)
        self.assertEqual(result["cluster_summary"]["clustered_comments"], 4)
        self.assertEqual(result["cluster_summary"]["noise_comments"], 1)
        self.assertEqual(result["clusters"][0]["cluster_label"], 0)
        self.assertEqual(result["clusters"][-1]["cluster_label"], -1)
        self.assertIn("x", result["clusters"][0])
        self.assertIn("y", result["clusters"][0])
        self.assertNotIn("embedding", result["clusters"][0])
        self.assertEqual(FakeUMAP.instances[0].kwargs["n_components"], 3)
        self.assertEqual(FakeUMAP.instances[1].kwargs["n_components"], 2)
        self.assertEqual(len(FakeHDBSCAN.instances[0].input_vectors[0]), 3)

    def test_cluster_groups_include_distribution_and_representatives(self) -> None:
        FakeHDBSCAN.labels = [0, 0, 0, 1, 1, -1]
        result = build_comment_cluster_result(
            [
                _candidate(1, [1.0, 0.0, 0.0]),
                _candidate(2, [0.95, 0.05, 0.0]),
                {**_candidate(3, [0.9, 0.1, 0.0]), "sentiment": "NEGATIVE", "emotion": "ANGER"},
                _candidate(4, [0.0, 1.0, 0.0]),
                {**_candidate(5, [0.0, 0.95, 0.05]), "emotion": "ANGER"},
                _candidate(6, [0.0, 0.0, 1.0]),
            ],
            umap_cls=FakeUMAP,
            hdbscan_cls=FakeHDBSCAN,
        )

        groups = result["cluster_groups"]
        self.assertEqual([group["cluster_label"] for group in groups], [0, 1])
        self.assertEqual(groups[0]["comment_count"], 3)
        self.assertEqual(groups[0]["sentiment_distribution"], {"POSITIVE": 2, "NEGATIVE": 1})
        self.assertEqual(groups[0]["emotion_distribution"], {"JOY": 2, "ANGER": 1})
        self.assertEqual(groups[0]["dominant_sentiment"], "POSITIVE")
        self.assertEqual(groups[0]["dominant_emotion"], "JOY")
        self.assertLessEqual(len(groups[0]["representative_comments"]), 3)
        self.assertIn(groups[0]["representative_comments"][0]["comment_id"], {1, 2, 3})
        self.assertNotIn("embedding", groups[0]["representative_comments"][0])
        self.assertEqual(result["cluster_summary"]["unclustered_comments"], 1)
        self.assertEqual(result["cluster_summary"]["unclustered_percentage"], 16.67)

    def test_malformed_and_inconsistent_embeddings_are_skipped(self) -> None:
        candidates = [
            _candidate(1, [1.0, 0.0, 0.0]),
            _candidate(2, [0.9, 0.1, 0.0]),
            _candidate(3, [0.8, 0.2, 0.0]),
            _candidate(4, [0.7, 0.3, 0.0]),
            _candidate(5, [0.6, 0.4, 0.0]),
            _candidate(6, ["bad"]),
            _candidate(7, [1.0, 0.0]),
        ]

        result = build_comment_cluster_result(candidates, umap_cls=FakeUMAP, hdbscan_cls=FakeHDBSCAN)

        self.assertEqual(result["valid_embedding_count"], 5)
        self.assertEqual(result["embedding_dimension"], 3)
        self.assertEqual([point["comment_id"] for point in result["clusters"]], [1, 2, 3, 4, 5])

    def test_too_few_embeddings_returns_empty_clusters(self) -> None:
        result = build_comment_cluster_result(
            [_candidate(index, [float(index), 1.0]) for index in range(1, 5)],
            umap_cls=FakeUMAP,
            hdbscan_cls=FakeHDBSCAN,
        )

        self.assertEqual(result["clusters"], [])
        self.assertEqual(result["valid_embedding_count"], 4)
        self.assertEqual(FakeUMAP.instances, [])
        self.assertEqual(FakeHDBSCAN.instances, [])

    @patch("app.features.content_management.service.list_comment_clustering_candidates")
    @patch("app.features.content_management.service.save_comment_cluster_result")
    @patch("app.features.content_management.service.get_cached_comment_cluster_result")
    @patch("app.features.content_management.service.get_comment_clustering_source_snapshot")
    def test_cached_cluster_result_is_reused(
        self,
        get_snapshot,
        get_cached,
        save_result,
        list_candidates,
    ) -> None:
        get_snapshot.return_value = {
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
            "source_signature": "sig",
        }
        get_cached.return_value = {
            "clusters": [{"comment_id": 1, "cluster_label": -1, "x": 0.0, "y": 1.0}],
            "cluster_summary": {"cluster_count": 0, "clustered_comments": 0, "noise_comments": 1},
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
        }

        result = _comment_cluster_result_for_analysis(content_id=42, platform="instagram")

        self.assertEqual(result["clusters"][0]["comment_id"], 1)
        list_candidates.assert_not_called()
        save_result.assert_not_called()

    @patch("app.features.content_management.service.build_comment_cluster_result")
    @patch("app.features.content_management.service.list_comment_clustering_candidates")
    @patch("app.features.content_management.service.save_comment_cluster_result")
    @patch("app.features.content_management.service.get_cached_comment_cluster_result")
    @patch("app.features.content_management.service.get_comment_clustering_source_snapshot")
    def test_stale_cached_cluster_result_without_groups_is_recomputed(
        self,
        get_snapshot,
        get_cached,
        save_result,
        list_candidates,
        build_result,
    ) -> None:
        get_snapshot.return_value = {
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
            "source_signature": "sig",
        }
        get_cached.return_value = {
            "clusters": [{"comment_id": 1, "cluster_label": 0, "x": 0.0, "y": 1.0}],
            "cluster_summary": {"cluster_count": 1, "clustered_comments": 1, "noise_comments": 0},
            "cluster_groups": [],
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
        }
        list_candidates.return_value = [_candidate(index, [float(index), 1.0, 0.25]) for index in range(1, 6)]
        build_result.return_value = {
            "clusters": [{"comment_id": 1, "cluster_label": 0, "x": 0.0, "y": 1.0}],
            "cluster_summary": {"cluster_count": 1, "clustered_comments": 1, "noise_comments": 0},
            "cluster_groups": [{"cluster_label": 0, "name": "Conversation Group 1", "comment_count": 1}],
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
        }

        result = _comment_cluster_result_for_analysis(content_id=42, platform="instagram")

        self.assertEqual(result["cluster_groups"][0]["cluster_label"], 0)
        list_candidates.assert_called_once()
        save_result.assert_called_once()

    @patch("app.features.content_management.service.logger")
    @patch("app.features.content_management.service.build_comment_cluster_result", side_effect=CommentClusteringError("boom"))
    @patch("app.features.content_management.service.list_comment_clustering_candidates", return_value=[])
    @patch("app.features.content_management.service.get_cached_comment_cluster_result", return_value=None)
    @patch("app.features.content_management.service.get_comment_clustering_source_snapshot")
    def test_clustering_failure_returns_empty_result(
        self,
        get_snapshot,
        _get_cached,
        _list_candidates,
        _build_result,
        logger,
    ) -> None:
        get_snapshot.return_value = {
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
            "source_signature": "sig",
        }

        result = _comment_cluster_result_for_analysis(content_id=42, platform="instagram")

        self.assertEqual(result["clusters"], [])
        self.assertEqual(result["cluster_summary"]["cluster_count"], 0)
        self.assertEqual(result["valid_embedding_count"], 5)
        logger.exception.assert_called_once()


class ContentManagementCommentListServiceTests(unittest.TestCase):
    @patch("app.features.content_management.service.list_content_comments")
    @patch("app.features.content_management.service.get_classified_social_content_detail")
    def test_comment_list_response_masks_usernames(self, get_detail, list_comments) -> None:
        get_detail.return_value = {}
        list_comments.return_value = {
            "items": [
                {
                    "id": 1,
                    "content_id": 42,
                    "username": "ridwan_hafidz12",
                    "comment_text": "setuju",
                    "like_count": 4,
                    "reply_count": 0,
                    "commented_at": None,
                    "sentiment": "POSITIVE",
                    "sentiment_score": 0.9,
                    "sentiment_status": "DONE",
                    "sentiment_error_message": None,
                    "emotion": "JOY",
                    "emotion_score": 0.8,
                    "emotion_status": "DONE",
                    "emotion_error_message": None,
                    "embedding_status": "DONE",
                    "embedding_error_message": None,
                    "enrichment_version": "v1",
                    "processed_at": None,
                    "updated_at": None,
                }
            ],
            "page": 1,
            "page_size": 20,
            "total_items": 1,
            "total_pages": 1,
        }

        result = list_social_content_comments(
            42,
            SocialContentManagementFilters(platform="instagram"),
            page=1,
            page_size=20,
        )

        self.assertEqual(result.items[0].username, "rid***12")

    @patch("app.features.content_management.service._comment_cluster_result_for_analysis")
    @patch("app.features.content_management.service.get_content_comment_analysis")
    @patch("app.features.content_management.service.get_classified_social_content_detail")
    def test_comment_analysis_response_masks_usernames(
        self,
        get_detail,
        get_analysis,
        get_cluster_result,
    ) -> None:
        get_detail.return_value = {}
        get_analysis.return_value = {
            "total_comments": 3,
            "analyzed_comments": 3,
            "sentiment_distribution": [],
            "emotion_distribution": [],
            "dominant_emotion": "JOY",
            "top_comments": [
                {
                    "id": 1,
                    "username": "polaroid.bapra",
                    "comment_text": "setuju",
                    "like_count": 10,
                    "sentiment": "POSITIVE",
                    "emotion": "JOY",
                }
            ],
            "clusters": [],
            "cluster_summary": {},
            "cluster_groups": [],
            "word_cloud": [{"word": "setuju", "count": 3}],
            "comment_embeddings_available": True,
        }
        get_cluster_result.return_value = {
            "source_signature": "sig",
            "valid_embedding_count": 3,
            "embedding_dimension": 3,
            "clusters": [
                {
                    "comment_id": 1,
                    "username": "bayurizkifaoji.official",
                    "comment": "setuju",
                    "like_count": 10,
                    "sentiment": "POSITIVE",
                    "emotion": "JOY",
                    "cluster_label": 0,
                    "x": 0.1,
                    "y": 0.2,
                }
            ],
            "cluster_summary": {
                "cluster_count": 1,
                "clustered_comments": 3,
                "noise_comments": 0,
                "unclustered_comments": 0,
                "unclustered_percentage": 0.0,
            },
            "cluster_groups": [
                {
                    "cluster_label": 0,
                    "name": "Conversation Group 1",
                    "comment_count": 3,
                    "percentage": 100.0,
                    "dominant_sentiment": "POSITIVE",
                    "dominant_emotion": "JOY",
                    "sentiment_distribution": {"POSITIVE": 3},
                    "emotion_distribution": {"JOY": 3},
                    "representative_comments": [
                        {
                            "comment_id": 1,
                            "username": "lordwhitemanegara",
                            "comment": "setuju",
                            "like_count": 10,
                            "sentiment": "POSITIVE",
                            "emotion": "JOY",
                            "similarity": 0.95,
                        }
                    ],
                }
            ],
        }

        result = get_social_content_comment_analysis(
            42,
            SocialContentManagementFilters(platform="instagram"),
        )

        self.assertEqual(result.top_comments[0].username, "pol***ra")
        self.assertEqual(result.clusters[0].username, "bay***al")
        self.assertEqual(result.cluster_groups[0].representative_comments[0].username, "lor***ra")

    @patch("app.features.content_management.service.list_content_comments")
    @patch("app.features.content_management.service._comment_cluster_result_for_analysis")
    @patch("app.features.content_management.service.get_classified_social_content_detail")
    def test_cluster_label_filter_uses_current_cluster_signature(
        self,
        get_detail,
        get_cluster_result,
        list_comments,
    ) -> None:
        get_detail.return_value = {}
        get_cluster_result.return_value = {
            "source_signature": "sig",
            "clusters": [],
            "cluster_groups": [],
            "cluster_summary": {"cluster_count": 0, "clustered_comments": 0, "noise_comments": 0},
            "valid_embedding_count": 5,
            "embedding_dimension": 3,
        }
        list_comments.return_value = {"items": [], "page": 1, "page_size": 20, "total_items": 0, "total_pages": 0}

        list_social_content_comments(
            42,
            SocialContentManagementFilters(platform="instagram"),
            page=1,
            page_size=20,
            cluster_label=2,
        )

        self.assertEqual(list_comments.call_args.kwargs["cluster_label"], 2)
        self.assertEqual(list_comments.call_args.kwargs["source_signature"], "sig")


if __name__ == "__main__":
    unittest.main()
