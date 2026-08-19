from __future__ import annotations

import logging
from dataclasses import dataclass

from app.config import settings
from app.features.comment_enrichment.onnx_text_classification import (
    LocalOnnxTextClassifier,
)

logger = logging.getLogger(__name__)

_SENTIMENT_LABELS = {
    0: "POSITIVE",
    1: "NEUTRAL",
    2: "NEGATIVE",
}


@dataclass(frozen=True)
class SentimentResult:
    sentiment: str
    sentiment_score: float
    sentiment_model: str


class SentimentProvider:
    model_name: str

    def predict(self, texts: list[str]) -> list[SentimentResult]:
        raise NotImplementedError

    def close(self) -> None:
        return None


class OnnxSentimentProvider(SentimentProvider):
    def __init__(
        self,
        *,
        model_path: str,
        tokenizer_name: str,
        model_name: str,
        max_length: int,
    ) -> None:
        self.model_name = model_name
        self._classifier = LocalOnnxTextClassifier(
            model_path=model_path,
            tokenizer_name=tokenizer_name,
            model_kind="comment sentiment",
            expected_labels=_SENTIMENT_LABELS,
            max_length=max_length,
        )
        logger.warning(
            "[Job6][sentiment] ready model=%s model_load_ms=%s",
            model_path,
            self._classifier.model_load_ms,
        )

    def predict(self, texts: list[str]) -> list[SentimentResult]:
        predictions = self._classifier.predict(texts)
        return [
            SentimentResult(
                sentiment=prediction.label,
                sentiment_score=prediction.score,
                sentiment_model=self.model_name,
            )
            for prediction in predictions
        ]

    def close(self) -> None:
        self._classifier.close()


def build_sentiment_provider() -> SentimentProvider:
    if settings.comment_sentiment_provider != "onnx":
        raise ValueError("COMMENT_SENTIMENT_PROVIDER harus onnx. Lexicon fallback tidak didukung.")
    logger.warning(
        "[Job6][sentiment] provider=onnx model=%s revision=%s path=%s tokenizer=%s",
        settings.comment_sentiment_model,
        settings.comment_sentiment_model_revision,
        settings.comment_sentiment_onnx_model_path,
        settings.comment_sentiment_tokenizer_name,
    )
    logger.warning("[Job6][sentiment] loading")
    return OnnxSentimentProvider(
        model_path=settings.comment_sentiment_onnx_model_path,
        tokenizer_name=settings.comment_sentiment_tokenizer_name,
        model_name=settings.comment_sentiment_model,
        max_length=settings.comment_sentiment_max_length,
    )
