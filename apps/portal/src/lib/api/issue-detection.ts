import { request } from "./client";
import type { IssueLifecycleFilter, IssueSort, PlatformName, SocialIssueDetail, SocialIssueListResponse } from "./types";

export type SocialIssueListQuery = {
  date_from?: string;
  date_to?: string;
  page?: number;
  page_size?: number;
  platform: PlatformName;
  rapid_growth?: boolean;
  search?: string;
  sort?: IssueSort;
  status?: IssueLifecycleFilter;
};

export function listSocialIssues(
  query: SocialIssueListQuery,
) {
  const params = new URLSearchParams();
  params.set("platform", query.platform);
  params.set("page", String(query.page ?? 1));
  params.set("page_size", String(query.page_size ?? 20));
  params.set("sort", query.sort ?? "recommended");
  if (query.date_from) {
    params.set("date_from", query.date_from);
  }
  if (query.date_to) {
    params.set("date_to", query.date_to);
  }
  if (query.status) {
    params.set("status", query.status);
  }
  if (query.rapid_growth) {
    params.set("rapid_growth", "true");
  }
  if (query.search?.trim()) {
    params.set("search", query.search.trim());
  }
  return request<SocialIssueListResponse>(
    `/portal/issues?${params.toString()}`,
  );
}

export function getSocialIssueDetail(issueId: number, platform: PlatformName) {
  return request<SocialIssueDetail>(
    `/portal/issues/${issueId}?platform=${encodeURIComponent(platform)}`,
  );
}
