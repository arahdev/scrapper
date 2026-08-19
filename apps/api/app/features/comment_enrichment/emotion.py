from __future__ import annotations

import re
from dataclasses import dataclass

from app.config import settings

_TOKEN_PATTERN = re.compile(r"[a-zA-ZÀ-ÿ']+")
_EMOTION_TERMS = {
    "ANGER": {
        "benci",
        "geram",
        "kesal",
        "marah",
        "muak",
        "protes",
    },
    "SADNESS": {
        "duka",
        "kecewa",
        "menangis",
        "sedih",
        "susah",
    },
    "JOY": {
        "bahagia",
        "hebat",
        "lega",
        "senang",
        "syukur",
    },
    "FEAR": {
        "cemas",
        "khawatir",
        "ngeri",
        "panik",
        "takut",
    },
    "SURPRISE": {
        "heran",
        "kaget",
        "terkejut",
    },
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


class LexiconEmotionProvider(EmotionProvider):
    def __init__(self, *, model_name: str) -> None:
        self.model_name = model_name

    def predict(self, texts: list[str]) -> list[EmotionResult]:
        return [self._predict_one(text) for text in texts]

    def _predict_one(self, text: str) -> EmotionResult:
        tokens = [token.lower() for token in _TOKEN_PATTERN.findall(text)]
        scores = {
            emotion: sum(1 for token in tokens if token in terms)
            for emotion, terms in _EMOTION_TERMS.items()
        }
        emotion, count = max(scores.items(), key=lambda item: item[1])
        if count <= 0:
            return EmotionResult("NEUTRAL", 0.5, self.model_name)
        confidence = min(0.99, 0.55 + count / max(4, sum(scores.values()) + 2))
        return EmotionResult(emotion, round(float(confidence), 4), self.model_name)


def build_emotion_provider() -> EmotionProvider:
    return LexiconEmotionProvider(model_name=settings.comment_emotion_model)
