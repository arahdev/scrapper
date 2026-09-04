import { request } from "./client";
import type {
  AnalyticsBreakdownResponse,
  AnalyticsEngagementResponse,
  AnalyticsOverview,
  AnalyticsSourcesResponse,
  PortalTopicDetailResponse,
  PortalTopicListResponse,
} from "./types";

export type AnalyticsQuery = {
  dateRange: string;
  issueId?: number | null;
  platform: string;
  topic: string;
  entity: string;
  location: string;
  search: string;
};

export type TimeSeriesGranularity = "day" | "hour";

function toISODate(date: Date) {
  const month = `${date.getMonth() + 1}`.padStart(2, "0");
  const day = `${date.getDate()}`.padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

export function buildAnalyticsParams(query: AnalyticsQuery) {
  const days = Number(query.dateRange || 7);
  const today = new Date();
  const from = new Date(today.getFullYear(), today.getMonth(), today.getDate() - days + 1);
  const params = new URLSearchParams({
    date_from: toISODate(from),
    date_to: toISODate(today),
  });

  [
    ["platform", query.platform],
    ["issue_id", query.issueId ? String(query.issueId) : ""],
    ["topic", query.topic],
    ["entity", query.entity],
    ["location", query.location],
    ["search", query.search.trim()],
  ].forEach(([key, value]) => {
    if (value) {
      params.set(key, value);
    }
  });

  return params;
}

export function getAnalyticsOverview(query: AnalyticsQuery) {
  return request<AnalyticsOverview>(`/portal/overview?${buildAnalyticsParams(query).toString()}`);
}

export function getAnalyticsEngagement(
  query: AnalyticsQuery,
  options?: { dateFrom?: string; dateTo?: string; granularity?: TimeSeriesGranularity },
) {
  const params = buildAnalyticsParams(query);
  if (options?.dateFrom) {
    params.set("date_from", options.dateFrom);
  }
  if (options?.dateTo) {
    params.set("date_to", options.dateTo);
  }
  if (options?.granularity) {
    params.set("granularity", options.granularity);
  }
  return request<AnalyticsEngagementResponse>(`/portal/analytics/engagement?${params.toString()}`);
}

export function getAnalyticsBreakdown(
  dimension: "topics" | "entities" | "locations",
  query: AnalyticsQuery,
  pagination: { page: number; pageSize: number },
) {
  const params = buildAnalyticsParams(query);
  params.set("page", String(pagination.page));
  params.set("page_size", String(pagination.pageSize));
  return request<AnalyticsBreakdownResponse>(`/portal/analytics/${dimension}?${params.toString()}`);
}

export function getAnalyticsSources(query: AnalyticsQuery, pagination: { page: number; pageSize: number }) {
  const params = buildAnalyticsParams(query);
  params.set("page", String(pagination.page));
  params.set("page_size", String(pagination.pageSize));
  return request<AnalyticsSourcesResponse>(`/portal/analytics/sources?${params.toString()}`);
}

export function getPortalTopics(query: AnalyticsQuery, limit = 8) {
  const params = buildAnalyticsParams(query);
  params.set("limit", String(limit));
  return request<PortalTopicListResponse>(`/portal/topics?${params.toString()}`);
}

export function getPortalTopicDetail(topic: string, query: AnalyticsQuery, options?: { issueLimit?: number; subtopicLimit?: number }) {
  const params = buildAnalyticsParams(query);
  params.set("subtopic_limit", String(options?.subtopicLimit ?? 8));
  params.set("issue_limit", String(options?.issueLimit ?? 8));
  return request<PortalTopicDetailResponse>(`/portal/topics/${encodeURIComponent(topic)}?${params.toString()}`);
}
