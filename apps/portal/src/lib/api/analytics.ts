import { request } from "./client";
import type { AnalyticsOverview } from "./types";

export type AnalyticsQuery = {
  dateRange: string;
  platform: string;
  topic: string;
  entity: string;
  location: string;
  search: string;
};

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
  return request<AnalyticsOverview>(`/analytics/overview?${buildAnalyticsParams(query).toString()}`);
}
