import { buildAnalyticsParams, type AnalyticsQuery } from "./analytics";
import { request } from "./client";
import type { ConversationListResponse, ConversationSort } from "./types";

export function listConversations(
  query: AnalyticsQuery,
  options: { page: number; pageSize: number; sort: ConversationSort },
) {
  const params = buildAnalyticsParams(query);
  params.set("page", String(options.page));
  params.set("page_size", String(options.pageSize));
  params.set("sort", options.sort);
  return request<ConversationListResponse>(`/portal/conversations?${params.toString()}`);
}
