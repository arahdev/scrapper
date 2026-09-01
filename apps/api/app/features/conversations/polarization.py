from __future__ import annotations

from app.features.conversations.schemas import PolarizationLevel

MIN_SENTIMENT_SAMPLE = 10
MIN_POLARIZATION_SAMPLE = 20
HIGH_POLARIZATION_THRESHOLD = 0.7
MEDIUM_POLARIZATION_THRESHOLD = 0.4


def calculate_polarization_score(
    *,
    positive: int,
    negative: int,
    neutral: int,
    sample_size: int | None = None,
) -> float:
    """Score 0..1 based on strong positive/negative shares, balance, and low neutral dominance."""
    denominator = sample_size if sample_size is not None else positive + negative + neutral
    if denominator < MIN_POLARIZATION_SAMPLE:
        return 0.0

    positive_ratio = positive / denominator
    negative_ratio = negative / denominator
    neutral_ratio = neutral / denominator
    debate_ratio = positive_ratio + negative_ratio
    balance = 1 - (abs(positive - negative) / max(positive + negative, 1))
    non_neutral_weight = 1 - neutral_ratio
    return round(max(0.0, min(1.0, debate_ratio * balance * non_neutral_weight)), 4)


def polarization_level(score: float) -> PolarizationLevel | None:
    if score >= HIGH_POLARIZATION_THRESHOLD:
        return "HIGH"
    if score >= MEDIUM_POLARIZATION_THRESHOLD:
        return "MEDIUM"
    if score > 0:
        return "LOW"
    return None
