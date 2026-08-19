from __future__ import annotations

import logging
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)

_models: dict[str, Any] = {}


class EmbeddingServiceError(Exception):
    pass


def encode_texts(
    texts: list[str],
    *,
    model_name: str | None = None,
    batch_size: int | None = None,
    log_prefix: str = "Embedding",
) -> list[list[float]]:
    effective_model = model_name or settings.issue_detection_embedding_model
    effective_batch_size = batch_size or settings.issue_detection_embedding_batch_size
    if effective_model not in _models:
        logger.warning("%s model loading: model=%s device=cpu", log_prefix, effective_model)
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingServiceError("sentence-transformers belum terpasang.") from exc
        _models[effective_model] = SentenceTransformer(effective_model, device="cpu")
        logger.warning("%s model loaded: model=%s device=cpu", log_prefix, effective_model)

    logger.warning(
        "%s encode started: text_count=%s batch_size=%s",
        log_prefix,
        len(texts),
        effective_batch_size,
    )
    vectors = _models[effective_model].encode(
        texts,
        batch_size=effective_batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    logger.warning("%s encode finished: text_count=%s", log_prefix, len(texts))
    return [[float(value) for value in vector] for vector in vectors.tolist()]
