from __future__ import annotations

import os
import unittest
from difflib import SequenceMatcher
from typing import Sequence

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.features.geo_normalizer.models import AdminRegion, GeoStatus, GeoType, OsmFeature
from app.features.geo_normalizer.service import GeoNormalizer
from app.features.geo_normalizer.text import normalize_name


class FakeGeoReferenceRepository:
    def __init__(self) -> None:
        self.regions = [
            self._region("31", "Daerah Khusus Ibukota Jakarta", 1, "PROVINCE", None),
            self._region("31.71", "Kota Administrasi Jakarta Selatan", 2, "REGENCY_CITY", "31"),
            self._region("31.71.06", "Kecamatan Setiabudi", 3, "DISTRICT", "31.71"),
            self._region("31.71.06.1005", "Kelurahan Karet Kuningan", 4, "VILLAGE", "31.71.06"),
            self._region("31.73", "Kota Administrasi Jakarta Pusat", 2, "REGENCY_CITY", "31"),
            self._region("34", "Daerah Istimewa Yogyakarta", 1, "PROVINCE", None),
            self._region("34.01", "Kabupaten Kulon Progo", 2, "REGENCY_CITY", "34"),
            self._region("34.02", "Kabupaten Bantul", 2, "REGENCY_CITY", "34"),
            self._region("34.03", "Kabupaten Gunungkidul", 2, "REGENCY_CITY", "34"),
            self._region("34.04", "Kabupaten Sleman", 2, "REGENCY_CITY", "34"),
            self._region("34.04.09", "Kecamatan Turi", 3, "DISTRICT", "34.04"),
            self._region("34.04.09.2004", "Desa Girikerto", 4, "VILLAGE", "34.04.09"),
            self._region("34.71", "Kota Yogyakarta", 2, "REGENCY_CITY", "34"),
            self._region("18", "Lampung", 1, "PROVINCE", None),
            self._region("18.10", "Kabupaten Pringsewu", 2, "REGENCY_CITY", "18"),
            self._region("18.10.07", "Kecamatan Gading Rejo", 3, "DISTRICT", "18.10"),
            self._region("18.10.07.2001", "Desa Yogyakarta", 4, "VILLAGE", "18.10.07"),
            self._region("18.72", "Kota Metro", 2, "REGENCY_CITY", "18"),
            self._region("18.72.03", "Kecamatan Metro Timur", 3, "DISTRICT", "18.72"),
            self._region("18.72.03.1001", "Kelurahan Yosodadi", 4, "VILLAGE", "18.72.03"),
            self._region("33", "Jawa Tengah", 1, "PROVINCE", None),
            self._region("33.23", "Kabupaten Temanggung", 2, "REGENCY_CITY", "33"),
            self._region("32", "Jawa Barat", 1, "PROVINCE", None),
            self._region("32.01", "Kabupaten Bogor", 2, "REGENCY_CITY", "32"),
            self._region("32.01.06", "Kecamatan Cileungsi", 3, "DISTRICT", "32.01"),
            self._region("32.01.06.2001", "Desa Situsari", 4, "VILLAGE", "32.01.06"),
            self._region("32.04", "Kabupaten Bandung", 2, "REGENCY_CITY", "32"),
            self._region("32.14", "Kabupaten Purwakarta", 2, "REGENCY_CITY", "32"),
            self._region("32.14.01", "Kecamatan Purwakarta", 3, "DISTRICT", "32.14"),
            self._region("32.14.01.2001", "Desa Situsari", 4, "VILLAGE", "32.14.01"),
            self._region("32.73", "Kota Bandung", 2, "REGENCY_CITY", "32"),
            self._region("32.76", "Kota Depok", 2, "REGENCY_CITY", "32"),
            self._region("35", "Jawa Timur", 1, "PROVINCE", None),
            self._region("35.13", "Kabupaten Probolinggo", 2, "REGENCY_CITY", "35"),
            self._region("64", "Kalimantan Timur", 1, "PROVINCE", None),
            self._region("64.02", "Kabupaten Kutai Kartanegara", 2, "REGENCY_CITY", "64"),
            self._region("73", "Sulawesi Selatan", 1, "PROVINCE", None),
            self._region("73.71", "Kota Makassar", 2, "REGENCY_CITY", "73"),
            self._region("75", "Gorontalo", 1, "PROVINCE", None),
            self._region("75.02", "Kabupaten Pohuwato", 2, "REGENCY_CITY", "75"),
            self._region("91", "Papua", 1, "PROVINCE", None),
            self._region("34.04.01", "Kecamatan Depok", 3, "DISTRICT", "34.04"),
        ]
        self.region_by_code = {region.code: region for region in self.regions}
        self.aliases = {
            "jakarta": ["31"],
            "dki": ["31"],
            "diy": ["34"],
            "jogjakarta": ["34"],
            "jogja": ["34", "34.71"],
            "kulonprogo": ["34.01"],
            "gunung kidul": ["34.03"],
            "kaltim": ["64"],
            "kukar": ["64.02"],
        }
        self.osm_features = [
            self._osm(GeoType.STREET, 1001, "Jalan Godean", "primary", "34.04", -7.751, 110.310),
            self._osm(GeoType.STREET, 1002, "Jalan Kaliurang", "primary", "34.04", -7.710, 110.386),
            self._osm(GeoType.STREET, 1003, "Jalan AP Pettarani", "primary", "73.71", -5.158, 119.444),
            self._osm(GeoType.STREET, 1004, "Jalan Sudirman", "primary", "34.71", -7.792, 110.367),
            self._osm(GeoType.STREET, 1005, "Jalan Sudirman", "primary", "73.71", -5.141, 119.410),
            self._osm(GeoType.STREET, 1006, "Jalan Sudirman", "primary", "31.73", -6.185, 106.823),
            self._osm(GeoType.STREET, 1007, "Jalan Sudirman", "primary", "31.73", -6.191, 106.824),
            self._osm(GeoType.STREET, 1008, "Jalan Pandanaran", "primary", "34.71", -7.786, 110.372),
            self._osm(GeoType.STREET, 1009, "Jalan Pandanaran", "primary", "34.71", -7.787, 110.374),
            self._osm(GeoType.STREET, 1010, "Jalan Pandanaran", "primary", "33", -7.002, 110.417),
            self._osm(GeoType.POI, 2001, "Monas", "tourism", "31.73", -6.175, 106.827),
            self._osm(GeoType.POI, 2002, "Bandara Soekarno Hatta", "aeroway", "36", -6.127, 106.653),
            self._osm(GeoType.POI, 2003, "Hotel The G", "tourism", "31.71.06.1005", -6.218, 106.830),
            self._osm(GeoType.POI, 2004, "Sarinah", "retail", "31.73", -6.187, 106.823),
            self._osm(GeoType.POI, 2005, "Taman Margasatwa Ragunan", "tourism", "31.71", -6.312, 106.820),
            self._osm(GeoType.POI, 2006, "Kompleks Parlemen Senayan", "government", "31.73", -6.210, 106.802),
            self._osm(GeoType.POI, 2007, "Sleman City Hall", "retail", "34.04", -7.716, 110.360),
            self._osm(GeoType.POI, 2008, "Bundaran Hotel Indonesia", "landmark", "31.73", -6.194, 106.823),
            self._osm(GeoType.NATURAL, 3001, "Gunung Bromo", "natural", "35.13", -7.942, 112.953),
            self._osm(GeoType.NATURAL, 3002, "Waduk Jatiluhur", "water", "32.14", -6.526, 107.384),
            self._osm(GeoType.NATURAL, 3003, "Pantai Parangtritis", "natural", "34.02", -8.025, 110.329),
            self._osm(GeoType.NATURAL, 3004, "Gunung Sumbing", "natural", "33.23", -7.384, 110.070),
            self._osm(GeoType.NATURAL, 3005, "Gunung Sumbing", "natural", "34.04", -7.628, 110.426),
            self._osm(GeoType.PLACE, 4001, "Kampung Tegal Lempuyangan", "neighbourhood", "34.71", -7.789, 110.375),
            self._osm(GeoType.PLACE, 4002, "Kampung Tegal Lempuyangan", "neighbourhood", "73.71", -5.149, 119.432),
            self._osm(GeoType.PLACE, 4003, "Bundaran Hotel Indonesia", "landmark", "31.73", -6.194, 106.823),
            self._osm(GeoType.PLACE, 4004, "Perempatan Ketandan", "junction", "18.10.07.2001", -5.365, 104.975),
            self._osm(GeoType.PLACE, 4005, "Puncak Jaya", "village", "75.02", 0.575, 121.805),
            self._osm(GeoType.PLACE, 4006, "Bromo", "village", "75.02", 0.595, 121.823),
        ]
        self.osm_region_codes = {feature.osm_id: region_code for feature, region_code in self.osm_features}

    def _region(
        self,
        code: str,
        name: str,
        level: int,
        region_type: str,
        parent_code: str | None,
    ) -> AdminRegion:
        return AdminRegion(
            code=code,
            name=name,
            name_normalized=normalize_name(name),
            level=level,
            region_type=region_type,
            parent_code=parent_code,
        )

    def _osm(
        self,
        feature_kind: GeoType,
        osm_id: int,
        name: str,
        category: str,
        region_code: str,
        latitude: float,
        longitude: float,
    ) -> tuple[OsmFeature, str]:
        return (
            OsmFeature(
                feature_kind=feature_kind,
                osm_id=osm_id,
                name=name,
                name_normalized=normalize_name(name),
                category=category,
                latitude=latitude,
                longitude=longitude,
            ),
            region_code,
        )

    def find_admin_by_normalized(
        self,
        normalized_names: Sequence[str],
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        limit: int = 20,
    ) -> list[AdminRegion]:
        names = set(normalized_names)
        return self._filter_admin(
            [region for region in self.regions if region.name_normalized in names],
            parent_code=parent_code,
            levels=levels,
        )[:limit]

    def find_admin_alias(
        self,
        alias_normalized: str,
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        limit: int = 20,
    ) -> list[AdminRegion]:
        regions = [
            self.region_by_code[code]
            for code in self.aliases.get(alias_normalized, [])
            if code in self.region_by_code
        ]
        return self._filter_admin(regions, parent_code=parent_code, levels=levels)[:limit]

    def find_admin_fuzzy(
        self,
        query_normalized: str,
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        limit: int = 10,
    ) -> list[tuple[AdminRegion, float]]:
        regions = self._filter_admin(self.regions, parent_code=parent_code, levels=levels)
        scored = [
            (region, SequenceMatcher(None, query_normalized, region.name_normalized).ratio())
            for region in regions
        ]
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit]

    def get_admin_hierarchy(self, region_code: str) -> list[AdminRegion]:
        hierarchy: list[AdminRegion] = []
        current = self.region_by_code.get(region_code)
        while current is not None:
            hierarchy.append(current)
            current = self.region_by_code.get(current.parent_code or "")
        return list(reversed(hierarchy))

    def find_osm_by_normalized(
        self,
        feature_kind: GeoType,
        normalized_names: Sequence[str],
        *,
        context_region_code: str | None = None,
        limit: int = 20,
    ) -> list[OsmFeature]:
        names = set(normalized_names)
        features = [
            feature
            for feature, _region_code in self.osm_features
            if feature.feature_kind == feature_kind and feature.name_normalized in names
        ]
        return self._filter_osm_context(features, context_region_code)[:limit]

    def find_osm_fuzzy(
        self,
        feature_kind: GeoType,
        query_normalized: str,
        *,
        context_region_code: str | None = None,
        limit: int = 10,
    ) -> list[tuple[OsmFeature, float]]:
        features = [
            feature
            for feature, _region_code in self.osm_features
            if feature.feature_kind == feature_kind
        ]
        features = self._filter_osm_context(features, context_region_code)
        scored = [
            (feature, SequenceMatcher(None, query_normalized, feature.name_normalized).ratio())
            for feature in features
        ]
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit]

    def _filter_admin(
        self,
        regions: list[AdminRegion],
        *,
        parent_code: str | None,
        levels: Sequence[int] | None,
    ) -> list[AdminRegion]:
        if parent_code:
            regions = [region for region in regions if region.parent_code == parent_code]
        if levels:
            allowed_levels = set(levels)
            regions = [region for region in regions if region.level in allowed_levels]
        return regions

    def _filter_osm_context(
        self,
        features: list[OsmFeature],
        context_region_code: str | None,
    ) -> list[OsmFeature]:
        if not context_region_code:
            return features
        return [
            feature
            for feature in features
            if self._is_inside_context(self.osm_region_codes[feature.osm_id], context_region_code)
        ]

    def _is_inside_context(self, feature_region_code: str, context_region_code: str) -> bool:
        return feature_region_code == context_region_code or feature_region_code.startswith(
            f"{context_region_code}."
        )


class GeoNormalizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.normalizer = GeoNormalizer(FakeGeoReferenceRepository())

    def test_sample_locations(self) -> None:
        cases = [
            ("Kota Makassar, Sulawesi Selatan", GeoStatus.MATCHED, GeoType.ADMIN),
            ("Kelurahan Yosodadi, Metro Timur", GeoStatus.MATCHED, GeoType.ADMIN),
            ("Tritis, Girikerto, Turi, Sleman", GeoStatus.PARTIAL_MATCH, GeoType.ADMIN),
            ("Jalan Godean KM 14, Sleman", GeoStatus.MATCHED, GeoType.STREET),
            ("Jl. Kaliurang KM 8", GeoStatus.MATCHED, GeoType.STREET),
            ("Jalan AP Pettarani Makassar", GeoStatus.MATCHED, GeoType.STREET),
            ("Monas, Jakarta", GeoStatus.MATCHED, GeoType.POI),
            ("Bandara Soekarno-Hatta", GeoStatus.MATCHED, GeoType.POI),
            ("Hotel The G, Karet Kuningan, Setiabudi, Jakarta Selatan", GeoStatus.MATCHED, GeoType.POI),
            ("Gunung Bromo, Jawa Timur", GeoStatus.MATCHED, GeoType.NATURAL),
            ("Waduk Jatiluhur, Purwakarta", GeoStatus.MATCHED, GeoType.NATURAL),
            ("Pantai Parangtritis, Bantul", GeoStatus.MATCHED, GeoType.NATURAL),
            ("Jakarta, Bandung, Semarang, Surabaya, Makassar", GeoStatus.MULTI_LOCATION, GeoType.MULTI_LOCATION),
            ("Venezuela", GeoStatus.FOREIGN, GeoType.FOREIGN),
            ("TikTok", GeoStatus.NOT_GEOGRAPHIC, GeoType.NOT_GEOGRAPHIC),
            ("global", GeoStatus.NOT_GEOGRAPHIC, GeoType.NOT_GEOGRAPHIC),
            ("Jl AP Petarani", GeoStatus.MATCHED, GeoType.STREET),
            ("Kulonprogo", GeoStatus.MATCHED, GeoType.ADMIN),
            ("Jogjakarta", GeoStatus.MATCHED, GeoType.ADMIN),
            ("Kukar", GeoStatus.MATCHED, GeoType.ADMIN),
            ("Jogja", GeoStatus.AMBIGUOUS, GeoType.ADMIN),
        ]

        for raw, expected_status, expected_type in cases:
            with self.subTest(raw=raw):
                result = self.normalizer.normalize_location(raw)
                self.assertEqual(result.status, expected_status)
                self.assertEqual(result.geo_type, expected_type)

    def test_hierarchical_admin_context_reconstructs_parent_chain(self) -> None:
        result = self.normalizer.normalize_location("Kelurahan Yosodadi, Metro Timur")

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.province, "Lampung")
        self.assertEqual(result.regency, "Kota Metro")
        self.assertEqual(result.district, "Kecamatan Metro Timur")
        self.assertEqual(result.village, "Kelurahan Yosodadi")
        self.assertEqual(result.match_method, "HIERARCHICAL")

    def test_context_only_admin_match_returns_partial_match(self) -> None:
        result = self.normalizer.normalize_location("Tritis, Girikerto, Turi, Sleman")

        self.assertEqual(result.status, GeoStatus.PARTIAL_MATCH)
        self.assertEqual(result.regency, "Kabupaten Sleman")
        self.assertEqual(result.district, "Kecamatan Turi")
        self.assertEqual(result.village, "Desa Girikerto")
        self.assertIsNone(result.matched_name)
        self.assertEqual(result.match_method, "ADMIN_CONTEXT_PARTIAL")

    def test_street_normalization_extracts_km_and_context(self) -> None:
        result = self.normalizer.normalize_location("Jalan Godean KM 14, Sleman")

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.street, "Jalan Godean")
        self.assertEqual(result.street_km, "14")
        self.assertEqual(result.regency, "Kabupaten Sleman")
        self.assertEqual(result.match_method, "OSM_EXACT_WITH_ADMIN_CONTEXT")

    def test_fuzzy_street_typo_is_deterministic(self) -> None:
        result = self.normalizer.normalize_location("Jl AP Petarani")

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.street, "Jalan AP Petarani")
        self.assertEqual(result.matched_name, "Jalan AP Pettarani")
        self.assertEqual(result.match_method, "OSM_FUZZY")
        self.assertGreaterEqual(result.confidence, 0.85)

    def test_alias_and_ambiguity(self) -> None:
        alias_result = self.normalizer.normalize_location("Kukar")
        ambiguous_result = self.normalizer.normalize_location("Jogja")

        self.assertEqual(alias_result.status, GeoStatus.MATCHED)
        self.assertEqual(alias_result.regency, "Kabupaten Kutai Kartanegara")
        self.assertEqual(alias_result.match_method, "ALIAS")
        self.assertEqual(ambiguous_result.status, GeoStatus.AMBIGUOUS)
        self.assertEqual(ambiguous_result.ambiguity_count, 2)

    def test_canonical_alias_uses_location_context_for_primary_match(self) -> None:
        result = self.normalizer.normalize_location(
            "Kaltim",
            location_context="Kalimantan Timur",
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.geo_type, GeoType.ADMIN)
        self.assertEqual(result.province, "Kalimantan Timur")
        self.assertEqual(result.matched_name, "Kalimantan Timur")
        self.assertEqual(result.match_method, "ALIAS_WITH_ADMIN_CONTEXT")

    def test_location_context_beats_account_geo_context_for_admin(self) -> None:
        result = self.normalizer.normalize_location(
            "Depok",
            location_context="Jawa Barat",
            account_geo_context={"province": "DI Yogyakarta", "country": "Indonesia"},
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.regency, "Kota Depok")
        self.assertNotIn("ACCOUNT_CONTEXT", result.match_method or "")

    def test_account_geo_context_helps_ambiguous_local_admin(self) -> None:
        result = self.normalizer.normalize_location(
            "Depok",
            account_geo_context={"province": "DI Yogyakarta", "country": "Indonesia"},
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.district, "Kecamatan Depok")
        self.assertIn("ACCOUNT_CONTEXT", result.match_method or "")

    def test_account_geo_context_helps_ambiguous_local_place(self) -> None:
        result = self.normalizer.normalize_location(
            "Kampung Tegal Lempuyangan",
            account_geo_context={
                "city": "Yogyakarta",
                "province": "DI Yogyakarta",
                "country": "Indonesia",
            },
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.matched_name, "Kampung Tegal Lempuyangan")
        self.assertEqual(result.regency, "Kota Yogyakarta")
        self.assertIn("ACCOUNT_CONTEXT", result.match_method or "")

    def test_account_geo_context_does_not_override_caption_context(self) -> None:
        result = self.normalizer.normalize_location(
            "Jalan Sudirman",
            location_context="Yogyakarta",
            account_geo_context={"city": "Makassar", "province": "Sulawesi Selatan"},
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.osm_id, 1004)
        self.assertEqual(result.regency, "Kota Yogyakarta")
        self.assertEqual(result.match_method, "OSM_EXACT_WITH_ADMIN_CONTEXT")

    def test_account_geo_context_does_not_force_other_location(self) -> None:
        result = self.normalizer.normalize_location(
            "Jl AP Petarani",
            account_geo_context={"city": "Yogyakarta", "province": "DI Yogyakarta"},
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.osm_id, 1003)
        self.assertNotIn("ACCOUNT_CONTEXT", result.match_method or "")

    def test_account_geo_context_does_not_force_unresolved_location(self) -> None:
        result = self.normalizer.normalize_location(
            "Kampung Tidak Ada",
            account_geo_context={"city": "Yogyakarta", "province": "DI Yogyakarta"},
        )

        self.assertEqual(result.status, GeoStatus.UNRESOLVED)

    def test_location_context_does_not_become_primary_canonical(self) -> None:
        result = self.normalizer.normalize_location(
            "Bundaran Hotel Indonesia",
            location_context="Jakarta Pusat",
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.matched_name, "Bundaran Hotel Indonesia")
        self.assertEqual(result.regency, "Kota Administrasi Jakarta Pusat")
        self.assertNotEqual(result.matched_name, "Kota Administrasi Jakarta Pusat")

    def test_only_context_resolved_returns_partial_match(self) -> None:
        result = self.normalizer.normalize_location(
            "Gedung Tidak Ada",
            location_context="Jakarta Pusat",
        )

        self.assertEqual(result.status, GeoStatus.PARTIAL_MATCH)
        self.assertIsNone(result.matched_name)
        self.assertEqual(result.regency, "Kota Administrasi Jakarta Pusat")
        self.assertEqual(result.match_method, "ADMIN_CONTEXT_PARTIAL")

    def test_poi_alias_monas_monumen_nasional_with_context(self) -> None:
        result = self.normalizer.normalize_location(
            "Monumen Nasional",
            location_context="Jakarta",
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.geo_type, GeoType.POI)
        self.assertEqual(result.matched_name, "Monas")
        self.assertEqual(result.province, "Daerah Khusus Ibukota Jakarta")
        self.assertEqual(result.match_method, "OSM_ALIAS_WITH_ADMIN_CONTEXT")

    def test_poi_alias_bundaran_hi_with_context(self) -> None:
        result = self.normalizer.normalize_location(
            "Bundaran HI",
            location_context="Jakarta Pusat",
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.matched_name, "Bundaran Hotel Indonesia")
        self.assertEqual(result.regency, "Kota Administrasi Jakarta Pusat")
        self.assertEqual(result.match_method, "OSM_ALIAS_WITH_ADMIN_CONTEXT")

    def test_poi_landmarks_match_with_admin_context(self) -> None:
        cases = [
            ("Sarinah", "Jakarta", "Sarinah"),
            ("Taman Margasatwa Ragunan", "Jakarta Selatan", "Taman Margasatwa Ragunan"),
            ("Kompleks Parlemen Senayan", "Jakarta", "Kompleks Parlemen Senayan"),
            ("Sleman City Hall", "Sleman, DI Yogyakarta", "Sleman City Hall"),
        ]

        for location, context, expected_name in cases:
            with self.subTest(location=location):
                result = self.normalizer.normalize_location(location, location_context=context)

                self.assertEqual(result.status, GeoStatus.MATCHED)
                self.assertEqual(result.geo_type, GeoType.POI)
                self.assertEqual(result.matched_name, expected_name)

    def test_street_context_groups_same_road_segments_inside_admin_context(self) -> None:
        result = self.normalizer.normalize_location(
            "Jalan Sudirman",
            location_context="Jakarta Pusat",
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.street, "Jalan Sudirman")
        self.assertEqual(result.regency, "Kota Administrasi Jakarta Pusat")
        self.assertEqual(result.matched_name, "Jalan Sudirman")
        self.assertEqual(result.match_method, "OSM_EXACT_WITH_ADMIN_CONTEXT_SEGMENT_GROUP")

    def test_street_without_context_remains_ambiguous_across_regions(self) -> None:
        result = self.normalizer.normalize_location("Jalan Sudirman")

        self.assertEqual(result.status, GeoStatus.AMBIGUOUS)
        self.assertEqual(result.street, "Jalan Sudirman")
        self.assertEqual(result.match_method, "OSM_EXACT")

    def test_street_context_narrows_candidate_group(self) -> None:
        result = self.normalizer.normalize_location(
            "Jalan Pandanaran",
            location_context="Kota Yogyakarta, DI Yogyakarta",
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.street, "Jalan Pandanaran")
        self.assertEqual(result.regency, "Kota Yogyakarta")
        self.assertEqual(result.match_method, "OSM_EXACT_WITH_ADMIN_CONTEXT_SEGMENT_GROUP")

    def test_street_context_failure_falls_back_to_existing_matcher(self) -> None:
        result = self.normalizer.normalize_location(
            "Jalan Sudirman",
            location_context="Wilayah Tidak Ada",
        )

        self.assertEqual(result.status, GeoStatus.AMBIGUOUS)
        self.assertEqual(result.street, "Jalan Sudirman")
        self.assertEqual(result.match_method, "OSM_EXACT")

    def test_admin_duplicate_name_uses_hierarchy_context(self) -> None:
        result = self.normalizer.normalize_location(
            "Desa Situsari",
            location_context="Cileungsi, Bogor",
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.province, "Jawa Barat")
        self.assertEqual(result.regency, "Kabupaten Bogor")
        self.assertEqual(result.district, "Kecamatan Cileungsi")
        self.assertEqual(result.village, "Desa Situsari")
        self.assertEqual(result.matched_code, "32.01.06.2001")

    def test_admin_hierarchy_accepts_ancestor_parent_context(self) -> None:
        result = self.normalizer.normalize_location(
            "Desa Situsari",
            location_context="Bogor",
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.regency, "Kabupaten Bogor")
        self.assertEqual(result.district, "Kecamatan Cileungsi")
        self.assertEqual(result.village, "Desa Situsari")

    def test_admin_hierarchy_rejects_primary_candidates_outside_strong_context(self) -> None:
        result = self.normalizer.normalize_location(
            "Desa Situsari",
            location_context="Sleman",
        )

        self.assertEqual(result.status, GeoStatus.PARTIAL_MATCH)
        self.assertIsNone(result.matched_name)
        self.assertEqual(result.regency, "Kabupaten Sleman")
        self.assertEqual(result.match_method, "ADMIN_CONTEXT_PARTIAL")

    def test_location_context_rejects_osm_exact_outside_yogyakarta(self) -> None:
        result = self.normalizer.normalize_location(
            "Perempatan Ketandan",
            location_context="Yogyakarta",
            account_geo_context={
                "city": "Kota Yogyakarta",
                "province": "DI Yogyakarta",
                "country": "Indonesia",
            },
        )

        self.assertEqual(result.status, GeoStatus.PARTIAL_MATCH)
        self.assertIsNone(result.matched_name)
        self.assertEqual(result.province, "Daerah Istimewa Yogyakarta")
        self.assertEqual(result.regency, "Kota Yogyakarta")
        self.assertNotEqual(result.province, "Lampung")
        self.assertEqual(result.match_method, "ADMIN_CONTEXT_PARTIAL")

    def test_location_context_rejects_osm_exact_outside_papua(self) -> None:
        result = self.normalizer.normalize_location(
            "Puncak Jaya",
            location_context="Papua",
        )

        self.assertEqual(result.status, GeoStatus.PARTIAL_MATCH)
        self.assertIsNone(result.matched_name)
        self.assertEqual(result.province, "Papua")
        self.assertNotEqual(result.province, "Gorontalo")
        self.assertEqual(result.match_method, "ADMIN_CONTEXT_PARTIAL")

    def test_location_context_beats_account_geo_context_for_natural_feature(self) -> None:
        result = self.normalizer.normalize_location(
            "Gunung Sumbing",
            location_context="Kabupaten Temanggung, Jawa Tengah",
            account_geo_context={
                "city": "Kota Yogyakarta",
                "province": "DI Yogyakarta",
                "country": "Indonesia",
            },
        )

        self.assertEqual(result.status, GeoStatus.MATCHED)
        self.assertEqual(result.geo_type, GeoType.NATURAL)
        self.assertEqual(result.matched_name, "Gunung Sumbing")
        self.assertEqual(result.province, "Jawa Tengah")
        self.assertEqual(result.regency, "Kabupaten Temanggung")
        self.assertEqual(result.osm_id, 3004)
        self.assertNotIn("ACCOUNT_CONTEXT", result.match_method or "")

    def test_location_context_rejects_bromo_osm_candidate_in_other_province(self) -> None:
        result = self.normalizer.normalize_location(
            "Bromo",
            location_context="Jawa Timur",
        )

        self.assertEqual(result.status, GeoStatus.PARTIAL_MATCH)
        self.assertIsNone(result.matched_name)
        self.assertEqual(result.province, "Jawa Timur")
        self.assertNotEqual(result.province, "Gorontalo")
        self.assertEqual(result.match_method, "ADMIN_CONTEXT_PARTIAL")

    def test_bandung_with_jawa_barat_remains_ambiguous(self) -> None:
        result = self.normalizer.normalize_location(
            "Bandung",
            location_context="Jawa Barat",
        )

        self.assertEqual(result.status, GeoStatus.AMBIGUOUS)
        self.assertEqual(result.geo_type, GeoType.ADMIN)
        self.assertEqual(result.ambiguity_count, 2)

    def test_foreign_country_context_returns_foreign(self) -> None:
        cases = [
            ("Santa Marta", "Kolombia"),
            ("Zamboanga", "Filipina"),
            ("Sint-Gillis-Dendermonde", "Belgia"),
            ("Gunung Kilimanjaro", "Tanzania"),
            ("Guilin", "China"),
            ("Selat Hormuz", "Iran"),
            ("New Taipei City", "Taiwan"),
        ]

        for location, context in cases:
            with self.subTest(location=location, context=context):
                result = self.normalizer.normalize_location(location, location_context=context)

                self.assertEqual(result.status, GeoStatus.FOREIGN)
                self.assertEqual(result.geo_type, GeoType.FOREIGN)
                self.assertIsNone(result.country)
                self.assertIsNone(result.matched_name)

    def test_indonesia_country_context_is_not_foreign(self) -> None:
        result = self.normalizer.normalize_location(
            "Bandung",
            location_context="Indonesia",
        )

        self.assertEqual(result.status, GeoStatus.AMBIGUOUS)
        self.assertEqual(result.geo_type, GeoType.ADMIN)

    def test_unknown_country_context_is_not_forced_foreign(self) -> None:
        result = self.normalizer.normalize_location(
            "Guilin",
            location_context="Atlantis",
        )

        self.assertEqual(result.status, GeoStatus.UNRESOLVED)
        self.assertNotEqual(result.geo_type, GeoType.FOREIGN)


if __name__ == "__main__":
    unittest.main()
