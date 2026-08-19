from __future__ import annotations

import re

from app.config import settings
from app.services.embedding import encode_texts

_BOILERPLATE_PATTERNS = [
    r"warning[:\-\s].*$",
    r"perhatian[:\-\s].*$",
    r"disclaimer[:\-\s].*$",
]


def build_comment_embedding_text(comment_text: str) -> str:
    cleaned = " ".join(comment_text.split())
    for pattern in _BOILERPLATE_PATTERNS:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?:#|@)\S+", " ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or "komentar sosial"


def build_embedding_input(text: str) -> str:
    return f"passage: {text.strip()}"


def encode_comment_embeddings(texts: list[str]) -> list[list[float]]:
    return encode_texts(
        [build_embedding_input(build_comment_embedding_text(text)) for text in texts],
        model_name=settings.comment_embedding_model,
        batch_size=settings.comment_embedding_batch_size,
        log_prefix="Comment enrichment embedding",
    )
