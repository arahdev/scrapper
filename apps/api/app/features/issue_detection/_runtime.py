"""Shared imports, constants, and repository hooks for issue detection modules."""

from __future__ import annotations

import json
import logging
import math
import re
import time
import warnings
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from hashlib import sha1
from pathlib import Path
from typing import Any
from redis import Redis
from app.clients.llm import (
    ChatMessage,
    LlmClient,
    LlmClientError,
    LlmProviderConfig,
    LlmTimeoutError,
    build_llm_provider_config,
)
from app.config import settings
from app.features.issue_detection.schemas import (
    IssueClusterGenerateRequest,
    IssueDetectionRunRequest,
    IssueDetectionRunResponse,
)
from app.repositories.issue_detection_repository import (
    add_issue_detection_job_tokens,
    apply_issue_assignment_results,
    assign_content_to_issue,
    claim_embedding_candidates,
    count_social_issues as count_social_issue_rows,
    create_cluster_preview_run,
    create_issue,
    find_reusable_cluster_preview_run,
    get_cluster_preview_run,
    get_latest_cluster_preview_run,
    get_social_issue_detail,
    has_do_not_merge_history,
    get_issue_detection_candidate_diagnostics,
    list_active_issues,
    list_issue_metric_source_rows,
    list_social_issues as list_social_issue_rows,
    list_assignment_candidates,
    list_cluster_candidates,
    list_cluster_member_fingerprint_statuses,
    list_cluster_preview_snapshots,
    list_issue_merge_backfill_candidates,
    list_issues_by_ids,
    list_merge_candidate_issues,
    list_pending_clusters,
    list_recent_closed_issues,
    merge_issues,
    clear_pending_cluster_members,
    mark_cluster_low_confidence,
    mark_cluster_failed,
    mark_cluster_members,
    record_cluster_assignment_decision,
    mark_embedding_failed,
    record_issue_merge_decision,
    refresh_issue_metadata,
    reopen_closed_issue,
    save_content_embeddings,
    SocialIssueNotFoundError,
    social_issue_total_pages,
    update_cluster_preview_snapshot_status,
    update_cluster_preview_run_status,
    update_issue_lifecycle_statuses,
    upsert_issue_metrics,
)
from app.services.embedding import EmbeddingServiceError, encode_texts as encode_embedding_texts
PROMPT_PATH = Path(__file__).resolve().with_name("prompt.txt")
logger = logging.getLogger(__name__)
DEFAULT_CLUSTER_WINDOW_DAYS = 7
DEFAULT_BACKFILL_CLUSTER_WINDOW_DAYS = 30
ISSUE_METADATA_REPAIR_SYSTEM_PROMPT = (
    "Perbaiki output menjadi satu JSON object valid, minified, tanpa markdown. "
    "Jangan menambah narasi. reason maksimal 150 karakter. "
    "canonical_event_summary maksimal 300 karakter."
)
ISSUE_METADATA_RETRY_SAME_REQUEST_PROMPT = (
    "Balas ulang satu JSON object valid, minified, tanpa markdown, tanpa teks lain."
)
VALID_ISSUE_SCOPES = {"SPECIFIC_EVENT", "ONGOING_CASE", "EVENT_SERIES", "GENERAL_ISSUE", "GENERAL", "SPECIFIC"}
_KNOWN_LLM_ATTEMPT_ERROR_KINDS = {
    "reasoning_budget_exhausted",
    "reasoning_budget_exhausted_after_recovery",
    "provider_empty_response",
    "provider_length_response",
    "provider_request_failed",
    "provider_timeout",
    "provider_transient_error",
    "truncated_json",
    "invalid_json",
    "schema_invalid",
}
_AUTO_ACTION_CONFLICTS = {
    "main_entity_mismatch",
    "event_tokens_mismatch",
    "location_mismatch",
    "event_date_far",
    "specific_event_temporal_mismatch",
    "identifying_detail_mismatch",
}
_HARD_CASE_CONFLICT_COMBINATIONS = (
    {"identifying_detail_mismatch"},
    {"main_entity_mismatch", "location_mismatch"},
    {"main_entity_mismatch", "event_tokens_mismatch"},
    {"main_entity_mismatch", "identifying_detail_mismatch"},
    {"location_mismatch", "identifying_detail_mismatch"},
    {"location_mismatch", "event_tokens_mismatch", "event_date_far"},
)
_STRUCTURED_CASE_ANCHORS = {"entity", "location", "event_date"}
_CONTEXT_CASE_ANCHORS = {"event_context", "event_type"}
_PARENT_EVENT_UPDATE_CONFLICTS = {
    "main_entity_mismatch",
    "event_tokens_mismatch",
    "subtopic_mismatch_penalty",
}
_CASE_UPDATE_SCOPES = {"ONGOING_CASE", "EVENT_SERIES"}
_SPECIFIC_EVENT_SCOPE = "SPECIFIC_EVENT"
_CASE_ANCHOR_CONFLICTS = {
    "entity": {"main_entity_mismatch"},
    "location": {"location_mismatch"},
    "event_date": {"event_date_far", "specific_event_temporal_mismatch"},
    "event_context": {"event_tokens_mismatch"},
    "event_type": {"event_tokens_mismatch"},
    "identifying_detail": {"identifying_detail_mismatch"},
}
_MERGE_CONFLICT_PENALTIES = {
    "main_entity_mismatch": 0.20,
    "location_mismatch": 0.20,
    "event_tokens_mismatch": 0.22,
    "event_date_far": 0.18,
    "specific_event_temporal_mismatch": 0.24,
    "identifying_detail_mismatch": 0.22,
    "subtopic_mismatch_penalty": 0.02,
}
_issue_metrics_redis_client: Redis | None = None
_REOPEN_HARD_CONFLICTS = {
    "main_entity_mismatch",
    "location_mismatch",
    "event_tokens_mismatch",
    "event_date_far",
    "identifying_detail_mismatch",
}
_REOPEN_STRONG_CASE_ANCHORS = _STRUCTURED_CASE_ANCHORS | _CONTEXT_CASE_ANCHORS | {"identifying_detail"}
_REOPEN_THRESHOLD_MARGIN = 0.05
_ISSUE_REUSE_ALLOWED_DECISIONS = {"SAME_ISSUE", "SAME_CASE_UPDATE"}
_BOILERPLATE_PATTERNS = [
    r"warning[:\-\s].*$",
    r"perhatian[:\-\s].*$",
    r"disclaimer[:\-\s].*$",
    r"konten ini hanya.*$",
    r"untuk informasi lebih lanjut.*$",
    r"follow akun.*$",
    r"jangan lupa (?:like|share|comment|subscribe).*$",
]

__all__ = [name for name in globals() if not name.startswith("__")]
