from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from app.clients.llm import (
    ChatMessage,
    LlmClient,
    LlmClientError,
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
    get_content_enrichment_summary,
    list_content_enrichment_candidates,
    list_recent_content_enrichments,
    mark_content_enrichments_failed,
    mark_content_enrichments_processing,
    save_content_enrichment_results,
)

PROMPT_VERSION = "content-enrichment-v1"
PROMPT_PATH = Path(__file__).resolve().with_name("prompt.txt")
LOG_TEXT_LIMIT = 12_000

logger = logging.getLogger(__name__)


class ContentEnrichmentError(Exception):
    pass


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
    config = build_llm_provider_config(settings)
    client = llm_client or LlmClient(config)
    prompt = _load_prompt()
    processed = 0
    enriched = 0
    skipped = 0
    failed = 0
    batches_started = 0
    logger.warning(
        "Content enrichment run started: platform=%s provider=%s model=%s "
        "prompt_version=%s batch_count=%s batch_size=%s",
        payload.platform,
        config.provider,
        config.model,
        PROMPT_VERSION,
        payload.batch_count,
        payload.batch_size,
    )

    for _batch_number in range(payload.batch_count):
        candidates = list_content_enrichment_candidates(
            platform=payload.platform,
            prompt_version=PROMPT_VERSION,
            model_name=config.model,
            limit=payload.batch_size,
        )
        if not candidates:
            logger.warning(
                "Content enrichment no candidates: platform=%s provider=%s model=%s "
                "prompt_version=%s next_batch_number=%s",
                payload.platform,
                config.provider,
                config.model,
                PROMPT_VERSION,
                batches_started + 1,
            )
            break

        batches_started += 1
        content_ids = [int(item["id"]) for item in candidates]
        input_text_hashes = {
            int(item["id"]): _sha256_text(str(item["caption_clean"]))
            for item in candidates
        }
        mark_content_enrichments_processing(
            content_ids=content_ids,
            provider=config.provider,
            model_name=config.model,
            prompt_version=PROMPT_VERSION,
        )
        logger.warning(
            "Content enrichment batch marked processing: platform=%s provider=%s model=%s "
            "prompt_version=%s batch_number=%s content_ids=%s",
            payload.platform,
            config.provider,
            config.model,
            PROMPT_VERSION,
            batches_started,
            content_ids,
        )

        prompt_input = _build_prompt_input(candidates)
        llm_output: str | None = None
        logger.info(
            "Content enrichment LLM request: platform=%s provider=%s model=%s "
            "prompt_version=%s batch_number=%s content_ids=%s prompt_input=%s",
            payload.platform,
            config.provider,
            config.model,
            PROMPT_VERSION,
            batches_started,
            content_ids,
            _truncate_log_text(prompt_input),
        )
        try:
            llm_result = client.chat_completion(
                [
                    ChatMessage(role="system", content=prompt),
                    ChatMessage(role="user", content=prompt_input),
                ],
                max_tokens=max(settings.llm_default_max_tokens, payload.batch_size * 80),
                temperature=0,
            )
            llm_output = llm_result.content
            logger.info(
                "Content enrichment LLM response: platform=%s provider=%s model=%s "
                "prompt_version=%s batch_number=%s content_ids=%s response=%s",
                payload.platform,
                config.provider,
                config.model,
                PROMPT_VERSION,
                batches_started,
                content_ids,
                _truncate_log_text(llm_output),
            )
            parsed_results = _parse_llm_results(llm_output, expected_ids=content_ids)
            token_counts = _extract_token_counts(llm_result.raw)
            logger.warning(
                "Content enrichment batch parsed: platform=%s provider=%s model=%s "
                "prompt_version=%s batch_number=%s content_ids=%s result_count=%s",
                payload.platform,
                config.provider,
                config.model,
                PROMPT_VERSION,
                batches_started,
                content_ids,
                len(parsed_results),
            )
            save_content_enrichment_results(
                results=parsed_results,
                provider=config.provider,
                model_name=config.model,
                prompt_version=PROMPT_VERSION,
                input_text_hashes=input_text_hashes,
                input_token_count=token_counts["input_token_count"],
                output_token_count=token_counts["output_token_count"],
            )
            logger.warning(
                "Content enrichment batch saved: platform=%s provider=%s model=%s "
                "prompt_version=%s batch_number=%s content_ids=%s enriched=%s skipped=%s",
                payload.platform,
                config.provider,
                config.model,
                PROMPT_VERSION,
                batches_started,
                content_ids,
                sum(1 for item in parsed_results if item["should_enrich"]),
                sum(1 for item in parsed_results if not item["should_enrich"]),
            )
        except (ContentEnrichmentError, LlmClientError) as exc:
            logger.warning(
                "Content enrichment LLM batch failed: platform=%s provider=%s model=%s "
                "prompt_version=%s batch_number=%s content_ids=%s error=%s prompt_input=%s llm_output=%s",
                payload.platform,
                config.provider,
                config.model,
                PROMPT_VERSION,
                batches_started,
                content_ids,
                exc,
                _truncate_log_text(prompt_input),
                _truncate_log_text(llm_output or ""),
                exc_info=True,
            )
            failed += len(content_ids)
            mark_content_enrichments_failed(
                content_ids=content_ids,
                provider=config.provider,
                model_name=config.model,
                prompt_version=PROMPT_VERSION,
                error_message=str(exc),
            )
            continue

        processed += len(parsed_results)
        enriched += sum(1 for item in parsed_results if item["should_enrich"])
        skipped += sum(1 for item in parsed_results if not item["should_enrich"])

    summary = _get_summary(payload.platform, config.model)
    recent_items = _get_recent_items(payload.platform, config.model)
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
        payload.platform,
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
        platform=payload.platform,
        provider=config.provider,
        model=config.model,
        prompt_version=PROMPT_VERSION,
        requested_batches=payload.batch_count,
        batch_size=payload.batch_size,
        batches_started=batches_started,
        processed=processed,
        enriched=enriched,
        skipped=skipped,
        failed=failed,
        remaining_candidates=remaining_candidates,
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
        summary=_get_summary(platform, model),
        recent_items=_get_recent_items(platform, model),
    )


def _configured_provider_and_model() -> tuple[str, str]:
    provider = settings.llm_provider.strip().lower() or "sumopod"
    model = settings.llm_model.strip() or "gpt-4o-mini"
    if not settings.llm_base_url.strip() and provider not in OPENAI_COMPATIBLE_BASE_URLS:
        provider = f"{provider} (custom base URL unset)"
    return provider, model


def _get_summary(platform: str, model: str) -> ContentEnrichmentSummary:
    return ContentEnrichmentSummary(
        **get_content_enrichment_summary(
            platform=platform,
            prompt_version=PROMPT_VERSION,
            model_name=model,
        )
    )


def _get_recent_items(platform: str, model: str) -> list[ContentEnrichmentItem]:
    return [
        ContentEnrichmentItem(**item)
        for item in list_recent_content_enrichments(
            platform=platform,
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


def _build_prompt_input(candidates: list[dict[str, Any]]) -> str:
    payload = {
        "items": [
            {
                "id": str(item["id"]),
                "text": item["caption_clean"],
            }
            for item in candidates
        ]
    }
    return json.dumps(payload, ensure_ascii=False)


def _parse_llm_results(content: str, *, expected_ids: list[int]) -> list[dict[str, Any]]:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ContentEnrichmentError("LLM response bukan JSON valid.") from exc

    raw_results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(raw_results, list):
        raise ContentEnrichmentError("LLM response harus memiliki field results berupa list.")
    if len(raw_results) != len(expected_ids):
        raise ContentEnrichmentError("Jumlah results LLM tidak sama dengan jumlah input.")

    parsed: list[dict[str, Any]] = []
    expected_id_texts = [str(item) for item in expected_ids]
    for index, item in enumerate(raw_results):
        if not isinstance(item, dict):
            raise ContentEnrichmentError("Setiap result LLM harus berupa object.")
        content_id = str(item.get("id"))
        if content_id != expected_id_texts[index]:
            raise ContentEnrichmentError("Urutan atau id results LLM tidak sesuai input.")

        should_enrich = item.get("should_enrich")
        skip_reason = item.get("skip_reason")
        primary_topic = item.get("primary_topic")
        subtopic = item.get("subtopic")
        if not isinstance(should_enrich, bool):
            raise ContentEnrichmentError("Field should_enrich harus boolean.")
        if should_enrich:
            if skip_reason is not None or not primary_topic or not subtopic:
                raise ContentEnrichmentError("Result enriched wajib punya topic/subtopic dan skip_reason null.")
        elif not skip_reason or primary_topic is not None or subtopic is not None:
            raise ContentEnrichmentError("Result skipped wajib punya skip_reason dan topic/subtopic null.")

        parsed.append(
            {
                "id": int(content_id),
                "should_enrich": should_enrich,
                "skip_reason": skip_reason,
                "primary_topic": primary_topic,
                "subtopic": subtopic,
            }
        )
    return parsed


def _extract_token_counts(raw_response: Any) -> dict[str, int | None]:
    usage = getattr(raw_response, "usage", None)
    if usage is None:
        return {"input_token_count": None, "output_token_count": None}
    return {
        "input_token_count": getattr(usage, "prompt_tokens", None),
        "output_token_count": getattr(usage, "completion_tokens", None),
    }


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
