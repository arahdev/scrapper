from __future__ import annotations

from dataclasses import replace
from typing import Sequence

from app.features.geo_normalizer.models import (
    AdminMatch,
    AdminMatchOutcome,
    AdminRegion,
    GeoReferenceRepository,
    GeoStatus,
    GeoType,
    NormalizedGeoResult,
    OsmFeature,
    OsmMatch,
    OsmMatchOutcome,
    ParsedLocation,
    StreetParts,
)
from app.features.geo_normalizer.text import (
    admin_search_variants,
    normalize_name,
    normalize_street,
    parse_location,
    with_street_context,
)


ADMIN_FUZZY_THRESHOLD = 0.78
OSM_FUZZY_THRESHOLD = 0.72
FUZZY_AMBIGUITY_GAP = 0.04


class AdminRegionMatcher:
    def __init__(self, repository: GeoReferenceRepository) -> None:
        self.repository = repository

    def match(
        self,
        text: str,
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        allow_fuzzy: bool = True,
    ) -> AdminMatchOutcome:
        normalized = normalize_name(text)
        if not normalized:
            return AdminMatchOutcome(status=GeoStatus.UNRESOLVED, match=None, candidates=[])

        exact_method = "HIERARCHICAL" if parent_code else "EXACT"
        exact = self.repository.find_admin_by_normalized(
            [normalized],
            parent_code=parent_code,
            levels=levels,
        )
        if exact:
            return self._candidate_outcome(exact, exact_method, 1.0 if not parent_code else 0.97)

        normalized_variants = [
            variant for variant in admin_search_variants(text) if variant != normalized
        ]
        if normalized_variants:
            normalized_exact = self.repository.find_admin_by_normalized(
                normalized_variants,
                parent_code=parent_code,
                levels=levels,
            )
            if normalized_exact:
                method = "HIERARCHICAL" if parent_code else "NORMALIZED_EXACT"
                return self._candidate_outcome(
                    normalized_exact,
                    method,
                    0.96 if not parent_code else 0.94,
                )

        alias = self.repository.find_admin_alias(
            normalized,
            parent_code=parent_code,
            levels=levels,
        )
        if alias:
            method = "HIERARCHICAL" if parent_code else "ALIAS"
            return self._candidate_outcome(alias, method, 0.94 if not parent_code else 0.92)

        if not allow_fuzzy:
            return AdminMatchOutcome(status=GeoStatus.UNRESOLVED, match=None, candidates=[])

        fuzzy = [
            (region, score)
            for region, score in self.repository.find_admin_fuzzy(
                normalized,
                parent_code=parent_code,
                levels=levels,
            )
            if score >= ADMIN_FUZZY_THRESHOLD
        ]
        if not fuzzy:
            return AdminMatchOutcome(status=GeoStatus.UNRESOLVED, match=None, candidates=[])

        matches = [
            AdminMatch(
                region=region,
                match_method="FUZZY" if not parent_code else "HIERARCHICAL_FUZZY",
                confidence=round(min(0.90, score), 3),
                similarity=round(score, 3),
            )
            for region, score in fuzzy
        ]
        return self._fuzzy_outcome(matches)

    def _candidate_outcome(
        self,
        regions: list[AdminRegion],
        method: str,
        confidence: float,
    ) -> AdminMatchOutcome:
        matches = [
            AdminMatch(region=region, match_method=method, confidence=confidence)
            for region in regions
        ]
        if len(matches) == 1:
            return AdminMatchOutcome(
                status=GeoStatus.MATCHED,
                match=matches[0],
                candidates=matches,
            )
        return AdminMatchOutcome(status=GeoStatus.AMBIGUOUS, match=None, candidates=matches)

    def _fuzzy_outcome(self, matches: list[AdminMatch]) -> AdminMatchOutcome:
        if len(matches) == 1:
            return AdminMatchOutcome(status=GeoStatus.MATCHED, match=matches[0], candidates=matches)
        top_score = matches[0].similarity or 0.0
        second_score = matches[1].similarity or 0.0
        if top_score - second_score >= FUZZY_AMBIGUITY_GAP:
            return AdminMatchOutcome(status=GeoStatus.MATCHED, match=matches[0], candidates=matches)
        close_matches = [
            match
            for match in matches
            if top_score - (match.similarity or 0.0) < FUZZY_AMBIGUITY_GAP
        ]
        return AdminMatchOutcome(status=GeoStatus.AMBIGUOUS, match=None, candidates=close_matches)


class OsmMatcher:
    def __init__(self, repository: GeoReferenceRepository) -> None:
        self.repository = repository

    def match(
        self,
        feature_kind: GeoType,
        query: str,
        *,
        context_match: AdminMatch | None = None,
    ) -> OsmMatchOutcome:
        normalized = normalize_name(query)
        if not normalized:
            return OsmMatchOutcome(status=GeoStatus.UNRESOLVED, match=None, candidates=[])

        context_region_code = context_match.region.code if context_match else None
        variants = self._query_variants(feature_kind, normalized)
        exact = self.repository.find_osm_by_normalized(
            feature_kind,
            variants,
            context_region_code=context_region_code,
        )
        if exact:
            return self._candidate_outcome(
                exact,
                "OSM_EXACT_WITH_ADMIN_CONTEXT" if context_region_code else "OSM_EXACT",
                0.95 if context_region_code else 0.90,
            )

        fuzzy = [
            (feature, score)
            for feature, score in self.repository.find_osm_fuzzy(
                feature_kind,
                normalized,
                context_region_code=context_region_code,
            )
            if score >= OSM_FUZZY_THRESHOLD
        ]
        if not fuzzy:
            return OsmMatchOutcome(status=GeoStatus.UNRESOLVED, match=None, candidates=[])

        matches = [
            OsmMatch(
                feature=feature,
                match_method="OSM_FUZZY_WITH_ADMIN_CONTEXT" if context_region_code else "OSM_FUZZY",
                confidence=round(min(0.88, score), 3),
                similarity=round(score, 3),
            )
            for feature, score in fuzzy
        ]
        return self._fuzzy_outcome(matches, has_context=context_region_code is not None)

    def _query_variants(self, feature_kind: GeoType, normalized: str) -> list[str]:
        variants = [normalized]
        if feature_kind == GeoType.STREET and normalized.startswith("jalan "):
            variants.append(normalized.removeprefix("jalan ").strip())
        return [variant for variant in variants if variant]

    def _candidate_outcome(
        self,
        features: list[OsmFeature],
        method: str,
        confidence: float,
    ) -> OsmMatchOutcome:
        matches = [
            OsmMatch(feature=feature, match_method=method, confidence=confidence)
            for feature in features
        ]
        if len(matches) == 1:
            return OsmMatchOutcome(status=GeoStatus.MATCHED, match=matches[0], candidates=matches)
        return OsmMatchOutcome(status=GeoStatus.AMBIGUOUS, match=None, candidates=matches)

    def _fuzzy_outcome(self, matches: list[OsmMatch], *, has_context: bool) -> OsmMatchOutcome:
        if len(matches) == 1 or has_context:
            return OsmMatchOutcome(status=GeoStatus.MATCHED, match=matches[0], candidates=matches)
        top_score = matches[0].similarity or 0.0
        second_score = matches[1].similarity or 0.0
        if top_score - second_score >= FUZZY_AMBIGUITY_GAP:
            return OsmMatchOutcome(status=GeoStatus.MATCHED, match=matches[0], candidates=matches)
        close_matches = [
            match
            for match in matches
            if top_score - (match.similarity or 0.0) < FUZZY_AMBIGUITY_GAP
        ]
        return OsmMatchOutcome(status=GeoStatus.AMBIGUOUS, match=None, candidates=close_matches)


class GeoNormalizer:
    def __init__(self, repository: GeoReferenceRepository) -> None:
        self.repository = repository
        self.admin_matcher = AdminRegionMatcher(repository)
        self.osm_matcher = OsmMatcher(repository)

    def normalize_location(self, raw_location: str) -> NormalizedGeoResult:
        raw = (raw_location or "").strip()
        parsed = parse_location(raw)
        if parsed.geo_type == GeoType.NOT_GEOGRAPHIC:
            return self._base_result(parsed, status=GeoStatus.NOT_GEOGRAPHIC)
        if parsed.geo_type == GeoType.FOREIGN:
            return self._base_result(parsed, status=GeoStatus.FOREIGN)
        if parsed.geo_type == GeoType.MULTI_LOCATION:
            return self._base_result(parsed, status=GeoStatus.MULTI_LOCATION)
        if parsed.geo_type == GeoType.STREET:
            return self._normalize_street(parsed)
        if parsed.geo_type in {GeoType.POI, GeoType.NATURAL}:
            return self._normalize_osm(parsed.geo_type, parsed.entity, parsed.context_parts, parsed)

        admin_result = self._normalize_admin(parsed)
        if admin_result.status != GeoStatus.UNRESOLVED or parsed.geo_type == GeoType.ADMIN:
            return admin_result
        return self._normalize_osm(GeoType.PLACE, parsed.entity, parsed.context_parts, parsed)

    def _normalize_admin(self, parsed: ParsedLocation) -> NormalizedGeoResult:
        outcome = self._match_admin_parts(parsed.parts or [parsed.raw])
        if outcome.status == GeoStatus.AMBIGUOUS:
            return replace(
                self._base_result(parsed, status=GeoStatus.AMBIGUOUS),
                geo_type=GeoType.ADMIN,
                ambiguity_count=len(outcome.candidates),
                match_method=outcome.candidates[0].match_method if outcome.candidates else None,
                confidence=outcome.candidates[0].confidence if outcome.candidates else 0.0,
            )
        if outcome.match is None:
            return self._base_result(parsed, status=GeoStatus.UNRESOLVED)
        return self._result_from_admin_match(parsed.raw, GeoType.ADMIN, outcome.match)

    def _match_admin_parts(self, parts: list[str]) -> AdminMatchOutcome:
        if len(parts) <= 1:
            return self.admin_matcher.match(parts[0] if parts else "")

        context_outcome = self._resolve_context(parts[1:])
        if context_outcome.status == GeoStatus.AMBIGUOUS:
            return context_outcome

        parent_code = context_outcome.match.region.code if context_outcome.match else None
        entity_outcome = self.admin_matcher.match(parts[0], parent_code=parent_code)
        if entity_outcome.status == GeoStatus.MATCHED:
            return entity_outcome
        if entity_outcome.status == GeoStatus.AMBIGUOUS:
            return entity_outcome
        if context_outcome.match is not None:
            context_match = replace(
                context_outcome.match,
                match_method="HIERARCHICAL_CONTEXT",
                confidence=min(context_outcome.match.confidence, 0.86),
            )
            return AdminMatchOutcome(
                status=GeoStatus.MATCHED,
                match=context_match,
                candidates=[context_match],
            )
        return self.admin_matcher.match(", ".join(parts))

    def _normalize_street(self, parsed: ParsedLocation) -> NormalizedGeoResult:
        street = normalize_street(parsed.raw)
        context_match = self._resolve_context(street.context_parts).match if street.context_parts else None
        if context_match is None and not street.context_parts:
            street, context_match = self._extract_trailing_street_context(street)

        outcome = self.osm_matcher.match(
            GeoType.STREET,
            street.street_query,
            context_match=context_match,
        )
        if outcome.status == GeoStatus.AMBIGUOUS:
            return replace(
                self._result_from_context(parsed.raw, GeoType.STREET, context_match),
                street=street.street_display,
                street_km=street.km,
                street_number=street.number,
                status=GeoStatus.AMBIGUOUS,
                ambiguity_count=len(outcome.candidates),
                match_method=outcome.candidates[0].match_method if outcome.candidates else None,
                confidence=outcome.candidates[0].confidence if outcome.candidates else 0.0,
            )
        if outcome.match is None:
            return replace(
                self._result_from_context(parsed.raw, GeoType.STREET, context_match),
                street=street.street_display,
                street_km=street.km,
                street_number=street.number,
                status=GeoStatus.UNRESOLVED,
            )
        return self._result_from_osm_match(
            parsed.raw,
            GeoType.STREET,
            outcome.match,
            context_match=context_match,
            street=street,
        )

    def _normalize_osm(
        self,
        feature_kind: GeoType,
        entity: str,
        context_parts: list[str],
        parsed: ParsedLocation,
    ) -> NormalizedGeoResult:
        context_outcome = self._resolve_context(context_parts) if context_parts else None
        if context_outcome and context_outcome.status == GeoStatus.AMBIGUOUS:
            return replace(
                self._base_result(parsed, status=GeoStatus.AMBIGUOUS),
                ambiguity_count=len(context_outcome.candidates),
                match_method="ADMIN_CONTEXT_AMBIGUOUS",
            )
        context_match = context_outcome.match if context_outcome else None

        outcome = self.osm_matcher.match(feature_kind, entity, context_match=context_match)
        if outcome.status == GeoStatus.AMBIGUOUS:
            return replace(
                self._result_from_context(parsed.raw, feature_kind, context_match),
                status=GeoStatus.AMBIGUOUS,
                ambiguity_count=len(outcome.candidates),
                match_method=outcome.candidates[0].match_method if outcome.candidates else None,
                confidence=outcome.candidates[0].confidence if outcome.candidates else 0.0,
            )
        if outcome.match is None:
            return replace(
                self._result_from_context(parsed.raw, feature_kind, context_match),
                status=GeoStatus.UNRESOLVED,
            )
        return self._result_from_osm_match(
            parsed.raw,
            feature_kind,
            outcome.match,
            context_match=context_match,
        )

    def _resolve_context(self, context_parts: list[str]) -> AdminMatchOutcome:
        context_match: AdminMatch | None = None
        ambiguous: AdminMatchOutcome | None = None

        for part in reversed([part for part in context_parts if part.strip()]):
            outcome = self.admin_matcher.match(
                part,
                parent_code=context_match.region.code if context_match else None,
            )
            if outcome.status == GeoStatus.AMBIGUOUS:
                ambiguous = outcome
                break
            if outcome.match is not None:
                context_match = outcome.match

        if ambiguous is not None:
            return ambiguous
        if context_match is None:
            return AdminMatchOutcome(status=GeoStatus.UNRESOLVED, match=None, candidates=[])
        return AdminMatchOutcome(status=GeoStatus.MATCHED, match=context_match, candidates=[context_match])

    def _extract_trailing_street_context(
        self,
        street: StreetParts,
    ) -> tuple[StreetParts, AdminMatch | None]:
        words = street.street_query.split()
        max_tail = min(3, max(0, len(words) - 3))
        for tail_length in range(1, max_tail + 1):
            context_text = " ".join(words[-tail_length:])
            outcome = self.admin_matcher.match(context_text, allow_fuzzy=False)
            if outcome.status != GeoStatus.MATCHED or outcome.match is None:
                continue
            street_query = " ".join(words[:-tail_length])
            if len(street_query.split()) >= 3 and street_query.startswith("jalan "):
                return with_street_context(street, street_query, [context_text]), outcome.match
        return street, None

    def _result_from_admin_match(
        self,
        raw: str,
        geo_type: GeoType,
        match: AdminMatch,
    ) -> NormalizedGeoResult:
        hierarchy = self.repository.get_admin_hierarchy(match.region.code) or [match.region]
        return replace(
            self._result_from_hierarchy(raw, geo_type, hierarchy),
            matched_name=match.region.name,
            matched_code=match.region.code,
            match_method=match.match_method,
            confidence=match.confidence,
            status=GeoStatus.MATCHED,
        )

    def _result_from_osm_match(
        self,
        raw: str,
        geo_type: GeoType,
        match: OsmMatch,
        *,
        context_match: AdminMatch | None,
        street: StreetParts | None = None,
    ) -> NormalizedGeoResult:
        result = self._result_from_context(raw, geo_type, context_match)
        return replace(
            result,
            street=street.street_display if geo_type == GeoType.STREET and street else None,
            street_km=street.km if geo_type == GeoType.STREET and street else None,
            street_number=street.number if geo_type == GeoType.STREET and street else None,
            matched_name=match.feature.name,
            osm_id=match.feature.osm_id,
            latitude=match.feature.latitude,
            longitude=match.feature.longitude,
            match_method=match.match_method,
            confidence=match.confidence,
            status=GeoStatus.MATCHED,
        )

    def _result_from_context(
        self,
        raw: str,
        geo_type: GeoType,
        context_match: AdminMatch | None,
    ) -> NormalizedGeoResult:
        if context_match is None:
            return NormalizedGeoResult(raw_location=raw, geo_type=geo_type, country="Indonesia")
        hierarchy = self.repository.get_admin_hierarchy(context_match.region.code) or [context_match.region]
        return self._result_from_hierarchy(raw, geo_type, hierarchy)

    def _result_from_hierarchy(
        self,
        raw: str,
        geo_type: GeoType,
        hierarchy: list[AdminRegion],
    ) -> NormalizedGeoResult:
        values: dict[str, str | None] = {
            "province_code": None,
            "province": None,
            "regency_code": None,
            "regency": None,
            "district_code": None,
            "district": None,
            "village_code": None,
            "village": None,
        }
        for region in hierarchy:
            if region.level == 1:
                values["province_code"] = region.code
                values["province"] = region.name
            elif region.level == 2:
                values["regency_code"] = region.code
                values["regency"] = region.name
            elif region.level == 3:
                values["district_code"] = region.code
                values["district"] = region.name
            elif region.level == 4:
                values["village_code"] = region.code
                values["village"] = region.name
        return NormalizedGeoResult(
            raw_location=raw,
            geo_type=geo_type,
            country="Indonesia",
            province_code=values["province_code"],
            province=values["province"],
            regency_code=values["regency_code"],
            regency=values["regency"],
            district_code=values["district_code"],
            district=values["district"],
            village_code=values["village_code"],
            village=values["village"],
        )

    def _base_result(self, parsed: ParsedLocation, *, status: GeoStatus) -> NormalizedGeoResult:
        country = None if status in {GeoStatus.FOREIGN, GeoStatus.NOT_GEOGRAPHIC} else "Indonesia"
        return NormalizedGeoResult(
            raw_location=parsed.raw,
            geo_type=parsed.geo_type,
            country=country,
            status=status,
        )


def normalize_location(
    raw_location: str,
    repository: GeoReferenceRepository | None = None,
) -> NormalizedGeoResult:
    if repository is None:
        from app.features.geo_normalizer.repository import PsycopgGeoReferenceRepository

        repository = PsycopgGeoReferenceRepository()
    return GeoNormalizer(repository).normalize_location(raw_location)
