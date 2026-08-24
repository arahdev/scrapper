from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.clients.llm import (
    ChatMessage,
    LlmClient,
    LlmClientError,
    LlmProviderConfig,
    LlmTimeoutError,
    OPENAI_COMPATIBLE_BASE_URLS,
    build_llm_provider_config,
)
from app.config import settings
from app.features.content_enrichment.schemas import (
    ContentEnrichmentRunRequest,
    ContentEnrichmentRunResponse,
    ContentEnrichmentStatusResponse,
    ContentEnrichmentSummary,
    ContentEnrichmentItem,
)
from app.repositories.content_enrichment_repository import (
    claim_content_enrichment_candidates,
    count_pending_content_enrichment_candidates,
    get_content_enrichment_summary,
    list_recent_content_enrichments,
    mark_content_enrichments_failed,
    mark_content_enrichments_pending,
    save_content_enrichment_results,
)

PROMPT_VERSION = "content-enrichment-v4"
PROMPT_PATH = Path(__file__).resolve().with_name("prompt.txt")
LOG_TEXT_LIMIT = 12_000
GLOBAL_JOB_BATCH_SIZE = 30

logger = logging.getLogger(__name__)

class ContentEnrichmentError(Exception):
    pass


class ContentEnrichmentJsonParseError(ContentEnrichmentError):
    def __init__(self, message: str, *, is_truncated: bool) -> None:
        super().__init__(message)
        self.is_truncated = is_truncated
        self.finish_reason: str | None = None
        self.token_counts: dict[str, int | None] = {
            "input_token_count": None,
            "output_token_count": None,
        }
        self.output_length: int | None = None
        self.output_text: str | None = None


class LLMOutputTruncatedError(ContentEnrichmentError):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.finish_reason = "length"
        self.token_counts: dict[str, int | None] = {
            "input_token_count": None,
            "output_token_count": None,
        }
        self.output_length: int | None = None
        self.output_text: str | None = None


@dataclass(frozen=True)
class ContentEnrichmentBatch:
    candidates: list[dict[str, Any]]
    prompt_input: str
    content_ids: list[int]
    estimated_input_tokens: int
    requested_output_tokens: int


@dataclass(frozen=True)
class ContentEnrichmentBatchResult:
    processed: int
    enriched: int
    skipped: int
    failed: int
    llm_batches_started: int


def get_content_enrichment_status(platform: str = "instagram") -> ContentEnrichmentStatusResponse:
    provider, model = _configured_provider_and_model()
    return _build_status_response(
        platform=platform,
        provider=provider,
        model=model,
    )


def run_content_enrichment(
    payload: ContentEnrichmentRunRequest,
    *,
    llm_client: LlmClient | None = None,
) -> ContentEnrichmentRunResponse:
    return _run_content_enrichment_core(
        platform=payload.platform,
        batch_count=payload.batch_count,
        batch_size=payload.batch_size,
        requested_batches=payload.batch_count,
        llm_client=llm_client,
    )


def run_content_enrichment_full_batches(
    platform: str = "instagram",
    *,
    llm_client: LlmClient | None = None,
) -> ContentEnrichmentRunResponse:
    candidate_count = count_pending_content_enrichment_candidates(platform=platform)
    processable_count = (candidate_count // GLOBAL_JOB_BATCH_SIZE) * GLOBAL_JOB_BATCH_SIZE
    deferred_count = candidate_count - processable_count
    total_batches = processable_count // GLOBAL_JOB_BATCH_SIZE
    if total_batches == 0:
        provider, model = _configured_provider_and_model()
        summary = _get_summary(platform, provider, model)
        recent_items = _get_recent_items(platform, provider, model)
        return ContentEnrichmentRunResponse(
            platform=platform,
            provider=provider,
            model=model,
            prompt_version=PROMPT_VERSION,
            requested_batches=0,
            batch_size=GLOBAL_JOB_BATCH_SIZE,
            batches_started=0,
            processed=0,
            enriched=0,
            skipped=0,
            failed=0,
            remaining_candidates=candidate_count,
            candidates_found=candidate_count,
            processable_candidates=processable_count,
            deferred_candidates=deferred_count,
            summary=summary,
            recent_items=recent_items,
        )
    return _run_content_enrichment_core(
        platform=platform,
        batch_count=total_batches,
        batch_size=GLOBAL_JOB_BATCH_SIZE,
        requested_batches=total_batches,
        candidates_found=candidate_count,
        processable_candidates=processable_count,
        deferred_candidates=deferred_count,
        force_batch_size=True,
        llm_client=llm_client,
    )


def _run_content_enrichment_core(
    *,
    platform: str,
    batch_count: int,
    batch_size: int,
    requested_batches: int,
    candidates_found: int | None = None,
    processable_candidates: int | None = None,
    deferred_candidates: int | None = None,
    force_batch_size: bool = False,
    llm_client: LlmClient | None = None,
) -> ContentEnrichmentRunResponse:
    config = _build_content_enrichment_llm_config()
    client = llm_client or LlmClient(config)
    prompt = _load_prompt()
    processed = 0
    enriched = 0
    skipped = 0
    failed = 0
    batches_started = 0
    attempted_content_ids: set[int] = set()
    max_items_per_fetch = (
        batch_size
        if force_batch_size
        else min(
            batch_size,
            settings.content_enrichment_max_items_per_batch,
        )
    )
    logger.warning(
        "Content enrichment run started: platform=%s provider=%s model=%s "
        "prompt_version=%s batch_count=%s batch_size=%s max_items_per_fetch=%s",
        platform,
        config.provider,
        config.model,
        PROMPT_VERSION,
        batch_count,
        batch_size,
        max_items_per_fetch,
    )

    for _batch_number in range(batch_count):
        candidates = claim_content_enrichment_candidates(
            platform=platform,
            provider=config.provider,
            prompt_version=PROMPT_VERSION,
            model_name=config.model,
            limit=max_items_per_fetch,
            exclude_content_ids=sorted(attempted_content_ids),
        )
        if not candidates:
            logger.warning(
                "Content enrichment no candidates: platform=%s provider=%s model=%s "
                "prompt_version=%s next_batch_number=%s",
                platform,
                config.provider,
                config.model,
                PROMPT_VERSION,
                batches_started + 1,
            )
            break

        input_text_hashes = {
            int(item["id"]): _sha256_text(str(item["caption_clean"]))
            for item in candidates
        }
        attempted_content_ids.update(int(item["id"]) for item in candidates)
        dynamic_batches = _build_dynamic_batches(
            candidates,
            system_prompt=prompt,
            max_items=max_items_per_fetch,
        )

        for batch in dynamic_batches:
            batches_started += 1
            logger.warning(
                "Content enrichment batch marked processing: platform=%s provider=%s model=%s "
                "prompt_version=%s batch_number=%s batch_size=%s content_ids=%s "
                "estimated_input_tokens=%s requested_output_tokens=%s",
                platform,
                config.provider,
                config.model,
                PROMPT_VERSION,
                batches_started,
                len(batch.candidates),
                batch.content_ids,
                batch.estimated_input_tokens,
                batch.requested_output_tokens,
            )
            batch_result = _process_llm_batch(
                batch,
                client=client,
                system_prompt=prompt,
                platform=platform,
                provider=config.provider,
                model_name=config.model,
                prompt_version=PROMPT_VERSION,
                batch_number=batches_started,
                input_text_hashes=input_text_hashes,
            )
            processed += batch_result.processed
            enriched += batch_result.enriched
            skipped += batch_result.skipped
            failed += batch_result.failed
            batches_started += batch_result.llm_batches_started - 1

    summary = _get_summary(platform, config.provider, config.model)
    recent_items = _get_recent_items(platform, config.provider, config.model)
    remaining_candidates = max(
        0,
        summary.eligible_content_count
        - summary.pending_count
        - summary.processing_count
        - summary.done_count
        - summary.skipped_count
        - summary.failed_count,
    )
    logger.warning(
        "Content enrichment run finished: platform=%s provider=%s model=%s "
        "prompt_version=%s batches_started=%s processed=%s enriched=%s skipped=%s failed=%s",
        platform,
        config.provider,
        config.model,
        PROMPT_VERSION,
        batches_started,
        processed,
        enriched,
        skipped,
        failed,
    )

    return ContentEnrichmentRunResponse(
        platform=platform,
        provider=config.provider,
        model=config.model,
        prompt_version=PROMPT_VERSION,
        requested_batches=requested_batches,
        batch_size=batch_size,
        batches_started=batches_started,
        processed=processed,
        enriched=enriched,
        skipped=skipped,
        failed=failed,
        remaining_candidates=remaining_candidates,
        candidates_found=candidates_found,
        processable_candidates=processable_candidates,
        deferred_candidates=deferred_candidates,
        summary=summary,
        recent_items=recent_items,
    )


def _build_status_response(
    *,
    platform: str,
    provider: str,
    model: str,
) -> ContentEnrichmentStatusResponse:
    return ContentEnrichmentStatusResponse(
        platform=platform,
        provider=provider,
        model=model,
        prompt_version=PROMPT_VERSION,
        summary=_get_summary(platform, provider, model),
        recent_items=_get_recent_items(platform, provider, model),
    )


def _configured_provider_and_model() -> tuple[str, str]:
    config = _build_content_enrichment_llm_config()
    provider = config.provider
    model = config.model
    if not settings.llm_base_url.strip() and provider not in OPENAI_COMPATIBLE_BASE_URLS:
        provider = f"{provider} (custom base URL unset)"
    return provider, model


def _build_content_enrichment_llm_config() -> LlmProviderConfig:
    config = build_llm_provider_config(settings)
    enrichment_model = settings.content_enrichment_llm_model.strip()
    if not enrichment_model:
        return config
    return replace(config, model=enrichment_model)


def _content_enrichment_provider_options() -> dict[str, Any] | None:
    if settings.content_enrichment_reasoning_enabled:
        return None
    if settings.content_enrichment_reasoning_disable_mode == "none":
        return None
    return {"extra_body": {"enable_thinking": False}}


def _is_temporary_llm_response_failure(exc: LlmClientError) -> bool:
    return bool(getattr(exc, "content_is_empty", False)) or getattr(exc, "finish_reason", None) == "length"


def _get_summary(platform: str, provider: str, model: str) -> ContentEnrichmentSummary:
    return ContentEnrichmentSummary(
        **get_content_enrichment_summary(
            platform=platform,
            provider=provider,
            prompt_version=PROMPT_VERSION,
            model_name=model,
        )
    )


def _get_recent_items(platform: str, provider: str, model: str) -> list[ContentEnrichmentItem]:
    return [
        ContentEnrichmentItem(**item)
        for item in list_recent_content_enrichments(
            platform=platform,
            provider=provider,
            prompt_version=PROMPT_VERSION,
            model_name=model,
            limit=20,
        )
    ]


def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").strip()


def _truncate_log_text(text: str, *, limit: int = LOG_TEXT_LIMIT) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]}...[truncated {len(text) - limit} chars]"


def _build_dynamic_batches(
    candidates: list[dict[str, Any]],
    *,
    system_prompt: str,
    max_items: int | None = None,
) -> list[ContentEnrichmentBatch]:
    batches: list[ContentEnrichmentBatch] = []
    current: list[dict[str, Any]] = []
    item_limit = max_items or settings.content_enrichment_max_items_per_batch
    max_input_tokens = settings.content_enrichment_max_input_tokens

    for candidate in candidates[:item_limit]:
        prepared_candidate = _prepare_candidate_for_llm(candidate)
        proposed = [*current, prepared_candidate]
        proposed_batch = _build_llm_batch(proposed, system_prompt=system_prompt)
        if current and proposed_batch.estimated_input_tokens > max_input_tokens:
            batches.append(_build_llm_batch(current, system_prompt=system_prompt))
            current = [prepared_candidate]
            continue
        current = proposed

    if current:
        batches.append(_build_llm_batch(current, system_prompt=system_prompt))
    return batches


def _prepare_candidate_for_llm(candidate: dict[str, Any]) -> dict[str, Any]:
    published_at = candidate.get("published_at")
    prepared = {
        "id": candidate["id"],
        "caption_clean": _limit_text_tokens(
            str(candidate.get("caption_clean") or ""),
            settings.content_enrichment_max_text_tokens_per_item,
        ),
        "published_at": published_at.isoformat() if hasattr(published_at, "isoformat") else published_at,
    }
    account_geo_context = _format_account_geo_context(candidate.get("geo_context"))
    if account_geo_context:
        prepared["account_geo_context"] = account_geo_context
    return prepared


def _build_llm_batch(
    candidates: list[dict[str, Any]],
    *,
    system_prompt: str,
) -> ContentEnrichmentBatch:
    prompt_input = _build_prompt_input(candidates)
    estimated_input_tokens = (
        _estimate_tokens(system_prompt)
        + _estimate_tokens(prompt_input)
        + settings.content_enrichment_token_safety_margin
    )
    requested_output_tokens = _requested_output_tokens(len(candidates))
    return ContentEnrichmentBatch(
        candidates=candidates,
        prompt_input=prompt_input,
        content_ids=[int(item["id"]) for item in candidates],
        estimated_input_tokens=estimated_input_tokens,
        requested_output_tokens=requested_output_tokens,
    )


def _process_llm_batch(
    batch: ContentEnrichmentBatch,
    *,
    client: LlmClient,
    system_prompt: str,
    platform: str,
    provider: str,
    model_name: str,
    prompt_version: str,
    batch_number: int,
    input_text_hashes: dict[int, str],
    retry_attempt: int = 0,
    split_depth: int = 0,
) -> ContentEnrichmentBatchResult:
    try:
        parsed_results, token_counts, finish_reason, output_length = _request_and_parse_llm_batch_with_timeout_retries(
            batch,
            client=client,
            system_prompt=system_prompt,
            model_name=model_name,
            retry_attempt=retry_attempt,
            split_depth=split_depth,
        )
    except ContentEnrichmentJsonParseError as exc:
        _mark_batch_pending(
            exc,
            batch,
            platform=platform,
            provider=provider,
            model_name=model_name,
            prompt_version=prompt_version,
            batch_number=batch_number,
            retry_attempt=retry_attempt,
            split_depth=split_depth,
            finish_reason=getattr(exc, "finish_reason", None),
            token_counts=exc.token_counts,
            output_length=getattr(exc, "output_length", None),
            output_text=getattr(exc, "output_text", None),
        )
        return ContentEnrichmentBatchResult(0, 0, 0, len(batch.content_ids), 1)
    except LLMOutputTruncatedError as exc:
        _mark_batch_pending(
            exc,
            batch,
            platform=platform,
            provider=provider,
            model_name=model_name,
            prompt_version=prompt_version,
            batch_number=batch_number,
            retry_attempt=retry_attempt,
            split_depth=split_depth,
            finish_reason=exc.finish_reason,
            token_counts=exc.token_counts,
            output_length=exc.output_length,
            output_text=exc.output_text,
        )
        return ContentEnrichmentBatchResult(0, 0, 0, len(batch.content_ids), 1)
    except ContentEnrichmentError as exc:
        _mark_batch_failed(
            exc,
            batch,
            platform=platform,
            provider=provider,
            model_name=model_name,
            prompt_version=prompt_version,
            batch_number=batch_number,
            retry_attempt=retry_attempt,
            split_depth=split_depth,
            finish_reason=None,
            token_counts={"input_token_count": None, "output_token_count": None},
            output_length=None,
            output_text=None,
        )
        return ContentEnrichmentBatchResult(0, 0, 0, len(batch.content_ids), 1)
    except LlmTimeoutError as exc:
        _mark_batch_failed(
            exc,
            batch,
            platform=platform,
            provider=provider,
            model_name=model_name,
            prompt_version=prompt_version,
            batch_number=batch_number,
            retry_attempt=retry_attempt,
            split_depth=split_depth,
            finish_reason=None,
            token_counts={"input_token_count": None, "output_token_count": None},
            output_length=None,
            output_text=None,
        )
        return ContentEnrichmentBatchResult(0, 0, 0, len(batch.content_ids), 1)
    except LlmClientError as exc:
        if _is_temporary_llm_response_failure(exc):
            _mark_batch_pending(
                exc,
                batch,
                platform=platform,
                provider=provider,
                model_name=model_name,
                prompt_version=prompt_version,
                batch_number=batch_number,
                retry_attempt=retry_attempt,
                split_depth=split_depth,
                finish_reason=getattr(exc, "finish_reason", None),
                token_counts=getattr(exc, "token_counts", None)
                or {"input_token_count": None, "output_token_count": None},
                output_length=len(getattr(exc, "content", "") or ""),
                output_text=getattr(exc, "content", None),
            )
            return ContentEnrichmentBatchResult(0, 0, 0, len(batch.content_ids), 1)
        _mark_batch_failed(
            exc,
            batch,
            platform=platform,
            provider=provider,
            model_name=model_name,
            prompt_version=prompt_version,
            batch_number=batch_number,
            retry_attempt=retry_attempt,
            split_depth=split_depth,
            finish_reason=None,
            token_counts={"input_token_count": None, "output_token_count": None},
            output_length=None,
            output_text=None,
        )
        return ContentEnrichmentBatchResult(0, 0, 0, len(batch.content_ids), 1)

    estimated_token_counts = _estimate_item_token_counts(
        batch=batch,
        parsed_results=parsed_results,
        token_counts=token_counts,
    )
    save_content_enrichment_results(
        results=parsed_results,
        provider=provider,
        model_name=model_name,
        prompt_version=prompt_version,
        input_text_hashes=input_text_hashes,
        input_token_count=estimated_token_counts["input_token_count"],
        output_token_count=estimated_token_counts["output_token_count"],
    )
    _enqueue_geo_normalization_for_results(parsed_results)
    enriched = sum(1 for item in parsed_results if item["should_enrich"])
    skipped = sum(1 for item in parsed_results if not item["should_enrich"])
    logger.warning(
        "Content enrichment batch saved: platform=%s provider=%s model=%s "
        "prompt_version=%s batch_number=%s batch_size=%s content_ids=%s "
        "estimated_input_tokens=%s requested_output_tokens=%s actual_prompt_tokens=%s "
        "actual_completion_tokens=%s finish_reason=%s retry_attempt=%s split_depth=%s "
        "output_length=%s status=saved enriched=%s skipped=%s",
        platform,
        provider,
        model_name,
        prompt_version,
        batch_number,
        len(batch.candidates),
        batch.content_ids,
        batch.estimated_input_tokens,
        batch.requested_output_tokens,
        token_counts["input_token_count"],
        token_counts["output_token_count"],
        finish_reason,
        retry_attempt,
        split_depth,
        output_length,
        enriched,
        skipped,
    )
    return ContentEnrichmentBatchResult(
        processed=len(parsed_results),
        enriched=enriched,
        skipped=skipped,
        failed=0,
        llm_batches_started=1,
    )


def _enqueue_geo_normalization_for_results(
    results: list[dict[str, Any]],
    *,
    enqueue_func: Any | None = None,
) -> None:
    content_ids = [
        int(item["id"])
        for item in results
        if bool(item.get("should_enrich")) and str(item.get("location") or "").strip()
    ]
    if not content_ids:
        return
    try:
        if enqueue_func is None:
            from app.tasks.geo_normalization import enqueue_geo_normalization

            enqueue_func = enqueue_geo_normalization

        task_id = enqueue_func(content_ids)
        logger.warning(
            "Geo normalization task queued after content enrichment: content_ids=%s task_id=%s",
            content_ids,
            task_id,
        )
    except Exception:
        logger.exception(
            "Geo normalization dispatch failed after content enrichment save: content_ids=%s",
            content_ids,
        )


def _request_and_parse_llm_batch_with_timeout_retries(
    batch: ContentEnrichmentBatch,
    *,
    client: LlmClient,
    system_prompt: str,
    model_name: str,
    retry_attempt: int,
    split_depth: int,
) -> tuple[list[dict[str, Any]], dict[str, int | None], str | None, int]:
    timeout_seconds = getattr(getattr(client, "config", None), "read_timeout_seconds", None)
    max_attempts = max(1, settings.content_enrichment_timeout_max_attempts)
    for timeout_attempt in range(1, max_attempts + 1):
        started_at = time.monotonic()
        try:
            result = _request_and_parse_llm_batch(
                batch,
                client=client,
                system_prompt=system_prompt,
                retry_attempt=retry_attempt,
                split_depth=split_depth,
            )
            duration = time.monotonic() - started_at
            logger.warning(
                "Content enrichment LLM batch completed: model=%s batch_size=%s prompt_chars=%s "
                "timeout_attempt=%s timeout_seconds=%s duration_seconds=%.3f",
                model_name,
                len(batch.candidates),
                len(batch.prompt_input),
                timeout_attempt,
                timeout_seconds,
                duration,
            )
            return result
        except LlmTimeoutError as exc:
            duration = time.monotonic() - started_at
            logger.warning(
                "Content enrichment LLM timeout: model=%s batch_size=%s prompt_chars=%s "
                "timeout_attempt=%s timeout_max_attempts=%s timeout_seconds=%s "
                "duration_seconds=%.3f status=%s error=%s",
                model_name,
                len(batch.candidates),
                len(batch.prompt_input),
                timeout_attempt,
                max_attempts,
                getattr(exc, "timeout_seconds", None) or timeout_seconds,
                duration,
                "retrying" if timeout_attempt < max_attempts else "exhausted",
                exc,
            )
            if timeout_attempt >= max_attempts:
                raise
            time.sleep(2 ** (timeout_attempt - 1))

    raise LlmTimeoutError("LLM timeout retry exhausted.", timeout_seconds=timeout_seconds)


def _request_and_parse_llm_batch(
    batch: ContentEnrichmentBatch,
    *,
    client: LlmClient,
    system_prompt: str,
    retry_attempt: int,
    split_depth: int,
) -> tuple[list[dict[str, Any]], dict[str, int | None], str | None, int]:
    request_log_message = (
        "Content enrichment LLM request: batch_size=%s content_ids=%s "
        "estimated_input_tokens=%s requested_output_tokens=%s actual_prompt_tokens=%s "
        "actual_completion_tokens=%s finish_reason=%s retry_attempt=%s split_depth=%s "
        "status=request"
    )
    request_log_args: list[Any] = [
        len(batch.candidates),
        batch.content_ids,
        batch.estimated_input_tokens,
        batch.requested_output_tokens,
        None,
        None,
        None,
        retry_attempt,
        split_depth,
    ]
    if settings.content_enrichment_log_llm_payloads:
        request_log_message += " prompt_input=%s"
        request_log_args.append(_truncate_log_text(batch.prompt_input))
    logger.info(request_log_message, *request_log_args)
    provider_options = _content_enrichment_provider_options()
    logger.warning(
        "Content enrichment reasoning request options: provider=%s model=%s "
        "reasoning_enabled=%s reasoning_disable_mode=%s provider_options=%s",
        getattr(getattr(client, "config", None), "provider", None),
        getattr(getattr(client, "config", None), "model", None),
        settings.content_enrichment_reasoning_enabled,
        settings.content_enrichment_reasoning_disable_mode,
        provider_options,
    )
    llm_result = client.chat_completion(
        [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=batch.prompt_input),
        ],
        max_tokens=batch.requested_output_tokens,
        temperature=0,
        provider_options=provider_options,
    )
    finish_reason = _extract_finish_reason(llm_result.raw)
    token_counts = _extract_token_counts(llm_result.raw)
    output_length = len(llm_result.content)
    reasoning_content = _extract_reasoning_content(llm_result.raw)
    reasoning_content_present = bool(reasoning_content)
    logger.warning(
        "Content enrichment reasoning response: reasoning_enabled=%s "
        "reasoning_disable_mode=%s reasoning_content_present=%s reasoning_content_length=%s status=%s",
        settings.content_enrichment_reasoning_enabled,
        settings.content_enrichment_reasoning_disable_mode,
        reasoning_content_present,
        len(str(reasoning_content or "")),
        "reasoning_disable_not_applied"
        if not settings.content_enrichment_reasoning_enabled and reasoning_content_present
        else "ok",
    )
    response_log_message = (
        "Content enrichment LLM response: batch_size=%s content_ids=%s "
        "estimated_input_tokens=%s requested_output_tokens=%s actual_prompt_tokens=%s "
        "actual_completion_tokens=%s finish_reason=%s retry_attempt=%s split_depth=%s "
        "output_length=%s status=response"
    )
    response_log_args: list[Any] = [
        len(batch.candidates),
        batch.content_ids,
        batch.estimated_input_tokens,
        batch.requested_output_tokens,
        token_counts["input_token_count"],
        token_counts["output_token_count"],
        finish_reason,
        retry_attempt,
        split_depth,
        output_length,
    ]
    if settings.content_enrichment_log_llm_payloads:
        response_log_message += " response=%s"
        response_log_args.append(_truncate_log_text(llm_result.content))
    logger.info(response_log_message, *response_log_args)
    if finish_reason == "length":
        exc = LLMOutputTruncatedError("LLM response terpotong karena finish_reason=length.")
        exc.token_counts = token_counts
        exc.output_length = output_length
        exc.output_text = llm_result.content
        raise exc

    try:
        parsed_results = _parse_llm_results(
            llm_result.content,
            expected_ids=batch.content_ids,
            published_at_by_id={
                int(item["id"]): item.get("published_at")
                for item in batch.candidates
            },
        )
    except ContentEnrichmentJsonParseError as exc:
        exc.finish_reason = finish_reason
        exc.token_counts = token_counts
        exc.output_length = output_length
        exc.output_text = llm_result.content
        raise
    return parsed_results, token_counts, finish_reason, output_length


def _mark_batch_failed(
    exc: Exception,
    batch: ContentEnrichmentBatch,
    *,
    platform: str,
    provider: str,
    model_name: str,
    prompt_version: str,
    batch_number: int,
    retry_attempt: int,
    split_depth: int,
    finish_reason: str | None,
    token_counts: dict[str, int | None],
    output_length: int | None,
    output_text: str | None,
) -> None:
    failure_log_message = (
        "Content enrichment batch failed: platform=%s provider=%s model=%s "
        "prompt_version=%s batch_number=%s batch_size=%s content_ids=%s "
        "estimated_input_tokens=%s requested_output_tokens=%s actual_prompt_tokens=%s "
        "actual_completion_tokens=%s finish_reason=%s retry_attempt=%s split_depth=%s "
        "output_length=%s status=failed error=%s"
    )
    failure_log_args: list[Any] = [
        platform,
        provider,
        model_name,
        prompt_version,
        batch_number,
        len(batch.candidates),
        batch.content_ids,
        batch.estimated_input_tokens,
        batch.requested_output_tokens,
        token_counts["input_token_count"],
        token_counts["output_token_count"],
        finish_reason,
        retry_attempt,
        split_depth,
        output_length,
        exc,
    ]
    if settings.content_enrichment_log_llm_payloads:
        failure_log_message += " prompt_input=%s llm_output=%s"
        failure_log_args.extend(
            [
                _truncate_log_text(batch.prompt_input),
                _truncate_log_text(output_text or ""),
            ]
        )
    logger.warning(
        failure_log_message,
        *failure_log_args,
        exc_info=not isinstance(exc, (ContentEnrichmentError, LlmClientError)),
    )
    mark_content_enrichments_failed(
        content_ids=batch.content_ids,
        provider=provider,
        model_name=model_name,
        prompt_version=prompt_version,
        error_message=str(exc),
    )


def _mark_batch_pending(
    exc: Exception,
    batch: ContentEnrichmentBatch,
    *,
    platform: str,
    provider: str,
    model_name: str,
    prompt_version: str,
    batch_number: int,
    retry_attempt: int,
    split_depth: int,
    finish_reason: str | None,
    token_counts: dict[str, int | None],
    output_length: int | None,
    output_text: str | None,
) -> None:
    pending_log_message = (
        "Content enrichment batch temporary failure: platform=%s provider=%s model=%s "
        "prompt_version=%s batch_number=%s batch_size=%s content_ids=%s "
        "estimated_input_tokens=%s requested_output_tokens=%s actual_prompt_tokens=%s "
        "actual_completion_tokens=%s finish_reason=%s retry_attempt=%s split_depth=%s "
        "output_length=%s status=pending error=%s"
    )
    pending_log_args: list[Any] = [
        platform,
        provider,
        model_name,
        prompt_version,
        batch_number,
        len(batch.candidates),
        batch.content_ids,
        batch.estimated_input_tokens,
        batch.requested_output_tokens,
        token_counts["input_token_count"],
        token_counts["output_token_count"],
        finish_reason,
        retry_attempt,
        split_depth,
        output_length,
        exc,
    ]
    if settings.content_enrichment_log_llm_payloads:
        pending_log_message += " prompt_input=%s llm_output=%s"
        pending_log_args.extend(
            [
                _truncate_log_text(batch.prompt_input),
                _truncate_log_text(output_text or ""),
            ]
        )
    logger.warning(
        pending_log_message,
        *pending_log_args,
        exc_info=False,
    )
    mark_content_enrichments_pending(
        content_ids=batch.content_ids,
        provider=provider,
        model_name=model_name,
        prompt_version=prompt_version,
        error_message=str(exc),
    )


def _build_prompt_input(candidates: list[dict[str, Any]]) -> str:
    payload = {
        "items": [
            _build_prompt_item(item)
            for item in candidates
        ]
    }
    return json.dumps(payload, ensure_ascii=False)


def _build_prompt_item(item: dict[str, Any]) -> dict[str, Any]:
    prompt_item = {
        "id": str(item["id"]),
        "text": item["caption_clean"],
        "published_at": item.get("published_at"),
    }
    account_geo_context = item.get("account_geo_context") or _format_account_geo_context(
        item.get("geo_context")
    )
    if account_geo_context:
        prompt_item["account_geo_context"] = account_geo_context
    return prompt_item


def _format_account_geo_context(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if not isinstance(value, dict):
        return None

    parts = []
    for key in ("city", "regency", "province"):
        text = str(value.get(key) or "").strip()
        if text:
            parts.append(text)
    country = str(value.get("country") or "").strip()
    if country and country.casefold() != "indonesia":
        parts.append(country)

    deduped: list[str] = []
    seen: set[str] = set()
    for part in parts:
        normalized = part.casefold()
        if normalized not in seen:
            seen.add(normalized)
            deduped.append(part)
    return ", ".join(deduped) or None


def _estimate_tokens(text: str) -> int:
    # Conservative fallback: Indonesian/social text usually lands below this ratio.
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


def _requested_output_tokens(item_count: int) -> int:
    return min(
        settings.content_enrichment_max_output_tokens,
        settings.content_enrichment_output_base_tokens
        + (settings.content_enrichment_output_tokens_per_item * item_count),
    )


def _estimate_item_token_counts(
    *,
    batch: ContentEnrichmentBatch,
    parsed_results: list[dict[str, Any]],
    token_counts: dict[str, int | None],
) -> dict[str, dict[int, int | None]]:
    return {
        "input_token_count": _allocate_token_count(
            token_counts["input_token_count"],
            {
                int(item["id"]): _estimate_tokens(str(item["id"]))
                + _estimate_tokens(str(item.get("caption_clean") or ""))
                + _estimate_tokens(str(item.get("account_geo_context") or ""))
                for item in batch.candidates
            },
        ),
        "output_token_count": _allocate_token_count(
            token_counts["output_token_count"],
            {
                int(item["id"]): _estimate_tokens(json.dumps(item, ensure_ascii=False))
                for item in parsed_results
            },
        ),
    }


def _allocate_token_count(
    total_token_count: int | None,
    weights: dict[int, int],
) -> dict[int, int | None]:
    if total_token_count is None:
        return {content_id: None for content_id in weights}
    if not weights:
        return {}

    normalized_weights = {
        content_id: max(1, weight)
        for content_id, weight in weights.items()
    }
    total_weight = sum(normalized_weights.values())
    allocated: dict[int, int] = {}
    allocated_total = 0
    ordered_ids = list(normalized_weights)

    for content_id in ordered_ids:
        value = (total_token_count * normalized_weights[content_id]) // total_weight
        allocated[content_id] = value
        allocated_total += value

    remainder = total_token_count - allocated_total
    for content_id in ordered_ids[:remainder]:
        allocated[content_id] += 1

    return allocated


def _normalize_optional_text(value: Any, *, max_length: int) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    if not normalized:
        return None
    return normalized[:max_length]


def normalize_main_event(value: object) -> str | None:
    if not isinstance(value, str):
        return None

    value = " ".join(value.strip().split())
    return value[:160] or None


def _normalize_event_date(value: Any) -> str | None:
    if value in {None, ""}:
        return None
    if isinstance(value, date):
        return value.isoformat()
    raw = str(value).strip()
    if not raw:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        logger.warning("Content enrichment event_date ignored: value=%r reason=invalid_or_incomplete_format", value)
        return None
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        logger.warning("Content enrichment event_date ignored: value=%r reason=invalid_date", value)
        return None


def _fallback_event_date_from_published_at(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    raw = str(value).strip()
    if not raw:
        return None
    try:
        normalized = raw.replace("Z", "+00:00")
        return datetime.fromisoformat(normalized).date().isoformat()
    except ValueError:
        return _normalize_event_date(raw[:10])


def _parse_llm_results(
    content: str,
    *,
    expected_ids: list[int],
    published_at_by_id: dict[int, Any] | None = None,
) -> list[dict[str, Any]]:
    normalized_content = _normalize_llm_json_content(content)
    try:
        payload = json.loads(normalized_content)
    except json.JSONDecodeError as exc:
        raise ContentEnrichmentJsonParseError(
            "LLM response bukan JSON valid.",
            is_truncated=_is_probably_truncated_json(normalized_content, exc),
        ) from exc

    raw_results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(raw_results, list):
        raise ContentEnrichmentError("LLM response harus memiliki field results berupa list.")
    if len(raw_results) != len(expected_ids):
        raise ContentEnrichmentError("Jumlah results LLM tidak sama dengan jumlah input.")

    parsed: list[dict[str, Any]] = []
    expected_id_texts = {str(item) for item in expected_ids}
    parsed_by_id: dict[str, dict[str, Any]] = {}
    for item in raw_results:
        if not isinstance(item, dict):
            raise ContentEnrichmentError("Setiap result LLM harus berupa object.")
        content_id = str(item.get("id"))
        if content_id not in expected_id_texts:
            raise ContentEnrichmentError("LLM response berisi id asing.")
        if content_id in parsed_by_id:
            raise ContentEnrichmentError("LLM response berisi id duplikat.")

        required_fields = {
            "id",
            "should_enrich",
            "skip_reason",
            "primary_topic",
            "subtopic",
            "main_entity",
            "location",
            "event_date",
        }
        if not required_fields.issubset(item):
            raise ContentEnrichmentError("Field result LLM tidak lengkap.")
        should_enrich = item.get("should_enrich")
        skip_reason = item.get("skip_reason")
        primary_topic = item.get("primary_topic")
        subtopic = item.get("subtopic")
        main_entity = _normalize_optional_text(item.get("main_entity"), max_length=180)
        main_event = normalize_main_event(item.get("main_event"))
        location = _normalize_optional_text(item.get("location"), max_length=180)
        location_context = _normalize_optional_text(item.get("location_context"), max_length=180)
        event_date = _normalize_event_date(item.get("event_date"))
        if should_enrich is True and event_date is None:
            event_date = _fallback_event_date_from_published_at(
                (published_at_by_id or {}).get(int(content_id))
            )
        if not isinstance(should_enrich, bool):
            raise ContentEnrichmentError("Field should_enrich harus boolean.")
        if should_enrich:
            if skip_reason is not None or not primary_topic or not subtopic:
                raise ContentEnrichmentError("Result enriched wajib punya topic/subtopic dan skip_reason null.")
        elif (
            not skip_reason
            or primary_topic is not None
            or subtopic is not None
            or main_entity is not None
            or main_event is not None
            or location is not None
            or location_context is not None
            or event_date is not None
        ):
            raise ContentEnrichmentError(
                "Result skipped wajib punya skip_reason dan semua field enrichment lain null."
            )

        if skip_reason is not None and not isinstance(skip_reason, str):
            raise ContentEnrichmentError("Field skip_reason harus string atau null.")
        if primary_topic is not None and not isinstance(primary_topic, str):
            raise ContentEnrichmentError("Field primary_topic harus string atau null.")
        if subtopic is not None and not isinstance(subtopic, str):
            raise ContentEnrichmentError("Field subtopic harus string atau null.")
        if item.get("main_entity") is not None and not isinstance(item.get("main_entity"), str):
            raise ContentEnrichmentError("Field main_entity harus string atau null.")
        if item.get("location") is not None and not isinstance(item.get("location"), str):
            raise ContentEnrichmentError("Field location harus string atau null.")
        if item.get("location_context") is not None and not isinstance(item.get("location_context"), str):
            raise ContentEnrichmentError("Field location_context harus string atau null.")

        parsed_by_id[content_id] = {
            "id": int(content_id),
            "should_enrich": should_enrich,
            "skip_reason": skip_reason,
            "primary_topic": primary_topic,
            "subtopic": subtopic,
            "main_entity": main_entity,
            "main_event": main_event,
            "location": location,
            "location_context": location_context,
            "event_date": event_date,
        }
    missing_ids = expected_id_texts - set(parsed_by_id)
    if missing_ids:
        raise ContentEnrichmentError("LLM response tidak berisi semua input id.")
    return [parsed_by_id[str(content_id)] for content_id in expected_ids]


def _normalize_llm_json_content(content: str) -> str:
    stripped = content.strip()
    if not stripped.startswith("```"):
        return stripped

    lines = stripped.splitlines()
    if len(lines) < 3:
        return stripped
    opening_fence = lines[0].strip().lower()
    closing_fence = lines[-1].strip()
    if opening_fence in {"```", "```json"} and closing_fence == "```":
        return "\n".join(lines[1:-1]).strip()
    return stripped


def _is_probably_truncated_json(content: str, exc: json.JSONDecodeError) -> bool:
    stripped = content.rstrip()
    if not stripped:
        return False
    if not stripped.startswith(("{", "[")):
        return False
    if exc.pos >= max(0, len(content) - 3):
        return True
    return not stripped.endswith(("}", "]"))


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


def _extract_finish_reason(raw_response: Any) -> str | None:
    choices = getattr(raw_response, "choices", None)
    if choices is None and isinstance(raw_response, dict):
        choices = raw_response.get("choices")
    if not choices:
        return None
    first_choice = choices[0]
    if isinstance(first_choice, dict):
        return first_choice.get("finish_reason")
    return getattr(first_choice, "finish_reason", None)


def _extract_reasoning_content(raw_response: Any) -> Any:
    choices = getattr(raw_response, "choices", None)
    if choices is None and isinstance(raw_response, dict):
        choices = raw_response.get("choices")
    if not choices:
        return None
    first_choice = choices[0]
    message = first_choice.get("message") if isinstance(first_choice, dict) else getattr(first_choice, "message", None)
    if message is None:
        return None
    if isinstance(message, dict):
        return message.get("reasoning_content")
    return getattr(message, "reasoning_content", None)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
