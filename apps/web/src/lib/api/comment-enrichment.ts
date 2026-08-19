import { request, withPlatform } from "./client";
import type {
  CommentEnrichmentRunPayload,
  CommentEnrichmentRunResponse,
  CommentEnrichmentStatisticsResponse,
  CommentEnrichmentStatus,
  PlatformName,
} from "./types";

export function getCommentEnrichmentStatus(platform: PlatformName) {
  return request<CommentEnrichmentStatus>(
    withPlatform("/comment-enrichment/status", platform),
  );
}

export function getCommentEnrichmentStatistics(platform: PlatformName) {
  return request<CommentEnrichmentStatisticsResponse>(
    withPlatform("/comment-enrichment/statistics", platform),
  );
}

export function runCommentEnrichment(payload: CommentEnrichmentRunPayload) {
  return request<CommentEnrichmentRunResponse>("/comment-enrichment/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function forceReprocessCommentEnrichment(payload: CommentEnrichmentRunPayload) {
  return request<CommentEnrichmentRunResponse>("/comment-enrichment/force-reprocess", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...payload, force_reprocess: true }),
  });
}

export function retryFailedCommentEnrichment(payload: CommentEnrichmentRunPayload) {
  return request<CommentEnrichmentRunResponse>("/comment-enrichment/retry-failed", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...payload, force_reprocess: false }),
  });
}
