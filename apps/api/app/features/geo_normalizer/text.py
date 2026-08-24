from __future__ import annotations

import csv
import re
from functools import lru_cache
from importlib.resources import files

from app.features.geo_normalizer.models import GeoType, ParsedLocation, StreetParts


ADMIN_PREFIXES = (
    "provinsi",
    "propinsi",
    "kabupaten administrasi",
    "kota administrasi",
    "kabupaten",
    "kab",
    "kota",
    "kecamatan",
    "kec",
    "kelurahan",
    "kel",
    "desa",
)

STREET_PREFIX_RE = re.compile(r"^\s*(?:jl|jln|jalan)\.?\b", re.IGNORECASE)
KM_RE = re.compile(r"\bkm\.?\s*([0-9]+(?:[,.][0-9]+)?)\b", re.IGNORECASE)
NUMBER_RE = re.compile(r"\bno\.?\s*([A-Za-z0-9/-]+)\b", re.IGNORECASE)

NATURAL_PREFIXES = (
    "gunung",
    "pantai",
    "waduk",
    "danau",
    "sungai",
    "selat",
    "pulau",
    "teluk",
    "bukit",
    "tanjung",
)

POI_PREFIXES = (
    "bandara",
    "bandar udara",
    "bundaran",
    "kompleks parlemen",
    "monumen",
    "hotel",
    "stadion",
    "rs",
    "rumah sakit",
    "universitas",
    "terminal",
    "stasiun",
    "mall",
    "monas",
    "pasar",
    "pelabuhan",
    "taman margasatwa",
    "masjid",
    "gereja",
)

PLACE_PREFIXES = (
    "kawasan",
    "area",
    "blok",
    "perumahan",
    "kampung",
    "dusun",
)

NOT_GEOGRAPHIC_TERMS = {
    "global",
    "nasional",
    "internasional",
    "tiktok",
    "tik tok",
    "instagram",
    "facebook",
    "youtube",
    "twitter",
    "x",
    "media sosial",
    "online",
}

KNOWN_MULTI_LOCATION_PARTS = {
    "aceh",
    "maluku",
    "banten",
    "jakarta",
    "jakarta selatan",
    "tangerang selatan",
    "bandung",
    "semarang",
    "surabaya",
    "makassar",
    "medan",
    "palembang",
    "denpasar",
    "yogyakarta",
    "jogja",
}


def normalize_name(value: str) -> str:
    text = value.casefold().strip()
    text = re.sub(r"[^\w\s]+", " ", text)
    text = re.sub(r"[_\s]+", " ", text)
    return text.strip()


def split_location_parts(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def starts_with_any(normalized: str, prefixes: tuple[str, ...]) -> bool:
    return any(normalized == prefix or normalized.startswith(f"{prefix} ") for prefix in prefixes)


def strip_admin_prefix(value: str) -> str:
    normalized = normalize_name(value)
    for prefix in ADMIN_PREFIXES:
        if normalized == prefix:
            return ""
        if normalized.startswith(f"{prefix} "):
            return normalized[len(prefix) + 1 :].strip()
    return normalized


def admin_search_variants(value: str) -> list[str]:
    normalized = normalize_name(value)
    bare = strip_admin_prefix(value)
    variants = [normalized]
    if bare and bare != normalized:
        variants.append(bare)
    if bare:
        for prefix in ADMIN_PREFIXES:
            variants.append(f"{prefix} {bare}")
    return dedupe_preserve_order(variants)


def dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def detect_multi_location(raw: str) -> bool:
    parts = split_location_parts(raw)
    normalized_parts = [normalize_name(part) for part in parts]
    if len(parts) >= 3 and all(part in KNOWN_MULTI_LOCATION_PARTS for part in normalized_parts):
        return True
    if len(parts) >= 5 and not _first_part_has_single_location_signal(parts[0]):
        return True

    normalized = f" {normalize_name(raw)} "
    if " dan " not in normalized:
        return False
    left, right = normalized.strip().rsplit(" dan ", 1)
    left_tail = normalize_name(left.split(",")[-1])
    right_tail = normalize_name(right.split(",")[0])
    return left_tail in KNOWN_MULTI_LOCATION_PARTS and right_tail in KNOWN_MULTI_LOCATION_PARTS


def classify_location(raw: str) -> GeoType:
    normalized = normalize_name(raw)
    if not normalized:
        return GeoType.UNKNOWN
    if normalized in NOT_GEOGRAPHIC_TERMS:
        return GeoType.NOT_GEOGRAPHIC
    if is_foreign_text(raw):
        return GeoType.FOREIGN
    if detect_multi_location(raw):
        return GeoType.MULTI_LOCATION

    parts = split_location_parts(raw)
    entity = normalize_name(parts[0] if parts else raw)
    if starts_with_any(entity, tuple(prefix for prefix in ADMIN_PREFIXES if prefix not in {"kab", "kec", "kel"})):
        return GeoType.ADMIN
    if STREET_PREFIX_RE.match(raw):
        return GeoType.STREET
    if starts_with_any(entity, NATURAL_PREFIXES):
        return GeoType.NATURAL
    if starts_with_any(entity, POI_PREFIXES):
        return GeoType.POI
    if starts_with_any(entity, PLACE_PREFIXES):
        return GeoType.PLACE
    if "," in raw:
        return GeoType.ADMIN
    if len(normalized) <= 2:
        return GeoType.UNKNOWN
    return GeoType.PLACE


def is_foreign_text(value: str) -> bool:
    country = country_alias_for_text(value)
    return country is not None and normalize_name(country) != "indonesia"


def country_alias_for_text(value: str) -> str | None:
    normalized = normalize_name(value)
    if not normalized:
        return None

    country_aliases = _country_alias_lookup()
    country = country_aliases.get(normalized)
    if country is not None:
        return country

    for alias, candidate_country in country_aliases.items():
        if len(alias) >= 4 and normalized.endswith(f" {alias}"):
            return candidate_country
    return None


@lru_cache(maxsize=1)
def _country_alias_lookup() -> dict[str, str]:
    path = files("app.features.geo_normalizer.data").joinpath("country_aliases.csv")
    lookup: dict[str, str] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            country = (row.get("country") or "").strip()
            alias = normalize_name(row.get("alias") or "")
            if country and alias:
                lookup[alias] = country
    return lookup


def parse_location(raw: str) -> ParsedLocation:
    parts = split_location_parts(raw)
    entity = parts[0] if parts else raw.strip()
    return ParsedLocation(
        raw=raw,
        normalized=normalize_name(raw),
        geo_type=classify_location(raw),
        parts=parts,
        entity=entity,
        context_parts=parts[1:],
    )


def normalize_street(raw: str) -> StreetParts:
    parts = split_location_parts(raw)
    entity = parts[0] if parts else raw.strip()
    context_parts = parts[1:]

    km_match = KM_RE.search(entity)
    number_match = NUMBER_RE.search(entity)
    km = km_match.group(1).replace(",", ".") if km_match else None
    number = number_match.group(1) if number_match else None

    query = KM_RE.sub(" ", entity)
    query = NUMBER_RE.sub(" ", query)
    query = STREET_PREFIX_RE.sub("Jalan", query)
    query_normalized = normalize_name(query)
    if not query_normalized.startswith("jalan ") and query_normalized not in {"", "jalan"}:
        query_normalized = f"jalan {query_normalized}"
    street_display = _title_street(query_normalized)
    return StreetParts(
        raw=raw,
        street_query=query_normalized,
        street_display=street_display,
        context_parts=context_parts,
        km=km,
        number=number,
    )


def with_street_context(street: StreetParts, street_query: str, context_parts: list[str]) -> StreetParts:
    return StreetParts(
        raw=street.raw,
        street_query=street_query,
        street_display=_title_street(street_query),
        context_parts=context_parts,
        km=street.km,
        number=street.number,
    )


def _first_part_has_single_location_signal(part: str) -> bool:
    normalized = normalize_name(part)
    return (
        starts_with_any(normalized, POI_PREFIXES)
        or starts_with_any(normalized, STREET_PREFIXES)
        or starts_with_any(normalized, NATURAL_PREFIXES)
    )


def _title_street(normalized: str) -> str:
    if not normalized:
        return ""
    words = ["AP" if word == "ap" else word.capitalize() for word in normalized.split()]
    if words and words[0].casefold() in {"jl", "jln"}:
        words[0] = "Jalan"
    return " ".join(words)


STREET_PREFIXES = ("jl", "jln", "jalan")
