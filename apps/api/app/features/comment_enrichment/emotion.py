from __future__ import annotations

import logging
from dataclasses import dataclass

from app.config import settings
from app.features.comment_enrichment.onnx_text_classification import (
    ClassificationPrediction,
    LocalOnnxTextClassifier,
)

logger = logging.getLogger(__name__)

_EMOTION_LABELS = {
    0: "ANGER",
    1: "FEAR",
    2: "SADNESS",
    3: "JOY",
}


@dataclass(frozen=True)
class EmotionResult:
    emotion: str
    emotion_score: float
    emotion_model: str


class EmotionProvider:
    model_name: str

    def predict(self, texts: list[str]) -> list[EmotionResult]:
        raise NotImplementedError

    def close(self) -> None:
        return None


class OnnxEmotionProvider(EmotionProvider):
    def __init__(
        self,
        *,
        model_path: str,
        tokenizer_name: str,
        model_name: str,
        max_length: int,
        neutral_threshold: float,
    ) -> None:
        self.model_name = model_name
        self.neutral_threshold = neutral_threshold
        self._classifier = LocalOnnxTextClassifier(
            model_path=model_path,
            tokenizer_name=tokenizer_name,
            model_kind="comment emotion",
            expected_labels=_EMOTION_LABELS,
            max_length=max_length,
            tokenizer_kind="bert",
        )
        logger.warning(
            "[Job6][emotion] ready model=%s model_load_ms=%s neutral_threshold=%s",
            model_path,
            self._classifier.model_load_ms,
            neutral_threshold,
        )

    def predict(self, texts: list[str]) -> list[EmotionResult]:
        return [
            emotion_result_from_prediction(
                prediction,
                model_name=self.model_name,
                neutral_threshold=self.neutral_threshold,
            )
            for prediction in self._classifier.predict(texts)
        ]

    def close(self) -> None:
        self._classifier.close()


def emotion_result_from_prediction(
    prediction: ClassificationPrediction,
    *,
    model_name: str,
    neutral_threshold: float,
) -> EmotionResult:
    emotion = prediction.label if prediction.score >= neutral_threshold else "NEUTRAL"
    return EmotionResult(
        emotion=emotion,
        emotion_score=prediction.score,
        emotion_model=model_name,
    )


def build_emotion_provider() -> EmotionProvider:
    if settings.comment_emotion_provider != "onnx":
        raise ValueError("COMMENT_EMOTION_PROVIDER harus onnx. Lexicon fallback tidak didukung.")
    logger.warning(
        "[Job6][emotion] provider=onnx model=%s revision=%s path=%s tokenizer=%s",
        settings.comment_emotion_model,
        settings.comment_emotion_model_revision,
        settings.comment_emotion_onnx_model_path,
        settings.comment_emotion_tokenizer_name,
    )
    logger.warning("[Job6][emotion] loading")
    return OnnxEmotionProvider(
        model_path=settings.comment_emotion_onnx_model_path,
        tokenizer_name=settings.comment_emotion_tokenizer_name,
        model_name=settings.comment_emotion_model,
        max_length=settings.comment_emotion_max_length,
        neutral_threshold=settings.comment_emotion_neutral_threshold,
    )
