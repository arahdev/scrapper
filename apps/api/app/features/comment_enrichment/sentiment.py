from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)

_TOKEN_PATTERN = re.compile(r"[a-zA-ZÀ-ÿ']+")

_POSITIVE_TERMS = {
    "aman",
    "bagus",
    "baik",
    "benar",
    "berhasil",
    "hebat",
    "jujur",
    "keren",
    "mantap",
    "membantu",
    "puas",
    "setuju",
    "suka",
    "terbaik",
}
_NEGATIVE_TERMS = {
    "buruk",
    "bohong",
    "curang",
    "gagal",
    "jahat",
    "kecewa",
    "korup",
    "lambat",
    "mahal",
    "parah",
    "sedih",
    "susah",
    "takut",
    "tolol",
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


class LexiconSentimentProvider(SentimentProvider):
    def __init__(self, *, model_name: str) -> None:
        self.model_name = model_name

    def predict(self, texts: list[str]) -> list[SentimentResult]:
        return [self._predict_one(text) for text in texts]

    def _predict_one(self, text: str) -> SentimentResult:
        tokens = [token.lower() for token in _TOKEN_PATTERN.findall(text)]
        positive = sum(1 for token in tokens if token in _POSITIVE_TERMS)
        negative = sum(1 for token in tokens if token in _NEGATIVE_TERMS)
        diff = positive - negative
        if diff > 0:
            label = "POSITIVE"
        elif diff < 0:
            label = "NEGATIVE"
        else:
            label = "NEUTRAL"
        confidence = 0.5 if diff == 0 else min(0.99, 0.55 + abs(diff) / max(4, positive + negative + 2))
        return SentimentResult(
            sentiment=label,
            sentiment_score=round(float(confidence), 4),
            sentiment_model=self.model_name,
        )


class OnnxSentimentProvider(SentimentProvider):
    def __init__(self, *, model_path: str, tokenizer_name: str, model_name: str) -> None:
        if not model_path.strip():
            raise ValueError("COMMENT_SENTIMENT_ONNX_MODEL_PATH belum dikonfigurasi.")
        try:
            import onnxruntime as ort
            from transformers import AutoTokenizer
        except ImportError as exc:
            raise ValueError("onnxruntime dan transformers harus terpasang untuk sentiment ONNX.") from exc

        self.model_name = model_name
        self._tokenizer = AutoTokenizer.from_pretrained(tokenizer_name)
        self._session = ort.InferenceSession(
            str(Path(model_path)),
            providers=["CPUExecutionProvider"],
        )
        self._input_names = [item.name for item in self._session.get_inputs()]

    def predict(self, texts: list[str]) -> list[SentimentResult]:
        encoded = self._tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=128,
            return_tensors="np",
        )
        inputs = {
            name: encoded[name]
            for name in self._input_names
            if name in encoded
        }
        logits = self._session.run(None, inputs)[0]
        return [self._result_from_logits(row) for row in logits]

    def _result_from_logits(self, logits: Any) -> SentimentResult:
        values = [float(value) for value in list(logits)]
        if not values:
            return SentimentResult("NEUTRAL", 0.5, self.model_name)
        max_value = max(values)
        exp_values = [math.exp(value - max_value) for value in values]
        total = sum(exp_values) or 1.0
        probabilities = [value / total for value in exp_values]
        index = max(range(len(probabilities)), key=lambda idx: probabilities[idx])
        labels = ["NEGATIVE", "NEUTRAL", "POSITIVE"]
        label = labels[index] if index < len(labels) else "NEUTRAL"
        return SentimentResult(label, round(float(probabilities[index]), 4), self.model_name)


def build_sentiment_provider() -> SentimentProvider:
    if settings.comment_sentiment_provider == "onnx":
        logger.warning(
            "Comment sentiment ONNX provider loading: model=%s tokenizer=%s",
            settings.comment_sentiment_model,
            settings.comment_sentiment_tokenizer_name,
        )
        return OnnxSentimentProvider(
            model_path=settings.comment_sentiment_onnx_model_path,
            tokenizer_name=settings.comment_sentiment_tokenizer_name,
            model_name=settings.comment_sentiment_model,
        )
    return LexiconSentimentProvider(model_name=settings.comment_sentiment_model)
