from __future__ import annotations

import csv
from dataclasses import replace
from functools import lru_cache
from importlib.resources import files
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
    is_foreign_text,
    normalize_name,
    normalize_street,
    parse_location,
    split_location_parts,
    with_street_context,
)


ADMIN_FUZZY_THRESHOLD = 0.78
OSM_FUZZY_THRESHOLD = 0.72
FUZZY_AMBIGUITY_GAP = 0.04
WEAK_CONTEXT_BONUS = 0.05
CONTEXT_ROOT_ADMIN_LEVELS = (1, 2, 3)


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
        weak_context_match: AdminMatch | None = None,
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
            exact_outcome = self._candidate_outcome(
                feature_kind,
                exact,
                "OSM_EXACT_WITH_ADMIN_CONTEXT" if context_region_code else "OSM_EXACT",
                0.95 if context_region_code else 0.90,
                collapse_same_street=_can_group_street_segments(context_match),
            )
            if context_region_code is None and weak_context_match is not None:
                return self._apply_weak_context_to_exact(
                    feature_kind,
                    variants,
                    exact_outcome,
                    weak_context_match,
                )
            return exact_outcome

        alias_variants = self._alias_query_variants(feature_kind, normalized, variants)
        if alias_variants:
            alias_exact = self.repository.find_osm_by_normalized(
                feature_kind,
                alias_variants,
                context_region_code=context_region_code,
            )
            if alias_exact:
                alias_outcome = self._candidate_outcome(
                    feature_kind,
                    alias_exact,
                    "OSM_ALIAS_WITH_ADMIN_CONTEXT" if context_region_code else "OSM_ALIAS",
                    0.92 if context_region_code else 0.88,
                    collapse_same_street=False,
                )
                if context_region_code is None and weak_context_match is not None:
                    return self._apply_weak_context_to_exact(
                        feature_kind,
                        alias_variants,
                        alias_outcome,
                        weak_context_match,
                    )
                return alias_outcome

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
        if _can_group_street_segments(context_match):
            matches = self._collapse_same_street_segments(feature_kind, matches)
        if context_region_code is None and weak_context_match is not None:
            return self._apply_weak_context_to_fuzzy(
                feature_kind,
                normalized,
                matches,
                weak_context_match,
            )
        return self._fuzzy_outcome(matches, has_context=context_region_code is not None)

    def _query_variants(self, feature_kind: GeoType, normalized: str) -> list[str]:
        variants = [normalized]
        if feature_kind == GeoType.STREET and normalized.startswith("jalan "):
            variants.append(normalized.removeprefix("jalan ").strip())
        return [variant for variant in variants if variant]

    def _alias_query_variants(
        self,
        feature_kind: GeoType,
        normalized: str,
        exact_variants: list[str],
    ) -> list[str]:
        if feature_kind not in {GeoType.PLACE, GeoType.POI}:
            return []

        variants = _poi_alias_variants(normalized)
        exact_set = set(exact_variants)
        return [
            variant
            for variant in _dedupe_preserve_order(variants)
            if variant and variant not in exact_set
        ]

    def _candidate_outcome(
        self,
        feature_kind: GeoType,
        features: list[OsmFeature],
        method: str,
        confidence: float,
        *,
        collapse_same_street: bool = False,
    ) -> OsmMatchOutcome:
        matches = [
            OsmMatch(feature=feature, match_method=method, confidence=confidence)
            for feature in features
        ]
        if collapse_same_street:
            matches = self._collapse_same_street_segments(feature_kind, matches)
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

    def _apply_weak_context_to_exact(
        self,
        feature_kind: GeoType,
        variants: list[str],
        outcome: OsmMatchOutcome,
        weak_context_match: AdminMatch,
    ) -> OsmMatchOutcome:
        if outcome.status != GeoStatus.AMBIGUOUS or not outcome.candidates:
            return outcome

        context_features = self.repository.find_osm_by_normalized(
            feature_kind,
            variants,
            context_region_code=weak_context_match.region.code,
            limit=len(outcome.candidates),
        )
        context_ids = {feature.osm_id for feature in context_features}
        boosted = [
            self._boost_weak_context_match(match)
            for match in outcome.candidates
            if match.feature.osm_id in context_ids
        ]
        if _can_group_street_segments(weak_context_match):
            boosted = self._collapse_same_street_segments(feature_kind, boosted)
        if len(boosted) != 1:
            return outcome
        candidates = [
            boosted[0],
            *[
                match
                for match in outcome.candidates
                if match.feature.osm_id != boosted[0].feature.osm_id
            ],
        ]
        return OsmMatchOutcome(status=GeoStatus.MATCHED, match=boosted[0], candidates=candidates)

    def _apply_weak_context_to_fuzzy(
        self,
        feature_kind: GeoType,
        normalized: str,
        matches: list[OsmMatch],
        weak_context_match: AdminMatch,
    ) -> OsmMatchOutcome:
        if len(matches) <= 1:
            return self._fuzzy_outcome(matches, has_context=False)

        context_features = self.repository.find_osm_fuzzy(
            feature_kind,
            normalized,
            context_region_code=weak_context_match.region.code,
            limit=len(matches),
        )
        context_ids = {feature.osm_id for feature, _score in context_features}
        boosted_matches = [
            self._boost_weak_context_match(match)
            if match.feature.osm_id in context_ids
            else match
            for match in matches
        ]
        boosted_matches.sort(key=lambda match: match.similarity or 0.0, reverse=True)

        top_score = boosted_matches[0].similarity or 0.0
        second_score = boosted_matches[1].similarity or 0.0
        if top_score - second_score >= FUZZY_AMBIGUITY_GAP:
            return OsmMatchOutcome(
                status=GeoStatus.MATCHED,
                match=boosted_matches[0],
                candidates=boosted_matches,
            )
        close_matches = [
            match
            for match in boosted_matches
            if top_score - (match.similarity or 0.0) < FUZZY_AMBIGUITY_GAP
        ]
        return OsmMatchOutcome(status=GeoStatus.AMBIGUOUS, match=None, candidates=close_matches)

    def _boost_weak_context_match(self, match: OsmMatch) -> OsmMatch:
        similarity = match.similarity
        boosted_similarity = round(min(1.0, (similarity or match.confidence) + WEAK_CONTEXT_BONUS), 3)
        return replace(
            match,
            match_method=f"{match.match_method}_ACCOUNT_CONTEXT",
            confidence=round(min(0.93, match.confidence + 0.03), 3),
            similarity=boosted_similarity if similarity is not None else match.similarity,
        )

    def _collapse_same_street_segments(
        self,
        feature_kind: GeoType,
        matches: list[OsmMatch],
    ) -> list[OsmMatch]:
        if feature_kind != GeoType.STREET or len(matches) <= 1:
            return matches

        grouped: dict[str, OsmMatch] = {}
        for match in matches:
            key = match.feature.name_normalized or normalize_name(match.feature.name)
            if key and key not in grouped:
                grouped[key] = replace(
                    match,
                    match_method=f"{match.match_method}_SEGMENT_GROUP",
                )
        return list(grouped.values())


class GeoNormalizer:
    def __init__(self, repository: GeoReferenceRepository) -> None:
        self.repository = repository
        self.admin_matcher = AdminRegionMatcher(repository)
        self.osm_matcher = OsmMatcher(repository)

    def normalize_location(
        self,
        raw_location: str,
        *,
        location_context: str | None = None,
        account_geo_context: object | None = None,
    ) -> NormalizedGeoResult:
        raw = (raw_location or "").strip()
        parsed = parse_location(raw)
        explicit_context_parts = _context_parts_from_text(location_context)
        has_caption_context = bool(parsed.context_parts or explicit_context_parts)
        weak_context_match = None if has_caption_context else self._resolve_account_context(account_geo_context)
        if parsed.geo_type == GeoType.NOT_GEOGRAPHIC:
            return self._base_result(parsed, status=GeoStatus.NOT_GEOGRAPHIC)
        if parsed.geo_type == GeoType.FOREIGN or _has_foreign_context(explicit_context_parts):
            return self._foreign_result(parsed)
        if parsed.geo_type == GeoType.MULTI_LOCATION:
            return self._base_result(parsed, status=GeoStatus.MULTI_LOCATION)
        if parsed.geo_type == GeoType.STREET:
            return self._normalize_street(parsed, explicit_context_parts, weak_context_match)
        if parsed.geo_type in {GeoType.POI, GeoType.NATURAL}:
            feature_kinds = (
                [GeoType.POI, GeoType.PLACE]
                if parsed.geo_type == GeoType.POI
                else [GeoType.NATURAL]
            )
            return self._normalize_osm_candidates(
                feature_kinds,
                parsed.entity,
                parsed.context_parts,
                explicit_context_parts,
                parsed,
                weak_context_match=weak_context_match,
            )

        admin_result = self._normalize_admin(
            parsed,
            explicit_context_parts,
            weak_context_match,
        )
        if (
            admin_result.status not in {GeoStatus.UNRESOLVED, GeoStatus.PARTIAL_MATCH}
            or parsed.geo_type == GeoType.ADMIN
        ):
            return admin_result
        osm_result = self._normalize_osm_candidates(
            [GeoType.PLACE, GeoType.POI],
            parsed.entity,
            parsed.context_parts,
            explicit_context_parts,
            parsed,
            weak_context_match=weak_context_match,
        )
        if osm_result.status == GeoStatus.UNRESOLVED and admin_result.status == GeoStatus.PARTIAL_MATCH:
            return admin_result
        return osm_result

    def _normalize_admin(
        self,
        parsed: ParsedLocation,
        explicit_context_parts: list[str],
        weak_context_match: AdminMatch | None,
    ) -> NormalizedGeoResult:
        parts = parsed.parts or [parsed.raw]
        outcome = self._match_admin_parts(parts, explicit_context_parts=explicit_context_parts)
        if weak_context_match is not None:
            outcome = self._apply_weak_context_to_admin(outcome, weak_context_match)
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
        if outcome.status == GeoStatus.PARTIAL_MATCH:
            return self._partial_result_from_context(
                parsed.raw,
                GeoType.ADMIN,
                outcome.match,
                match_method=outcome.match.match_method,
                confidence=outcome.match.confidence,
            )
        return self._result_from_admin_match(parsed.raw, GeoType.ADMIN, outcome.match)

    def _match_admin_parts(
        self,
        parts: list[str],
        *,
        explicit_context_parts: list[str] | None = None,
    ) -> AdminMatchOutcome:
        primary_text = parts[0] if parts else ""
        raw_context_parts = parts[1:]
        explicit_context_parts = explicit_context_parts or []
        if not raw_context_parts and not explicit_context_parts:
            primary_text = parts[0] if parts else ""
            return self.admin_matcher.match(
                primary_text,
                levels=_admin_levels_for_text(primary_text),
            )

        context_outcome = self._resolve_context_by_priority(
            raw_context_parts,
            explicit_context_parts,
        )
        primary_levels = _admin_levels_for_text(primary_text)

        parent_code = context_outcome.match.region.code if context_outcome.match else None
        entity_outcome = self.admin_matcher.match(
            primary_text,
            parent_code=parent_code,
            levels=primary_levels,
        )
        if entity_outcome.status == GeoStatus.MATCHED:
            return entity_outcome
        if entity_outcome.status == GeoStatus.AMBIGUOUS:
            return entity_outcome

        primary_outcome = self.admin_matcher.match(
            primary_text,
            levels=primary_levels,
        )
        primary_conflicts_with_context = False
        if context_outcome.match is not None and primary_outcome.status != GeoStatus.UNRESOLVED:
            constrained_outcome = _constrain_admin_outcome_to_context(
                primary_outcome,
                context_outcome.match,
            )
            if constrained_outcome.status != GeoStatus.UNRESOLVED:
                return constrained_outcome
            primary_conflicts_with_context = True
        if primary_outcome.status != GeoStatus.UNRESOLVED and not primary_conflicts_with_context:
            return primary_outcome

        if context_outcome.status == GeoStatus.AMBIGUOUS:
            return context_outcome
        if context_outcome.match is not None:
            context_match = replace(
                context_outcome.match,
                match_method="ADMIN_CONTEXT_PARTIAL",
                confidence=min(context_outcome.match.confidence, 0.72),
            )
            return AdminMatchOutcome(
                status=GeoStatus.PARTIAL_MATCH,
                match=context_match,
                candidates=[context_match],
            )
        return self.admin_matcher.match(", ".join(parts))

    def _normalize_street(
        self,
        parsed: ParsedLocation,
        explicit_context_parts: list[str],
        weak_context_match: AdminMatch | None,
    ) -> NormalizedGeoResult:
        street = normalize_street(parsed.raw)
        context_outcome = self._resolve_context_by_priority(
            street.context_parts,
            explicit_context_parts,
        )
        context_match = (
            context_outcome.match
            if context_outcome.status == GeoStatus.MATCHED
            else None
        )
        if context_match is None and not street.context_parts and not explicit_context_parts:
            street, context_match = self._extract_trailing_street_context(street)

        outcome, result_context_match = self._match_osm_with_context_fallback(
            GeoType.STREET,
            street.street_query,
            context_match,
            weak_context_match,
        )
        if outcome.status == GeoStatus.AMBIGUOUS:
            return replace(
                self._result_from_context(parsed.raw, GeoType.STREET, result_context_match),
                street=street.street_display,
                street_km=street.km,
                street_number=street.number,
                status=GeoStatus.AMBIGUOUS,
                ambiguity_count=len(outcome.candidates),
                match_method=outcome.candidates[0].match_method if outcome.candidates else None,
                confidence=outcome.candidates[0].confidence if outcome.candidates else 0.0,
            )
        if outcome.match is None:
            if context_match is not None:
                return replace(
                    self._partial_result_from_context(
                        parsed.raw,
                        GeoType.STREET,
                        context_match,
                        match_method="ADMIN_CONTEXT_PARTIAL",
                    ),
                    street=street.street_display,
                    street_km=street.km,
                    street_number=street.number,
                )
            return replace(
                self._result_from_context(parsed.raw, GeoType.STREET, result_context_match),
                street=street.street_display,
                street_km=street.km,
                street_number=street.number,
                status=GeoStatus.UNRESOLVED,
            )
        return self._result_from_osm_match(
            parsed.raw,
            GeoType.STREET,
            outcome.match,
            context_match=result_context_match,
            street=street,
        )

    def _normalize_osm_candidates(
        self,
        feature_kinds: list[GeoType],
        entity: str,
        raw_context_parts: list[str],
        explicit_context_parts: list[str],
        parsed: ParsedLocation,
        *,
        weak_context_match: AdminMatch | None = None,
    ) -> NormalizedGeoResult:
        context_outcome = self._resolve_context_by_priority(
            raw_context_parts,
            explicit_context_parts,
        )
        context_match = (
            context_outcome.match
            if context_outcome.status == GeoStatus.MATCHED
            else None
        )
        ambiguous_result: NormalizedGeoResult | None = None

        for feature_kind in feature_kinds:
            outcome, result_context_match = self._match_osm_with_context_fallback(
                feature_kind,
                entity,
                context_match=context_match,
                weak_context_match=weak_context_match,
            )
            if outcome.match is not None:
                return self._result_from_osm_match(
                    parsed.raw,
                    feature_kind,
                    outcome.match,
                    context_match=result_context_match,
                )
            if outcome.status == GeoStatus.AMBIGUOUS and ambiguous_result is None:
                ambiguous_result = replace(
                    self._result_from_context(parsed.raw, feature_kind, result_context_match),
                    status=GeoStatus.AMBIGUOUS,
                    ambiguity_count=len(outcome.candidates),
                    match_method=outcome.candidates[0].match_method if outcome.candidates else None,
                    confidence=outcome.candidates[0].confidence if outcome.candidates else 0.0,
                )

        if ambiguous_result is not None:
            return ambiguous_result
        result_geo_type = feature_kinds[0] if feature_kinds else parsed.geo_type
        if context_match is not None:
            return self._partial_result_from_context(
                parsed.raw,
                result_geo_type,
                context_match,
                match_method="ADMIN_CONTEXT_PARTIAL",
            )
        return replace(
            self._result_from_context(parsed.raw, result_geo_type, None),
            status=GeoStatus.UNRESOLVED,
        )

    def _match_osm_with_context_fallback(
        self,
        feature_kind: GeoType,
        entity: str,
        context_match: AdminMatch | None,
        weak_context_match: AdminMatch | None,
    ) -> tuple[OsmMatchOutcome, AdminMatch | None]:
        if context_match is not None:
            context_outcome = self.osm_matcher.match(
                feature_kind,
                entity,
                context_match=context_match,
            )
            return context_outcome, context_match

        outcome = self.osm_matcher.match(
            feature_kind,
            entity,
            weak_context_match=weak_context_match,
        )
        result_context_match = _result_context_match(
            None,
            weak_context_match,
            outcome.match.match_method if outcome.match else None,
        )
        return outcome, result_context_match

    def _resolve_context_by_priority(
        self,
        raw_context_parts: list[str],
        explicit_context_parts: list[str],
    ) -> AdminMatchOutcome:
        explicit_outcome = (
            self._resolve_context(
                explicit_context_parts,
                root_levels=CONTEXT_ROOT_ADMIN_LEVELS,
            )
            if explicit_context_parts
            else None
        )
        if explicit_outcome is not None and explicit_outcome.match is not None:
            if raw_context_parts:
                raw_outcome = self._resolve_context(
                    raw_context_parts,
                    initial_context_match=explicit_outcome.match,
                )
                if raw_outcome.status == GeoStatus.MATCHED and raw_outcome.match is not None:
                    return raw_outcome
            return explicit_outcome
        if explicit_outcome is not None and explicit_outcome.status == GeoStatus.AMBIGUOUS:
            return explicit_outcome
        if raw_context_parts:
            return self._resolve_context(
                raw_context_parts,
                root_levels=CONTEXT_ROOT_ADMIN_LEVELS,
            )
        return AdminMatchOutcome(status=GeoStatus.UNRESOLVED, match=None, candidates=[])

    def _resolve_context(
        self,
        context_parts: list[str],
        *,
        initial_context_match: AdminMatch | None = None,
        root_levels: Sequence[int] | None = None,
    ) -> AdminMatchOutcome:
        context_match = initial_context_match
        ambiguous: AdminMatchOutcome | None = None

        for part in reversed([part for part in context_parts if part.strip()]):
            levels = _context_levels_for_part(
                part,
                has_parent=context_match is not None,
                root_levels=root_levels,
            )
            outcome = self.admin_matcher.match(
                part,
                parent_code=context_match.region.code if context_match else None,
                levels=levels,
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

    def _resolve_account_context(self, account_geo_context: object | None) -> AdminMatch | None:
        context_parts = _context_parts_from_geo_context(account_geo_context)
        if not context_parts:
            return None
        outcome = self._resolve_context(context_parts, root_levels=CONTEXT_ROOT_ADMIN_LEVELS)
        return outcome.match if outcome.status == GeoStatus.MATCHED else None

    def _apply_weak_context_to_admin(
        self,
        outcome: AdminMatchOutcome,
        weak_context_match: AdminMatch,
    ) -> AdminMatchOutcome:
        if outcome.status != GeoStatus.AMBIGUOUS or not outcome.candidates:
            return outcome

        boosted = [
            replace(
                match,
                match_method=f"{match.match_method}_ACCOUNT_CONTEXT",
                confidence=round(min(0.96, match.confidence + 0.02), 3),
            )
            for match in outcome.candidates
            if _region_related_to_context(match.region.code, weak_context_match.region.code)
        ]
        if len(boosted) != 1:
            return outcome
        candidates = [
            boosted[0],
            *[
                match
                for match in outcome.candidates
                if match.region.code != boosted[0].region.code
            ],
        ]
        return AdminMatchOutcome(status=GeoStatus.MATCHED, match=boosted[0], candidates=candidates)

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

    def _partial_result_from_context(
        self,
        raw: str,
        geo_type: GeoType,
        context_match: AdminMatch,
        *,
        match_method: str,
        confidence: float | None = None,
    ) -> NormalizedGeoResult:
        return replace(
            self._result_from_context(raw, geo_type, context_match),
            matched_name=None,
            matched_code=None,
            match_method=match_method,
            confidence=confidence if confidence is not None else min(context_match.confidence, 0.72),
            status=GeoStatus.PARTIAL_MATCH,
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

    def _foreign_result(self, parsed: ParsedLocation) -> NormalizedGeoResult:
        return replace(
            self._base_result(parsed, status=GeoStatus.FOREIGN),
            geo_type=GeoType.FOREIGN,
        )


def _context_parts_from_text(value: str | None) -> list[str]:
    if not value:
        return []
    return [_normalize_context_part(part) for part in split_location_parts(value)]


def _context_parts_from_geo_context(value: object | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return _context_parts_from_text(value)
    if not isinstance(value, dict):
        return []

    parts = []
    for key in ("city", "regency", "province"):
        text = str(value.get(key) or "").strip()
        if text:
            parts.append(_normalize_context_part(text))
    country = str(value.get("country") or "").strip()
    if country and country.casefold() != "indonesia":
        parts.append(_normalize_context_part(country))
    return parts


def _normalize_context_part(value: str) -> str:
    normalized = normalize_name(value)
    if normalized == "di yogyakarta":
        return "Daerah Istimewa Yogyakarta"
    return value.strip()


def _has_foreign_context(context_parts: list[str]) -> bool:
    return any(is_foreign_text(part) for part in context_parts)


def _can_group_street_segments(context_match: AdminMatch | None) -> bool:
    return context_match is not None and context_match.region.level >= 2


@lru_cache(maxsize=1)
def _poi_alias_lookup() -> dict[str, list[str]]:
    path = files("app.features.geo_normalizer.data").joinpath("poi_aliases.csv")
    lookup: dict[str, list[str]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            canonical = normalize_name(row.get("canonical") or "")
            alias = normalize_name(row.get("alias") or "")
            group = _dedupe_preserve_order([canonical, alias])
            for value in group:
                lookup[value] = _dedupe_preserve_order([*lookup.get(value, []), *group])
    return lookup


def _poi_alias_variants(normalized: str) -> list[str]:
    return _poi_alias_lookup().get(normalized, [])


def _admin_levels_for_text(value: str) -> list[int] | None:
    normalized = normalize_name(value)
    if normalized.startswith("provinsi ") or normalized.startswith("propinsi "):
        return [1]
    if normalized.startswith("kabupaten ") or normalized.startswith("kab "):
        return [2]
    if (
        normalized.startswith("kota ")
        or normalized.startswith("kabupaten administrasi ")
        or normalized.startswith("kota administrasi ")
    ):
        return [2]
    if normalized.startswith("kecamatan ") or normalized.startswith("kec "):
        return [3]
    if normalized.startswith("kelurahan ") or normalized.startswith("kel ") or normalized.startswith("desa "):
        return [4]
    return None


def _context_levels_for_part(
    value: str,
    *,
    has_parent: bool,
    root_levels: Sequence[int] | None,
) -> list[int] | None:
    explicit_levels = _admin_levels_for_text(value)
    if explicit_levels is not None:
        return explicit_levels
    if has_parent:
        return None
    return list(root_levels) if root_levels is not None else None


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _constrain_admin_outcome_to_context(
    outcome: AdminMatchOutcome,
    context_match: AdminMatch,
) -> AdminMatchOutcome:
    context_code = context_match.region.code
    candidates = [
        match
        for match in outcome.candidates
        if _region_inside_context(match.region.code, context_code)
    ]
    if not candidates:
        return AdminMatchOutcome(status=GeoStatus.UNRESOLVED, match=None, candidates=[])
    if len(candidates) == 1:
        match = candidates[0]
        if "CONTEXT" not in match.match_method and not match.match_method.startswith("HIERARCHICAL"):
            match = replace(match, match_method=f"{match.match_method}_WITH_ADMIN_CONTEXT")
        return AdminMatchOutcome(status=GeoStatus.MATCHED, match=match, candidates=[match])
    return AdminMatchOutcome(status=GeoStatus.AMBIGUOUS, match=None, candidates=candidates)


def _region_inside_context(region_code: str, context_code: str) -> bool:
    return region_code == context_code or region_code.startswith(f"{context_code}.")


def _region_related_to_context(region_code: str, context_code: str) -> bool:
    return (
        region_code == context_code
        or region_code.startswith(f"{context_code}.")
        or context_code.startswith(f"{region_code}.")
    )


def _result_context_match(
    context_match: AdminMatch | None,
    weak_context_match: AdminMatch | None,
    match_method: str | None,
) -> AdminMatch | None:
    if context_match is not None:
        return context_match
    if weak_context_match is None or not match_method or not match_method.endswith("_ACCOUNT_CONTEXT"):
        return None
    return weak_context_match


def normalize_location(
    raw_location: str,
    *,
    location_context: str | None = None,
    account_geo_context: object | None = None,
    repository: GeoReferenceRepository | None = None,
) -> NormalizedGeoResult:
    if repository is None:
        from app.features.geo_normalizer.repository import PsycopgGeoReferenceRepository

        repository = PsycopgGeoReferenceRepository()
    return GeoNormalizer(repository).normalize_location(
        raw_location,
        location_context=location_context,
        account_geo_context=account_geo_context,
    )
