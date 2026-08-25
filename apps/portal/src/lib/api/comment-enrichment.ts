import { request } from "./client";
import type { CommentEnrichmentStatisticsResponse, PlatformName } from "./types";

export function getCommentEnrichmentStatistics(platform: PlatformName) {
  return request<CommentEnrichmentStatisticsResponse>(
    `/comment-enrichment/statistics?platform=${encodeURIComponent(platform)}`,
  );
}
