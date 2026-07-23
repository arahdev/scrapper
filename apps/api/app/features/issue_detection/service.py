from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.clients.llm import ChatMessage, LlmClient, build_llm_provider_config
from app.config import settings
from app.features.issue_detection.schemas import IssueDetectionRunRequest, IssueDetectionRunResponse
from app.repositories.issue_detection_repository import (
    add_issue_detection_job_tokens,
    assign_content_to_issue,
    claim_embedding_candidates,
    create_issue_and_assign_cluster,
    get_issue_detection_candidate_diagnostics,
    list_active_issues,
    list_assignment_candidates,
    list_cluster_candidates,
    list_pending_clusters,
    mark_cluster_low_confidence,
    mark_cluster_members,
    mark_embedding_failed,
    save_content_embeddings,
    update_issue_lifecycle_statuses,
)

PROMPT_PATH = Path(__file__).resolve().with_name("prompt.txt")
logger = logging.getLogger(__name__)


class IssueDetectionError(Exception):
    pass


@dataclass(frozen=True)
class IssueCluster:
    cluster_id: str
    primary_topic: str
    subtopic: str | None
    members: list[dict[str, Any]]
    centroid: list[float]
    cohesion: float


_embedding_model: Any | None = None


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
        vectors = _encode_texts([str(item["caption_clean"]) for item in candidates])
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


def assign_existing_issues(payload: IssueDetectionRunRequest) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection assignment started: platform=%s batch_size=%s force_reprocess=%s threshold=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
        settings.issue_detection_assignment_threshold,
    )
    candidates = list_assignment_candidates(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=min(payload.batch_size, settings.issue_detection_max_assignments_per_run),
        window_days=settings.issue_detection_candidate_window_days,
        force_reprocess=payload.force_reprocess,
    )
    if not candidates:
        logger.warning("Issue detection assignment no candidates: platform=%s", payload.platform)
        _log_candidate_diagnostics(payload.platform)
        return IssueDetectionRunResponse(step="assign_existing_issues")

    assigned = 0
    issue_cache: dict[str, list[dict[str, Any]]] = {}
    for item in candidates:
        topic = str(item["primary_topic"])
        issues = issue_cache.setdefault(
            topic,
            list_active_issues(
                primary_topic=topic,
                window_days=settings.issue_detection_candidate_window_days,
            ),
        )
        match = _best_issue_match(item["embedding"], issues, topic=topic)
        if match is None or match["similarity"] < settings.issue_detection_assignment_threshold:
            continue

        assign_content_to_issue(
            content_id=int(item["id"]),
            issue_id=int(match["issue_id"]),
            similarity=float(match["similarity"]),
            assignment_version=settings.issue_detection_assignment_version,
            update_centroid=float(match["similarity"]) >= settings.issue_detection_centroid_update_threshold,
            content_embedding=item["embedding"],
        )
        assigned += 1

    logger.warning(
        "Issue detection assignment finished: platform=%s processed=%s assigned=%s pending=%s topics=%s",
        payload.platform,
        len(candidates),
        assigned,
        len(candidates) - assigned,
        sorted(issue_cache.keys()),
    )
    return IssueDetectionRunResponse(
        step="assign_existing_issues",
        processed=len(candidates),
        assigned=assigned,
        pending=len(candidates) - assigned,
    )


def cluster_pending_contents(payload: IssueDetectionRunRequest) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection clustering started: platform=%s window_days=%s min_contents=%s cohesion_threshold=%s",
        payload.platform,
        settings.issue_detection_cluster_window_days,
        settings.issue_detection_cluster_min_contents,
        settings.issue_detection_cluster_cohesion_threshold,
    )
    clusters = _cluster_pending(payload)
    for cluster in clusters:
        mark_cluster_members(
            cluster_id=cluster.cluster_id,
            content_ids=[int(item["id"]) for item in cluster.members],
            assignment_version=settings.issue_detection_assignment_version,
        )
    logger.warning(
        "Issue detection clustering finished: platform=%s clusters=%s clustered_contents=%s",
        payload.platform,
        len(clusters),
        sum(len(cluster.members) for cluster in clusters),
    )
    return IssueDetectionRunResponse(
        step="cluster_pending_contents",
        processed=sum(len(cluster.members) for cluster in clusters),
        clusters=len(clusters),
    )


def generate_issues(
    payload: IssueDetectionRunRequest,
    *,
    llm_client: LlmClient | None = None,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection issue generation started: platform=%s max_clusters=%s prompt_version=%s",
        payload.platform,
        settings.issue_detection_max_clusters_per_run,
        settings.issue_detection_prompt_version,
    )
    stored_clusters = list_pending_clusters(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=settings.issue_detection_max_clusters_per_run,
    )
    clusters = [
        IssueCluster(
            cluster_id=str(item["cluster_id"]),
            primary_topic=str(item["primary_topic"]),
            subtopic=item.get("subtopic"),
            members=list(item["members"]),
            centroid=_centroid([member["embedding"] for member in item["members"]]),
            cohesion=_cohesion([member["embedding"] for member in item["members"]]),
        )
        for item in stored_clusters
        if len(item["members"]) >= settings.issue_detection_cluster_min_contents
    ]
    if not clusters:
        clusters = _cluster_pending(payload)
        for cluster in clusters:
            mark_cluster_members(
                cluster_id=cluster.cluster_id,
                content_ids=[int(item["id"]) for item in cluster.members],
                assignment_version=settings.issue_detection_assignment_version,
            )

    if not clusters:
        logger.warning("Issue detection issue generation no clusters: platform=%s", payload.platform)
        return IssueDetectionRunResponse(step="generate_issues")

    config = build_llm_provider_config(settings)
    client = llm_client or LlmClient(config)
    created = 0
    low_confidence = 0
    for cluster in clusters[: settings.issue_detection_max_clusters_per_run]:
        logger.warning(
            "Issue detection LLM cluster started: cluster_id=%s topic=%s members=%s cohesion=%s",
            cluster.cluster_id,
            cluster.primary_topic,
            len(cluster.members),
            round(cluster.cohesion, 4),
        )
        result = _generate_issue_metadata(cluster, client=client, job_id=job_id)
        content_ids = [int(item["id"]) for item in cluster.members]
        if not result["is_valid_issue"]:
            logger.warning(
                "Issue detection LLM cluster low confidence: cluster_id=%s members=%s",
                cluster.cluster_id,
                len(content_ids),
            )
            mark_cluster_low_confidence(
                content_ids=content_ids,
                assignment_version=settings.issue_detection_assignment_version,
            )
            low_confidence += len(content_ids)
            continue
        issue_id = create_issue_and_assign_cluster(
            name=result["issue_name"],
            issue_scope=result["issue_scope"],
            primary_topic=cluster.primary_topic,
            subtopic=cluster.subtopic,
            centroid_embedding=cluster.centroid,
            prompt_version=settings.issue_detection_prompt_version,
            content_ids=content_ids,
            assignment_version=settings.issue_detection_assignment_version,
        )
        if issue_id is not None:
            created += 1
            logger.warning(
                "Issue detection issue created: issue_id=%s cluster_id=%s members=%s name=%s",
                issue_id,
                cluster.cluster_id,
                len(content_ids),
                result["issue_name"],
            )

    logger.warning(
        "Issue detection issue generation finished: platform=%s clusters=%s issues_created=%s low_confidence=%s",
        payload.platform,
        len(clusters),
        created,
        low_confidence,
    )
    return IssueDetectionRunResponse(
        step="generate_issues",
        processed=sum(len(cluster.members) for cluster in clusters),
        clusters=len(clusters),
        issues_created=created,
        low_confidence=low_confidence,
    )


def run_issue_detection_pipeline(
    payload: IssueDetectionRunRequest,
    *,
    llm_client: LlmClient | None = None,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection pipeline started: platform=%s batch_size=%s force_reprocess=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
    )
    embeddings = generate_pending_embeddings(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", embeddings.step, embeddings.model_dump(mode="json"))
    assignments = assign_existing_issues(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", assignments.step, assignments.model_dump(mode="json"))
    clustering = cluster_pending_contents(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", clustering.step, clustering.model_dump(mode="json"))
    generated = generate_issues(payload, llm_client=llm_client, job_id=job_id)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", generated.step, generated.model_dump(mode="json"))
    lifecycle = update_issue_lifecycle(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", lifecycle.step, lifecycle.model_dump(mode="json"))
    logger.warning(
        "Issue detection pipeline finished: platform=%s processed=%s assigned=%s clusters=%s issues_created=%s issues_updated=%s",
        payload.platform,
        embeddings.processed + assignments.processed + generated.processed,
        assignments.assigned,
        generated.clusters,
        generated.issues_created,
        lifecycle.issues_updated,
    )
    return IssueDetectionRunResponse(
        step="run_issue_detection_pipeline",
        processed=embeddings.processed + assignments.processed + generated.processed,
        assigned=assignments.assigned,
        pending=assignments.pending,
        low_confidence=generated.low_confidence,
        failed=embeddings.failed + assignments.failed + generated.failed,
        clusters=generated.clusters,
        issues_created=generated.issues_created,
        issues_updated=lifecycle.issues_updated,
    )


def update_issue_lifecycle(payload: IssueDetectionRunRequest | None = None) -> IssueDetectionRunResponse:
    del payload
    logger.warning(
        "Issue detection lifecycle started: cooling_down_after_hours=%s close_after_hours=%s",
        settings.issue_detection_cooling_down_after_hours,
        settings.issue_detection_close_after_hours,
    )
    result = update_issue_lifecycle_statuses(
        cooling_down_after_hours=settings.issue_detection_cooling_down_after_hours,
        close_after_hours=settings.issue_detection_close_after_hours,
    )
    logger.warning(
        "Issue detection lifecycle finished: cooling_down=%s closed=%s",
        result["cooling_down"],
        result["closed"],
    )
    return IssueDetectionRunResponse(
        step="update_issue_lifecycle",
        issues_updated=result["cooling_down"] + result["closed"],
    )


def _encode_texts(texts: list[str]) -> list[list[float]]:
    global _embedding_model
    if _embedding_model is None:
        logger.warning(
            "Issue detection embedding model loading: model=%s device=cpu",
            settings.issue_detection_embedding_model,
        )
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise IssueDetectionError("sentence-transformers belum terpasang.") from exc
        _embedding_model = SentenceTransformer(settings.issue_detection_embedding_model, device="cpu")
        logger.warning(
            "Issue detection embedding model loaded: model=%s device=cpu",
            settings.issue_detection_embedding_model,
        )

    logger.warning(
        "Issue detection embedding encode started: text_count=%s batch_size=%s",
        len(texts),
        settings.issue_detection_embedding_batch_size,
    )
    vectors = _embedding_model.encode(
        texts,
        batch_size=settings.issue_detection_embedding_batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    logger.warning("Issue detection embedding encode finished: text_count=%s", len(texts))
    return [[float(value) for value in vector] for vector in vectors.tolist()]


def _best_issue_match(
    embedding: list[float],
    issues: list[dict[str, Any]],
    *,
    topic: str,
) -> dict[str, float | int] | None:
    if not issues:
        return None
    try:
        import faiss
        import numpy as np
    except ImportError as exc:
        raise IssueDetectionError("faiss-cpu dan numpy belum terpasang.") from exc

    vectors = np.array([item["centroid_embedding"] for item in issues], dtype="float32")
    query = np.array([embedding], dtype="float32")
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    _write_faiss_index(
        name=f"issues-{_safe_index_name(topic)}",
        vectors=[list(map(float, row)) for row in vectors.tolist()],
        ids=[int(item["id"]) for item in issues],
    )
    scores, indices = index.search(query, 1)
    if int(indices[0][0]) < 0:
        return None
    issue = issues[int(indices[0][0])]
    return {"issue_id": int(issue["id"]), "similarity": float(scores[0][0])}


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


def _cluster_pending(payload: IssueDetectionRunRequest) -> list[IssueCluster]:
    try:
        from sklearn.cluster import DBSCAN
    except ImportError as exc:
        raise IssueDetectionError("scikit-learn belum terpasang.") from exc

    grouped = list_cluster_candidates(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        window_days=settings.issue_detection_cluster_window_days,
        limit_per_topic=settings.issue_detection_max_cluster_contents_per_topic,
    )
    logger.warning(
        "Issue detection clustering candidates loaded: platform=%s topics=%s total_contents=%s",
        payload.platform,
        len(grouped),
        sum(len(members) for members in grouped.values()),
    )
    if not grouped:
        _log_candidate_diagnostics(payload.platform)
    clusters: list[IssueCluster] = []
    for topic, members in grouped.items():
        if len(members) < settings.issue_detection_cluster_min_contents:
            continue
        labels = DBSCAN(
            eps=settings.issue_detection_cluster_eps,
            min_samples=settings.issue_detection_cluster_min_contents,
            metric="cosine",
        ).fit_predict([member["embedding"] for member in members])
        for label in sorted(set(labels)):
            if label == -1:
                continue
            cluster_members = [member for member, member_label in zip(members, labels, strict=True) if member_label == label]
            cluster = _build_valid_cluster(topic, int(label), cluster_members)
            if cluster is not None:
                clusters.append(cluster)
                if len(clusters) >= settings.issue_detection_max_clusters_per_run:
                    return clusters
    return clusters


def _build_valid_cluster(topic: str, label: int, members: list[dict[str, Any]]) -> IssueCluster | None:
    if len(members) < settings.issue_detection_cluster_min_contents:
        return None
    vectors = [member["embedding"] for member in members]
    cohesion = _cohesion(vectors)
    if cohesion < settings.issue_detection_cluster_cohesion_threshold:
        return None
    if _duplicate_dominance(vectors) > settings.issue_detection_duplicate_dominance_threshold:
        return None
    centroid = _centroid(vectors)
    subtopic = _dominant_subtopic(members)
    return IssueCluster(
        cluster_id=f"{settings.issue_detection_assignment_version}:{topic}:{label}:{_ids_hash(members)}",
        primary_topic=topic,
        subtopic=subtopic,
        members=members,
        centroid=centroid,
        cohesion=cohesion,
    )


def _generate_issue_metadata(cluster: IssueCluster, *, client: LlmClient, job_id: Any | None = None) -> dict[str, Any]:
    payload = {
        "primary_topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "cohesion": round(cluster.cohesion, 4),
        "captions": [
            {
                "id": item["id"],
                "caption": _limit_text_tokens(
                    str(item["caption_clean"]),
                    settings.issue_detection_llm_max_text_tokens_per_caption,
                ),
            }
            for item in _representative_members(cluster.members, cluster.centroid)[:3]
        ],
    }
    result = client.chat_completion(
        [
            ChatMessage(role="system", content=PROMPT_PATH.read_text(encoding="utf-8").strip()),
            ChatMessage(role="user", content=json.dumps(payload, ensure_ascii=False)),
        ],
        max_tokens=settings.issue_detection_llm_max_output_tokens,
        temperature=0,
    )
    token_counts = _extract_token_counts(result.raw)
    add_issue_detection_job_tokens(
        job_id=job_id,
        input_token_count=token_counts["input_token_count"],
        output_token_count=token_counts["output_token_count"],
    )
    return _parse_issue_metadata(result.content)


def _parse_issue_metadata(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped.lower().startswith("json"):
            stripped = stripped[4:].strip()
    data = json.loads(stripped)
    required = {"issue_name", "issue_scope", "is_valid_issue"}
    if not isinstance(data, dict) or not required.issubset(data):
        raise IssueDetectionError("Output LLM issue detection tidak lengkap.")
    is_valid = bool(data["is_valid_issue"])
    issue_scope = str(data.get("issue_scope") or "").strip().upper()
    if issue_scope not in {"SPECIFIC", "GENERAL"}:
        raise IssueDetectionError("issue_scope output LLM tidak valid.")
    issue_name = str(data.get("issue_name") or "").strip()[:180]
    if is_valid and not issue_name:
        raise IssueDetectionError("issue_name output LLM kosong.")
    return {
        "issue_name": issue_name,
        "issue_scope": issue_scope,
        "is_valid_issue": is_valid,
    }


def _extract_token_counts(raw_response: Any) -> dict[str, int | None]:
    usage = getattr(raw_response, "usage", None)
    if usage is None:
        return {"input_token_count": None, "output_token_count": None}
    return {
        "input_token_count": getattr(usage, "prompt_tokens", None)
        or getattr(usage, "input_tokens", None),
        "output_token_count": getattr(usage, "completion_tokens", None)
        or getattr(usage, "output_tokens", None),
    }


def _representative_members(members: list[dict[str, Any]], centroid: list[float]) -> list[dict[str, Any]]:
    ranked = sorted(
        members,
        key=lambda item: _cosine(item["embedding"], centroid),
        reverse=True,
    )
    selected: list[dict[str, Any]] = []
    for item in ranked:
        if all(_cosine(item["embedding"], other["embedding"]) < settings.issue_detection_duplicate_similarity_threshold for other in selected):
            selected.append(item)
        if len(selected) == 3:
            break
    return selected or ranked[:3]


def _cohesion(vectors: list[list[float]]) -> float:
    if len(vectors) < 2:
        return 1.0
    total = 0.0
    pairs = 0
    for index, left in enumerate(vectors):
        for right in vectors[index + 1 :]:
            total += _cosine(left, right)
            pairs += 1
    return total / pairs if pairs else 0.0


def _duplicate_dominance(vectors: list[list[float]]) -> float:
    if not vectors:
        return 0.0
    visited: set[int] = set()
    largest = 1
    for index, vector in enumerate(vectors):
        if index in visited:
            continue
        group = {index}
        for other_index, other in enumerate(vectors):
            if other_index == index:
                continue
            if _cosine(vector, other) >= settings.issue_detection_duplicate_similarity_threshold:
                group.add(other_index)
        visited.update(group)
        largest = max(largest, len(group))
    return largest / len(vectors)


def _centroid(vectors: list[list[float]]) -> list[float]:
    if not vectors:
        return []
    dimensions = len(vectors[0])
    averaged = [sum(vector[index] for vector in vectors) / len(vectors) for index in range(dimensions)]
    return _normalize(averaged)


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [float(value / norm) for value in vector]


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return float(sum(a * b for a, b in zip(left, right, strict=True)))


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 2) // 3)


def _limit_text_tokens(text: str, max_tokens: int) -> str:
    if _estimate_tokens(text) <= max_tokens:
        return text
    max_chars = max(1, max_tokens * 3)
    truncated = text[:max_chars].rstrip()
    newline_boundary = truncated.rfind("\n")
    if newline_boundary > max_chars // 2:
        return truncated[:newline_boundary].rstrip()
    word_boundary = truncated.rfind(" ")
    if word_boundary > max_chars // 2:
        return truncated[:word_boundary].rstrip()
    return truncated


def _dominant_subtopic(members: list[dict[str, Any]]) -> str | None:
    counts: dict[str, int] = {}
    for member in members:
        subtopic = member.get("subtopic")
        if subtopic:
            counts[str(subtopic)] = counts.get(str(subtopic), 0) + 1
    if not counts:
        return None
    return max(counts.items(), key=lambda item: item[1])[0]


def _ids_hash(members: list[dict[str, Any]]) -> str:
    value = sum(int(member["id"]) for member in members)
    return f"{value:x}"


def _safe_index_name(value: str) -> str:
    return "".join(char if char.isalnum() or char in ("-", "_") else "_" for char in value)[:80]


def _log_candidate_diagnostics(platform: str) -> None:
    try:
        diagnostics = get_issue_detection_candidate_diagnostics(
            platform=platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            assignment_window_days=settings.issue_detection_candidate_window_days,
            cluster_window_days=settings.issue_detection_cluster_window_days,
        )
    except Exception:
        logger.exception("Issue detection candidate diagnostics failed: platform=%s", platform)
        return
    logger.warning(
        "Issue detection candidate diagnostics: platform=%s counts=%s",
        platform,
        diagnostics,
    )
