# ruff: noqa: F403,F405
"""LLM provider configuration, JSON requests, retries, recovery, and parsing."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def _build_issue_detection_llm_config() -> LlmProviderConfig:
    config = build_llm_provider_config(settings)
    issue_model = settings.issue_detection_llm_model.strip()
    if not issue_model:
        return config
    return replace(config, model=issue_model)

def _issue_detection_provider_options() -> dict[str, Any] | None:
    if settings.issue_detection_reasoning_enabled:
        return None
    if settings.issue_detection_reasoning_disable_mode == "none":
        return None
    return {"extra_body": {"enable_thinking": False}}

def _issue_detection_llm_normal_max_tokens() -> int:
    return max(1, int(settings.issue_detection_llm_max_output_tokens))

def _issue_detection_llm_recovery_max_tokens() -> int:
    normal_max_tokens = _issue_detection_llm_normal_max_tokens()
    recovery_max_tokens = max(1, int(settings.issue_detection_llm_recovery_max_output_tokens))
    return max(normal_max_tokens + 1, recovery_max_tokens)

def _generate_issue_metadata_with_retries(
    cluster: IssueCluster,
    *,
    client: LlmClient,
    job_id: Any | None = None,
    failure_reasons: list[str] | None = None,
) -> dict[str, Any] | None:
    normal_max_tokens = _issue_detection_llm_normal_max_tokens()
    attempts: list[dict[str, Any]] = [
        {
            "request_mode": "generate",
            "attempt_mode": "normal",
            "max_tokens": normal_max_tokens,
            "retry_prompt": None,
        }
    ]
    json_retry_count = 0
    normal_retry_used = False
    recovery_used = False
    last_raw_content: str | None = None
    last_error_kind: str | None = None
    attempt_index = 0
    while attempt_index < len(attempts):
        attempt = attempts[attempt_index]
        attempt_index += 1
        try:
            return _generate_issue_metadata(
                cluster,
                client=client,
                job_id=job_id,
                attempt=attempt_index,
                max_tokens=int(attempt["max_tokens"]),
                attempt_mode=str(attempt["attempt_mode"]),
                retry_prompt=attempt.get("retry_prompt"),
            )
        except (IssueDetectionError, LlmClientError) as exc:
            finish_reason = getattr(exc, "finish_reason", None)
            content_is_empty = bool(getattr(exc, "content_is_empty", False))
            reasoning_only = bool(getattr(exc, "reasoning_only", False))
            last_raw_content = getattr(exc, "raw_content", None) or getattr(exc, "content", None) or last_raw_content
            last_error_kind = _issue_metadata_error_kind(exc)
            should_retry = False
            next_retry_strategy: str | None = None
            if _should_use_issue_detection_budget_recovery(
                last_error_kind,
                attempt_mode=str(attempt["attempt_mode"]),
                recovery_used=recovery_used,
            ):
                recovery_used = True
                attempts = attempts[:attempt_index] + [
                    {
                        "request_mode": "generate",
                        "attempt_mode": "budget_recovery",
                        "max_tokens": _issue_detection_llm_recovery_max_tokens(),
                        "retry_prompt": None,
                    }
                ]
                should_retry = True
                next_retry_strategy = "larger_output_budget"
            elif (
                not normal_retry_used
                and str(attempt["attempt_mode"]) == "normal"
                and last_error_kind in {"provider_timeout", "provider_transient_error"}
            ):
                normal_retry_used = True
                attempts = attempts[:attempt_index] + [
                    {
                        "request_mode": "generate",
                        "attempt_mode": "normal",
                        "max_tokens": normal_max_tokens,
                        "retry_prompt": None,
                    }
                ]
                should_retry = True
                next_retry_strategy = "normal_retry"
            elif (
                str(attempt["attempt_mode"]) == "normal"
                and json_retry_count < settings.issue_detection_max_retries
                and _should_retry_issue_metadata_attempt(exc, attempt_mode=str(attempt["request_mode"]))
            ):
                json_retry_count += 1
                attempts = attempts[:attempt_index] + [
                    {
                        "request_mode": "generate_retry",
                        "attempt_mode": "normal",
                        "max_tokens": normal_max_tokens,
                        "retry_prompt": ISSUE_METADATA_RETRY_SAME_REQUEST_PROMPT,
                    }
                ]
                should_retry = True
                next_retry_strategy = "json_retry"
            logged_error_kind = _issue_detection_terminal_error_kind(
                last_error_kind,
                attempt_mode=str(attempt["attempt_mode"]),
            )
            token_counts = _llm_error_token_counts(exc)
            logger.warning(
                "Issue detection LLM attempt failed: task_type=issue_generation cluster_id=%s attempt=%s attempt_mode=%s request_mode=%s provider=%s model=%s error_kind=%s max_attempts=%s max_tokens=%s prompt_tokens=%s completion_tokens=%s finish_reason=%s content_empty=%s reasoning_only=%s will_retry=%s next_retry_strategy=%s error=%s raw=%r",
                cluster.cluster_id,
                attempt_index,
                attempt["attempt_mode"],
                attempt["request_mode"],
                getattr(getattr(client, "config", None), "provider", None),
                getattr(getattr(client, "config", None), "model", None),
                logged_error_kind,
                len(attempts),
                attempt["max_tokens"],
                token_counts["input_token_count"],
                token_counts["output_token_count"],
                finish_reason,
                content_is_empty,
                reasoning_only,
                should_retry,
                next_retry_strategy,
                exc,
                _truncate_raw_content(last_raw_content),
                exc_info=not should_retry and logged_error_kind not in _KNOWN_LLM_ATTEMPT_ERROR_KINDS,
            )
            if not should_retry:
                if failure_reasons is not None:
                    failure_reasons.append(logged_error_kind)
                return None
            time.sleep(0.25 * (2 ** (attempt_index - 1)))
    if failure_reasons is not None and last_error_kind:
        failure_reasons.append(last_error_kind)
    return None

def _generate_issue_metadata(
    cluster: IssueCluster,
    *,
    client: LlmClient,
    job_id: Any | None = None,
    attempt: int,
    max_tokens: int,
    attempt_mode: str,
    retry_prompt: str | None = None,
) -> dict[str, Any]:
    representatives = _select_issue_metadata_representatives(cluster)
    caption_budget = settings.issue_detection_total_caption_max_tokens
    payload = {
        "primary_topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "cluster_size": len(cluster.members),
        "cluster_profile": _build_cluster_profile(cluster),
        "cohesion": round(cluster.cohesion, 4),
        "mean_pairwise_similarity": round(cluster.mean_pairwise_similarity, 4),
        "p10_pairwise_similarity": round(cluster.p10_pairwise_similarity, 4),
        "cluster_diameter": round(cluster.cluster_diameter, 4),
        "captions": _build_issue_metadata_caption_payload(representatives, token_budget=caption_budget),
    }
    return _request_issue_metadata(
        cluster=cluster,
        client=client,
        job_id=job_id,
        attempt=attempt,
        max_tokens=max_tokens,
        attempt_mode=attempt_mode,
        messages=[
            ChatMessage(
                role="system",
                content=(
                    f"{PROMPT_PATH.read_text(encoding='utf-8').strip()}\n{retry_prompt}"
                    if retry_prompt
                    else PROMPT_PATH.read_text(encoding="utf-8").strip()
                ),
            ),
            ChatMessage(role="user", content=json.dumps(payload, ensure_ascii=False)),
        ],
    )

def _repair_issue_metadata(
    cluster: IssueCluster,
    *,
    client: LlmClient,
    job_id: Any | None = None,
    attempt: int,
    max_tokens: int,
    attempt_mode: str,
    raw_content: str,
    error_kind: str,
) -> dict[str, Any]:
    return _request_issue_metadata(
        cluster=cluster,
        client=client,
        job_id=job_id,
        attempt=attempt,
        max_tokens=max_tokens,
        attempt_mode=attempt_mode,
        messages=[
            ChatMessage(role="system", content=ISSUE_METADATA_REPAIR_SYSTEM_PROMPT),
            ChatMessage(
                role="user",
                content=json.dumps(
                    {
                        "task": "repair_issue_metadata_json",
                        "error_kind": error_kind,
                        "raw_output_excerpt": _compact_repair_raw_content(raw_content),
                        "required_keys": "issue_name,issue_scope,is_valid_issue,is_single_event,event_type,canonical_event_summary,reason",
                    },
                    ensure_ascii=False,
                ),
            ),
        ],
    )

def _request_issue_metadata(
    *,
    cluster: IssueCluster,
    client: LlmClient,
    job_id: Any | None,
    attempt: int,
    max_tokens: int,
    attempt_mode: str,
    messages: list[ChatMessage],
) -> dict[str, Any]:
    provider_options = _issue_detection_provider_options()
    response_format = {"type": "json_object"}
    logger.warning(
        "Issue detection LLM request options: task_type=issue_generation cluster_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s reasoning_enabled=%s reasoning_disable_mode=%s provider_options=%s response_format=%s",
        cluster.cluster_id,
        attempt,
        attempt_mode,
        getattr(getattr(client, "config", None), "provider", None),
        getattr(getattr(client, "config", None), "model", None),
        max_tokens,
        settings.issue_detection_reasoning_enabled,
        settings.issue_detection_reasoning_disable_mode,
        provider_options,
        response_format,
    )
    result = client.chat_completion(
        [
            *messages,
        ],
        max_tokens=max_tokens,
        temperature=0,
        response_format=response_format,
        provider_options=provider_options,
    )
    token_counts = _extract_token_counts(result.raw)
    finish_reason = _extract_finish_reason(result.raw)
    reasoning_tokens = _extract_reasoning_tokens(result.raw)
    content_is_empty = not bool((result.content or "").strip())
    add_issue_detection_job_tokens(
        job_id=job_id,
        input_token_count=token_counts["input_token_count"],
        output_token_count=token_counts["output_token_count"],
    )
    logger.warning(
        "Issue detection LLM response: task_type=issue_generation cluster_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s prompt_tokens=%s completion_tokens=%s reasoning_tokens=%s finish_reason=%s content_empty=%s reasoning_only=%s error_kind=%s will_retry=%s next_retry_strategy=%s raw=%r",
        cluster.cluster_id,
        attempt,
        attempt_mode,
        getattr(getattr(client, "config", None), "provider", None),
        getattr(getattr(client, "config", None), "model", None),
        max_tokens,
        token_counts["input_token_count"],
        token_counts["output_token_count"],
        reasoning_tokens,
        finish_reason,
        content_is_empty,
        False,
        None,
        False,
        None,
        _truncate_raw_content(result.content),
    )
    try:
        parsed = _parse_issue_metadata(result.content)
        if finish_reason == "length":
            error = IssueDetectionError("Output LLM issue detection terpotong karena finish_reason=length.")
            setattr(error, "finish_reason", finish_reason)
            setattr(error, "content_is_empty", content_is_empty)
            setattr(error, "reasoning_only", False)
            setattr(error, "raw_content", result.content)
            setattr(error, "token_counts", token_counts)
            raise error
        return parsed
    except IssueDetectionError as exc:
        setattr(exc, "finish_reason", finish_reason)
        setattr(exc, "content_is_empty", content_is_empty)
        setattr(exc, "reasoning_only", False)
        setattr(exc, "raw_content", result.content)
        setattr(exc, "token_counts", token_counts)
        raise

def _parse_issue_metadata(text: str | None) -> dict[str, Any]:
    stripped = _normalize_issue_metadata_json(text)
    if not stripped:
        raise IssueDetectionError("Output LLM issue detection kosong.")
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise IssueDetectionError(
            f"Output LLM issue detection bukan JSON valid. raw={_raw_output_snippet(text)}"
        ) from exc
    required = {
        "issue_name",
        "issue_scope",
        "is_valid_issue",
        "is_single_event",
        "event_type",
        "canonical_event_summary",
    }
    if not isinstance(data, dict):
        raise IssueDetectionError(
            f"Output LLM issue detection harus JSON object. raw={_raw_output_snippet(text)}"
        )
    if not required.issubset(data):
        raise IssueDetectionError("Output LLM issue detection tidak lengkap.")
    is_valid = bool(data["is_valid_issue"])
    is_single_event = bool(data.get("is_single_event"))
    issue_name = str(data.get("issue_name") or "").strip()[:180]
    raw_scope = data.get("issue_scope")
    issue_scope = str(raw_scope or "").strip().upper() if raw_scope is not None else ""
    event_type = str(data.get("event_type") or "").strip()[:80]
    main_entity = str(data.get("main_entity") or "").strip()[:180]
    location = str(data.get("location") or "").strip()[:180]
    canonical_event_summary = str(data.get("canonical_event_summary") or "").strip()[:300]
    event_date = _normalize_event_date(data.get("event_date"))
    if is_valid:
        if not issue_name:
            raise IssueDetectionError("issue_name output LLM kosong.")
        if issue_scope not in VALID_ISSUE_SCOPES:
            raise IssueDetectionError("issue_scope output LLM tidak valid.")
        if not canonical_event_summary:
            raise IssueDetectionError("canonical_event_summary output LLM kosong.")
    else:
        issue_name = ""
        canonical_event_summary = ""
        event_type = ""
        main_entity = ""
        location = ""
        event_date = None
        issue_scope = issue_scope if issue_scope in VALID_ISSUE_SCOPES else ""
    return {
        "issue_name": issue_name,
        "issue_scope": _normalize_issue_scope(issue_scope),
        "is_valid_issue": is_valid,
        "is_single_event": is_single_event,
        "event_type": event_type,
        "main_entity": main_entity,
        "location": location,
        "event_date": event_date,
        "canonical_event_summary": canonical_event_summary,
        "reason": str(data.get("reason") or "").strip()[:150],
    }

def _normalize_issue_scope(value: str) -> str:
    if value == "SPECIFIC":
        return "SPECIFIC_EVENT"
    if value == "GENERAL":
        return "GENERAL_ISSUE"
    return value

def _should_retry_issue_metadata_attempt(exc: Exception, *, attempt_mode: str) -> bool:
    error_kind = _issue_metadata_error_kind(exc)
    if error_kind in {"non_retryable", "provider_request_failed", "reasoning_budget_exhausted"}:
        return False
    if error_kind in {"provider_timeout", "provider_transient_error"}:
        return False
    if attempt_mode == "generate":
        return error_kind in {"provider_empty_response", "truncated_json", "invalid_json", "schema_invalid"}
    if attempt_mode == "generate_retry":
        return error_kind in {"truncated_json", "invalid_json", "schema_invalid"}
    if attempt_mode == "repair":
        return error_kind in {"provider_empty_response", "truncated_json", "invalid_json", "schema_invalid"}
    return False

def _should_use_issue_detection_budget_recovery(
    error_kind: str,
    *,
    attempt_mode: str,
    recovery_used: bool,
) -> bool:
    return (
        error_kind == "reasoning_budget_exhausted"
        and attempt_mode != "budget_recovery"
        and not recovery_used
    )

def _issue_detection_terminal_error_kind(error_kind: str, *, attempt_mode: str) -> str:
    if error_kind == "reasoning_budget_exhausted" and attempt_mode == "budget_recovery":
        return "reasoning_budget_exhausted_after_recovery"
    return error_kind

def _merge_llm_error_kind(exc: Exception) -> str:
    client_error_kind = _llm_client_error_kind(exc)
    if client_error_kind is not None:
        return client_error_kind
    if isinstance(exc, (json.JSONDecodeError, TypeError)):
        return "invalid_json"
    return "non_retryable"

def _issue_metadata_error_kind(exc: Exception) -> str:
    finish_reason = getattr(exc, "finish_reason", None)
    client_error_kind = _llm_client_error_kind(exc)
    if client_error_kind is not None:
        return client_error_kind
    if isinstance(exc, IssueDetectionError):
        message = str(exc)
        if finish_reason == "length" or "terpotong" in message:
            return "truncated_json"
        if "bukan JSON valid" in message or "harus JSON object" in message:
            return "invalid_json"
        if "tidak lengkap" in message:
            return "schema_invalid"
    return "non_retryable"

def _llm_client_error_kind(exc: Exception) -> str | None:
    if not isinstance(exc, LlmClientError):
        return None
    finish_reason = getattr(exc, "finish_reason", None)
    content_is_empty = bool(getattr(exc, "content_is_empty", False))
    reasoning_only = bool(getattr(exc, "reasoning_only", False))
    if isinstance(exc, LlmTimeoutError):
        return "provider_timeout"
    if finish_reason == "length" and content_is_empty and reasoning_only:
        return "reasoning_budget_exhausted"
    if content_is_empty:
        return "provider_empty_response"
    if finish_reason == "length":
        return "provider_length_response"
    if _is_transient_llm_client_error(exc):
        return "provider_transient_error"
    return "provider_request_failed"

def _is_transient_llm_client_error(exc: LlmClientError) -> bool:
    message = str(exc).lower()
    transient_markers = (
        "timeout",
        "timed out",
        "connection reset",
        "connection aborted",
        "temporarily unavailable",
        "rate limit",
        "429",
        "500",
        "502",
        "503",
        "504",
        "server error",
    )
    return any(marker in message for marker in transient_markers)

def _llm_error_token_counts(exc: Exception) -> dict[str, int | None]:
    token_counts = getattr(exc, "token_counts", None)
    if not isinstance(token_counts, dict):
        return {"input_token_count": None, "output_token_count": None}
    return {
        "input_token_count": token_counts.get("input_token_count"),
        "output_token_count": token_counts.get("output_token_count"),
    }

def _compact_repair_raw_content(text: str | None, *, limit: int = 240) -> str:
    if not text:
        return ""
    raw = text.strip()
    if len(raw) <= limit:
        return raw
    head = raw[: min(140, limit // 2)].rstrip()
    tail = raw[-min(80, max(40, limit // 3)) :].lstrip()
    return f"{head} ... {tail}"

def _normalize_issue_metadata_json(text: str | None) -> str:
    if text is None:
        return ""
    stripped = text.strip()
    if not stripped:
        return ""

    lines = stripped.splitlines()
    if lines and lines[0].strip().lower() in {"```", "```json"}:
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()

    if stripped.lower().startswith("json"):
        remainder = stripped[4:].lstrip()
        if remainder.startswith(("{", "[")):
            stripped = remainder
    return stripped

def _raw_output_snippet(text: str | None, *, limit: int = 500) -> str:
    raw = "" if text is None else text
    if len(raw) > limit:
        raw = f"{raw[:limit]}...[truncated {len(raw) - limit} chars]"
    return repr(raw)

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
    if not choices and isinstance(raw_response, dict):
        choices = raw_response.get("choices")
    if not choices:
        return None
    first_choice = choices[0]
    value = getattr(first_choice, "finish_reason", None)
    if value is None and isinstance(first_choice, dict):
        value = first_choice.get("finish_reason")
    return value

def _extract_reasoning_tokens(raw_response: Any) -> int | None:
    usage = getattr(raw_response, "usage", None)
    if usage is None and isinstance(raw_response, dict):
        usage = raw_response.get("usage")
    if usage is None:
        return None
    if isinstance(usage, dict):
        completion_details = usage.get("completion_tokens_details") or {}
        if isinstance(completion_details, dict) and completion_details.get("reasoning_tokens") is not None:
            return int(completion_details["reasoning_tokens"])
        if usage.get("reasoning_tokens") is not None:
            return int(usage["reasoning_tokens"])
        return None
    completion_details = getattr(usage, "completion_tokens_details", None)
    if completion_details is not None:
        reasoning_tokens = getattr(completion_details, "reasoning_tokens", None)
        if reasoning_tokens is not None:
            return int(reasoning_tokens)
    reasoning_tokens = getattr(usage, "reasoning_tokens", None)
    return int(reasoning_tokens) if reasoning_tokens is not None else None

def _truncate_raw_content(text: str | None, *, limit: int = 500) -> str:
    raw = "" if text is None else text
    if len(raw) <= limit:
        return raw
    return f"{raw[:limit]}...[truncated {len(raw) - limit} chars]"


__all__ = [name for name in globals() if not name.startswith("__")]
