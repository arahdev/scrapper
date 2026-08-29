# ruff: noqa: F403,F405
"""Generate content embeddings and maintain FAISS similarity indexes."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def generate_pending_embeddings(payload: IssueDetectionRunRequest) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection embeddings started: platform=%s batch_size=%s force_reprocess=%s model=%s version=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
        settings.issue_detection_embedding_model,
        settings.issue_detection_embedding_version,
    )
    candidates = claim_embedding_candidates(
        platform=payload.platform,
        limit=min(payload.batch_size, settings.issue_detection_max_embeddings_per_run),
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        force_reprocess=payload.force_reprocess,
    )
    if not candidates:
        logger.warning("Issue detection embeddings no candidates: platform=%s", payload.platform)
        _log_candidate_diagnostics(payload.platform)
        return IssueDetectionRunResponse(step="generate_pending_embeddings")

    try:
        logger.warning(
            "Issue detection embeddings encoding: platform=%s candidate_count=%s content_ids=%s",
            payload.platform,
            len(candidates),
            [int(item["id"]) for item in candidates],
        )
        vectors = _encode_texts(
            [_build_embedding_input(_build_event_embedding_text(str(item["caption_clean"]))) for item in candidates]
        )
    except Exception:
        mark_embedding_failed(
            content_ids=[int(item["id"]) for item in candidates],
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
        )
        logger.exception("Issue detection embedding generation failed.")
        raise

    save_content_embeddings(
        embeddings=[
            {"id": int(item["id"]), "embedding": vector}
            for item, vector in zip(candidates, vectors, strict=True)
        ],
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        force_reprocess=payload.force_reprocess,
    )
    _write_faiss_index(
        name="contents",
        vectors=vectors,
        ids=[int(item["id"]) for item in candidates],
    )
    logger.warning(
        "Issue detection embeddings finished: platform=%s processed=%s faiss_path=%s",
        payload.platform,
        len(candidates),
        settings.issue_detection_faiss_path,
    )
    return IssueDetectionRunResponse(
        step="generate_pending_embeddings",
        processed=len(candidates),
        pending=len(candidates),
    )

def _encode_texts(texts: list[str]) -> list[list[float]]:
    try:
        return encode_embedding_texts(
            texts,
            model_name=settings.issue_detection_embedding_model,
            batch_size=settings.issue_detection_embedding_batch_size,
            log_prefix="Issue detection embedding",
        )
    except EmbeddingServiceError as exc:
        raise IssueDetectionError(str(exc)) from exc

def _write_faiss_index(*, name: str, vectors: list[list[float]], ids: list[int]) -> None:
    if not vectors:
        return
    try:
        import faiss
        import numpy as np
    except ImportError:
        return

    base_path = Path(settings.issue_detection_faiss_path)
    base_path.mkdir(parents=True, exist_ok=True)
    matrix = np.array(vectors, dtype="float32")
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    faiss.write_index(index, str(base_path / f"{name}.index"))
    (base_path / f"{name}.ids.json").write_text(json.dumps(ids), encoding="utf-8")

def _build_event_embedding_text(caption: str) -> str:
    cleaned = " ".join(caption.split())
    for pattern in _BOILERPLATE_PATTERNS:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?:#|@)\S+", " ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or "konten sosial"

def _build_embedding_input(text: str) -> str:
    return f"passage: {text.strip()}"


__all__ = [name for name in globals() if not name.startswith("__")]
